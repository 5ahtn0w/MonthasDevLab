"""Politica di accesso ai file (F004).

Il modulo decide, in modo deterministico e fail-closed, se un file o una
directory possano essere enumerati, letti o indicizzati. Dipende solo dalla
standard library e da ``FileMetadata``; non importa scanner né reader.

Convenzioni:

* I percorsi relativi sono interpretati rispetto alla root configurata.
* Le decisioni non contengono mai contenuto dei file.
* ``evaluate_directory`` ed ``evaluate_path`` leggono solo metadati del
  filesystem (``lstat``/``stat``/``resolve``), mai il contenuto.

Limiti noti (rischio residuo):

* Tra la valutazione e l'apertura del file esiste una finestra TOCTOU: il
  chiamante deve riverificare tipo e dimensione sull'handle aperto.
* Su Windows i symlink e le junction sono trattati come link, ma altri
  reparse point (mount point, placeholder cloud) non sono riconosciuti
  esplicitamente.
* Gli alias di nome breve 8.3 non sono espansi: un percorso scritto con un
  alias diverso dalla root configurata viene negato (``outside_root``).
* ``evaluate_probe`` rifiuta ogni contenuto con byte NUL: il testo UTF-16 è
  quindi respinto, coerentemente con il contratto UTF-8 di F003.
"""

import fnmatch
import os
import stat
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import NamedTuple

from monthasdevmind.knowledge.models import FileMetadata

DEFAULT_EXCLUDED_DIRECTORIES: frozenset[str] = frozenset(
    {
        ".git",
        ".venv",
        ".sertor",
        "node_modules",
        "__pycache__",
    }
)

DEFAULT_SENSITIVE_FILE_PATTERNS: frozenset[str] = frozenset(
    {
        ".env",
        ".env.*",
        "*.pem",
        "*.key",
        "*.pfx",
    }
)

DEFAULT_BINARY_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".7z",
        ".avi",
        ".bin",
        ".bmp",
        ".class",
        ".db",
        ".dll",
        ".dylib",
        ".eot",
        ".exe",
        ".gif",
        ".gz",
        ".ico",
        ".jar",
        ".jpeg",
        ".jpg",
        ".mov",
        ".mp3",
        ".mp4",
        ".o",
        ".obj",
        ".pdf",
        ".png",
        ".pyc",
        ".pyd",
        ".rar",
        ".so",
        ".sqlite",
        ".tar",
        ".ttf",
        ".wav",
        ".woff",
        ".woff2",
        ".zip",
    }
)


class ReasonCode(StrEnum):
    """Codici motivo stabili delle decisioni (parte del contratto)."""

    ALLOWED = "allowed"
    INVALID_PATH = "invalid_path"
    OUTSIDE_ROOT = "outside_root"
    EXCLUDED_DIRECTORY = "excluded_directory"
    SENSITIVE_FILE = "sensitive_file"
    USER_RULE = "user_rule"
    SYMLINK_DENIED = "symlink_denied"
    SYMLINK_EXTERNAL = "symlink_external"
    BROKEN_SYMLINK = "broken_symlink"
    NOT_FOUND = "not_found"
    NOT_REGULAR_FILE = "not_regular_file"
    NOT_A_DIRECTORY = "not_a_directory"
    BINARY_EXTENSION = "binary_extension"
    TOO_LARGE = "too_large"
    BINARY_CONTENT = "binary_content"
    INVALID_METADATA = "invalid_metadata"
    PERMISSION_DENIED = "permission_denied"
    IO_ERROR = "io_error"


class RuleScope(StrEnum):
    """Ambito di una regola di esclusione.

    ``DIRECTORY`` si applica a ogni componente del percorso (anche l'ultimo),
    ``FILE`` solo al nome del file valutato.
    """

    DIRECTORY = "directory"
    FILE = "file"


class SymlinkPolicy(StrEnum):
    """Gestione dei symlink: ``DENY_EXTERNAL`` è il default."""

    DENY_ALL = "deny_all"
    DENY_EXTERNAL = "deny_external"


class ConfigurationError(ValueError):
    """Configurazione della policy non valida."""


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    """Esito di una valutazione, privo di contenuto sensibile."""

    allowed: bool
    reason_code: str
    detail: str | None = None


class AccessDeniedError(Exception):
    """Accesso negato dalla policy; trasporta la decisione che lo motiva."""

    def __init__(self, decision: PolicyDecision) -> None:
        self.decision = decision
        super().__init__(f"Accesso negato: {decision.reason_code}")


