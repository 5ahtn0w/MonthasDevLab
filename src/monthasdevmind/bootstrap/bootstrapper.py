"""F050 — bootstrap di applicazioni.

Da un'architettura (F047) e da un piano di funzionalità (F048) costruisce lo scheletro di
un progetto nuovo: struttura, configurazione, test di fumo, una scheda e un test
segnaposto per ogni funzionalità. Nessuna logica applicativa.

Tre momenti separati:

- ``plan()`` è puro: non scrive, non avvia processi, non usa la rete. Restituisce
  l'elenco dei file con i loro hash e un ``plan_hash``;
- ``apply()`` scrive, e solo se riceve un permesso monouso legato a quel ``plan_hash``,
  all'azione ``bootstrap.apply`` e a quella destinazione; la destinazione deve essere
  una cartella nuova o vuota, dentro la radice consentita e fuori dal repository
  analizzato; nessun file viene mai sovrascritto;
- ``verify()`` avvia i comandi di verifica attraverso un esecutore iniettato.

Il testo che viene dalla specifica è dato non fidato: entra nei file solo come commento
di una riga, come stringa già quotata o come Markdown, mai come codice né come comando.
I segnaposto sono sostituiti alla lettera: nessun motore di modelli, nessuna valutazione.

Limiti dichiarati: fra il controllo di un percorso e l'apertura del file resta una
finestra (TOCTOU) che un processo concorrente con gli stessi permessi può sfruttare;
i punti di rianalisi di Windows (junction) sono riconosciuti solo attraverso il
percorso risolto; un collegamento fisico creato da altri verso un file dello scheletro
non è rilevato.
"""

from __future__ import annotations

import hashlib
import json
import keyword
import logging
import os
import re
import secrets
import sys
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol

from monthasdevmind.design.architecture import (
    ARCHITECTURE_STYLES,
    ArchitectureDesigner,
    ArchitectureProposal,
)
from monthasdevmind.observability import log_event
from monthasdevmind.planning.features import FeaturePlan, FeaturePlanner
from monthasdevmind.specs._text import safe_text
from monthasdevmind.specs.models import SpecificationError

SCHEMA_VERSION = 1
ACTION = "bootstrap.apply"

_RESERVED = frozenset(
    ["con", "prn", "aux", "nul"]
    + [f"com{n}" for n in range(1, 10)]
    + [f"lpt{n}" for n in range(1, 10)]
)
_PROJECT_NAME = re.compile(r"[a-z][a-z0-9]*(?:[-_][a-z0-9]+)*")
_PACKAGE_NAME = re.compile(r"[a-z][a-z0-9_]*")
# identificativi che finiscono nel codice generato: accettati solo in questa forma
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}")
# un pacchetto con questi nomi oscurerebbe la libreria standard o gli strumenti di prova
_SHADOWING = frozenset(sys.stdlib_module_names) | {
    "pytest",
    "ruff",
    "uv",
    "pip",
    "setuptools",
    "tests",
    "src",
    "docs",
}
_PATH_PART = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*|\.github|\.gitignore")
_MAX_NAME = 40
_MAX_PATH = 200


class BootstrapReasonCode(StrEnum):
    APPROVAL_REQUIRED = "approval_required"
    APPROVAL_INVALID = "approval_invalid"
    DESTINATION_NOT_EMPTY = "destination_not_empty"
    DESTINATION_UNSAFE = "destination_unsafe"
    PATH_REJECTED = "path_rejected"
    FILE_EXISTS = "file_exists"
    POLICY_DENIED = "policy_denied"
    COMMAND_FAILED = "command_failed"
    IO_ERROR = "io_error"
    # ingressi non adatti a costruire un piano
    INVALID_OPTIONS = "invalid_bootstrap_options"
    ARCHITECTURE_INVALID = "architecture_invalid"
    PLAN_INVALID = "plan_invalid"
    PLAN_MISMATCH = "plan_mismatch"
    UNKNOWN_TEMPLATE = "unknown_template"


class BootstrapError(SpecificationError):
    def __init__(self, reason_code: str, detail: str = "") -> None:
        super().__init__(str(reason_code))
        self.detail = detail


# ── nomi e percorsi ─────────────────────────────────────────────────────────────────


def _is_reserved(part: str) -> bool:
    stem = part.split(".", 1)[0].casefold()
    return stem in _RESERVED


def safe_name(text: str, *, fallback: str = "modulo") -> str:
    """Nome di pacchetto o di file ricavato da un testo qualunque: solo ``a-z``, cifre e
    ``_``, mai vuoto, mai riservato, mai una parola chiave, al massimo 40 caratteri."""
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    name = re.sub(r"[^a-z0-9]+", "_", folded.lower()).strip("_")[:_MAX_NAME].strip("_")
    if not name:
        name = fallback
    if name[0].isdigit():
        name = ("m_" + name)[:_MAX_NAME].strip("_")
    if _is_reserved(name) or keyword.iskeyword(name) or name == "git":
        name += "_x"
    return name


