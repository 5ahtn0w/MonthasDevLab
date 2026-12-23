"""Comandi dell'intelligenza del codice (E03): `symbols` (F013) e `impact` (F016).

Separati da cli.py e cli_local.py; usano gli stessi codici di uscita e la stessa lettura
protetta (F003/F004): il codice analizzato è solo letto, mai importato o eseguito.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from monthasdevmind.intelligence.symbols import ExtractionStatus, extract_symbols
from monthasdevmind.knowledge.changes import normalize_relative_path
from monthasdevmind.knowledge.policy import (
    AccessDeniedError,
    ConfigurationError,
    FileAccessPolicy,
    PolicyConfig,
)
from monthasdevmind.knowledge.reader import ContentReader


def add_parsers(subparsers: Any) -> None:
    symbols = subparsers.add_parser(
        "symbols",
        help="elenca i simboli di un file (classi, funzioni, metodi)",
        description="Estrazione statica dei simboli (F013): il file non viene eseguito.",
        epilog="Esempio: monthasdevmind symbols src/pkg/mod.py --repository . --json",
    )
    symbols.add_argument("file", metavar="FILE")
    symbols.add_argument("--repository", default=None, metavar="ROOT")
    symbols.add_argument("--json", action="store_true", help="output JSON")
    add_impact_parser(subparsers)
    quality = subparsers.add_parser(
        "quality",
        aliases=["analyze"],  # il nome che la scheda F038 dà all'analisi
        help="qualità del codice: metriche AST, regole sul grafo, Ruff se installato",
        description=(
            "Analisi della qualità (F017). Exit 0 = analisi completa; 7 = uno strumento "
            "mancante o fallito (nessuna conclusione di assenza di problemi)."
        ),
    )
    quality.add_argument("--repository", default=None, metavar="ROOT")
    quality.add_argument(
        "--state-dir", default=None, metavar="DIR", help="directory di stato"
    )
    quality.add_argument("--no-ruff", action="store_true", help="non eseguire Ruff")
    quality.add_argument(
        "--max-findings", type=int, default=200, help="finding mostrati"
    )
    quality.add_argument("--json", action="store_true", help="output JSON")


def add_impact_parser(subparsers: Any) -> None:
    impact = subparsers.add_parser(
        "impact",
        help="chi dipende da un file, modulo o simbolo (impatto di una modifica)",
        description=(
            "Analisi d'impatto (F016) sul grafo creato da `index`: dipendenti confermati con "
            "il cammino di evidenza, inferenze potenziali, test e documenti correlati."
        ),
        epilog="Esempio: monthasdevmind impact normalize_relative_path --repository . --json",
    )
    impact.add_argument("targets", nargs="+", metavar="TARGET")
    impact.add_argument("--repository", default=None, metavar="ROOT")
    impact.add_argument(
        "--state-dir", default=None, metavar="DIR", help="directory di stato"
    )
    impact.add_argument("--depth", type=int, default=3)
    impact.add_argument("--max-nodes", type=int, default=500)
    impact.add_argument("--json", action="store_true", help="output JSON")


def run_impact(args: argparse.Namespace, root: Path, state_dir: Path, cli) -> int:
    from monthasdevmind.intelligence.impact import ImpactAnalyzer, ImpactError
    from monthasdevmind.knowledge.local_index import (
        StaleGraphError,
        load_code_graph,
        search_repository,
    )

    if not (1 <= args.depth <= 32 and 1 <= args.max_nodes <= 10_000):
        raise cli.CliError(cli.ExitCode.USAGE, "usage", "invalid_argument")
    try:
        graph = load_code_graph(root, state_dir)
    except FileNotFoundError:
        raise cli.CliError(
            cli.ExitCode.CONFIGURATION, "configuration", "index_missing"
        ) from None
    except StaleGraphError:
        raise cli.CliError(
            cli.ExitCode.SOURCE_CHANGED, "source_changed", "graph_stale"
        ) from None

    def search(name: str):
        return search_repository(root, state_dir, name, mode="lexical", top_k=20)[1]

    try:
        report = ImpactAnalyzer(graph, search=search).analyze(
            args.targets, max_depth=args.depth, max_nodes=args.max_nodes
        )
    except ImpactError as error:
        document = {
            "command": "impact",
            "schema_version": 1,
            "error": {
                "category": "usage",
                "kind": error.code,
                "reason_code": None,
                "candidates": list(error.candidates),
            },
        }
        if args.json:
            cli._write_json(document)
        else:
            lines = [f"Errore: {error.code}"]
            lines += [f"  candidato: {c}" for c in error.candidates]
            cli._write_text("\n".join(lines) + "\n")
        return cli.ExitCode.USAGE
    if args.json:
        cli._write_json({"command": "impact", **report.to_json()})
    else:
        cli._write_text(_impact_text(report))
    return cli.ExitCode.OK


def quality_report(root: Path, state_dir: Path, *, ruff: bool):
    """Report F017 sui file ammessi da F004: AST, regole sul grafo e Ruff se richiesto."""
    from monthasdevmind.intelligence.quality import (
        AstMetricsPlugin,
        CodeQualityAnalyzer,
        GraphRulesPlugin,
        RuffPlugin,
    )
    from monthasdevmind.knowledge.local_index import load_code_graph
    from monthasdevmind.knowledge.scanner import RepositoryScanner

    policy = FileAccessPolicy(PolicyConfig(root=root))
    reader = ContentReader(policy)
    files = [
        item.relative_path.as_posix()
        for item in RepositoryScanner(
            repository_path=str(root), policy=policy
        ).scan_with_metadata()
    ]
    plugins = [
        AstMetricsPlugin(lambda rel: reader.read(root / rel)),
        GraphRulesPlugin(
            lambda: load_code_graph(root, state_dir),
            lambda rel: reader.read(root / rel),
        ),
    ]
    if ruff:
        plugins.append(RuffPlugin())
    return CodeQualityAnalyzer(plugins).analyze(root, files)


def run_quality(args: argparse.Namespace, root: Path, state_dir: Path, cli) -> int:
    if not 1 <= args.max_findings <= 10_000:
        raise cli.CliError(cli.ExitCode.USAGE, "usage", "invalid_argument")
    report = quality_report(root, state_dir, ruff=not args.no_ruff)
    document = {"command": "quality", **report.to_json()}
    shown = document["findings"][: args.max_findings]
    document["findings_truncated"] = len(document["findings"]) > len(shown)
    document["findings"] = shown
    if args.json:
        cli._write_json(document)
    else:
        lines = [
            "Qualità del codice: "
            + ("completa" if document["complete"] else "parziale"),
            "Finding: {total}  per severità: {by_severity}  doppioni uniti: {deduplicated}".format(
                **document["counts"]
            ),
        ]
        for tool in document["tools"]:
            reason = f" ({tool['reason']})" if tool["reason"] else ""
            lines.append(
                f"  strumento {tool['name']}: {tool['status']}{reason}, {tool['findings']} finding"
            )
        for f in shown:
            lines.append(
                f"  [{f['severity']}] {f['file']}:{f['line']} {f['rule_id']} {f['message']} ({f['evidence']})"
            )
        if document["findings_truncated"]:
            lines.append(
                f"  … altri {document['counts']['total'] - len(shown)} (usa --max-findings)"
            )
        cli._write_text("\n".join(lines) + "\n")
    return cli.ExitCode.OK if report.complete else cli.ExitCode.PARTIAL


def _impact_text(report) -> str:
    lines = ["Bersagli: " + ", ".join(report.targets)]

    def section(title, items):
        lines.append(f"{title}: {len(items)}")
        for item in items[:50]:
            where = f"  ({item.file}:{item.line})" if item.file and item.line else ""
            lines.append(f"  [{item.depth}] {item.label}{where}")

    section("Dipendenti confermati", report.confirmed_impacts)
    section("Dipendenti potenziali", report.potential_impacts)
    section("Test correlati", report.related_tests)
    section("Documenti correlati", report.documentation)
    for risk in report.risks:
        lines.append(f"Rischio: {risk}")
    for item in report.recommendations:
        lines.append(f"Consiglio: {item}")
    if report.unavailable:
        lines.append("Non disponibile: " + ", ".join(report.unavailable))
    if report.truncated:
        lines.append("Risultato troncato ai limiti.")
    return "\n".join(lines) + "\n"


def run_symbols(args: argparse.Namespace, root: Path, cli) -> int:
    if not args.file:
        raise cli.CliError(cli.ExitCode.USAGE, "usage", "invalid_argument")
    try:
        target = Path(args.file)
        relative = normalize_relative_path(
            target.resolve().relative_to(root) if target.is_absolute() else target
        )
    except ValueError:
        raise cli.CliError(cli.ExitCode.USAGE, "usage", "path_outside_root") from None
    try:
        policy = FileAccessPolicy(PolicyConfig(root=root))
        text = ContentReader(policy).read(root / relative)
    except AccessDeniedError as error:
        raise cli.CliError(
            cli.ExitCode.POLICY_DENIED,
            "policy_denied",
            "access_denied",
            str(error.decision.reason_code),
        ) from None
    except ConfigurationError:
        raise cli.CliError(
            cli.ExitCode.CONFIGURATION, "configuration", "configuration_error"
        ) from None
    except (OSError, UnicodeDecodeError):
        raise cli.CliError(cli.ExitCode.USAGE, "usage", "file_unreadable") from None
    result = extract_symbols(text, relative)
    document = {
        "command": "symbols",
        "schema_version": 1,
        "file": result.file,
        "language": result.language,
        "status": str(result.status),
        "diagnostic": (
            {
                "code": result.diagnostic.code,
                "line": result.diagnostic.line,
                "column": result.diagnostic.column,
            }
            if result.diagnostic
            else None
        ),
        "symbols": [record.to_json() for record in result.symbols],
    }
    if args.json:
        cli._write_json(document)
    else:
        lines = [
            f"File: {result.file}  Stato: {result.status}  Simboli: {len(result.symbols)}"
        ]
        if result.diagnostic:
            lines.append(
                f"Errore: {result.diagnostic.code} riga {result.diagnostic.line} "
                f"colonna {result.diagnostic.column}"
            )
        for record in result.symbols:
            lines.append(
                f"  {record.start_line}-{record.end_line}  {record.kind:<14} "
                f"{record.qualified_name}{record.signature or ''}"
            )
        cli._write_text("\n".join(lines) + "\n")
    if result.status is ExtractionStatus.SYNTAX_ERROR:
        return cli.ExitCode.CHUNKING
    if result.status is ExtractionStatus.UNSUPPORTED:
        return cli.ExitCode.PARTIAL
    return cli.ExitCode.OK