def _validate_pattern(pattern: object) -> str:
    if not isinstance(pattern, str) or not pattern.strip():
        raise ConfigurationError("Pattern di esclusione vuoto o non testuale")
    if any(char in pattern for char in "/\\\x00"):
        raise ConfigurationError(
            "Il pattern deve riferirsi a un nome, senza separatori di percorso"
        )
    position = 0
    while (start := pattern.find("[", position)) != -1:
        end = pattern.find("]", start + 2)
        if end == -1:
            raise ConfigurationError("Pattern glob non valido: '[' non chiusa")
        position = end + 1
    return pattern


@dataclass(frozen=True, slots=True)
class ExclusionRule:
    """Regola utente di esclusione (può solo restringere l'accesso)."""

    pattern: str
    scope: RuleScope = RuleScope.FILE
    reason_code: str = ReasonCode.USER_RULE

    def __post_init__(self) -> None:
        _validate_pattern(self.pattern)
        if not isinstance(self.scope, RuleScope):
            raise ConfigurationError("scope deve essere un RuleScope")
        if not isinstance(self.reason_code, str) or not self.reason_code.strip():
            raise ConfigurationError("reason_code vuoto o non testuale")


def _collection(value: object, name: str) -> tuple[object, ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Iterable):
        raise ConfigurationError(f"{name} deve essere una collezione")
    return tuple(value)