def _unique(names: Sequence[str]) -> list[str]:
    """Nomi distinti, nell'ordine dato. Il suffisso è provato finché il nome è libero:
    «a», «a», «a_2» non devono dare due volte «a_2»."""
    taken = set()
    result = []
    for name in names:
        candidate, number = name, 1
        while candidate in taken:
            number += 1
            candidate = f"{name[: _MAX_NAME - 4]}_{number}"
        taken.add(candidate)
        result.append(candidate)
    return result


def check_relative_path(path: str) -> None:
    """Rifiuta ogni percorso che non sia relativo, POSIX, fatto di parti innocue."""
    if not path or len(path) > _MAX_PATH or path != unicodedata.normalize("NFC", path):
        raise BootstrapError(BootstrapReasonCode.PATH_REJECTED)
    if "\\" in path or ":" in path or "\x00" in path or path.startswith("/"):
        raise BootstrapError(BootstrapReasonCode.PATH_REJECTED)
    for part in path.split("/"):
        if (
            not _PATH_PART.fullmatch(part)
            or part.casefold() == ".git"
            or part.endswith(".")
            or ".." in part
            or _is_reserved(part)
        ):
            raise BootstrapError(BootstrapReasonCode.PATH_REJECTED)


def _plan_hash(
    *,
    template,
    options,
    files,
    runtime,
    dev,
    commands,
    architecture_id,
    feature_plan_id,
) -> str:
    seed = json.dumps(
        {
            "template": template,
            "options": options.to_json(),
            "files": [[item.relative_path, item.content_sha256] for item in files],
            "runtime": list(runtime),
            "dev": list(dev),
            "commands": [list(argv) for argv in commands],
            "architecture": architecture_id,
            "features": feature_plan_id,
        },
        sort_keys=True,
        ensure_ascii=True,
    )
    return _sha(seed)


def _within(candidate: Path, root: Path) -> bool:
    left = os.path.normcase(str(candidate))
    right = os.path.normcase(str(root))
    return left == right or left.startswith(right.rstrip(os.sep) + os.sep)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ── modello ─────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class BootstrapOptions:
    project_name: str
    package_name: str | None = None
    style: str | None = None
    python_version: str = "3.13"
    include_ci: bool = False
    template: str = "python-uv"

    def __post_init__(self) -> None:
        bad = BootstrapError(BootstrapReasonCode.INVALID_OPTIONS)
        name = self.project_name
        if not isinstance(name, str) or len(name) > _MAX_NAME:
            raise bad
        if not _PROJECT_NAME.fullmatch(name) or _is_reserved(name) or name == "git":
            raise bad
        package = self.package_name
        if package is not None and (
            len(package) > _MAX_NAME
            or not _PACKAGE_NAME.fullmatch(package)
            or _is_reserved(package)
            or keyword.iskeyword(package)
        ):
            raise bad
        if self.style is not None and self.style not in ARCHITECTURE_STYLES:
            raise bad
        if not re.fullmatch(r"3\.\d{1,2}", self.python_version):
            raise bad
        if (package or safe_name(name)) in _SHADOWING:
            raise bad

    @property
    def package(self) -> str:
        return self.package_name or safe_name(self.project_name)

    def to_json(self) -> dict[str, Any]:
        return {
            "project_name": self.project_name,
            "package_name": self.package,
            "style": self.style,
            "python_version": self.python_version,
            "include_ci": self.include_ci,
            "template": self.template,
        }


@dataclass(frozen=True, slots=True)
class PlannedFile:
    relative_path: str  # POSIX, validato
    content_sha256: str
    size_bytes: int
    purpose: str

    def to_json(self) -> dict[str, Any]:
        return {
            "relative_path": self.relative_path,
            "content_sha256": self.content_sha256,
            "size_bytes": self.size_bytes,
            "purpose": self.purpose,
        }


@dataclass(frozen=True, slots=True)
class BootstrapPlan:
    plan_hash: str
    files: tuple[PlannedFile, ...]
    declared_runtime_dependencies: tuple[str, ...]
    commands: tuple[tuple[str, ...], ...]  # argv, mai stringhe di shell
    risks: tuple[str, ...]
    schema_version: int = SCHEMA_VERSION
    options: BootstrapOptions | None = None
    architecture_id: str = ""
    feature_plan_id: str = ""
    #: strumenti di sviluppo dichiarati nello scheletro: servono solo alla verifica
    declared_dev_dependencies: tuple[str, ...] = ()
    #: True se architettura e piano di partenza erano completi
    complete: bool = True

    @property
    def plan_id(self) -> str:
        return "BST-" + self.plan_hash[:10]

    def computed_hash(self) -> str:
        """L'hash che questo contenuto dovrebbe avere. Un piano il cui ``plan_hash``
        non coincide è stato alterato dopo il calcolo."""
        return _plan_hash(
            template=self.options.template,
            options=self.options,
            files=self.files,
            runtime=self.declared_runtime_dependencies,
            dev=self.declared_dev_dependencies,
            commands=self.commands,
            architecture_id=self.architecture_id,
            feature_plan_id=self.feature_plan_id,
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "plan_id": self.plan_id,
            "plan_hash": self.plan_hash,
            "files": [item.to_json() for item in self.files],
            "declared_runtime_dependencies": list(self.declared_runtime_dependencies),
            "declared_dev_dependencies": list(self.declared_dev_dependencies),
            "commands": [list(argv) for argv in self.commands],
            "risks": list(self.risks),
            "options": None if self.options is None else self.options.to_json(),
            "architecture_id": self.architecture_id,
            "feature_plan_id": self.feature_plan_id,
            "complete": self.complete,
            "schema_version": self.schema_version,
        }


