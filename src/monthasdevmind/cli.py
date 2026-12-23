"""Interfaccia a riga di comando di MonthasDevMind (F038, sottoinsieme Alpha 0.1).

In questa fase i comandi ``scan``, ``changes`` e ``chunk`` validano gli argomenti
ma non eseguono logica applicativa: rispondono con ``not_implemented`` e uscita
``internal`` (1). Nessun comando non implementato restituisce successo.
"""

import argparse
import json
import os
import re
import stat
import sys
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass
from enum import Enum, IntEnum, auto
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, NoReturn

from monthasdevmind import (
    cli_agents,
    cli_autonomy,
    cli_config,
    cli_dashboard,
    cli_intelligence,
    cli_local,
    cli_memory,
    cli_monitor,
    cli_recommendations,
    cli_specs,
)
from monthasdevmind.knowledge.change_orchestrator import RepositoryChangeOrchestrator
from monthasdevmind.knowledge.changes import (
    BaselineConflictError,
    ChangeDetectionError,
    ChangeSet,
    CorruptedStateStoreError,
    IncompleteSnapshotError,
    PolicyFingerprintMismatchError,
    RepositoryIdentityMismatchError,
    StateStoreBusyError,
    StateStoreError,
    UnsupportedSchemaError,
    normalize_relative_path,
)
from monthasdevmind.knowledge.chunking.text import Chunk, ChunkingError, TextChunker
from monthasdevmind.knowledge.indexing import IndexingError, IndexingLimits
from monthasdevmind.knowledge.indexing._alpha_pipeline import _run_alpha_dry_run
from monthasdevmind.knowledge.policy import (
    AccessDeniedError,
    ConfigurationError,
    FileAccessPolicy,
    PolicyConfig,
    ReasonCode,
)
from monthasdevmind.knowledge.scanner import RepositoryScanner
from monthasdevmind.knowledge.snapshot import SNAPSHOT_ID_PREFIX
from monthasdevmind.knowledge.state_store import (
    RepositoryStateStore,
    compute_repository_identity,
)
from monthasdevmind.private_fs import private_dir

SCHEMA_VERSION = 1


class ExitCode(IntEnum):
    """Codici di uscita stabili di F038 §11.5."""

    OK = 0
    INTERNAL = 1
    USAGE = 2
    POLICY_DENIED = 3
    CONFIGURATION = 4
    CHANGE_DETECTION = 5
    CHUNKING = 6
    PARTIAL = 7
    SOURCE_DENIED = 8
    SOURCE_CHANGED = 9
    POLICY_CHANGED = 10
    LIMIT = 11
    CANCELLED = 12
    TIMEOUT = 13
    PLANNING_FAILURE = 14


class CliError(Exception):
    """Errore della CLI con categoria e ``kind`` stabili, senza dettagli sensibili."""

    def __init__(
        self,
        exit_code: ExitCode,
        category: str,
        kind: str,
        reason_code: str | None = None,
    ) -> None:
        super().__init__(kind)
        self.exit_code = exit_code
        self.category = category
        self.kind = kind
        self.reason_code = reason_code


_HUMAN_MESSAGES: dict[str, str] = {
    "invalid_argument": "argomento non valido",
    "before_required": "diff vuole --before con la versione di prima",
    "name_required": "bootstrap vuole --name",
    "write_required": "--approve e --verify valgono solo con --write",
    "destination_required": "bootstrap --write vuole --destination",
    "approval_required": "serve --approve con il codice mostrato dall'anteprima",
    "approval_invalid": "l'approvazione non vale per questo piano",
    "invalid_bootstrap_options": "nome di progetto o di pacchetto non valido",
    "destination_unsafe": "destinazione non sicura",
    "destination_not_empty": "la destinazione non è vuota",
    "path_rejected": "percorso rifiutato",
    "file_exists": "il file esiste già",
    "plan_mismatch": "il piano non corrisponde ai contenuti",
    "plan_invalid": "piano di funzionalità non valido",
    "schema_mismatch": "versione dello schema non compatibile",
    "repository_not_found": "repository non trovato",
    "internal_error": "errore interno",
    "not_implemented": "comando non ancora implementato",
    "access_denied": "accesso negato dalla policy",
    "path_outside_root": "percorso fuori dalla radice autorizzata",
    "configuration_error": "configurazione non valida",
    "state_dir_exposed": (
        "la directory di stato, o una cartella che la contiene, è scrivibile da altri "
        "utenti: togli il permesso di scrittura al gruppo (chmod go-w) oppure "
        "indica una cartella privata con --state-dir"
    ),
    "platform_unsupported": "piattaforma non supportata (solo Windows NTFS)",
    "source_denied": "accesso alla sorgente negato",
    "source_changed": "sorgente modificata durante l'osservazione",
    "policy_changed": "policy modificata durante il piano",
    "resource_limit": "limite di risorse superato",
    "cancelled": "operazione annullata",
    "timeout": "tempo massimo superato",
    "incomplete": "prova incompleta",
    "invalid_plan": "piano non valido",
    "stale": "osservazione non aggiornata",
    "conflict": "conflitto tra percorsi",
    # E07 — sviluppo autonomo
    "autonomy_disabled": "sviluppo autonomo spento: aggiungi --enable o autonomy.enabled",
    "recommendation_required": "serve --recommendation con un flusso dello storico",
    "proposal_not_found": "proposta non trovata",
    "diff_missing": "la proposta non ha un diff: non è eseguibile",
    "invalid_diff": "il diff non è un diff unificato valido",
    "path_forbidden": "il diff tocca un file vietato dalla policy",
    "secret_in_proposal": "il diff contiene una credenziale riconoscibile",
    "base_stale": "la repository è cambiata rispetto alla base della proposta",
    "repository_dirty": "la copia di lavoro ha modifiche in sospeso",
    "branch_exists": "esiste già un workspace per questa proposta: usa cleanup",
    "lease_conflict": "esiste già un workspace per questa proposta: usa cleanup",
    "patch_does_not_apply": "il diff non si applica alla base",
    "actor_required": "serve --actor: una decisione ha sempre un nome",
    "decision_required": "serve --decision",
    "already_decided": "la richiesta ha già una decisione",
    "request_expired": "richiesta scaduta: nessuna decisione vale come rifiuto",
    "validation_blocked": "la validazione ha bloccanti: non si può approvare",
    "no_valid_grant": "nessun permesso valido: serve un'approvazione non ancora usata",
    "run_required": "prima va eseguito il giro nel workspace isolato",
    "approval_request_not_found": "nessuna richiesta di approvazione: esegui prima run",
    # E09 — sviluppo guidato dalle specifiche
    "specification_source_invalid": "sorgente delle specifiche non trovata o non valida",
    "no_specifications_found": "nessuna specifica importabile nella sorgente",
    "unknown_rule": "regola di validazione sconosciuta",
    "unknown_style": "stile architetturale sconosciuto",
    "empty_override_reason": "il motivo per scavalcare la validazione è vuoto",
    "invalid_planning_options": "opzioni di pianificazione non valide",
    "invalid_design_options": "opzioni di progettazione non valide",
    "validation_not_ready": "validazione bloccata o ignota: serve --override-reason",
    "architecture_invalid": "architettura non valida: il piano non si costruisce",
    "unknown_feature": "funzionalità non presente nel piano",
    "evidence_invalid": "file degli esiti dei test non leggibile o non valido",
    "store_unavailable": "deposito della tracciabilità non disponibile",
    "unsupported_schema_version": "deposito della tracciabilità di una versione più recente",
}


