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