@dataclass(frozen=True, slots=True)
class CommandOutcome:
    argv: tuple[str, ...]
    #: "passed" | "failed" | "denied" | "timed_out" | "error" | "not_run"
    status: str
    exit_code: int | None
    output: str = ""
    reason: str = ""

    def to_json(self) -> dict[str, Any]:
        return {
            "argv": list(self.argv),
            "status": self.status,
            "exit_code": self.exit_code,
            "output": self.output,
            "reason": self.reason,
        }


@dataclass(frozen=True, slots=True)
class BootstrapResult:
    status: str  # "applied" | "partial" | "failed"
    written: tuple[PlannedFile, ...]
    command_results: tuple[CommandOutcome, ...]
    reason_code: str | None
    schema_version: int = SCHEMA_VERSION
    destination: str = ""
    plan_hash: str = ""
    grant_id: str = ""
    #: "not_run" finché ``verify()`` non ha avviato davvero i comandi
    verification: str = "not_run"

    def to_json(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "written": [item.to_json() for item in self.written],
            "command_results": [item.to_json() for item in self.command_results],
            "reason_code": self.reason_code,
            "destination": self.destination,
            "plan_hash": self.plan_hash,
            "grant_id": self.grant_id,
            "verification": self.verification,
            "schema_version": self.schema_version,
        }


# ── interfacce iniettate ────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class BootstrapGrant:
    """Permesso monouso: vale per un piano, un'azione e una destinazione."""

    grant_id: str
    plan_hash: str
    action: str
    target: str
    expires_at: datetime


class GrantVerifier(Protocol):
    def consume(
        self, grant_id: str, *, plan_hash: str, action: str, target: str
    ) -> str | None:
        """Brucia il permesso se vale per questo scopo esatto. ``None`` se valido,
        altrimenti il motivo del rifiuto."""


class DestinationGuard(Protocol):
    def check(self, destination: Path) -> str | None:
        """``None`` se la destinazione è accettabile, altrimenti il codice del rifiuto."""


class WritePolicy(Protocol):
    def allows_write(self, destination: Path) -> bool: ...

    def allows_command(self, argv: tuple[str, ...]) -> bool: ...

    def allows_network(self) -> bool: ...


class CommandExecutor(Protocol):
    def run(
        self, cwd: Path, argv: Sequence[str], *, offline: bool = True
    ) -> CommandOutcome: ...


class InMemoryApprovals:
    """Registro dei permessi in memoria: emissione esplicita, uso singolo, scadenza."""

    def __init__(self, *, clock: Callable[[], datetime] | None = None) -> None:
        self._clock = clock or (lambda: datetime.now(UTC))
        self._grants: dict[str, BootstrapGrant] = {}
        self._used: set[str] = set()

    def issue(
        self, plan_hash: str, target: str, *, ttl: timedelta = timedelta(minutes=5)
    ) -> BootstrapGrant:
        grant = BootstrapGrant(
            "GRT-" + secrets.token_hex(8),
            plan_hash,
            ACTION,
            target,
            self._clock() + ttl,
        )
        self._grants[grant.grant_id] = grant
        return grant

    def consume(
        self, grant_id: str, *, plan_hash: str, action: str, target: str
    ) -> str | None:
        grant = self._grants.get(grant_id)
        if grant is None:
            return "grant_unknown"
        if grant_id in self._used:
            return "grant_already_used"
        if self._clock() >= grant.expires_at:
            return "grant_expired"
        if (grant.plan_hash, grant.action, grant.target) != (plan_hash, action, target):
            return "grant_scope_mismatch"
        self._used.add(grant_id)
        return None


class IsolatedDestination:
    """La destinazione deve stare dentro ``allowed_root``, non essere né attraversare un
    collegamento simbolico, non toccare ``protected`` (il repository analizzato, la
    cartella delle specifiche) ed essere nuova o vuota."""

    def __init__(self, allowed_root: Path, *, protected: Sequence[Path] = ()) -> None:
        self._root = Path(allowed_root)
        self._protected = tuple(Path(item) for item in protected)

    def check(self, destination: Path) -> str | None:
        unsafe = BootstrapReasonCode.DESTINATION_UNSAFE.value
        destination = Path(destination)
        try:
            if not destination.is_absolute() or not self._root.is_absolute():
                return unsafe
            if ".." in destination.parts:
                return unsafe
            root = self._root.resolve()
            real = destination.resolve()
            if real == root or not _within(real, root):
                return unsafe
            # nessun collegamento fra la radice consentita e la destinazione
            current = destination
            while True:
                if current.is_symlink():
                    return unsafe
                if current.parent == current or current.resolve() == root:
                    break
                current = current.parent
            for item in self._protected:
                other = item.resolve()
                if _within(real, other) or _within(other, real):
                    return unsafe
            if os.path.lexists(destination):
                if not destination.is_dir():
                    return unsafe
                if any(destination.iterdir()):
                    return BootstrapReasonCode.DESTINATION_NOT_EMPTY.value
        except OSError:
            return unsafe
        return None