class _UsageError(Exception):
    """Errore di parsing: il messaggio di argparse non viene mai stampato."""


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise _UsageError


def _package_version() -> str:
    try:
        return version("monthasdevmind")
    except PackageNotFoundError:
        return "sconosciuta"


def _build_parser() -> argparse.ArgumentParser:
    parser = _ArgumentParser(
        prog="monthasdevmind",
        description="MonthasDevMind: analisi locale e sicura dei repository.",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {_package_version()}"
    )
    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
        metavar="COMANDO",
        parser_class=_ArgumentParser,
    )

    scan = subparsers.add_parser(
        "scan",
        help="elenca i file eleggibili di un repository",
        description="Elenca i file eleggibili e le negazioni di policy.",
        epilog="Esempio: monthasdevmind scan . --json",
    )
    scan.add_argument("repository", nargs="?", default=None, metavar="REPOSITORY")
    scan.add_argument("--json", action="store_true", help="output JSON")
    scan.add_argument(
        "--show-denied", action="store_true", help="mostra i percorsi relativi negati"
    )

    changes = subparsers.add_parser(
        "changes",
        help="rileva le modifiche rispetto al baseline",
        description="Crea il baseline al primo avvio; rileva modifiche dopo.",
        epilog="Esempio: monthasdevmind changes . --state-dir DIR --json",
    )
    changes.add_argument("repository", nargs="?", default=None, metavar="REPOSITORY")
    changes.add_argument(
        "--state-dir", default=None, metavar="DIR", help="directory di stato"
    )
    changes.add_argument("--json", action="store_true", help="output JSON")
    changes.add_argument(
        "--show-denied", action="store_true", help="mostra i percorsi relativi negati"
    )

    chunk = subparsers.add_parser(
        "chunk",
        help="suddivide un file autorizzato in chunk (solo metadati)",
        description="Suddivide un file autorizzato; non stampa il contenuto.",
        epilog="Esempio: monthasdevmind chunk docs/a.md --repository . --json",
    )
    chunk.add_argument("file", metavar="FILE")
    chunk.add_argument("--repository", default=None, metavar="ROOT")
    chunk.add_argument("--json", action="store_true", help="output JSON")

    index = subparsers.add_parser(
        "index",
        help="indicizza il repository per la ricerca (o dry-run Alpha)",
        description=(
            "Indicizza il repository nella directory di stato (lessicale, e semantica "
            "con Ollama locale). Con --dry-run: Esperimento Alpha (Windows), dry-run "
            "di sola lettura e non autoritativo."
        ),
        epilog="Esempio: monthasdevmind index . --json",
    )
    index.add_argument("repository", nargs="?", default=None, metavar="REPOSITORY")
    index.add_argument(
        "--dry-run",
        action="store_true",
        help="esegue solo il dry-run Alpha (Windows)",
    )
    index.add_argument("--json", action="store_true", help="output JSON")
    cli_local.add_index_options(index)
    cli_local.add_search_parser(subparsers)
    cli_intelligence.add_parsers(subparsers)
    cli_config.add_parsers(subparsers)
    cli_local.add_mcp_parser(subparsers)
    cli_agents.add_parsers(subparsers)
    cli_recommendations.add_parsers(subparsers)
    cli_dashboard.add_parsers(subparsers)
    cli_autonomy.add_parsers(subparsers)
    cli_monitor.add_parsers(subparsers)
    cli_memory.add_parsers(subparsers)
    cli_specs.add_parsers(subparsers)

    return parser


