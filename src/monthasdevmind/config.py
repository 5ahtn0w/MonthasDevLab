"""F042 — gestore della configurazione: fonti a strati, validazione completa, origine di ogni valore.

Precedenza (dalla più debole): default < file utente (XDG) < file di progetto < ambiente < CLI.

- file utente: ``$XDG_CONFIG_HOME/monthasdevmind/config.toml`` (``~/.config`` se la variabile manca);
- file di progetto: ``<repo>/.monthasdevmind.toml`` oppure ``[tool.monthasdevmind]`` del
  ``pyproject.toml`` della repo (se ci sono entrambi vince il file dedicato e lo si dichiara);
- ambiente: ``MONTHASDEVMIND_<SEZIONE>_<CHIAVE>`` (es. ``MONTHASDEVMIND_KNOWLEDGE_MODEL``);
- CLI: dizionario ``{"sezione.chiave": valore}`` dei soli flag passati davvero.

Il file di progetto sta dentro la repo analizzata, quindi **non è fidato**: non può impostare
le chiavi marcate ``trusted`` (indirizzo di Ollama, directory di stato, segreti). Chiavi
sconosciute e versioni future sono errori; i percorsi relativi si risolvono rispetto al file
che li dichiara (ambiente e CLI: rispetto alla directory corrente). I segreti sono solo
riferimenti ``env:NOME``: il valore non viene mai letto finché non serve, né serializzato.
Nessun effetto collaterale all'import.
"""

from __future__ import annotations

import os
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field, fields, replace
from enum import StrEnum
from pathlib import Path
from typing import Any, get_type_hints

from monthasdevmind.private_fs import writable_by_others

__all__ = [
    "CONFIG_VERSION",
    "AppConfig",
    "ConfigDiagnostic",
    "ConfigError",
    "ConfigSource",
    "ConfigurationManager",
    "SecretRef",
]

CONFIG_VERSION = 1
ENV_PREFIX = "MONTHASDEVMIND_"
_TOML_POSITION = re.compile(r"\(at line (\d+), column (\d+)\)")


class ConfigSource(StrEnum):
    DEFAULT = "default"
    USER_FILE = "user_file"
    PROJECT_FILE = "project_file"
    ENVIRONMENT = "environment"
    CLI = "cli"


@dataclass(frozen=True, slots=True)
class SecretRef:
    """Riferimento a un segreto (``env:NOME``); il valore non entra mai in repr, JSON o log."""

    reference: str

    def __post_init__(self) -> None:
        if not re.fullmatch(r"env:[A-Z_][A-Z0-9_]*", self.reference):
            raise ValueError("secret_reference_invalid")

    def resolve(self, environ: Mapping[str, str] | None = None) -> str | None:
        return (os.environ if environ is None else environ).get(self.reference[4:])

    def __repr__(self) -> str:
        return f"SecretRef({self.reference!r}, value=<redacted>)"

    __str__ = __repr__


# ── schema ───────────────────────────────────────────────────────────────────────────


def _meta(
    *, trusted: bool = False, choices: tuple[str, ...] = (), minimum=None, maximum=None
):
    return {"trusted": trusted, "choices": choices, "min": minimum, "max": maximum}


def _field(
    default,
    *,
    trusted: bool = False,
    choices: tuple[str, ...] = (),
    minimum=None,
    maximum=None,
):
    meta = {"trusted": trusted, "choices": choices, "min": minimum, "max": maximum}
    return field(default=default, metadata=meta)


@dataclass(frozen=True, slots=True)
class RepositoryConfig:
    state_dir: Path | None = field(default=None, metadata=_meta(trusted=True))


@dataclass(frozen=True, slots=True)
class KnowledgeConfig:
    model: str = _field("nomic-embed-text")
    ollama_url: str = _field("http://127.0.0.1:11434", trusted=True)
    embeddings: bool = _field(True)
    # 0 = decide Ollama (tutti i core). Su una macchina già occupata conviene 1 o 2: con
    # tutti i core i thread si contendono la CPU e l'indice rallenta di un ordine di grandezza.
    ollama_threads: int = _field(0, minimum=0, maximum=64)
    chunk_size: int = _field(1000, minimum=100, maximum=20000)
    overlap: int = _field(150, minimum=0, maximum=5000)
    top_k: int = _field(10, minimum=1, maximum=50)