@dataclass(frozen=True, slots=True)
class ExplicitPolicy:
    """Politica minima: tutto negato finché chi chiama non lo consente."""

    write: bool = False
    commands: bool = False
    network: bool = False

    def allows_write(self, destination: Path) -> bool:
        del destination
        return self.write

    def allows_command(self, argv: tuple[str, ...]) -> bool:
        del argv
        return self.commands

    def allows_network(self) -> bool:
        return self.network


# ── modelli di progetto ─────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class TemplateContext:
    options: BootstrapOptions
    architecture: ArchitectureProposal
    features: FeaturePlan
    architecture_markdown: str
    #: scheda Markdown di ogni funzionalità, per chiave
    cards: Mapping[str, str]


class ProjectTemplate(Protocol):
    name: str
    runtime_dependencies: tuple[str, ...]
    dev_dependencies: tuple[str, ...]

    def render(self, context: TemplateContext) -> Mapping[str, tuple[str, str]]:
        """Per ogni percorso relativo: ``(contenuto, a che cosa serve)``."""

    def commands(self, context: TemplateContext) -> tuple[tuple[str, ...], ...]: ...


def _skip_decorator(reason: str) -> list[str]:
    """Il decoratore nella forma che il formattatore lascia intatta: virgolette doppie,
    e su tre righe quando la riga unica supera la larghezza."""
    literal = '"' + reason.replace("\\", "\\\\").replace('"', '\\"') + '"'
    single = f"@pytest.mark.skip(reason={literal})"
    if len(single) <= 88:
        return [single]
    return ["@pytest.mark.skip(", f"    reason={literal}", ")"]


def _fill(text: str, values: Mapping[str, str]) -> str:
    """Sostituzione alla lettera di ``{{nome}}``: nessuna espressione, nessun codice."""
    return re.sub(r"\{\{(\w+)\}\}", lambda match: values[match.group(1)], text)


def _requirement_comments(ids: Sequence[str]) -> list[str]:
    return [f"# req: {', '.join(ids[i : i + 6])}" for i in range(0, len(ids), 6)]


_PYPROJECT = """[project]
name = "{{project}}"
version = "0.1.0"
description = "Scheletro generato da una specifica: nessuna funzionalità è implementata."
requires-python = ">={{python}}"
dependencies = []

[dependency-groups]
dev = [{{dev}}]

[tool.uv]
package = false

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["src"]

[tool.ruff]
target-version = "py{{pyshort}}"
src = ["src", "tests"]
"""

_CI = """name: ci
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v5
      - run: uv run ruff check
      - run: uv run pytest -q
"""