def _try_resolve_directory(candidate: Path) -> tuple[Path | None, str | None]:
    # Nessuna eccezione viene rilanciata da qui: evita catene con percorsi assoluti.
    try:
        resolved = candidate.resolve(strict=True)
    except FileNotFoundError:
        return None, "repository_not_found"
    except (OSError, ValueError):
        return None, "invalid_argument"
    if not resolved.is_dir():
        return None, "invalid_argument"
    return resolved, None


def _resolve_repository(value: str | None) -> Path:
    if value == "":
        raise CliError(ExitCode.USAGE, "usage", "invalid_argument")
    candidate = Path.cwd() if value is None else Path(value)
    resolved, failure = _try_resolve_directory(candidate)
    if failure is not None:
        raise CliError(ExitCode.USAGE, "usage", failure)
    assert resolved is not None
    return resolved


_POLICY_REASONS = frozenset(
    {
        ReasonCode.EXCLUDED_DIRECTORY,
        ReasonCode.SENSITIVE_FILE,
        ReasonCode.USER_RULE,
        ReasonCode.OUTSIDE_ROOT,
        ReasonCode.SYMLINK_DENIED,
        ReasonCode.SYMLINK_EXTERNAL,
        ReasonCode.BROKEN_SYMLINK,
        ReasonCode.BINARY_EXTENSION,
        ReasonCode.TOO_LARGE,
        ReasonCode.BINARY_CONTENT,
        ReasonCode.NOT_REGULAR_FILE,
        ReasonCode.NOT_A_DIRECTORY,
    }
)
_SCAN_ERROR_REASONS = frozenset(
    {
        ReasonCode.IO_ERROR,
        ReasonCode.PERMISSION_DENIED,
        ReasonCode.NOT_FOUND,
        ReasonCode.INVALID_METADATA,
        ReasonCode.INVALID_PATH,
    }
)
_NOT_REPORTED = ("candidates", "discovered", "excluded_by_scanner")
_CATEGORY_POLICY = "policy"
_CATEGORY_SCAN_ERROR = "scan_error"


def _category_for(reason_code: str) -> str:
    """Categoria di una negazione (F038 §11.15).

    Un codice non classificato, incluso uno futuro, e' trattato come errore di
    scansione: la scansione risulta incompleta (classificazione conservativa).
    """
    if reason_code in _POLICY_REASONS:
        return _CATEGORY_POLICY
    return _CATEGORY_SCAN_ERROR


@dataclass(frozen=True)
class _DenialRecord:
    path: str | None
    reason_code: str
    category: str