@dataclass(frozen=True, slots=True)
class AgentsConfig:
    """F020/F023. I limiti sono ``trusted``: la repo analizzata non può alzarseli da sola."""

    enabled: bool = _field(False)
    max_parallel: int = _field(4, trusted=True, minimum=1, maximum=16)
    max_steps: int = _field(20, trusted=True, minimum=1, maximum=200)
    step_timeout: int = _field(120, trusted=True, minimum=1, maximum=3600)
    max_seconds: int = _field(600, trusted=True, minimum=1, maximum=86400)
    max_tool_calls: int = _field(50, trusted=True, minimum=0, maximum=10000)
    max_processes: int = _field(4, trusted=True, minimum=0, maximum=1000)
    max_external_calls: int = _field(0, trusted=True, minimum=0, maximum=1000)


@dataclass(frozen=True, slots=True)
class DashboardConfig:
    """F041. La porta è ``trusted``: la repository osservata non sceglie dove si ascolta."""

    port: int = _field(8741, trusted=True, minimum=0, maximum=65535)
    refresh_seconds: int = _field(5, minimum=1, maximum=3600)


@dataclass(frozen=True, slots=True)
class AutonomyConfig:
    """E07. Tutto ``trusted``: eseguire i test è eseguire codice della repo, e la repo
    analizzata non può accenderselo né allargarsi i limiti dal proprio file di progetto."""

    enabled: bool = _field(False, trusted=True)
    workspaces_dir: Path | None = field(default=None, metadata=_meta(trusted=True))
    command_timeout: int = _field(900, trusted=True, minimum=1, maximum=86400)
    max_output_bytes: int = _field(20_000, trusted=True, minimum=0, maximum=10_000_000)
    approval_ttl_hours: int = _field(72, trusted=True, minimum=1, maximum=720)


@dataclass(frozen=True, slots=True)
class MonitoringConfig:
    metrics: bool = _field(True)
    #: ogni quanti secondi il monitor guarda git (F024, direzione 6A: a intervalli)
    watch_interval: int = _field(30, minimum=1, maximum=3600)
    #: quiete richiesta dopo l'ultima modifica prima di reindicizzare
    debounce_seconds: int = _field(2, minimum=0, maximum=600)
    #: rilettura completa di sicurezza, anche senza modifiche viste
    reindex_minutes: int = _field(1440, minimum=1, maximum=10080)
    #: analisi di qualità giornaliera «HH:MM» nel fuso ``timezone``; vuoto = spenta
    quality_daily_at: str = _field("")
    #: raccomandazioni registrate nello storico ogni giorno «HH:MM»; vuoto = spento
    recommendations_daily_at: str = _field("")
    timezone: str = _field("UTC")
    retention_days: int = _field(90, minimum=1, maximum=3650)


@dataclass(frozen=True, slots=True)
class SpecsConfig:
    """E09 (F044-F049). ``assist`` è ``trusted``: la cartella analizzata non può
    accendersi da sola l'uso di un modello. Spento, tutto lavora a regole in locale."""

    assist: bool = _field(False, trusted=True)
    max_file_bytes: int = _field(2_097_152, minimum=1, maximum=104_857_600)
    max_total_bytes: int = _field(20_971_520, minimum=1, maximum=1_073_741_824)
    max_files: int = _field(200, minimum=1, maximum=10_000)
    max_requirements: int = _field(5000, minimum=1, maximum=100_000)
    max_findings: int = _field(1000, minimum=1, maximum=100_000)
    #: somiglianza (percentuale) oltre la quale due requisiti sono «quasi uguali»
    near_duplicate_percent: int = _field(90, minimum=0, maximum=100)
    #: regole del validatore da spegnere, separate da virgola (es. «VAL-UND-001»)
    disabled_rules: str = _field("")
    #: stile architetturale per ``specs design`` (vuoto = ne viene proposto uno)
    design_style: str = _field(
        "",
        choices=("", "modular_monolith", "layered", "hexagonal", "cli_tool", "library"),
    )
    #: carico (requisiti che non sono criteri) oltre il quale una funzionalità del
    #: piano è «da dividere»
    max_feature_size: int = _field(20, minimum=1, maximum=10_000)


@dataclass(frozen=True, slots=True)
class LoggingConfig:
    level: str = _field("WARNING", choices=("DEBUG", "INFO", "WARNING", "ERROR"))
    format: str = _field("text", choices=("text", "json"))
    file: Path | None = field(default=None, metadata=_meta(trusted=True))
    max_bytes: int = _field(5_000_000, minimum=10_000, maximum=1_000_000_000)
    backups: int = _field(3, minimum=0, maximum=50)