class PythonUvTemplate:
    """Progetto Python gestito con ``uv``: ``src/``, ``tests/``, Ruff e pytest, nessuna
    dipendenza di esecuzione. Vale per tutti gli stili: con uno stile a strati i
    componenti che dichiarano uno strato finiscono in una cartella con quel nome."""

    name = "python-uv"
    runtime_dependencies: tuple[str, ...] = ()
    dev_dependencies: tuple[str, ...] = ("pytest", "ruff")

    def commands(self, context: TemplateContext) -> tuple[tuple[str, ...], ...]:
        del context
        sync = (("uv", "sync"),) if self.runtime_dependencies else ()
        return (*sync, ("uv", "run", "pytest", "-q"), ("uv", "run", "ruff", "check"))

    def render(self, context: TemplateContext) -> Mapping[str, tuple[str, str]]:
        options = context.options
        package = options.package
        style = options.style or context.architecture.style
        files: dict[str, tuple[str, str]] = {}
        files["pyproject.toml"] = (
            _fill(
                _PYPROJECT,
                {
                    "project": options.project_name,
                    "python": options.python_version,
                    "pyshort": options.python_version.replace(".", ""),
                    "dev": ", ".join(f'"{name}"' for name in self.dev_dependencies),
                },
            ),
            "configurazione del progetto",
        )
        files[".gitignore"] = (
            "__pycache__/\n.pytest_cache/\n.ruff_cache/\n.venv/\ndist/\n",
            "file da non versionare",
        )
        components = sorted(
            context.architecture.components, key=lambda c: c.component_id
        )
        names = _unique([safe_name(item.component_id) for item in components])
        modules: list[str] = []
        layers: set[str] = set()
        for item, name in zip(components, names, strict=True):
            layer = safe_name(item.layer) if style == "layered" and item.layer else None
            if layer:
                layers.add(layer)
            dotted = ".".join(part for part in (package, layer, name) if part)
            modules.append(dotted)
            lines = [
                f'"""Componente {item.component_id} ({item.kind}): non ancora implementato."""',
                "",
                f"# {safe_text(item.name, 100)}",
                *_requirement_comments(sorted(item.requirement_ids)),
            ]
            path = "/".join(part for part in ("src", package, layer, name) if part)
            files[f"{path}/__init__.py"] = ("\n".join(lines) + "\n", "componente vuoto")
        for layer in sorted(layers):
            files[f"src/{package}/{layer}/__init__.py"] = (
                f'"""Strato {layer}."""\n',
                "strato",
            )
        files[f"src/{package}/__init__.py"] = (
            (
                f'"""{options.project_name}: scheletro generato, nessuna funzionalità '
                'implementata."""\n\n__version__ = "0.1.0"\n'
            ),
            "pacchetto",
        )
        smoke = [
            '"""Test di fumo: il pacchetto e ogni componente si importano."""',
            "",
            "import importlib",
            "",
            "import pytest",
            "",
            f"import {package}",
            "",
            "MODULES = [",
            *[f'    "{name}",' for name in sorted(modules)],
            "]",
            "",
            "",
            "def test_package_has_a_version():",
            f'    assert {package}.__version__ == "0.1.0"',
            "",
            "",
            '@pytest.mark.parametrize("name", MODULES)',
            "def test_component_imports(name):",
            "    assert importlib.import_module(name).__doc__",
        ]
        if not modules:
            smoke = smoke[:2] + smoke[6:8] + smoke[12:16]
        files["tests/test_smoke.py"] = ("\n".join(smoke) + "\n", "test di fumo")

        features = sorted(context.features.features, key=lambda f: f.feature_key)
        keys = _unique(
            [safe_name(item.feature_key, fallback="feature") for item in features]
        )
        listing = []
        for item, key in zip(features, keys, strict=True):
            ids = sorted(item.requirement_ids)
            shown = ", ".join(ids[:5]) + (
                f" e altri {len(ids) - 5}" if len(ids) > 5 else ""
            )
            reason = f"non implementato: funzionalità {item.feature_key}; requisiti: {shown or 'nessuno'}"
            files[f"tests/test_feature_{key}.py"] = (
                "\n".join(
                    [
                        (
                            f'"""Segnaposto della funzionalità {item.feature_key}: nessun test '
                            'è ancora scritto."""'
                        ),
                        "",
                        "import pytest",
                        "",
                        "",
                        *_skip_decorator(reason),
                        f"def test_{key}_is_not_implemented():",
                        '    raise AssertionError("segnaposto")',
                    ]
                )
                + "\n",
                "test segnaposto, saltato con motivo",
            )
            identifier = safe_name(item.suggested_id or "f", fallback="f")
            card = f"docs/features/{identifier}-{key}.md"
            files[card] = (context.cards[item.feature_key], "scheda della funzionalità")
            listing.append(
                f"- `{item.feature_key}` ({item.size}): {safe_text(item.title, 100)}"
            )
        files["docs/architecture.md"] = (context.architecture_markdown, "architettura")
        files["README.md"] = (
            "\n".join(
                [
                    f"# {options.project_name}",
                    "",
                    "Scheletro generato da una specifica. Nessuna funzionalità è implementata:",
                    "ogni funzionalità ha una scheda in `docs/features/` e un test segnaposto",
                    "saltato in `tests/`.",
                    "",
                    f"- Architettura: `{context.architecture.proposal_id}`, stile `{style}`",
                    f"- Piano: `{context.features.plan_id}`",
                    "",
                    "## Funzionalità",
                    "",
                    *(listing or ["- nessuna"]),
                    "",
                    "## Verifica",
                    "",
                    "```",
                    "uv run pytest -q",
                    "uv run ruff check",
                    "```",
                ]
            )
            + "\n",
            "documentazione di base",
        )
        if options.include_ci:
            files[".github/workflows/ci.yml"] = (_CI, "integrazione continua")
        return files


class TemplateRegistry:
    def __init__(self, templates: Sequence[ProjectTemplate] | None = None) -> None:
        items = templates if templates is not None else (PythonUvTemplate(),)
        self._templates = {item.name: item for item in items}

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._templates))

    def get(self, name: str) -> ProjectTemplate:
        try:
            return self._templates[name]
        except KeyError:
            raise BootstrapError(BootstrapReasonCode.UNKNOWN_TEMPLATE) from None


# ── servizio ────────────────────────────────────────────────────────────────────────


