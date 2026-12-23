"""Comando ``monitor`` (E05): monitoraggio continuo a intervalli, senza hook.

- ``monitor run``     guarda git ogni ``monitoring.watch_interval`` secondi e tiene fresco
                      l'indice finché non viene interrotto (Ctrl-C);
- ``monitor once``    un solo giro: indice incrementale, record nello storico, stato;
- ``monitor status``  cosa ha visto il monitor l'ultima volta;
- ``monitor history`` storico delle analisi concluse, con filtri e pagine;
- ``monitor compare`` differenza dei conteggi fra due analisi;
- ``monitor purge``   ritenzione esplicita dello storico;
- ``monitor pr``      analisi del diff fra due ref (F026), solo locale e in sola lettura.

Nessun sottocomando fa commit, push, merge o commenti remoti.
"""

from __future__ import annotations

import argparse
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

ANALYSES_DB = "analyses.sqlite"
PR_CACHE = "pr-reports"


def add_parsers(subparsers: Any) -> None:
    monitor = subparsers.add_parser(
        "monitor",
        help="monitoraggio continuo: indice sempre fresco, storico delle analisi (E05)",
        description=(
            "Guarda la repository a intervalli (nessun hook), reindicizza dopo le "
            "modifiche e registra ogni analisi conclusa."
        ),
        epilog="Esempio: monthasdevmind monitor run --repository .",
    )
    actions = monitor.add_subparsers(dest="monitor_action", required=True)

    def common(parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--repository", default=None, metavar="ROOT")
        parser.add_argument("--state-dir", default=None, metavar="DIR")
        parser.add_argument("--json", action="store_true", help="output JSON")

    for name, text in (
        ("run", "ciclo continuo fino a Ctrl-C"),
        ("once", "un solo giro ed esce"),
    ):
        parser = actions.add_parser(name, help=text)
        common(parser)
        parser.add_argument("--model", default=None)
        parser.add_argument("--ollama-url", default=None)
        parser.add_argument("--no-embeddings", action="store_true")
        parser.add_argument("--no-ruff", action="store_true")
    common(actions.add_parser("status", help="ultimo stato scritto dal monitor"))

    history = actions.add_parser("history", help="storico delle analisi concluse")
    common(history)
    history.add_argument("--kind", default=None)
    history.add_argument("--status", default=None)
    history.add_argument(
        "--correlation", default=None, metavar="ID", help="analisi con questo id"
    )
    history.add_argument("--limit", type=int, default=20)
    history.add_argument("--cursor", default=None)

    compare = actions.add_parser("compare", help="confronta due analisi")
    common(compare)
    compare.add_argument("first")
    compare.add_argument("second")

    purge = actions.add_parser("purge", help="cancella i record oltre la ritenzione")
    common(purge)
    purge.add_argument("--older-than-days", type=int, required=True)
    purge.add_argument("--keep-last", type=int, default=100)

    pr = actions.add_parser("pr", help="analizza il diff fra due ref (F026)")
    common(pr)
    pr.add_argument("--base", required=True, metavar="REF")
    pr.add_argument("--head", default="HEAD", metavar="REF")
    pr.add_argument("--no-ruff", action="store_true")


# ── costruzione ──


def open_history(root: Path, state_dir: Path, cli):
    from monthasdevmind.cli_recommendations import project_id
    from monthasdevmind.monitoring.history import AnalysisHistory, AnalysisHistoryError

    try:
        return AnalysisHistory(
            state_dir / ANALYSES_DB, project_id=project_id(root), state_dir=state_dir
        )
    except AnalysisHistoryError as error:
        raise cli.CliError(
            cli.ExitCode.CONFIGURATION, "configuration", error.code
        ) from None


def _head(root: Path) -> str:
    from monthasdevmind.monitoring.git_watcher import GitUnavailableError, SubprocessGit

    try:
        return SubprocessGit(root).head()
    except GitUnavailableError:
        return ""


def index_job(args: argparse.Namespace, root: Path, state_dir: Path):
    """Job ``index``: lo stesso servizio del comando ``index``, niente logica duplicata."""
    from monthasdevmind import cli_local
    from monthasdevmind.knowledge.local_index import (
        EmbeddingsRequiredError,
        index_repository,
    )
    from monthasdevmind.monitoring.scheduler import JobOutcome

    def run(_cancel: threading.Event) -> JobOutcome:
        provider = None
        if not args.no_embeddings:
            provider = cli_local._provider(args, required=False)
        try:
            report = index_repository(
                root,
                state_dir,
                provider=provider,
                lexical_only=args.no_embeddings,
                chunk_size=getattr(args, "chunk_size", 1000),
                overlap=getattr(args, "overlap", 150),
            )
        except EmbeddingsRequiredError:
            return JobOutcome("failed", reason="ollama_unavailable")
        except (OSError, ValueError) as error:
            return JobOutcome("failed", reason=type(error).__name__.lower())
        return JobOutcome(
            "ok" if report.complete else "partial",
            counts={
                "indexed": report.indexed,
                "unchanged": report.unchanged,
                "removed": report.removed,
                "chunks": report.chunks,
                "failed": len(report.failed) + len(report.graph_failed),
            },
            snapshot=_head(root),
            reason="" if report.complete else "files_failed",
        )

    return run


def quality_job(args: argparse.Namespace, root: Path, state_dir: Path):
    from monthasdevmind.cli_intelligence import quality_report
    from monthasdevmind.monitoring.scheduler import JobOutcome

    def run(_cancel: threading.Event) -> JobOutcome:
        report = quality_report(root, state_dir, ruff=not args.no_ruff)
        counts = report.to_json()["counts"]
        return JobOutcome(
            "ok" if report.complete else "partial",
            counts={
                "findings": counts["total"],
                **{f"severity_{k}": v for k, v in counts["by_severity"].items()},
            },
            snapshot=_head(root),
            reason="" if report.complete else "tool_unavailable",
        )

    return run


def recommendations_job(args: argparse.Namespace, root: Path, state_dir: Path, cli):
    """Job ``recommendations``: genera e registra nello storico F030.

    Gli eventi scritti portano l'identificativo di correlazione del giro (lo apre il
    monitor), lo stesso del record F027: da un'analisi si risale alle raccomandazioni
    che ha toccato, e viceversa.
    """
    from monthasdevmind import cli_recommendations
    from monthasdevmind.monitoring.scheduler import JobOutcome

    def run(_cancel: threading.Event) -> JobOutcome:
        request = argparse.Namespace(
            no_ruff=args.no_ruff,
            target=[],
            agents=False,
            enable=False,
            app_config=args.app_config,
        )
        try:
            result = cli_recommendations.generate(request, root, state_dir, cli)
            summary = cli_recommendations.record(
                root, state_dir, cli, result, actor="monitor", origin="monitor"
            )
        except cli.CliError as error:
            return JobOutcome("failed", reason=str(error.reason_code or error.kind))
        return JobOutcome(
            "ok" if summary.complete else "partial",
            counts=cli_recommendations.summary_counts(summary),
            snapshot=_head(root),
            reason="" if summary.complete else "analysis_partial",
        )

    return run


def build_monitor(args: argparse.Namespace, root: Path, state_dir: Path, cli):
    from monthasdevmind.knowledge.policy import FileAccessPolicy, PolicyConfig
    from monthasdevmind.monitoring.git_watcher import (
        GitChangeWatcher,
        GitWatcherConfigError,
    )
    from monthasdevmind.monitoring.scheduler import SchedulerConfigError
    from monthasdevmind.monitoring.service import MonitorService, MonitorSettings

    config = args.app_config.monitoring
    policy = FileAccessPolicy(PolicyConfig(root=root))

    def excluded(relative: str) -> bool:
        # F004 decide dai metadati; un file cancellato non si può valutare e resta un evento
        target = root / relative
        if not target.exists():
            return False
        return not policy.evaluate_path(target).allowed

    try:
        watcher = GitChangeWatcher(
            root, is_excluded=excluded, debounce_seconds=config.debounce_seconds
        )
        return MonitorService(
            state_dir,
            watcher=watcher,
            history=open_history(root, state_dir, cli),
            jobs={
                "index": index_job(args, root, state_dir),
                "quality": quality_job(args, root, state_dir),
                "recommendations": recommendations_job(args, root, state_dir, cli),
            },
            settings=MonitorSettings(
                watch_interval=config.watch_interval,
                reindex_minutes=config.reindex_minutes,
                quality_daily_at=config.quality_daily_at,
                recommendations_daily_at=config.recommendations_daily_at,
                timezone=config.timezone,
                retention_days=config.retention_days,
            ),
        )
    except (GitWatcherConfigError, SchedulerConfigError) as error:
        raise cli.CliError(
            cli.ExitCode.CONFIGURATION, "configuration", error.code
        ) from None


# ── sottocomandi ──


def _run_loop(args, root: Path, state_dir: Path, cli) -> int:
    service = build_monitor(args, root, state_dir, cli)
    if args.monitor_action == "once":
        service.start()
        service.step()
        idle = service.wait_idle(timeout=3600)
        service.stop()
        state = service.state()
        if args.json:
            cli._write_json({"command": "monitor", "action": "once", **state})
        else:
            cli._write_text(_state_text(state))
        last = state["last_index"] or {}
        if not idle:
            return cli.ExitCode.TIMEOUT
        return cli.ExitCode.OK if last.get("status") == "ok" else cli.ExitCode.PARTIAL
    seconds = args.app_config.monitoring.watch_interval
    cli._write_text(
        f"Monitor attivo su {root.name}: controllo ogni {seconds} s (Ctrl-C per fermare)\n"
    )
    stop = threading.Event()
    try:
        service.run(stop)
    except KeyboardInterrupt:
        stop.set()
    return cli.ExitCode.OK


def _state_text(state: dict[str, Any]) -> str:
    last = state.get("last_index") or {}
    lines = [
        f"Ultimo controllo: {state['checked_at']} (ogni {state['interval_seconds']:g} s)",
        f"Watcher: {state['watcher']}"
        + (f" ({state['diagnostic']})" if state.get("diagnostic") else ""),
        "Indice: "
        + ("da aggiornare" if state["stale"] else "allineato alle modifiche viste"),
    ]
    if last:
        lines.append(
            f"Ultimo giro d'indice: {last['finished_at']} → {last['status']} ({last['trigger']})"
        )
    if state.get("running"):
        lines.append("In corso: " + ", ".join(state["running"]))
    if state.get("history_error"):
        lines.append(f"Storico non scritto: {state['history_error']}")
    return "\n".join(lines) + "\n"


def _status(args, root: Path, state_dir: Path, cli) -> int:
    from monthasdevmind.monitoring.service import read_state

    state = read_state(state_dir)
    if state is None:
        if args.json:
            cli._write_json({"command": "monitor", "action": "status", "monitor": None})
        else:
            cli._write_text("Il monitor non ha mai girato su questa repository.\n")
        return cli.ExitCode.PARTIAL
    if args.json:
        cli._write_json({"command": "monitor", "action": "status", "monitor": state})
    else:
        cli._write_text(_state_text(state))
    return cli.ExitCode.OK


def _history(args, root: Path, state_dir: Path, cli) -> int:
    from monthasdevmind.monitoring.history import AnalysisHistoryError, HistoryQuery

    history = open_history(root, state_dir, cli)
    try:
        records, cursor = history.query(
            HistoryQuery(
                kind=args.kind,
                status=args.status,
                correlation_id=args.correlation,
                limit=args.limit,
                cursor=args.cursor,
            )
        )
    except AnalysisHistoryError as error:
        raise cli.CliError(cli.ExitCode.USAGE, "usage", error.code) from None
    rows = [r.to_json(broken=history.broken_refs(r)) for r in records]
    if args.json:
        cli._write_json(
            {
                "command": "monitor",
                "action": "history",
                "runs": rows,
                "next_cursor": cursor,
                "series": history.series(),
            }
        )
        return cli.ExitCode.OK
    if not rows:
        cli._write_text("Nessuna analisi conclusa nello storico.\n")
        return cli.ExitCode.OK
    lines = []
    for row in rows:
        counts = " ".join(f"{k}={v}" for k, v in row["counts"].items())
        lines.append(
            f"{row['finished_at'][:19]}Z  {row['kind']:<13} {row['status']:<9} "
            f"{row['trigger']:<8} {row['duration_ms']:>7} ms  {row['run_id']}  {counts}"
        )
    if cursor:
        lines.append(f"… altre: --cursor '{cursor}'")
    cli._write_text("\n".join(lines) + "\n")
    return cli.ExitCode.OK


def _compare(args, root: Path, state_dir: Path, cli) -> int:
    from monthasdevmind.monitoring.history import AnalysisHistoryError

    try:
        document = open_history(root, state_dir, cli).compare(args.first, args.second)
    except AnalysisHistoryError as error:
        raise cli.CliError(cli.ExitCode.USAGE, "usage", error.code) from None
    if args.json:
        cli._write_json({"command": "monitor", "action": "compare", **document})
    else:
        lines = [f"{args.first} → {args.second}"]
        if not document["comparable"]:
            lines.append(
                "Attenzione: analisi di tipo diverso, confronto solo indicativo"
            )
        for name, value in document["counts"].items():
            delta = "n/d" if value["delta"] is None else f"{value['delta']:+d}"
            lines.append(f"  {name}: {value['first']} → {value['second']} ({delta})")
        cli._write_text("\n".join(lines) + "\n")
    return cli.ExitCode.OK


def _purge(args, root: Path, state_dir: Path, cli) -> int:
    if args.older_than_days < 1 or args.keep_last < 0:
        raise cli.CliError(cli.ExitCode.USAGE, "usage", "invalid_argument")
    removed = open_history(root, state_dir, cli).purge(
        before=datetime.now(UTC) - timedelta(days=args.older_than_days),
        keep_last=args.keep_last,
    )
    if args.json:
        cli._write_json({"command": "monitor", "action": "purge", "removed": removed})
    else:
        cli._write_text(f"Record cancellati: {removed}\n")
    return cli.ExitCode.OK


def _pr(args, root: Path, state_dir: Path, cli) -> int:
    import time

    from monthasdevmind.cli_intelligence import quality_report
    from monthasdevmind.intelligence.impact import ImpactAnalyzer, ImpactError
    from monthasdevmind.knowledge.local_index import StaleGraphError, load_code_graph
    from monthasdevmind.monitoring.history import AnalysisRunRecord
    from monthasdevmind.monitoring.pr_analysis import LocalGitScm, PullRequestAnalyzer

    scm = LocalGitScm(root)

    def quality(paths):
        report = quality_report(root, state_dir, ruff=not args.no_ruff)
        wanted = set(paths)
        notes = [f"{p.name}_{p.status}" for p in report.plugins if p.status != "ok"]
        return [f.to_json() for f in report.findings if f.file in wanted], notes

    graph_state: dict[str, Any] = {}

    def impact(path):
        if "graph" not in graph_state:
            try:
                graph_state["graph"] = ImpactAnalyzer(load_code_graph(root, state_dir))
            except FileNotFoundError:
                graph_state["graph"] = "graph_missing"
            except StaleGraphError:
                graph_state["graph"] = "graph_stale"
        analyzer = graph_state["graph"]
        if isinstance(analyzer, str):
            return [], [], [analyzer]
        try:
            report = analyzer.analyze([path])
        except ImpactError:
            return [], [], []
        items = [
            i.to_json() for i in (*report.confirmed_impacts, *report.potential_impacts)
        ]
        tests = [i.file for i in report.related_tests if i.file]
        return items, tests, ["impact_truncated"] if report.truncated else []

    analyzer = PullRequestAnalyzer(
        quality=quality,
        impact=impact,
        worktree_at=scm.worktree_at,
        cache_dir=state_dir / PR_CACHE,
    )
    started, clock = datetime.now(UTC), time.monotonic()
    report = analyzer.analyze_refs(scm, args.base, args.head)
    document = report.to_json()
    cached = (
        state_dir
        / PR_CACHE
        / (
            f"v{document['report_version']}-{report.base_sha[:16]}-{report.head_sha[:16]}.json"
        )
    )
    if not report.cached:
        open_history(root, state_dir, cli).append(
            AnalysisRunRecord(
                run_id=f"pr-{uuid.uuid4().hex[:12]}",
                kind="pull_request",
                trigger="manual",
                status=report.status,
                started_at=started,
                finished_at=datetime.now(UTC),
                duration_ms=int((time.monotonic() - clock) * 1000),
                snapshot=report.head_sha if len(report.head_sha) >= 40 else "",
                counts={k: v for k, v in report.summary.items() if isinstance(v, int)},
                artifact_refs=(f"{PR_CACHE}/{cached.name}",)
                if cached.is_file()
                else (),
                reason=",".join(report.incomplete_reasons),
            )
        )
    if args.json:
        cli._write_json({"command": "monitor", "action": "pr", **document})
    else:
        summary = report.summary
        lines = [
            f"Analisi {report.base_sha[:10]}..{report.head_sha[:10]}: {report.status}"
        ]
        if summary:
            lines.append(
                "File: {files}  +{additions} −{deletions}  finding: {findings} "
                "(nel diff: {findings_in_diff})  componenti toccati: "
                "{impacted_components}".format(**summary)
            )
        for finding in report.findings[:30]:
            where = "diff" if finding["in_diff"] else "file"
            lines.append(
                f"  [{finding['severity']}] {finding['file']}:{finding['line'] or '-'} "
                f"{finding['rule_id']} ({where}) {finding['message']}"
            )
        for path in report.missing_tests:
            lines.append(f"  senza test: {path}")
        if report.missing_docs:
            lines.append("  nessun documento toccato dalla modifica")
        for reason in report.incomplete_reasons:
            lines.append(f"  incompleto: {reason}")
        cli._write_text("\n".join(lines) + "\n")
    if report.status == "ok":
        return cli.ExitCode.OK
    if report.status == "partial":
        return cli.ExitCode.PARTIAL
    return cli.ExitCode.CONFIGURATION


def run_monitor(args: argparse.Namespace, root: Path, state_dir: Path, cli) -> int:
    action = args.monitor_action
    if action in ("run", "once"):
        return _run_loop(args, root, state_dir, cli)
    return {
        "status": _status,
        "history": _history,
        "compare": _compare,
        "purge": _purge,
        "pr": _pr,
    }[action](args, root, state_dir, cli)
