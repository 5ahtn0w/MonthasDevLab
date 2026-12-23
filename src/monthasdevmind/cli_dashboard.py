"""Comando ``dashboard`` (F041): interfaccia locale in sola lettura.

``monthasdevmind dashboard`` ascolta su 127.0.0.1 finché non viene interrotto;
``--snapshot`` stampa l'istantanea JSON ed esce, senza aprire nessuna porta. Il comando
non indicizza e non scrive: se un dato manca, la sua sezione risulta «non disponibile».
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any


def add_parsers(subparsers: Any) -> None:
    dash = subparsers.add_parser(
        "dashboard",
        help="dashboard locale in sola lettura (F041)",
        description=(
            "Mostra stato dell'indice, raccomandazioni, qualità ed errori. Solo lettura, "
            "solo su questa macchina (127.0.0.1)."
        ),
        epilog="Esempio: monthasdevmind dashboard --repository . --port 8741",
    )
    dash.add_argument("--repository", default=None, metavar="ROOT")
    dash.add_argument(
        "--state-dir", default=None, metavar="DIR", help="directory di stato"
    )
    dash.add_argument(
        "--port", type=int, default=None, help="porta locale (0 = libera)"
    )
    dash.add_argument("--no-ruff", action="store_true", help="qualità senza Ruff")
    dash.add_argument(
        "--snapshot", action="store_true", help="stampa l'istantanea JSON ed esce"
    )
    status = subparsers.add_parser(
        "status",
        help="stato dell'indice e della sua freschezza, in sola lettura (F038)",
        description=(
            "Dice se la repository è indicizzata, con quanti file e chunk, in che modo "
            "(lessicale o semantico) e se il monitor ne garantisce la freschezza. Non "
            "indicizza e non scrive. Exit 0 = indice presente e completo; 7 = indice "
            "assente, incompleto o non leggibile."
        ),
        epilog="Esempio: monthasdevmind status --repository . --json",
    )
    status.add_argument("--repository", default=None, metavar="ROOT")
    status.add_argument(
        "--state-dir", default=None, metavar="DIR", help="directory di stato"
    )
    status.add_argument("--json", action="store_true", help="output JSON")


def build_service(args: argparse.Namespace, root: Path, state_dir: Path):
    from monthasdevmind.cli_recommendations import project_id
    from monthasdevmind.dashboard.service import DashboardService, local_sources

    config = args.app_config
    sources = local_sources(
        root,
        state_dir,
        log_file=config.logging.file if config.logging.format == "json" else None,
        project_id=project_id(root),
        ruff=not args.no_ruff,
    )
    return DashboardService(
        root, sources, refresh_seconds=config.dashboard.refresh_seconds
    )


def run_dashboard(args: argparse.Namespace, root: Path, state_dir: Path, cli) -> int:
    from monthasdevmind.dashboard.server import (
        DashboardServerError,
        LocalDashboardServer,
    )

    service = build_service(args, root, state_dir)
    if args.snapshot:
        cli._write_json(service.snapshot().to_json())
        return cli.ExitCode.OK
    port = args.app_config.dashboard.port if args.port is None else args.port
    try:
        server = LocalDashboardServer(service, port=port)
        url = server.bind()
    except DashboardServerError as error:
        raise cli.CliError(
            cli.ExitCode.CONFIGURATION, "configuration", error.code
        ) from None
    cli._write_text(f"Dashboard in ascolto su {url} (Ctrl-C per fermare)\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return cli.ExitCode.OK


_STATUS_TEXT = {
    "ok": "Indice presente e completo.",
    "empty": "La repository non è indicizzata: lancia `monthasdevmind index`.",
    "partial": "Indice incompleto: rilancia `monthasdevmind index`.",
    "unavailable": "Indice non disponibile.",
    "error": "Indice non leggibile.",
}


def run_status(args: argparse.Namespace, root: Path, state_dir: Path, cli) -> int:
    """Comando ``status``: la stessa sezione di stato della dashboard, senza server."""
    args.no_ruff = True  # lo stato non lancia nessuno strumento
    section = build_service(args, root, state_dir).status()
    if args.json:
        cli._write_json({"command": "status", "schema_version": 1, **section.to_json()})
    else:
        lines = [_STATUS_TEXT[section.state]]
        data = section.data if isinstance(section.data, dict) else {}
        if data.get("indexed"):
            lines.append(
                f"  file {data['files']}, chunk {data['chunks']}, "
                f"vettori {data['vectors']}, modo {data['mode']}"
            )
        if section.diagnostics:
            lines.append("  note: " + ", ".join(section.diagnostics))
        cli._write_text("\n".join(lines) + "\n")
    return cli.ExitCode.OK if section.state == "ok" else cli.ExitCode.PARTIAL