class ApplicationBootstrapper:
    """``workspaces`` decide se una destinazione è accettabile, ``approvals`` verifica e
    brucia i permessi, ``executor`` avvia i comandi di verifica, ``policy`` autorizza
    scrittura, comandi e rete. Senza ``workspaces``, ``approvals`` o ``policy`` nessuna
    scrittura è possibile."""

    def __init__(
        self,
        *,
        workspaces: DestinationGuard | None = None,
        approvals: GrantVerifier | None = None,
        executor: CommandExecutor | None = None,
        policy: WritePolicy | None = None,
        templates: TemplateRegistry | None = None,
        audit: Callable[[Mapping[str, Any]], None] | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self._workspaces = workspaces
        self._approvals = approvals
        self._executor = executor
        self._policy = policy or ExplicitPolicy()
        self._templates = templates or TemplateRegistry()
        self._audit = audit
        self._logger = logger or logging.getLogger(__name__)
        self._rendered: dict[str, dict[str, str]] = {}
        # ciò che questa istanza ha scritto davvero: (hash del piano, destinazione) → permesso
        self._applied: dict[tuple[str, str], str] = {}

    # ── piano ───────────────────────────────────────────────────────────────────────

    def _contents(
        self,
        architecture: ArchitectureProposal,
        features: FeaturePlan,
        options: BootstrapOptions,
    ) -> tuple[ProjectTemplate, TemplateContext, dict[str, tuple[str, str]]]:
        if architecture.status != "draft":
            raise BootstrapError(BootstrapReasonCode.ARCHITECTURE_INVALID)
        if features.status != "ready_for_review":
            raise BootstrapError(BootstrapReasonCode.PLAN_INVALID)
        if (
            features.architecture_id
            and features.architecture_id != architecture.proposal_id
        ):
            raise BootstrapError(BootstrapReasonCode.PLAN_MISMATCH)
        # ciò che finisce nel codice generato deve avere la forma di un identificativo:
        # un oggetto costruito a mano non può portare virgolette o ritorni a capo
        for component in architecture.components:
            values = (
                component.component_id,
                component.kind,
                *component.requirement_ids,
            )
            if not all(isinstance(v, str) and _IDENTIFIER.fullmatch(v) for v in values):
                raise BootstrapError(BootstrapReasonCode.ARCHITECTURE_INVALID)
        for feature in features.features:
            values = (feature.feature_key, *feature.requirement_ids)
            if not all(isinstance(v, str) and _IDENTIFIER.fullmatch(v) for v in values):
                raise BootstrapError(BootstrapReasonCode.PLAN_INVALID)
        template = self._templates.get(options.template)
        if template.name != options.template:
            raise BootstrapError(BootstrapReasonCode.UNKNOWN_TEMPLATE)
        planner = FeaturePlanner()
        context = TemplateContext(
            options=options,
            architecture=architecture,
            features=features,
            architecture_markdown=ArchitectureDesigner().to_markdown(architecture),
            cards={
                item.feature_key: planner.render_feature_card(item, features)
                for item in features.features
            },
        )
        rendered = dict(template.render(context))
        for path in rendered:
            check_relative_path(path)
        folded = [path.casefold() for path in rendered]
        if len(set(folded)) != len(folded):
            # due nomi uguali su un disco che non distingue le maiuscole
            raise BootstrapError(BootstrapReasonCode.PATH_REJECTED)
        return template, context, rendered

    def plan(
        self,
        architecture: ArchitectureProposal,
        features: FeaturePlan,
        options: BootstrapOptions,
    ) -> BootstrapPlan:
        template, context, rendered = self._contents(architecture, features, options)
        files = tuple(
            PlannedFile(path, _sha(text), len(text.encode("utf-8")), purpose)
            for path, (text, purpose) in sorted(rendered.items())
        )
        commands = tuple(tuple(argv) for argv in template.commands(context))
        risks = ["nothing_implemented", "verification_needs_dev_tools"]
        if not architecture.complete or not features.complete:
            risks.append("source_incomplete")
        if features.unplanned_requirement_ids:
            risks.append(
                f"unplanned_requirements:{len(features.unplanned_requirement_ids)}"
            )
        if template.runtime_dependencies:
            risks.append("runtime_dependencies_need_network")
        plan = BootstrapPlan(
            plan_hash=_plan_hash(
                template=options.template,
                options=options,
                files=files,
                runtime=template.runtime_dependencies,
                dev=template.dev_dependencies,
                commands=commands,
                architecture_id=architecture.proposal_id,
                feature_plan_id=features.plan_id,
            ),
            files=files,
            declared_runtime_dependencies=tuple(template.runtime_dependencies),
            commands=commands,
            risks=tuple(risks),
            options=options,
            architecture_id=architecture.proposal_id,
            feature_plan_id=features.plan_id,
            declared_dev_dependencies=tuple(template.dev_dependencies),
            complete=architecture.complete and features.complete,
        )
        self._rendered[plan.plan_hash] = {
            path: text for path, (text, _) in rendered.items()
        }
        return plan

    def render(
        self,
        plan: BootstrapPlan,
        architecture: ArchitectureProposal,
        features: FeaturePlan,
    ) -> Mapping[str, str]:
        """Il contenuto dei file del piano, ricostruito e verificato con gli hash."""
        if plan.options is None:
            raise BootstrapError(BootstrapReasonCode.PLAN_MISMATCH)
        _, _, rendered = self._contents(architecture, features, plan.options)
        contents = {path: text for path, (text, _) in rendered.items()}
        self._check_contents(plan, contents)
        return contents

    @staticmethod
    def _check_contents(plan: BootstrapPlan, contents: Mapping[str, str]) -> None:
        expected = {item.relative_path: item.content_sha256 for item in plan.files}
        if set(expected) != set(contents) or any(
            _sha(contents[path]) != digest for path, digest in expected.items()
        ):
            raise BootstrapError(BootstrapReasonCode.PLAN_MISMATCH)

    # ── applicazione ────────────────────────────────────────────────────────────────

    def _record(self, event: str, plan: BootstrapPlan, **fields: Any) -> None:
        entry = {"event": event, "plan_hash": plan.plan_hash, **fields}
        log_event(
            self._logger, "bootstrap_" + event, status=str(fields.get("status", "ok"))
        )
        if self._audit is not None:
            self._audit(entry)

    def _record_quietly(self, event: str, plan: BootstrapPlan, **fields: Any) -> bool:
        """Come ``_record``, dopo che i file sono stati toccati: un registro che non
        risponde non deve far perdere l'elenco di ciò che è su disco."""
        try:
            self._record(event, plan, **fields)
        except Exception:  # noqa: BLE001 - il registro è di chi chiama
            return False
        return True

    def _refuse(
        self, plan: BootstrapPlan, code: str, destination: Path, detail: str = ""
    ):
        self._record(
            "refused",
            plan,
            status="refused",
            reason=str(code),
            destination=str(destination),
        )
        return BootstrapError(code, detail)

    def apply(
        self,
        plan: BootstrapPlan,
        grant: BootstrapGrant | None,
        destination: Path,
        *,
        contents: Mapping[str, str] | None = None,
    ) -> BootstrapResult:
        """Scrive lo scheletro. Ogni controllo che non si può fare nega l'operazione."""
        code = BootstrapReasonCode
        destination = Path(destination)
        if plan.plan_hash != plan.computed_hash():
            # il permesso vale per un hash: il contenuto deve essere quello dell'hash
            raise self._refuse(plan, code.PLAN_MISMATCH, destination)
        if not self._policy.allows_write(destination):
            raise self._refuse(plan, code.POLICY_DENIED, destination)
        if grant is None or self._approvals is None:
            raise self._refuse(plan, code.APPROVAL_REQUIRED, destination)
        if self._workspaces is None:
            raise self._refuse(plan, code.DESTINATION_UNSAFE, destination)
        why = self._workspaces.check(destination)
        if why is not None:
            raise self._refuse(plan, why, destination)
        files = contents if contents is not None else self._rendered.get(plan.plan_hash)
        if files is None:
            raise self._refuse(plan, code.PLAN_MISMATCH, destination)
        try:
            for item in plan.files:
                check_relative_path(item.relative_path)
            self._check_contents(plan, files)
        except BootstrapError as error:
            raise self._refuse(plan, error.reason_code, destination) from None
        root = destination.resolve()
        target = str(root)
        if (grant.plan_hash, grant.action, grant.target) != (
            plan.plan_hash,
            ACTION,
            target,
        ):
            raise self._refuse(
                plan, code.APPROVAL_INVALID, destination, "grant_scope_mismatch"
            )
        invalid = self._approvals.consume(
            grant.grant_id, plan_hash=plan.plan_hash, action=ACTION, target=target
        )
        if invalid is not None:
            raise self._refuse(plan, code.APPROVAL_INVALID, destination, invalid)
        self._record(
            "grant_consumed", plan, grant_id=grant.grant_id, destination=target
        )

        slots: list[tuple[PlannedFile, _PublicationSlot]] = []
        reason: str | None = None
        try:
            root.mkdir(parents=True, exist_ok=True)
            for item in plan.files:
                slot = _PublicationSlot()
                slots.append((item, slot))
                _write_exclusive(
                    root,
                    item.relative_path,
                    files[item.relative_path],
                    slot=slot,
                )
        except BootstrapError as error:
            reason = error.reason_code
        except OSError:
            reason = code.IO_ERROR.value
        except BaseException:
            # interruzione propagata (Ctrl-C, uscita, chiusura del generatore): traccia best-effort
            self._record_quietly(
                "partial",
                plan,
                status="partial",
                grant_id=grant.grant_id,
                destination=target,
                written=_confirmed_paths(slots),
                uncertain=_uncertain_paths(slots),
                reason="interrupted",
            )
            raise
        written = _confirmed(slots)
        status = "applied" if reason is None else "partial"
        result = BootstrapResult(
            status=status,
            written=tuple(written),
            command_results=(),
            reason_code=reason,
            destination=target,
            plan_hash=plan.plan_hash,
            grant_id=grant.grant_id,
        )
        recorded = self._record_quietly(
            status,
            plan,
            status=status,
            grant_id=grant.grant_id,
            destination=target,
            written=[item.relative_path for item in written],
            uncertain=_uncertain_paths(slots),
            reason=reason,
        )
        if not recorded:
            # i file ci sono, la traccia no: non è un esito pulito e non si verifica
            return replace(result, status="failed", reason_code="audit_failed")
        if status == "applied":
            self._applied[(plan.plan_hash, target)] = grant.grant_id
        return result

    # ── verifica ────────────────────────────────────────────────────────────────────

    def verify(
        self,
        plan: BootstrapPlan,
        result: BootstrapResult,
        *,
        allow_network: bool = False,
    ) -> BootstrapResult:
        """Avvia i comandi del piano nello scheletro scritto. Un comando fallito non
        cancella nulla; un comando non avviato non risulta mai passato."""
        if result.status != "applied" or result.plan_hash != plan.plan_hash:
            raise BootstrapError(BootstrapReasonCode.PLAN_MISMATCH)
        if plan.plan_hash != plan.computed_hash():
            raise BootstrapError(BootstrapReasonCode.PLAN_MISMATCH)
        # si verifica solo uno scheletro scritto da questa istanza, con quel permesso:
        # un esito costruito a mano non fa avviare comandi in una cartella qualunque
        applied = self._applied.get((plan.plan_hash, result.destination))
        if applied is None or applied != result.grant_id:
            raise BootstrapError(BootstrapReasonCode.APPROVAL_REQUIRED)
        network = allow_network and self._policy.allows_network()
        outcomes: list[CommandOutcome] = []
        for argv in plan.commands:
            if self._executor is None:
                outcomes.append(
                    CommandOutcome(argv, "not_run", None, reason="no_executor")
                )
            elif not self._policy.allows_command(argv):
                outcomes.append(
                    CommandOutcome(argv, "denied", None, reason="policy_denied")
                )
            elif argv[:2] == ("uv", "sync") and not network:
                outcomes.append(
                    CommandOutcome(argv, "denied", None, reason="network_not_allowed")
                )
            else:
                outcomes.append(
                    self._executor.run(
                        Path(result.destination), argv, offline=not network
                    )
                )
        statuses = {item.status for item in outcomes}
        if statuses <= {"passed"} and outcomes:
            verification, status, reason = "passed", "applied", None
        elif statuses <= {"not_run"}:
            verification, status, reason = "not_run", "applied", None
        elif "denied" in statuses and not statuses & {"failed", "timed_out", "error"}:
            verification, status = "failed", "failed"
            reason = BootstrapReasonCode.POLICY_DENIED.value
        else:
            verification, status = "failed", "failed"
            reason = BootstrapReasonCode.COMMAND_FAILED.value
        self._record(
            "verified",
            plan,
            status=verification,
            destination=result.destination,
            commands=[[*item.argv, item.status, item.exit_code] for item in outcomes],
        )
        return replace(
            result,
            status=status,
            command_results=tuple(outcomes),
            reason_code=reason,
            verification=verification,
        )


def _discard_temporary(temporary: Path) -> OSError | None:
    """Rimuove il file temporaneo; restituisce l'errore di rimozione, se c'è."""
    try:
        if os.path.lexists(temporary):
            os.unlink(temporary)
    except OSError as error:
        return error
    return None


class _Publication(StrEnum):
    NOT_PUBLISHED = "not_published"
    PUBLICATION_UNCERTAIN = "publication_uncertain"
    PUBLISHED_RECORDED = "published_recorded"


@dataclass
class _PublicationSlot:
    state: _Publication = _Publication.NOT_PUBLISHED


def _confirmed(
    slots: Sequence[tuple[PlannedFile, _PublicationSlot]],
) -> list[PlannedFile]:
    return [
        item for item, slot in slots if slot.state is _Publication.PUBLISHED_RECORDED
    ]


def _confirmed_paths(
    slots: Sequence[tuple[PlannedFile, _PublicationSlot]],
) -> list[str]:
    return [item.relative_path for item in _confirmed(slots)]


def _uncertain_paths(
    slots: Sequence[tuple[PlannedFile, _PublicationSlot]],
) -> list[str]:
    return [
        item.relative_path
        for item, slot in slots
        if slot.state is _Publication.PUBLICATION_UNCERTAIN
    ]


def _write_exclusive(
    root: Path,
    relative: str,
    text: str,
    *,
    slot: _PublicationSlot | None = None,
) -> None:
    """Scrive un file nuovo: file temporaneo nella stessa cartella, poi collegamento al
    nome finale, che fallisce se il nome esiste già. Nessuna sovrascrittura, nessuna rinomina.
    Lo stato è registrato in ``slot``: ``PUBLICATION_UNCERTAIN`` durante la chiamata a
    ``os.link``, ``PUBLISHED_RECORDED`` solo dopo il suo ritorno normale."""
    if slot is None:
        slot = _PublicationSlot()
    check_relative_path(relative)
    final = root.joinpath(*relative.split("/"))
    parent = final.parent
    parent.mkdir(parents=True, exist_ok=True)
    # secondo controllo, al momento della scrittura: la cartella è ancora dentro la radice
    current = parent
    while current != root:
        if current.is_symlink() or current == current.parent:
            raise BootstrapError(BootstrapReasonCode.PATH_REJECTED)
        current = current.parent
    if not _within(parent.resolve(), root):
        raise BootstrapError(BootstrapReasonCode.PATH_REJECTED)
    if os.path.lexists(final):
        raise BootstrapError(BootstrapReasonCode.FILE_EXISTS)
    temporary = parent / f".{final.name}.{secrets.token_hex(4)}.tmp"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(temporary, flags, 0o644)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        slot.state = _Publication.PUBLICATION_UNCERTAIN
        try:
            os.link(temporary, final)
        except FileExistsError:
            slot.state = _Publication.NOT_PUBLISHED
            raise BootstrapError(BootstrapReasonCode.FILE_EXISTS) from None
        except OSError:
            slot.state = _Publication.NOT_PUBLISHED
            raise BootstrapError(BootstrapReasonCode.IO_ERROR) from None
        slot.state = _Publication.PUBLISHED_RECORDED
    except BaseException as failure:
        if _discard_temporary(temporary) is not None:
            failure.add_note(f"file temporaneo non rimosso: {temporary.name}")
        raise
    cleanup = _discard_temporary(temporary)
    if cleanup is not None:
        error = BootstrapError(BootstrapReasonCode.IO_ERROR)
        error.add_note(f"file temporaneo non rimosso: {temporary.name}")
        raise error from cleanup