@dataclass(frozen=True, slots=True)
class IntegrationsConfig:
    github_token: SecretRef | None = field(default=None, metadata=_meta(trusted=True))


@dataclass(frozen=True, slots=True)
class AppConfig:
    """Configurazione tipizzata e immutabile; ``sources`` dice da dove viene ogni valore."""

    repository: RepositoryConfig = field(default_factory=RepositoryConfig)
    knowledge: KnowledgeConfig = field(default_factory=KnowledgeConfig)
    agents: AgentsConfig = field(default_factory=AgentsConfig)
    dashboard: DashboardConfig = field(default_factory=DashboardConfig)
    autonomy: AutonomyConfig = field(default_factory=AutonomyConfig)
    monitoring: MonitoringConfig = field(default_factory=MonitoringConfig)
    specs: SpecsConfig = field(default_factory=SpecsConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    integrations: IntegrationsConfig = field(default_factory=IntegrationsConfig)
    config_version: int = CONFIG_VERSION
    sources: Mapping[str, tuple[ConfigSource, str]] = field(default_factory=dict)

    def value(self, key: str) -> Any:
        section, name = key.split(".", 1)
        return getattr(getattr(self, section), name)

    def explain(self) -> list[dict[str, Any]]:
        """Ogni chiave con valore (segreti redatti) e origine, in ordine di sezione e chiave."""
        out = []
        for key in _keys():
            source, origin = self.sources.get(key, (ConfigSource.DEFAULT, ""))
            out.append(
                {
                    "key": key,
                    "value": _public(self.value(key)),
                    "source": str(source),
                    "origin": origin,
                }
            )
        return out

    def to_json(self) -> dict[str, Any]:
        data: dict[str, Any] = {"config_version": self.config_version}
        for key in _keys():
            section, name = key.split(".", 1)
            data.setdefault(section, {})[name] = _public(self.value(key))
        return data


_SECTIONS = {
    "repository": RepositoryConfig,
    "knowledge": KnowledgeConfig,
    "agents": AgentsConfig,
    "dashboard": DashboardConfig,
    "autonomy": AutonomyConfig,
    "monitoring": MonitoringConfig,
    "specs": SpecsConfig,
    "logging": LoggingConfig,
    "integrations": IntegrationsConfig,
}


def _keys() -> list[str]:
    return [f"{s}.{f.name}" for s, cls in _SECTIONS.items() for f in fields(cls)]


def _spec(key: str):
    section, name = key.split(".", 1)
    cls = _SECTIONS[section]
    hints = get_type_hints(cls)
    meta = next(f for f in fields(cls) if f.name == name).metadata
    return hints[name], meta


def _public(value: Any) -> Any:
    if isinstance(value, SecretRef):
        return value.reference  # il riferimento, mai il valore
    if isinstance(value, Path):
        return value.as_posix()
    return value


# ── diagnostiche ─────────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True, order=True)
class ConfigDiagnostic:
    """Errore o avviso con origine e chiave; mai il valore (potrebbe essere un segreto)."""

    severity: str  # error | warning
    code: str
    source: str
    origin: str
    key: str = ""
    line: int | None = None
    column: int | None = None

    def to_json(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "code": self.code,
            "source": self.source,
            "origin": self.origin,
            "key": self.key,
            "line": self.line,
            "column": self.column,
        }


class ConfigError(Exception):
    def __init__(self, diagnostics: list[ConfigDiagnostic]) -> None:
        super().__init__(", ".join(sorted({d.code for d in diagnostics})))
        self.diagnostics = sorted(diagnostics)


# ── conversione e validazione di un singolo valore ───────────────────────────────────


def _convert(key: str, raw: Any, *, from_text: bool, base: Path) -> Any:
    """Valore tipizzato o ValueError(codice). ``from_text``: ambiente (stringhe da interpretare)."""
    kind, meta = _spec(key)
    optional = type(None) in getattr(kind, "__args__", ())
    target = next(
        (a for a in getattr(kind, "__args__", (kind,)) if a is not type(None)), kind
    )
    if optional and (raw is None or (from_text and raw == "")):
        return None
    if target is bool:
        if isinstance(raw, bool):
            return raw
        if (
            from_text
            and isinstance(raw, str)
            and raw.lower() in ("1", "true", "yes", "on", "0", "false", "no", "off")
        ):
            return raw.lower() in ("1", "true", "yes", "on")
        raise ValueError("expected_bool")
    if target is int:
        if isinstance(raw, int) and not isinstance(raw, bool):
            value = raw
        elif (
            from_text
            and isinstance(raw, str)
            and re.fullmatch(r"-?\d{1,12}", raw.strip())
        ):
            value = int(raw)
        else:
            raise ValueError("expected_int")
        if (meta["min"] is not None and value < meta["min"]) or (
            meta["max"] is not None and value > meta["max"]
        ):
            raise ValueError("out_of_range")
        return value
    if target is Path:
        if not isinstance(raw, str) or not raw or "\x00" in raw:
            raise ValueError("expected_path")
        path = Path(raw).expanduser()
        return path if path.is_absolute() else (base / path)
    if target is SecretRef:
        if not isinstance(raw, str):
            raise ValueError("secret_reference_invalid")
        return SecretRef(raw)  # ValueError se non è env:NOME
    if not isinstance(raw, str) or not raw:
        raise ValueError("expected_string")
    if meta["choices"]:
        value = raw.upper() if key == "logging.level" else raw
        if value not in meta["choices"]:
            raise ValueError("invalid_choice")
        return value
    return raw


# ── gestore ──────────────────────────────────────────────────────────────────────────


class ConfigurationManager:
    """Carica e valida la configurazione. Filesystem, ambiente e directory corrente iniettabili."""

    def __init__(
        self,
        *,
        environ: Mapping[str, str] | None = None,
        cwd: Path | None = None,
        user_config: Path | None = None,
    ) -> None:
        self.environ = dict(os.environ if environ is None else environ)
        self.cwd = Path.cwd() if cwd is None else cwd
        if user_config is None:
            home = self.environ.get("XDG_CONFIG_HOME") or str(
                Path(self.environ.get("HOME", "~")).expanduser() / ".config"
            )
            user_config = Path(home) / "monthasdevmind" / "config.toml"
        self.user_config = user_config

    # -- fonti --
    def _read_toml(
        self, path: Path, source: ConfigSource, diagnostics: list
    ) -> dict | None:
        try:
            text = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        except (OSError, UnicodeDecodeError):
            diagnostics.append(
                ConfigDiagnostic("error", "config_unreadable", str(source), path.name)
            )
            return None
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError as error:
            match = _TOML_POSITION.search(str(error))
            line, column = (
                (int(match.group(1)), int(match.group(2)))
                if match
                else (text.count("\n") + 1, None)
            )
            diagnostics.append(
                ConfigDiagnostic(
                    "error", "toml_invalid", str(source), path.name, "", line, column
                )
            )
            return None
        try:
            exposed = writable_by_others(path)
        except OSError:
            exposed = False
        if exposed:
            diagnostics.append(
                ConfigDiagnostic(
                    "warning", "config_writable_by_others", str(source), path.name
                )
            )
        return data

    def _project(self, root: Path, diagnostics: list) -> tuple[dict | None, str]:
        dedicated = root / ".monthasdevmind.toml"
        pyproject = root / "pyproject.toml"
        data = self._read_toml(dedicated, ConfigSource.PROJECT_FILE, diagnostics)
        if data is not None:
            if pyproject.exists():
                py = self._read_toml(pyproject, ConfigSource.PROJECT_FILE, []) or {}
                if py.get("tool", {}).get("monthasdevmind") is not None:
                    diagnostics.append(
                        ConfigDiagnostic(
                            "warning",
                            "pyproject_section_ignored",
                            "project_file",
                            "pyproject.toml",
                        )
                    )
            return data, dedicated.name
        py = self._read_toml(pyproject, ConfigSource.PROJECT_FILE, diagnostics)
        section = (py or {}).get("tool", {}).get("monthasdevmind")
        if section is not None and not isinstance(section, dict):
            diagnostics.append(
                ConfigDiagnostic(
                    "error",
                    "expected_table",
                    "project_file",
                    "pyproject.toml",
                    "tool.monthasdevmind",
                )
            )
            return None, ""
        return section, "pyproject.toml"

    def _layer(
        self,
        data: Mapping[str, Any],
        source: ConfigSource,
        origin: str,
        base: Path,
        values: dict,
        sources: dict,
        diagnostics: list,
    ) -> None:
        version = data.get("config_version", CONFIG_VERSION)
        if not isinstance(version, int) or isinstance(version, bool) or version < 1:
            diagnostics.append(
                ConfigDiagnostic(
                    "error",
                    "config_version_invalid",
                    str(source),
                    origin,
                    "config_version",
                )
            )
            return
        if version > CONFIG_VERSION:
            diagnostics.append(
                ConfigDiagnostic(
                    "error",
                    "config_version_future",
                    str(source),
                    origin,
                    "config_version",
                )
            )
            return
        for section, table in data.items():
            if section == "config_version":
                continue
            if section not in _SECTIONS:
                diagnostics.append(
                    ConfigDiagnostic(
                        "error", "unknown_key", str(source), origin, section
                    )
                )
                continue
            if not isinstance(table, dict):
                diagnostics.append(
                    ConfigDiagnostic(
                        "error", "expected_table", str(source), origin, section
                    )
                )
                continue
            for name, raw in table.items():
                self._set(
                    f"{section}.{name}",
                    raw,
                    source,
                    origin,
                    base,
                    False,
                    values,
                    sources,
                    diagnostics,
                )

    def _set(
        self, key, raw, source, origin, base, from_text, values, sources, diagnostics
    ) -> None:
        if key not in _keys():
            diagnostics.append(
                ConfigDiagnostic("error", "unknown_key", str(source), origin, key)
            )
            return
        _, meta = _spec(key)
        if source is ConfigSource.PROJECT_FILE and meta["trusted"]:
            diagnostics.append(
                ConfigDiagnostic(
                    "error", "key_not_allowed_in_project", str(source), origin, key
                )
            )
            return
        try:
            values[key] = _convert(key, raw, from_text=from_text, base=base)
        except ValueError as error:
            diagnostics.append(
                ConfigDiagnostic("error", str(error), str(source), origin, key)
            )
            return
        sources[key] = (source, origin)

    # -- caricamento --
    def load(
        self, root: Path | None = None, cli: Mapping[str, Any] | None = None
    ) -> tuple[AppConfig, list[ConfigDiagnostic]]:
        """AppConfig validata e avvisi; ConfigError con TUTTE le diagnostiche se c'è un errore."""
        diagnostics: list[ConfigDiagnostic] = []
        values: dict[str, Any] = {}
        sources: dict[str, tuple[ConfigSource, str]] = {}
        user = self._read_toml(self.user_config, ConfigSource.USER_FILE, diagnostics)
        if user is not None:
            self._layer(
                user,
                ConfigSource.USER_FILE,
                str(self.user_config),
                self.user_config.parent,
                values,
                sources,
                diagnostics,
            )
        if root is not None:
            project, origin = self._project(root, diagnostics)
            if project is not None:
                self._layer(
                    project,
                    ConfigSource.PROJECT_FILE,
                    origin,
                    root,
                    values,
                    sources,
                    diagnostics,
                )
        for name in sorted(self.environ):
            if not name.startswith(ENV_PREFIX):
                continue
            rest = name[len(ENV_PREFIX) :].lower()
            section, _, key = rest.partition("_")
            self._set(
                f"{section}.{key}",
                self.environ[name],
                ConfigSource.ENVIRONMENT,
                name,
                self.cwd,
                True,
                values,
                sources,
                diagnostics,
            )
        for key, raw in sorted((cli or {}).items()):
            if raw is None:
                continue  # flag non passato: non è un override
            self._set(
                key,
                str(raw) if isinstance(raw, Path) else raw,
                ConfigSource.CLI,
                f"--{key.split('.', 1)[1].replace('_', '-')}",
                self.cwd,
                False,
                values,
                sources,
                diagnostics,
            )
        config = AppConfig(sources=dict(sources))
        for section in _SECTIONS:
            current = getattr(config, section)
            updates = {
                k.split(".", 1)[1]: v
                for k, v in values.items()
                if k.startswith(section + ".")
            }
            if updates:
                config = replace(config, **{section: replace(current, **updates)})
        if config.knowledge.overlap >= config.knowledge.chunk_size:
            origin = sources.get("knowledge.overlap", (ConfigSource.DEFAULT, ""))
            diagnostics.append(
                ConfigDiagnostic(
                    "error",
                    "overlap_not_below_chunk_size",
                    str(origin[0]),
                    origin[1],
                    "knowledge.overlap",
                )
            )
        errors = [d for d in diagnostics if d.severity == "error"]
        if errors:
            raise ConfigError(diagnostics)
        return config, sorted(diagnostics)
