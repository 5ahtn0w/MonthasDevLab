"""Comandi ``config validate`` / ``config explain`` (F042) e applicazione della configurazione
agli argomenti di ``index``, ``search`` e ``impact``."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from monthasdevmind.config import ConfigError, ConfigurationManager

# flag della CLI → chiave di configurazione (solo i flag passati davvero sono override)
_FLAGS = {
    "state_dir": "repository.state_dir",
    "model": "knowledge.model",
    "ollama_url": "knowledge.ollama_url",
    "top_k": "knowledge.top_k",
}


def add_parsers(subparsers: Any) -> None:
    config = subparsers.add_parser(
        "config",
        help="valida o spiega la configurazione effettiva",
        description=(
            "Configurazione a strati (F042): default < file utente < file di progetto < "
            "ambiente MONTHASDEVMIND_* < CLI."
        ),
    )
    config.add_argument("action", choices=("validate", "explain"))
    config.add_argument("--repository", default=None, metavar="ROOT")
    config.add_argument("--json", action="store_true", help="output JSON")


def _cli_values(args: argparse.Namespace) -> dict[str, Any]:
    values = {key: getattr(args, flag, None) for flag, key in _FLAGS.items()}
    if getattr(args, "no_embeddings", False):
        values["knowledge.embeddings"] = False
    return values


def apply_config(
    args: argparse.Namespace,
    root: Path,
    cli,
    manager: ConfigurationManager | None = None,
):
    """Completa ``args`` con la configurazione effettiva; ConfigError → exit 4 config_invalid."""
    manager = manager or ConfigurationManager()
    try:
        config, _warnings = manager.load(root, _cli_values(args))
    except ConfigError:
        raise cli.CliError(
            cli.ExitCode.CONFIGURATION, "configuration", "config_invalid"
        ) from None
    knowledge = config.knowledge
    if hasattr(args, "model"):
        args.model = knowledge.model
        args.ollama_url = knowledge.ollama_url
    if hasattr(args, "top_k"):
        args.top_k = knowledge.top_k
    if hasattr(args, "no_embeddings"):
        args.no_embeddings = not knowledge.embeddings
    args.chunk_size, args.overlap = knowledge.chunk_size, knowledge.overlap
    args.ollama_threads = knowledge.ollama_threads
    if (
        config.repository.state_dir is not None
        and getattr(args, "state_dir", None) is None
    ):
        args.state_dir = str(config.repository.state_dir)
    args.app_config = config
    from monthasdevmind.observability import LoggingConfigurator

    LoggingConfigurator.from_config(config.logging).configure()
    return config


def run_config(
    args: argparse.Namespace,
    root: Path,
    cli,
    manager: ConfigurationManager | None = None,
) -> int:
    manager = manager or ConfigurationManager()
    try:
        config, diagnostics = manager.load(root)
    except ConfigError as error:
        document = {
            "command": "config",
            "schema_version": 1,
            "action": args.action,
            "valid": False,
            "diagnostics": [d.to_json() for d in error.diagnostics],
        }
        _emit(args, cli, document)
        return cli.ExitCode.CONFIGURATION
    document = {
        "command": "config",
        "schema_version": 1,
        "action": args.action,
        "valid": True,
        "diagnostics": [d.to_json() for d in diagnostics],
    }
    if args.action == "explain":
        document["values"] = config.explain()
    _emit(args, cli, document)
    return cli.ExitCode.OK


def _emit(args, cli, document: dict[str, Any]) -> None:
    if args.json:
        cli._write_json(document)
        return
    lines = ["Configurazione: " + ("valida" if document["valid"] else "non valida")]
    for d in document["diagnostics"]:
        where = f" riga {d['line']}" if d["line"] else ""
        key = f" {d['key']}" if d["key"] else ""
        lines.append(
            f"  {d['severity']}: {d['code']}{key} ({d['source']} {d['origin']}{where})"
        )
    for item in document.get("values", []):
        lines.append(f"  {item['key']} = {item['value']!r}  [{item['source']}]")
    cli._write_text("\n".join(lines) + "\n")
