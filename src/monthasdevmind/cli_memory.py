"""Comando ``memory`` (F022): la memoria operativa del progetto, dal terminale.

Chi sta al terminale è l'unico che scrive: gli agenti restano in sola lettura (F023 nega
``write_memory``) e leggono le note di progetto e le preferenze approvate attraverso lo
strumento ``memory``. Le note di sessione non escono dalla sessione che le ha scritte.

``add`` · ``list`` · ``show`` · ``delete`` · ``purge`` (toglie le scadute). Il file sta
nella directory di stato, fuori dal repository, leggibile solo dal proprietario.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

SESSION_DEFAULT = "cli"


def add_parsers(subparsers: Any) -> None:
    memory = subparsers.add_parser(
        "memory",
        help="memoria del progetto: note con origine e scadenza, lette dagli agenti",
        description=(
            "Note brevi sul progetto (F022). Ogni nota ha origine, data e, se serve, "
            "scadenza; gli agenti le leggono, non le scrivono."
        ),
        epilog=(
            "Esempio: monthasdevmind memory add --summary 'parser.py è generato: "
            "non rifattorizzare' --evidence file:src/parser.py --ttl-days 90"
        ),
    )
    actions = memory.add_subparsers(dest="memory_action", required=True)

    def common(parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--repository", default=None, metavar="ROOT")
        parser.add_argument("--state-dir", default=None, metavar="DIR")
        parser.add_argument(
            "--session",
            default=SESSION_DEFAULT,
            metavar="ID",
            help="sessione delle note con scope session",
        )
        parser.add_argument("--json", action="store_true", help="output JSON")

    add = actions.add_parser("add", help="scrive una nota")
    common(add)
    add.add_argument("--summary", required=True, help="al massimo 2000 caratteri")
    add.add_argument(
        "--scope", default="project", choices=("session", "project", "preference")
    )
    add.add_argument("--agent", default="user", help="etichetta di chi scrive")
    add.add_argument("--provenance", default="cli", help="da dove viene la nota")
    add.add_argument(
        "--evidence", action="append", default=[], metavar="REF", help="ripetibile"
    )
    add.add_argument("--tag", action="append", default=[], help="ripetibile")
    add.add_argument("--ttl-days", type=int, default=None, help="scadenza in giorni")
    add.add_argument(
        "--approved-by", default=None, help="obbligatorio per lo scope preference"
    )

    listing = actions.add_parser("list", help="cerca fra le note")
    common(listing)
    listing.add_argument("--text", default="", help="tutte le parole nel riassunto")
    listing.add_argument("--tag", action="append", default=[], help="ripetibile")
    listing.add_argument("--agent", default=None)
    listing.add_argument(
        "--scope",
        action="append",
        default=None,
        choices=("session", "project", "preference"),
    )
    listing.add_argument("--limit", type=int, default=20)

    for name, text in (("show", "una nota per id"), ("delete", "cancella una nota")):
        one = actions.add_parser(name, help=text)
        common(one)
        one.add_argument("id")
    common(actions.add_parser("purge", help="toglie le note scadute"))


def open_store(root: Path, state_dir: Path, session: str):
    """Memoria del progetto ``root``; i riferimenti ``file:`` passano dalla policy F004."""
    from monthasdevmind.agents.memory import (
        MEMORY_FILE,
        SQLiteAgentMemory,
        policy_path_check,
    )
    from monthasdevmind.cli_recommendations import project_id
    from monthasdevmind.knowledge.policy import FileAccessPolicy, PolicyConfig

    return SQLiteAgentMemory(
        state_dir / MEMORY_FILE,
        project_id=project_id(root),
        session_id=session,
        path_allowed=policy_path_check(root, FileAccessPolicy(PolicyConfig(root=root))),
    )


def run_memory(args: argparse.Namespace, root: Path, state_dir: Path, cli) -> int:
    from monthasdevmind.agents.memory import (
        MemoryError as StoreError,
    )
    from monthasdevmind.agents.memory import (
        MemoryQuery,
        MemoryRecord,
        MemoryScope,
        MemoryUnavailableError,
    )

    action = args.memory_action
    base = {"command": "memory", "action": action}
    try:
        store = open_store(root, state_dir, args.session)
        if action == "add":
            if args.ttl_days is not None and not 1 <= args.ttl_days <= 3650:
                raise StoreError("invalid_ttl")
            result = store.append(
                MemoryRecord(
                    agent_id=args.agent,
                    scope=MemoryScope(args.scope),
                    summary=args.summary,
                    provenance=args.provenance,
                    evidence_refs=tuple(args.evidence),
                    tags=tuple(args.tag),
                    ttl_seconds=args.ttl_days * 86400 if args.ttl_days else None,
                    approved_by=args.approved_by,
                )
            )
            record = store.get(result.id)
            document = {
                **base,
                "deduplicated": result.deduplicated,
                "record": record.to_json() if record else None,
            }
            text = (
                f"{'Già presente' if result.deduplicated else 'Scritta'}: {result.id}\n"
            )
        elif action == "list":
            records = store.query(
                MemoryQuery(
                    text=args.text,
                    tags=tuple(args.tag),
                    agent_id=args.agent,
                    scopes=tuple(MemoryScope(s) for s in args.scope)
                    if args.scope
                    else tuple(MemoryScope),
                    limit=args.limit,
                )
            )
            document = {**base, "records": [r.to_json() for r in records]}
            text = "".join(_line(r) for r in document["records"]) or (
                "Nessuna nota corrisponde.\n"
            )
        elif action == "purge":
            removed = store.purge_expired()
            document = {**base, "removed": removed}
            text = f"Note scadute tolte: {removed}\n"
        else:
            record = store.get(args.id)
            if record is None:
                raise cli.CliError(cli.ExitCode.USAGE, "usage", "memory_not_found")
            document = {**base, "record": record.to_json()}
            text = _line(document["record"])
            if action == "delete":
                document["deleted"] = store.delete(args.id)
                text = f"Cancellata: {args.id}\n"
    except MemoryUnavailableError as error:
        raise cli.CliError(
            cli.ExitCode.CONFIGURATION, "configuration", error.code
        ) from None
    except StoreError as error:
        raise cli.CliError(cli.ExitCode.USAGE, "usage", error.code) from None
    if args.json:
        cli._write_json(document)
    else:
        cli._write_text(text)
    return cli.ExitCode.OK


def _line(record: dict[str, Any]) -> str:
    expires = record["expires_at"][:10] if record["expires_at"] else "mai"
    refs = " ".join(record["evidence_refs"])
    return (
        f"{record['id']}  {record['scope']:<10} {record['created_at'][:10]} "
        f"scade {expires}  da {record['agent_id']} ({record['provenance']})\n"
        f"    {record['summary']}{'  [' + refs + ']' if refs else ''}\n"
    )
