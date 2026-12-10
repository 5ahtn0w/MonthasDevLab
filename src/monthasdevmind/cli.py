"""Interfaccia a riga di comando di MonthasDevMind (F038, sottoinsieme Alpha 0.1).

In questa fase i comandi ``scan``, ``changes`` e ``chunk`` validano gli argomenti
ma non eseguono logica applicativa: rispondono con ``not_implemented`` e uscita
``internal`` (1). Nessun comando non implementato restituisce successo.
"""

import argparse
import json
import sys
from collections.abc import Callable
from enum import IntEnum
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, NoReturn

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
    candidate = Path.cwd() if value is None else Path(value)
    resolved, failure = _try_resolve_directory(candidate)
    if failure is not None:
        raise CliError(ExitCode.USAGE, "usage", failure)
    assert resolved is not None
    return resolved


def _not_implemented(command: str) -> NoReturn:
    raise CliError(ExitCode.INTERNAL, "internal", "not_implemented")


def _run_scan(args: argparse.Namespace) -> None:
    _resolve_repository(args.repository)
    _not_implemented("scan")


def _run_changes(args: argparse.Namespace) -> None:
    _resolve_repository(args.repository)
    _not_implemented("changes")


def _run_chunk(args: argparse.Namespace) -> None:
    _resolve_repository(args.repository)
    _not_implemented("chunk")


_COMMANDS: dict[str, Callable[[argparse.Namespace], None]] = {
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
        _COMMANDS[args.command](args)
    except CliError as error:
        return _emit_error(error, args.command, json_output)
    except Exception:  # noqa: BLE001 - errore imprevisto: nessun dettaglio stampato
        # Nessun dettaglio dell'eccezione viene stampato (F038 §11.9, Q7).
        error = CliError(ExitCode.INTERNAL, "internal", "internal_error")
        return _emit_error(error, args.command, json_output)
    return int(ExitCode.OK)