@dataclass(frozen=True, slots=True)
class PolicyConfig:
    """Configurazione immutabile, validata alla costruzione.

    ``case_sensitive=False`` (default, più restrittivo) confronta i nomi senza
    distinguere maiuscole/minuscole e ignora ``:stream``, punti e spazi finali,
    che Windows trascura. ``weakened_defaults`` elenca i pattern predefiniti
    da disattivare: è l'unico modo di indebolire le esclusioni built-in.
    """

    root: Path
    max_file_size_bytes: int = 1_048_576
    binary_probe_bytes: int = 8192
    symlink_policy: SymlinkPolicy = SymlinkPolicy.DENY_EXTERNAL
    extra_rules: tuple[ExclusionRule, ...] = ()
    binary_extensions: frozenset[str] = DEFAULT_BINARY_EXTENSIONS
    weakened_defaults: frozenset[str] = frozenset()
    case_sensitive: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.root, Path):
            raise ConfigurationError("root deve essere un pathlib.Path")
        try:
            root_is_dir = self.root.is_dir()
        except (OSError, ValueError) as exc:
            raise ConfigurationError("Root del repository non valida") from exc
        if not root_is_dir:
            raise ConfigurationError(f"Root del repository non valida: {self.root}")

        for name in ("max_file_size_bytes", "binary_probe_bytes"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ConfigurationError(f"{name} deve essere un intero > 0")

        if not isinstance(self.symlink_policy, SymlinkPolicy):
            raise ConfigurationError("symlink_policy deve essere un SymlinkPolicy")
        if not isinstance(self.case_sensitive, bool):
            raise ConfigurationError("case_sensitive deve essere un bool")

        rules = _collection(self.extra_rules, "extra_rules")
        if not all(isinstance(rule, ExclusionRule) for rule in rules):
            raise ConfigurationError("extra_rules deve contenere ExclusionRule")
        object.__setattr__(self, "extra_rules", rules)

        extensions = _collection(self.binary_extensions, "binary_extensions")
        for extension in extensions:
            if (
                not isinstance(extension, str)
                or len(extension) < 2
                or not extension.startswith(".")
                or any(char in extension for char in "/\\\x00")
            ):
                raise ConfigurationError(
                    "binary_extensions: estensioni nel formato '.ext'"
                )
        object.__setattr__(
            self, "binary_extensions", frozenset(e.casefold() for e in extensions)
        )

        weakened = frozenset(_collection(self.weakened_defaults, "weakened_defaults"))
        known = DEFAULT_EXCLUDED_DIRECTORIES | DEFAULT_SENSITIVE_FILE_PATTERNS
        unknown = sorted(str(item) for item in weakened - known)
        if unknown:
            raise ConfigurationError(
                f"weakened_defaults contiene pattern non predefiniti: {unknown}"
            )
        object.__setattr__(self, "weakened_defaults", weakened)


class _Located(NamedTuple):
    lexical: Path
    root: Path
    parts: tuple[str, ...]


def _allow() -> PolicyDecision:
    return PolicyDecision(True, ReasonCode.ALLOWED)


def _deny(code: str, detail: str | None = None) -> PolicyDecision:
    return PolicyDecision(False, code, detail)


def _target_missing(path: Path) -> bool:
    try:
        os.stat(path)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return False


def _os_error_decision(exc: OSError) -> PolicyDecision:
    code = (
        ReasonCode.PERMISSION_DENIED
        if isinstance(exc, PermissionError)
        else ReasonCode.IO_ERROR
    )
    # Solo il tipo dell'errore: il messaggio potrebbe contenere percorsi.
    return _deny(code, type(exc).__name__)


class FileAccessPolicy:
    """Valuta l'accesso a file e directory; stateless dopo la costruzione."""

    def __init__(self, config: PolicyConfig) -> None:
        self._config = config
        self._root_lexical = Path(os.path.abspath(config.root))
        try:
            self._root_resolved = config.root.resolve(strict=False)
        except (OSError, RuntimeError) as exc:
            raise ConfigurationError("Root del repository non risolvibile") from exc
        weakened = config.weakened_defaults
        self._default_dirs = tuple(sorted(DEFAULT_EXCLUDED_DIRECTORIES - weakened))
        self._default_sensitive = tuple(
            sorted(DEFAULT_SENSITIVE_FILE_PATTERNS - weakened)
        )

    @property
    def config(self) -> PolicyConfig:
        return self._config

    def evaluate_directory(self, path: Path) -> PolicyDecision:
        """Decide se una directory può essere attraversata.

        Le directory raggiunte tramite symlink sono sempre negate: in questa
        fase i link a directory non vengono seguiti.
        """
        return self._evaluate_location(path, is_directory=True)

    def evaluate_path(self, path: Path) -> PolicyDecision:
        """Decide se un file può essere considerato (regole 1-6).

        Usa solo metadati del filesystem; non apre né legge il file.
        """
        return self._evaluate_location(path, is_directory=False)

    def evaluate_metadata(self, metadata: FileMetadata) -> PolicyDecision:
        """Decide in base ai metadati F002 (regole 1-8).

        Rivalida ``absolute_path`` con ``evaluate_path`` (solo metadati del
        filesystem), così un ``FileMetadata`` costruito a mano non può
        aggirare confinamento ed esclusioni.
        """
        size = metadata.size_bytes
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            return _deny(ReasonCode.INVALID_METADATA, "size_bytes non valido")

        decision = self.evaluate_path(metadata.absolute_path)
        if not decision.allowed:
            return decision

        relative = metadata.relative_path
        if relative.is_absolute() or ".." in relative.parts:
            return _deny(ReasonCode.INVALID_METADATA, "relative_path non valido")
        excluded = self._check_exclusions(relative.parts, is_file=True)
        if excluded is not None:
            return excluded

        binary_extensions = self._config.binary_extensions
        candidates = {
            str(metadata.extension).casefold(),
            metadata.absolute_path.suffix.casefold(),
        }
        if candidates & binary_extensions:
            return _deny(ReasonCode.BINARY_EXTENSION)

        if size > self._config.max_file_size_bytes:
            return _deny(
                ReasonCode.TOO_LARGE,
                f"{size} > {self._config.max_file_size_bytes} byte",
            )
        return _allow()

    def evaluate_opened(self, requested: Path, actual: Path) -> PolicyDecision:
        """Verifica il percorso reale di un file gia' aperto.

        ``actual`` e' il percorso risolto dell'handle (senza link). Si
        rivalutano confinamento ed esclusioni sull'oggetto realmente aperto;
        con ``DENY_ALL`` il percorso aperto deve inoltre coincidere con quello
        richiesto, cosi' un link inserito dopo la valutazione e' negato.
        """
        decision = self.evaluate_path(actual)
        if not decision.allowed:
            return decision
        if self._config.symlink_policy is SymlinkPolicy.DENY_ALL:
            located = self._locate(requested)
            if isinstance(located, PolicyDecision):
                return located
            try:
                actual_parts = (
                    Path(os.path.normpath(actual))
                    .relative_to(self._root_resolved)
                    .parts
                )
            except ValueError:
                return _deny(ReasonCode.OUTSIDE_ROOT)
            if tuple(map(self._fold, actual_parts)) != tuple(
                map(self._fold, located.parts)
            ):
                return _deny(ReasonCode.SYMLINK_DENIED, "percorso aperto diverso")
        return decision

    def evaluate_probe(self, head: bytes) -> PolicyDecision:
        """Classifica i primi byte di un file (regola 9). Funzione pura.

        Solo i primi ``binary_probe_bytes`` vengono esaminati. Un byte NUL
        indica contenuto binario; la validità UTF-8 non è verificata qui
        (la segnala F003 in lettura).
        """
        window = bytes(head[: self._config.binary_probe_bytes])
        if b"\x00" in window:
            return _deny(ReasonCode.BINARY_CONTENT, "byte NUL nel probe")
        return _allow()

    def _fold(self, name: str) -> str:
        if self._config.case_sensitive:
            return name
        return name.split(":", 1)[0].rstrip(". ").casefold()

    def _matches(self, name: str, pattern: str) -> bool:
        return fnmatch.fnmatchcase(self._fold(name), self._fold(pattern))

    def _locate(self, path: Path) -> _Located | PolicyDecision:
        try:
            raw = os.fspath(path)
        except TypeError:
            return _deny(ReasonCode.INVALID_PATH, "percorso non valido")
        if "\x00" in raw:
            return _deny(ReasonCode.INVALID_PATH, "byte NUL nel percorso")

        candidate = Path(raw)
        absolute = (
            candidate if candidate.is_absolute() else self._root_lexical / candidate
        )
        lexical = Path(os.path.normpath(absolute))
        for root in (self._root_resolved, self._root_lexical):
            try:
                relative = lexical.relative_to(root)
            except ValueError:
                continue
            return _Located(lexical, root, relative.parts)
        return _deny(ReasonCode.OUTSIDE_ROOT)

    def _check_exclusions(
        self, parts: tuple[str, ...], *, is_file: bool
    ) -> PolicyDecision | None:
        for part in parts:
            for pattern in self._default_dirs:
                if self._matches(part, pattern):
                    return _deny(ReasonCode.EXCLUDED_DIRECTORY, pattern)
        if is_file and parts:
            for pattern in self._default_sensitive:
                if self._matches(parts[-1], pattern):
                    return _deny(ReasonCode.SENSITIVE_FILE, pattern)
        for rule in self._config.extra_rules:
            if rule.scope is RuleScope.DIRECTORY:
                names: tuple[str, ...] = parts
            else:
                names = parts[-1:] if is_file else ()
            if any(self._matches(name, rule.pattern) for name in names):
                return _deny(rule.reason_code, rule.pattern)
        return None

    def _check_links(
        self, located: _Located, *, is_directory: bool
    ) -> tuple[PolicyDecision | None, bool]:
        """Controlla symlink/junction; restituisce (deny, link_trovato)."""
        link_found = False
        current = located.root
        for part in located.parts:
            current = current / part
            try:
                mode = os.lstat(current).st_mode
            except FileNotFoundError:
                break
            except OSError as exc:
                return _os_error_decision(exc), link_found
            if stat.S_ISLNK(mode) or os.path.isjunction(current):
                link_found = True

        try:
            resolved = located.lexical.resolve(strict=False)
        except (OSError, RuntimeError) as exc:
            detail = type(exc).__name__
            return _deny(ReasonCode.IO_ERROR, detail), link_found

        try:
            resolved_relative = resolved.relative_to(self._root_resolved)
        except ValueError:
            resolved_relative = None

        if link_found:
            # Un link con target inesistente e' sempre broken_symlink (Q3).
            if _target_missing(located.lexical):
                return _deny(ReasonCode.BROKEN_SYMLINK), link_found
            if self._config.symlink_policy is SymlinkPolicy.DENY_ALL:
                return _deny(ReasonCode.SYMLINK_DENIED), link_found
            if resolved_relative is None:
                return _deny(ReasonCode.SYMLINK_EXTERNAL), link_found
            excluded = self._check_exclusions(
                resolved_relative.parts, is_file=not is_directory
            )
            if excluded is not None:
                return excluded, link_found
            if is_directory:
                return (
                    _deny(ReasonCode.SYMLINK_DENIED, "link a directory non seguito"),
                    link_found,
                )
        elif resolved_relative is None:
            return _deny(ReasonCode.OUTSIDE_ROOT), link_found
        return None, link_found

    def _evaluate_location(self, path: Path, *, is_directory: bool) -> PolicyDecision:
        located = self._locate(path)
        if isinstance(located, PolicyDecision):
            return located

        excluded = self._check_exclusions(located.parts, is_file=not is_directory)
        if excluded is not None:
            return excluded

        denied, link_found = self._check_links(located, is_directory=is_directory)
        if denied is not None:
            return denied

        try:
            mode = os.stat(located.lexical).st_mode
        except FileNotFoundError:
            code = ReasonCode.BROKEN_SYMLINK if link_found else ReasonCode.NOT_FOUND
            return _deny(code)
        except OSError as exc:
            return _os_error_decision(exc)

        if is_directory:
            if not stat.S_ISDIR(mode):
                return _deny(ReasonCode.NOT_A_DIRECTORY)
        elif not stat.S_ISREG(mode):
            return _deny(ReasonCode.NOT_REGULAR_FILE)
        return _allow()