@dataclass(frozen=True)
class _ScanResult:
    repository_name: str
    eligible: tuple[str, ...]
    denials: tuple[_DenialRecord, ...]

    @property
    def policy_denied(self) -> int:
        return sum(1 for record in self.denials if record.category == _CATEGORY_POLICY)

    @property
    def scan_errors(self) -> int:
        return sum(
            1 for record in self.denials if record.category == _CATEGORY_SCAN_ERROR
        )

    @property
    def complete(self) -> bool:
        return self.scan_errors == 0

    @property
    def denied_by_reason(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for record in self.denials:
            counts[record.reason_code] = counts.get(record.reason_code, 0) + 1
        return dict(sorted(counts.items()))


def _safe_relative_path(root: Path, path: Path) -> str | None:
    """Percorso relativo POSIX rappresentabile, o None (mai il percorso assoluto)."""
    try:
        relative = path.relative_to(root)
    except ValueError:
        return None
    text = relative.as_posix()
    if text in ("", ".") or any(part in ("", ".", "..") for part in text.split("/")):
        return None
    if any(ord(char) < 32 or ord(char) == 127 for char in text):
        return None
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return None
    return text


def _scan_repository(root: Path) -> _ScanResult:
    configuration_failed = False
    eligible: list[Any] = []
    denials: list[tuple[Path, Any]] = []
    try:
        policy = FileAccessPolicy(PolicyConfig(root=root))
        scanner = RepositoryScanner(repository_path=str(root), policy=policy)
        eligible = scanner.scan_with_metadata()
        denials = list(scanner.denials)
    except ConfigurationError:
        configuration_failed = True
    if configuration_failed:
        raise CliError(ExitCode.CONFIGURATION, "configuration", "configuration_error")

    records = [
        _DenialRecord(
            _safe_relative_path(root, path),
            str(decision.reason_code),
            _category_for(str(decision.reason_code)),
        )
        for path, decision in denials
    ]
    records.sort(
        key=lambda record: (record.path is None, record.path or "", record.reason_code)
    )
    return _ScanResult(
        repository_name=root.name or "(radice)",
        eligible=tuple(sorted(item.relative_path.as_posix() for item in eligible)),
        denials=tuple(records),
    )


def _display(text: str) -> str:
    return "".join(
        char if char.isprintable() else char.encode("unicode_escape").decode("ascii")
        for char in text
    )


class _OutputState(Enum):
    NOT_STARTED = auto()
    EMITTING = auto()
    COMPLETED = auto()


class _OutputTracker:
    def __init__(self) -> None:
        self.state = _OutputState.NOT_STARTED


# Un tracker per invocazione di main(): nidificate o concorrenti (thread distinti)
# non condividono lo stato. Fuori da main() non esiste un gestore di errori.
_OUTPUT: ContextVar[_OutputTracker | None] = ContextVar("_output", default=None)


def _emit_stdout(text: str) -> None:
    tracker = _OUTPUT.get()
    if tracker is None:
        tracker = _OutputTracker()
    tracker.state = _OutputState.EMITTING
    sys.stdout.write(text)
    sys.stdout.flush()
    tracker.state = _OutputState.COMPLETED


def _write_text(text: str) -> None:
    encoding = sys.stdout.encoding or "utf-8"
    _emit_stdout(text.encode(encoding, errors="backslashreplace").decode(encoding))


def _write_json(document: dict[str, Any]) -> None:
    _emit_stdout(json.dumps(document, sort_keys=True, ensure_ascii=True) + "\n")


def _scan_document(result: _ScanResult, show_denied: bool) -> dict[str, Any]:
    denials = (
        [
            {
                "category": record.category,
                "path": record.path,
                "reason_code": record.reason_code,
            }
            for record in result.denials
        ]
        if show_denied
        else []
    )
    return {
        "command": "scan",
        "complete": result.complete,
        "counts": {
            "eligible": len(result.eligible),
            "policy_denied": result.policy_denied,
            "scan_errors": result.scan_errors,
        },
        "denied_by_reason": result.denied_by_reason,
        "denials": denials,
        "eligible": list(result.eligible),
        "not_reported": list(_NOT_REPORTED),
        "repository": result.repository_name,
        "schema_version": SCHEMA_VERSION,
    }


def _scan_text(result: _ScanResult, show_denied: bool) -> str:
    lines = [
        f"Repository: {_display(result.repository_name)}",
        f"File eleggibili: {len(result.eligible)}",
        f"Negazioni di policy: {result.policy_denied}",
        f"Errori di scansione: {result.scan_errors}",
    ]
    lines.extend(
        f"  {reason}: {count}" for reason, count in result.denied_by_reason.items()
    )
    if result.complete:
        lines.append("Completa: si")
    else:
        lines.append("Completa: no")
        lines.append(
            "AVVISO: scansione incompleta. Alcuni elementi non sono stati valutati; "
            "il risultato non e' un elenco completo."
        )
    lines.append(
        "Non riportati: file con estensione non supportata e directory escluse."
    )
    if show_denied:
        lines.append("Negazioni:")
        for record in result.denials:
            path = "(percorso omesso)" if record.path is None else _display(record.path)
            lines.append(f"  {path} [{record.reason_code}] ({record.category})")
    lines.append("File eleggibili:")
    lines.extend(f"  {_display(path)}" for path in result.eligible)
    return "\n".join(lines) + "\n"


def _run_scan(args: argparse.Namespace) -> int:
    root = _resolve_repository(args.repository)
    result = _scan_repository(root)
    if args.json:
        _write_json(_scan_document(result, args.show_denied))
    else:
        _write_text(_scan_text(result, args.show_denied))
    return ExitCode.OK if result.complete else ExitCode.PARTIAL


_CHANGE_KINDS: tuple[tuple[type[ChangeDetectionError], str], ...] = (
    (IncompleteSnapshotError, "incomplete_snapshot"),
    (PolicyFingerprintMismatchError, "policy_fingerprint_mismatch"),
    (BaselineConflictError, "baseline_conflict"),
    (RepositoryIdentityMismatchError, "repository_identity_mismatch"),
    (StateStoreBusyError, "state_store_busy"),
    (CorruptedStateStoreError, "corrupted_state_store"),
    (UnsupportedSchemaError, "unsupported_schema"),
    (StateStoreError, "state_store_error"),
)


def _change_kind(error: ChangeDetectionError) -> str:
    for error_type, kind in _CHANGE_KINDS:
        if isinstance(error, error_type):
            return kind
    return "state_store_error"


def _home() -> Path | None:
    # Nessuna eccezione viene rilanciata da qui: evita catene con dettagli di sistema.
    try:
        return Path.home()
    except RuntimeError:
        return None


def _default_state_dir() -> Path | None:
    """Directory di stato utente per sistema operativo (F038 §11.8), senza dipendenze."""
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA", "")
        return Path(base) / "MonthasDevMind" / "state" if base else None
    home = _home()
    if home is None:
        return None
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "MonthasDevMind" / "state"
    xdg = os.environ.get("XDG_STATE_HOME", "")
    if xdg and Path(xdg).is_absolute():
        return Path(xdg) / "monthasdevmind"
    return home / ".local" / "state" / "monthasdevmind"


def _resolve_state_dir(value: str | None) -> Path:
    if value == "":
        raise CliError(ExitCode.USAGE, "usage", "invalid_argument")
    candidate = _default_state_dir() if value is None else Path(value)
    if candidate is None:
        raise CliError(ExitCode.CONFIGURATION, "configuration", "configuration_error")
    return candidate.resolve()


def _is_within(candidate: Path, root: Path) -> bool:
    left = os.path.normcase(str(candidate))
    right = os.path.normcase(str(root))
    return left == right or left.startswith(right.rstrip(os.sep) + os.sep)


def _state_dir_is_usable(state_dir: Path) -> bool:
    """Crea o verifica la directory di stato (F038 Q9). Non modifica mai l'ACL di una
    directory che esiste già.

    Una directory nuova nasce privata: modalità 0700 su POSIX; su Windows proprietario
    l'utente e DACL protetta per utente e SYSTEM, la forma che il deposito di conoscenza
    pretende. Su POSIX deve restare privata. Una directory esistente che l'utente corrente
    non può elencare viene rifiutata senza essere ricreata.
    """
    try:
        if not os.path.lexists(state_dir):
            if os.name == "nt":
                private_dir(state_dir)
            else:
                os.makedirs(state_dir, mode=0o700)
        status = os.lstat(state_dir)
    except OSError:
        return False
    if stat.S_ISLNK(status.st_mode) or not stat.S_ISDIR(status.st_mode):
        return False
    if os.name != "nt":
        return not stat.S_IMODE(status.st_mode) & 0o077
    try:
        os.listdir(state_dir)
    except OSError:
        return False
    return True


def _database_is_readable(database: Path) -> bool:
    """False solo se il database esiste ma non può essere letto."""
    try:
        os.lstat(database)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    try:
        with open(database, "rb"):
            pass
    except OSError:
        return False
    return True


def _run_change_detection(root: Path, state_dir: Path) -> ChangeSet:
    outcome: tuple[ExitCode, str, str] | None = None
    changes: ChangeSet | None = None
    try:
        identity = compute_repository_identity(root)
        database = state_dir / f"{identity.removeprefix('v1:')}.sqlite3"
        if not _database_is_readable(database):
            raise StateStoreError("database non leggibile")
        policy = FileAccessPolicy(PolicyConfig(root=root))
        with RepositoryStateStore(database, root) as store:
            changes = RepositoryChangeOrchestrator(policy, store).detect_changes()
    except ConfigurationError:
        outcome = (ExitCode.CONFIGURATION, "configuration", "configuration_error")
    except ChangeDetectionError as error:
        outcome = (ExitCode.CHANGE_DETECTION, "change_detection", _change_kind(error))
    except OSError:
        outcome = (ExitCode.CHANGE_DETECTION, "change_detection", "state_store_error")
    if outcome is not None:
        code, category, kind = outcome
        raise CliError(code, category, kind)
    assert changes is not None
    return changes


def _changes_document(
    name: str, changes: ChangeSet, show_denied: bool
) -> dict[str, Any]:
    excluded = (
        [
            {"path": item.relative_path, "reason_code": item.reason}
            for item in changes.newly_excluded
        ]
        if show_denied
        else []
    )
    return {
        "added": list(changes.added),
        "baseline": "created" if changes.previous_snapshot_id is None else "updated",
        "command": "changes",
        "deleted": list(changes.deleted),
        "has_changes": changes.has_changes,
        "modified": list(changes.modified),
        "newly_excluded": excluded,
        "newly_excluded_count": len(changes.newly_excluded),
        "previous_snapshot_id": changes.previous_snapshot_id,
        "repository": name,
        "schema_version": SCHEMA_VERSION,
        "snapshot_id": changes.snapshot_id,
        "unchanged_count": len(changes.unchanged),
    }


def _changes_text(name: str, changes: ChangeSet, show_denied: bool) -> str:
    created = changes.previous_snapshot_id is None
    lines = [
        f"Repository: {_display(name)}",
        (
            "Baseline: creato (primo avvio; i file esistenti non sono segnalati come aggiunti)"
            if created
            else "Baseline: aggiornato"
        ),
    ]
    for title, paths in (
        ("File aggiunti", changes.added),
        ("File modificati", changes.modified),
        ("File eliminati", changes.deleted),
    ):
        lines.append(f"{title}: {len(paths)}")
        lines.extend(f"  {_display(path)}" for path in paths)
    lines.append(f"Invariati: {len(changes.unchanged)}")
    lines.append(f"Esclusi di recente: {len(changes.newly_excluded)}")
    if show_denied:
        for item in changes.newly_excluded:
            lines.append(f"  {_display(item.relative_path)} [{item.reason}]")
    lines.append("Esito: completato")
    return "\n".join(lines) + "\n"


def _usable_state_dir(value: str | None, root: Path) -> Path:
    """Directory di stato fuori dal repository, privata e utilizzabile (F038 Q9)."""
    state_dir = _resolve_state_dir(value)
    if _is_within(state_dir, root) or not _state_dir_is_usable(state_dir):
        raise CliError(ExitCode.CONFIGURATION, "configuration", "configuration_error")
    return state_dir


def _run_changes(args: argparse.Namespace) -> int:
    root = _resolve_repository(args.repository)
    state_dir = _usable_state_dir(args.state_dir, root)

    changes = _run_change_detection(root, state_dir)
    name = root.name or "(radice)"
    if args.json:
        _write_json(_changes_document(name, changes, args.show_denied))
    else:
        _write_text(_changes_text(name, changes, args.show_denied))
    return ExitCode.OK


def _chunk_file(root: Path, path: Path) -> tuple[str, list[Chunk]]:
    """Delega lettura e chunking a F006 (che usa F003/F004). Restituisce (sorgente, chunk)."""
    failure: CliError | None = None
    result: tuple[str, list[Chunk]] | None = None
    try:
        policy = FileAccessPolicy(PolicyConfig(root=root))
        chunks = TextChunker(policy=policy).chunk_file(path)
        source = normalize_relative_path(
            path.relative_to(root) if path.is_absolute() else path
        )
        result = (source, chunks)
    except AccessDeniedError as error:
        failure = CliError(
            ExitCode.POLICY_DENIED,
            "policy_denied",
            "access_denied",
            str(error.decision.reason_code),
        )
    except ConfigurationError:
        failure = CliError(
            ExitCode.CONFIGURATION, "configuration", "configuration_error"
        )
    except ChunkingError as error:
        failure = CliError(ExitCode.CHUNKING, "chunking", error.category)
    except ValueError:
        failure = CliError(ExitCode.USAGE, "usage", "path_outside_root")
    if failure is not None:
        raise failure
    assert result is not None
    return result


def _chunk_document(name: str, source: str, chunks: list[Chunk]) -> dict[str, Any]:
    return {
        "chunk_count": len(chunks),
        "chunks": [
            {
                "chunk_id": chunk.chunk_id,
                "content_hash": chunk.content_hash,
                "end_offset": chunk.end_offset,
                "length": chunk.end_offset - chunk.start_offset,
                "ordinal": chunk.ordinal,
                "start_offset": chunk.start_offset,
            }
            for chunk in chunks
        ],
        "command": "chunk",
        "repository": name,
        "schema_version": SCHEMA_VERSION,
        "source_file": source,
    }


def _chunk_text(name: str, source: str, chunks: list[Chunk]) -> str:
    lines = [
        f"Repository: {_display(name)}",
        f"File: {_display(source)}",
        f"Chunk totali: {len(chunks)}",
    ]
    lines.extend(
        f"  {chunk.ordinal}: inizio={chunk.start_offset} fine={chunk.end_offset} "
        f"chunk_id={chunk.chunk_id} hash={chunk.content_hash}"
        for chunk in chunks
    )
    return "\n".join(lines) + "\n"


def _run_chunk(args: argparse.Namespace) -> int:
    root = _resolve_repository(args.repository)
    if args.file == "":
        raise CliError(ExitCode.USAGE, "usage", "invalid_argument")
    source, chunks = _chunk_file(root, Path(args.file))
    name = root.name or "(radice)"
    if args.json:
        _write_json(_chunk_document(name, source, chunks))
    else:
        _write_text(_chunk_text(name, source, chunks))
    return ExitCode.OK


_ALPHA_LIMIT_PROFILE: dict[str, int | float] = {
    "max_eligible_files": 256,
    "max_visited_entries": 2048,
    "max_changed_files": 24,
    "max_deleted_files": 8,
    "max_mutation_targets": 24,
    "max_source_bytes": 16777216,
    "max_chunks": 1024,
    "max_symbols": 2048,
    "max_chunk_utf8_bytes": 2097152,
    "max_embedding_inputs": 512,
    "max_provider_batches": 16,
    "max_embedding_input_bytes": 2097152,
    "max_embedding_coordinates": 524288,
    "max_verification_pages": 64,
    "max_elapsed_seconds": 30.0,
}
_ALPHA_DIRECT_FAILURES: dict[str, tuple[ExitCode, str, str]] = {
    "configuration": (ExitCode.CONFIGURATION, "configuration", "configuration_error"),
    "source_denied": (ExitCode.SOURCE_DENIED, "source_denied", "source_denied"),
    "source_changed": (ExitCode.SOURCE_CHANGED, "source_changed", "source_changed"),
    "policy_changed": (ExitCode.POLICY_CHANGED, "policy_changed", "policy_changed"),
    "limit": (ExitCode.LIMIT, "limit", "resource_limit"),
    "cancelled": (ExitCode.CANCELLED, "cancelled", "cancelled"),
    "timeout": (ExitCode.TIMEOUT, "timeout", "timeout"),
}
_ALPHA_PLANNING_FAILURES = frozenset(
    {"incomplete", "invalid_plan", "stale", "conflict"}
)


def _is_windows_platform() -> bool:
    return sys.platform == "win32"


def _alpha_failure(error: IndexingError) -> CliError:
    category = getattr(error, "category", None)
    if category in _ALPHA_PLANNING_FAILURES:
        return CliError(ExitCode.PLANNING_FAILURE, "planning_failure", category)
    direct = _ALPHA_DIRECT_FAILURES.get(category)
    if direct is None:
        # Contenimento fail-closed: nessuna categoria o eccezione viene esposta.
        return CliError(ExitCode.INTERNAL, "internal", "internal_error")
    exit_code, envelope_category, kind = direct
    return CliError(exit_code, envelope_category, kind)


_ALPHA_LABEL = "ALPHA_DRY_RUN_NON_AUTHORITATIVE"
_ALPHA_RESULT_KEYS = frozenset(
    {
        "schema_version",
        "label",
        "mode",
        "dry_run",
        "snapshot_id",
        "previous_binding",
        "targets",
    }
)
_ALPHA_TARGET_KEYS = frozenset({"path", "operation"})
_ALPHA_TARGET_CAP = min(
    _ALPHA_LIMIT_PROFILE["max_changed_files"],
    _ALPHA_LIMIT_PROFILE["max_mutation_targets"],
)
_ALPHA_SNAPSHOT_ID = re.compile(re.escape(SNAPSHOT_ID_PREFIX) + r"[0-9a-f]{64}")


class _MalformedAlphaResult(Exception):
    """Rifiuto fisso di un risultato malformato, senza input grezzo."""


def _require(condition: bool) -> None:
    if not condition:
        raise _MalformedAlphaResult


def _validated_target(root: Path, target: Any) -> dict[str, str]:
    _require(type(target) is dict and target.keys() == _ALPHA_TARGET_KEYS)
    path = target["path"]
    _require(type(path) is str and target["operation"] == "added")
    _require(_canonical_relative(path))
    _require(_safe_relative_path(root, root / path) == path)
    return {"operation": "added", "path": path}


def _canonical_relative(path: str) -> bool:
    # Forma canonica indipendente dalla piattaforma (F005): su POSIX «C:/x» e «a\\b» sono
    # nomi validi per il sistema operativo, ma non percorsi relativi del contratto.
    try:
        return normalize_relative_path(path) == path
    except ValueError:
        return False


def _validated_index_document(root: Path, result: Any) -> dict[str, Any]:
    try:
        raw = result.to_dict()
        _require(type(raw) is dict and raw.keys() == _ALPHA_RESULT_KEYS)
        _require(
            type(raw["schema_version"]) is int
            and raw["schema_version"] == SCHEMA_VERSION
        )
        _require(raw["label"] == _ALPHA_LABEL and raw["mode"] == "initial")
        _require(type(raw["dry_run"]) is bool and raw["dry_run"] is True)
        _require(raw["previous_binding"] == "not_applicable")
        _require(
            type(raw["snapshot_id"]) is str
            and _ALPHA_SNAPSHOT_ID.fullmatch(raw["snapshot_id"]) is not None
        )
        _require(type(raw["targets"]) is list)
        _require(len(raw["targets"]) <= _ALPHA_TARGET_CAP)
        targets = [_validated_target(root, item) for item in raw["targets"]]
        paths = [item["path"] for item in targets]
        _require(len(set(paths)) == len(paths))
        _require(paths == sorted(paths))
    except (_MalformedAlphaResult, AttributeError, KeyError, TypeError, ValueError):
        raise CliError(ExitCode.INTERNAL, "internal", "internal_error") from None
    return {
        "command": "index",
        "dry_run": True,
        "label": _ALPHA_LABEL,
        "mode": "initial",
        "previous_binding": "not_applicable",
        "schema_version": SCHEMA_VERSION,
        "snapshot_id": raw["snapshot_id"],
        "targets": targets,
    }


def _index_text(document: dict[str, Any]) -> str:
    lines = [
        "Dry-run Alpha sperimentale: risultato non autoritativo.",
        f"Snapshot: {document['snapshot_id']}",
        f"Target: {len(document['targets'])}",
    ]
    lines.extend(
        f"  {target['operation']} {_display(target['path'])}"
        for target in document["targets"]
    )
    return "\n".join(lines) + "\n"


def _run_index(args: argparse.Namespace) -> int:
    if not args.dry_run:
        root = _resolve_repository(args.repository)
        cli_config.apply_config(args, root, sys.modules[__name__])
        state_dir = _usable_state_dir(args.state_dir, root)
        return _observed(
            "index",
            lambda: cli_local.run_index(args, root, state_dir, sys.modules[__name__]),
        )
    if not _is_windows_platform():
        raise CliError(ExitCode.CONFIGURATION, "configuration", "platform_unsupported")
    root = _resolve_repository(args.repository)
    try:
        policy = FileAccessPolicy(PolicyConfig(root=root))
    except ConfigurationError:
        raise CliError(
            ExitCode.CONFIGURATION, "configuration", "configuration_error"
        ) from None
    try:
        result = _run_alpha_dry_run(policy, IndexingLimits(**_ALPHA_LIMIT_PROFILE))
    except IndexingError as error:
        raise _alpha_failure(error) from None
    document = _validated_index_document(root, result)
    if args.json:
        _write_json(document)
    else:
        _write_text(_index_text(document))
    return ExitCode.OK


def _run_impact(args: argparse.Namespace) -> int:
    root = _resolve_repository(args.repository)
    cli_config.apply_config(args, root, sys.modules[__name__])
    state_dir = _usable_state_dir(args.state_dir, root)
    return _observed(
        "impact",
        lambda: cli_intelligence.run_impact(
            args, root, state_dir, sys.modules[__name__]
        ),
    )


def _run_symbols(args: argparse.Namespace) -> int:
    root = _resolve_repository(args.repository)
    return cli_intelligence.run_symbols(args, root, sys.modules[__name__])


def _observed(name: str, run: Callable[[], int]) -> int:
    """Log strutturato (stderr) di inizio/fine con correlazione, durata ed esito (F043)."""
    from monthasdevmind.observability import operation

    with operation(name, component="cli") as info:
        code = run()
        info["status"] = "ok" if code == ExitCode.OK else f"exit_{int(code)}"
    return code


def _run_quality(args: argparse.Namespace) -> int:
    root = _resolve_repository(args.repository)
    cli_config.apply_config(args, root, sys.modules[__name__])
    state_dir = _usable_state_dir(args.state_dir, root)
    return _observed(
        "quality",
        lambda: cli_intelligence.run_quality(
            args, root, state_dir, sys.modules[__name__]
        ),
    )


def _run_agents(args: argparse.Namespace) -> int:
    root = _resolve_repository(args.repository)
    cli_config.apply_config(args, root, sys.modules[__name__])
    state_dir = _usable_state_dir(args.state_dir, root)
    return _observed(
        "agents",
        lambda: cli_agents.run_agents(args, root, state_dir, sys.modules[__name__]),
    )


def _run_recommendations(args: argparse.Namespace) -> int:
    root = _resolve_repository(args.repository)
    cli_config.apply_config(args, root, sys.modules[__name__])
    state_dir = _usable_state_dir(args.state_dir, root)
    return _observed(
        "recommendations",
        lambda: cli_recommendations.run_recommendations(
            args, root, state_dir, sys.modules[__name__]
        ),
    )


def _run_dashboard(args: argparse.Namespace) -> int:
    root = _resolve_repository(args.repository)
    cli_config.apply_config(args, root, sys.modules[__name__])
    state_dir = _usable_state_dir(args.state_dir, root)
    return cli_dashboard.run_dashboard(args, root, state_dir, sys.modules[__name__])


def _run_status(args: argparse.Namespace) -> int:
    root = _resolve_repository(args.repository)
    cli_config.apply_config(args, root, sys.modules[__name__])
    state_dir = _usable_state_dir(args.state_dir, root)
    return cli_dashboard.run_status(args, root, state_dir, sys.modules[__name__])


def _run_autonomy(args: argparse.Namespace) -> int:
    root = _resolve_repository(args.repository)
    cli_config.apply_config(args, root, sys.modules[__name__])
    state_dir = _usable_state_dir(args.state_dir, root)
    return _observed(
        "autonomy",
        lambda: cli_autonomy.run_autonomy(args, root, state_dir, sys.modules[__name__]),
    )


def _run_monitor(args: argparse.Namespace) -> int:
    root = _resolve_repository(args.repository)
    cli_config.apply_config(args, root, sys.modules[__name__])
    state_dir = _usable_state_dir(args.state_dir, root)
    if args.monitor_action == "run":
        # ciclo lungo: l'operazione osservata è ogni singolo giro, non il comando
        return cli_monitor.run_monitor(args, root, state_dir, sys.modules[__name__])
    return _observed(
        "monitor",
        lambda: cli_monitor.run_monitor(args, root, state_dir, sys.modules[__name__]),
    )


def _run_memory(args: argparse.Namespace) -> int:
    root = _resolve_repository(args.repository)
    cli_config.apply_config(args, root, sys.modules[__name__])
    state_dir = _usable_state_dir(args.state_dir, root)
    return _observed(
        "memory",
        lambda: cli_memory.run_memory(args, root, state_dir, sys.modules[__name__]),
    )


def _run_specs(args: argparse.Namespace) -> int:
    root = _resolve_repository(args.repository)
    cli_config.apply_config(args, root, sys.modules[__name__])
    return _observed(
        "specs", lambda: cli_specs.run_specs(args, sys.modules[__name__], root=root)
    )


def _run_mcp(args: argparse.Namespace) -> int:
    root = _resolve_repository(args.repository)
    cli_config.apply_config(args, root, sys.modules[__name__])
    state_dir = _usable_state_dir(args.state_dir, root)
    return cli_local.run_mcp(args, root, state_dir, sys.modules[__name__])


def _run_config(args: argparse.Namespace) -> int:
    root = _resolve_repository(args.repository)
    return cli_config.run_config(args, root, sys.modules[__name__])


def _run_search(args: argparse.Namespace) -> int:
    root = _resolve_repository(args.repository)
    cli_config.apply_config(args, root, sys.modules[__name__])
    state_dir = _usable_state_dir(args.state_dir, root)
    return _observed(
        "search",
        lambda: cli_local.run_search(args, root, state_dir, sys.modules[__name__]),
    )


_COMMANDS: dict[str, Callable[[argparse.Namespace], int]] = {
    "scan": _run_scan,
    "changes": _run_changes,
    "chunk": _run_chunk,
    "index": _run_index,
    "search": _run_search,
    "symbols": _run_symbols,
    "impact": _run_impact,
    "config": _run_config,
    "quality": _run_quality,
    "analyze": _run_quality,
    "status": _run_status,
    "mcp": _run_mcp,
    "agents": _run_agents,
    "recommendations": _run_recommendations,
    "dashboard": _run_dashboard,
    "autonomy": _run_autonomy,
    "monitor": _run_monitor,
    "memory": _run_memory,
    "specs": _run_specs,
}


def _write_stderr(line: str) -> None:
    try:
        sys.stderr.write(line)
        sys.stderr.flush()
    except Exception:  # noqa: BLE001 - stderr non scrivibile: nessun traceback né dettaglio
        # Il codice di uscita è già determinato; nessun'altra emissione è tentata.
        return


def _emit_error(error: CliError, command: str | None, json_output: bool) -> int:
    if json_output:
        document: dict[str, Any] = {
            "command": command,
            "error": {
                "category": error.category,
                "kind": error.kind,
                "reason_code": error.reason_code,
            },
            "schema_version": SCHEMA_VERSION,
        }
        try:
            _write_json(document)
        except Exception:  # noqa: BLE001 - trasporto fallito: nessun dettaglio stampato
            return _transport_failure()
    else:
        message = _HUMAN_MESSAGES.get(error.kind, "errore")
        line = f"Errore: {error.category} ({error.kind}): {message}"
        if error.reason_code is not None:
            line += f" [motivo: {error.reason_code}]"
        _write_stderr(line + "\n")
    return int(error.exit_code)


def _transport_failure() -> int:
    _write_stderr("Errore: internal (internal_error): errore interno\n")
    return int(ExitCode.INTERNAL)


def _emit_failure(error: CliError, command: str | None, json_output: bool) -> int:
    tracker = _OUTPUT.get()
    if tracker is not None and tracker.state is not _OutputState.NOT_STARTED:
        return _transport_failure()
    return _emit_error(error, command, json_output)


def main(argv: list[str] | None = None) -> int:
    """Esegue la CLI e restituisce il codice di uscita (0-7)."""
    token = _OUTPUT.set(_OutputTracker())
    try:
        return _run_cli(argv)
    finally:
        _OUTPUT.reset(token)


def _run_cli(argv: list[str] | None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    parser = _build_parser()
    try:
        args = parser.parse_args(arguments)
    except _UsageError:
        error = CliError(ExitCode.USAGE, "usage", "invalid_argument")
        return _emit_error(error, None, "--json" in arguments)
    except SystemExit as exit_request:
        # --help e --version terminano con SystemExit(0).
        return exit_request.code if isinstance(exit_request.code, int) else 0

    json_output = bool(getattr(args, "json", False))
    try:
        return int(_COMMANDS[args.command](args))
    except CliError as error:
        return _emit_failure(error, args.command, json_output)
    except Exception:  # noqa: BLE001 - errore imprevisto: nessun dettaglio stampato
        # Nessun dettaglio dell'eccezione viene stampato (F038 §11.9, Q7).
        error = CliError(ExitCode.INTERNAL, "internal", "internal_error")
        return _emit_failure(error, args.command, json_output)
