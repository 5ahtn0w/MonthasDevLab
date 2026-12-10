"""Interfaccia a riga di comando di MonthasDevMind (F038, sottoinsieme Alpha 0.1).

In questa fase i comandi ``scan``, ``changes`` e ``chunk`` validano gli argomenti
ma non eseguono logica applicativa: rispondono con ``not_implemented`` e uscita
``internal`` (1). Nessun comando non implementato restituisce successo.
"""

import argparse
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from enum import IntEnum
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, NoReturn

from monthasdevmind.knowledge.policy import (
    ConfigurationError,
    FileAccessPolicy,
    PolicyConfig,
    ReasonCode,
)
from monthasdevmind.knowledge.scanner import RepositoryScanner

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
    "repository_not_found": "repository non trovato",
    "internal_error": "errore interno",
    "not_implemented": "comando non ancora implementato",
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


def _write_text(text: str) -> None:
    stream = sys.stdout
    encoding = stream.encoding or "utf-8"
    stream.write(text.encode(encoding, errors="backslashreplace").decode(encoding))


def _write_json(document: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(document, sort_keys=True, ensure_ascii=True) + "\n")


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


def _not_implemented(command: str) -> NoReturn:
    raise CliError(ExitCode.INTERNAL, "internal", "not_implemented")


def _run_changes(args: argparse.Namespace) -> int:
    _resolve_repository(args.repository)
    _not_implemented("changes")


def _run_chunk(args: argparse.Namespace) -> int:
    _resolve_repository(args.repository)
    _not_implemented("chunk")


_COMMANDS: dict[str, Callable[[argparse.Namespace], int]] = {
    "scan": _run_scan,
    "changes": _run_changes,
    "chunk": _run_chunk,
}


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
        sys.stdout.write(json.dumps(document, sort_keys=True, ensure_ascii=True) + "\n")
    else:
        message = _HUMAN_MESSAGES.get(error.kind, "errore")
        line = f"Errore: {error.category} ({error.kind}): {message}"
        if error.reason_code is not None:
            line += f" [motivo: {error.reason_code}]"
        sys.stderr.write(line + "\n")
    return int(error.exit_code)


def main(argv: list[str] | None = None) -> int:
    """Esegue la CLI e restituisce il codice di uscita (0-7)."""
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
        return _emit_error(error, args.command, json_output)
    except Exception:  # noqa: BLE001 - errore imprevisto: nessun dettaglio stampato
        # Nessun dettaglio dell'eccezione viene stampato (F038 §11.9, Q7).
        error = CliError(ExitCode.INTERNAL, "internal", "internal_error")
        return _emit_error(error, args.command, json_output)
