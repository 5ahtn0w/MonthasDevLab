"""Comando ``recommendations`` (E06): generazione F028 sopra qualità, impatto e agenti.

Separato da cli.py (lì solo gli agganci). Il codice analizzato è solo letto (F003/F004):
nessuna azione nasce da una raccomandazione. Exit 0 = analisi completa; 7 = qualche
ingresso parziale (strumento mancante, ricerca indisponibile, agenti incompleti); 4 = indice
assente; 9 = indice superato dalla repository.
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
from typing import Any

ACTIONS = (
    "generate",
    "score",
    "record",
    "list",
    "show",
    "transition",
    "trend",
    "feedback",
    "feedback-summary",
    "feedback-export",
    "feedback-proposals",
)
_FEEDBACK = ("feedback", "feedback-summary", "feedback-export", "feedback-proposals")
_ANALYSE = ("generate", "score", "record")


def add_parsers(subparsers: Any) -> None:
    rec = subparsers.add_parser(
        "recommendations",
        help="raccomandazioni: genera (F028), punteggio (F029), storico (F030), feedback (F031)",
        description=(
            "Raccomandazioni azionabili da qualità (F017), impatto (F016) e agenti (F020). "
            "Exit 0 = completa; 7 = parziale (nessuna conclusione di assenza di problemi)."
        ),
        epilog="Esempio: monthasdevmind recommendations generate --repository . --json",
    )
    rec.add_argument("action", choices=ACTIONS)
    rec.add_argument("--repository", default=None, metavar="ROOT")
    rec.add_argument(
        "--state-dir", default=None, metavar="DIR", help="directory di stato"
    )
    rec.add_argument(
        "--target", action="append", default=[], help="bersaglio d'impatto (ripetibile)"
    )
    rec.add_argument("--no-ruff", action="store_true", help="qualità senza Ruff")
    rec.add_argument(
        "--agents",
        action="store_true",
        help="aggiungi le affermazioni degli agenti (F020)",
    )
    rec.add_argument(
        "--enable", action="store_true", help="abilita gli agenti per questa esecuzione"
    )
    rec.add_argument(
        "--profile",
        default="default",
        choices=("default", "risk_first", "quick_wins"),
        help="profilo di punteggio (F029), non cambia le raccomandazioni",
    )
    rec.add_argument("--max", type=int, default=50, help="raccomandazioni mostrate")
    rec.add_argument("--id", default=None, help="flusso dello storico (rh-…)")
    rec.add_argument(
        "--event",
        default=None,
        choices=("accepted", "rejected", "implemented", "dismissed", "superseded"),
        help="transizione da registrare (transition)",
    )
    rec.add_argument("--expected-version", type=int, default=None)
    rec.add_argument("--superseded-by", default=None, metavar="ID")
    rec.add_argument("--actor", default="local", help="etichetta di chi agisce")
    rec.add_argument("--status", default=None, help="filtro di list")
    rec.add_argument("--category", default=None, help="filtro di list")
    rec.add_argument("--rule", default=None, help="filtro di list")
    rec.add_argument(
        "--correlation",
        default=None,
        metavar="ID",
        help="filtro di list: flussi toccati dall'analisi con questo id (F027)",
    )
    rec.add_argument("--offset", type=int, default=0)
    rec.add_argument("--useful", choices=("yes", "no"), default=None, help="feedback")
    rec.add_argument(
        "--reason",
        default=None,
        choices=(
            "accurate",
            "inaccurate",
            "duplicate",
            "not_actionable",
            "already_known",
            "other",
        ),
    )
    rec.add_argument("--rating", type=int, default=None, help="voto 1-5 facoltativo")
    rec.add_argument("--comment", default=None, help="al massimo 500 caratteri")
    rec.add_argument(
        "--identity",
        default="pseudonymous",
        choices=("pseudonymous", "anonymous", "plain"),
        help="come salvare l'attore del feedback",
    )
    rec.add_argument("--by", default="category", choices=("category", "rule"))
    rec.add_argument("--since", default=None, help="inizio periodo ISO-8601 UTC")
    rec.add_argument(
        "--until", default=None, help="fine periodo ISO-8601 UTC (esclusa)"
    )
    rec.add_argument(
        "--output", default=None, metavar="FILE", help="file nuovo da esportare"
    )
    rec.add_argument("--format", default="json", choices=("json", "csv"))
    rec.add_argument("--include-comments", action="store_true")
    rec.add_argument("--min-samples", type=int, default=5)
    rec.add_argument("--json", action="store_true", help="output JSON")


def _symbol_at(root: Path):
    """Simbolo più interno (funzione, metodo, classe) che contiene la riga, relativo al modulo."""
    from monthasdevmind.intelligence.symbols import (
        SymbolKind,
        extract_symbols,
        python_module_name,
    )
    from monthasdevmind.knowledge.policy import (
        AccessDeniedError,
        FileAccessPolicy,
        PolicyConfig,
    )
    from monthasdevmind.knowledge.reader import ContentReader

    reader = ContentReader(FileAccessPolicy(PolicyConfig(root=root)))
    cache: dict[str, tuple] = {}

    def at(file: str, line: int) -> str | None:
        if file not in cache:
            try:
                cache[file] = extract_symbols(reader.read(root / file), file).symbols
            except (AccessDeniedError, OSError, UnicodeDecodeError, ValueError):
                cache[file] = ()
        # il modulo contiene ogni riga: tenerlo vinceva il pari merito con una funzione
        # alla riga 1 («m.py::m»); una riga solo di modulo resta senza simbolo
        inside = [
            s
            for s in cache[file]
            if s.kind is not SymbolKind.MODULE and s.start_line <= line <= s.end_line
        ]
        if not inside:
            return None
        name = max(inside, key=lambda s: (s.start_line, -s.end_line)).qualified_name
        # il file è già nel bersaglio: resta il nome dentro il modulo (Classe.metodo)
        return name.removeprefix(python_module_name(file) + ".")

    return at


def generate(args: argparse.Namespace, root: Path, state_dir: Path, cli):
    """Esegue gli analizzatori in sola lettura e restituisce il GenerationResult F028."""
    from monthasdevmind import cli_intelligence
    from monthasdevmind.intelligence.impact import ImpactAnalyzer, ImpactError
    from monthasdevmind.knowledge.local_index import (
        StaleGraphError,
        load_code_graph,
        search_repository,
    )
    from monthasdevmind.recommendations.generator import (
        GenerationInput,
        RecommendationGenerator,
        claims_from_orchestration,
        dependents_from_graph,
    )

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
    quality = cli_intelligence.quality_report(root, state_dir, ruff=not args.no_ruff)

    def search(name: str):
        return search_repository(root, state_dir, name, mode="lexical", top_k=20)[1]

    impacts = []
    for target in args.target:
        try:
            impacts.append(ImpactAnalyzer(graph, search=search).analyze([target]))
        except ImpactError as error:
            raise cli.CliError(cli.ExitCode.USAGE, "usage", error.code) from None
    claims: list = []
    claims_complete = True
    if args.agents:
        from monthasdevmind import cli_agents

        config = args.app_config
        if not (config.agents.enabled or args.enable):
            raise cli.CliError(cli.ExitCode.USAGE, "usage", "agents_disabled")
        _, orchestrator = cli_agents.build(root, state_dir, config)
        plan = orchestrator.plan(
            "raccomandazioni: analisi in sola lettura",
            target=args.target[0] if args.target else None,
        )
        claims, claims_complete = claims_from_orchestration(
            asyncio.run(orchestrator.run(plan))
        )
    return RecommendationGenerator(symbol_at=_symbol_at(root)).generate(
        GenerationInput(
            graph.snapshot_id,
            quality=quality,
            impacts=impacts,
            claims=claims,
            claims_complete=claims_complete,
            dependents=dependents_from_graph(graph),
            target_aliases={
                t: ",".join(r.targets)
                for t, r in zip(args.target, impacts, strict=True)
            },
        )
    )


def run_recommendations(
    args: argparse.Namespace, root: Path, state_dir: Path, cli
) -> int:
    if not 1 <= args.max <= 10_000:
        raise cli.CliError(cli.ExitCode.USAGE, "usage", "invalid_argument")
    if args.action in _FEEDBACK:
        return _feedback_action(args, root, state_dir, cli)
    if args.action not in _ANALYSE:
        return _history_action(args, root, state_dir, cli)
    result = generate(args, root, state_dir, cli)
    code = cli.ExitCode.OK if result.complete else cli.ExitCode.PARTIAL
    if args.action == "record":
        return _record(args, root, state_dir, cli, result, code)
    if args.action == "score":
        return _score(args, cli, result, code)
    document = {"command": "recommendations", "action": "generate", **result.to_json()}
    shown = document["recommendations"][: args.max]
    document["recommendations_truncated"] = len(document["recommendations"]) > len(
        shown
    )
    document["recommendations"] = shown
    _emit(args, cli, document, _generate_text(document))
    return code


def _score(args, cli, result, code) -> int:
    from monthasdevmind.recommendations.scoring import (
        PROFILES,
        RecommendationScorer,
        scored_document,
    )

    policy = PROFILES[args.profile]
    scored = RecommendationScorer(policy).rank(result.recommendations)
    document = {
        "command": "recommendations",
        "action": "score",
        "snapshot_id": result.snapshot_id,
        "complete": result.complete,
        "diagnostics": [d.to_json() for d in result.diagnostics],
        **scored_document(scored, policy),
        "total": len(scored),
    }
    document["ranked"] = document["ranked"][: args.max]
    titles = {s.recommendation.id: s.recommendation.title for s in scored}
    for item in document["ranked"]:
        item["title"] = titles[item["id"]]
    document["ranked_truncated"] = len(scored) > len(document["ranked"])
    head = (
        f"Classifica {policy.profile} ({policy.version}): {len(scored)} raccomandazioni, "
        f"analisi {'completa' if result.complete else 'PARZIALE'}"
    )
    lines = [head, f"  per priorità: {document['by_priority']}"]
    for item in document["ranked"]:
        lines.append(
            f"  {item['rank']:>3}. {item['score']:6.2f} {item['priority']} "
            f"[{item['severity']}] {item['id']} {item['title']}"
        )
        lines.append(f"       {item['rank_reason']}")
    _emit(args, cli, document, "\n".join(lines) + "\n")
    return code


def project_id(root: Path) -> str:
    """Identità del progetto nello storico: impronta della radice, mai il percorso in chiaro."""
    import hashlib

    return "repo-" + hashlib.sha256(str(root.resolve()).encode()).hexdigest()[:12]


def _repository(root: Path, state_dir: Path, cli):
    from monthasdevmind.recommendations.history import (
        HistoryError,
        RecommendationRepository,
    )

    try:
        return RecommendationRepository(
            state_dir / "recommendations.sqlite", project_id=project_id(root)
        )
    except HistoryError as error:
        raise cli.CliError(
            cli.ExitCode.CONFIGURATION, "configuration", error.code
        ) from None


def record(root, state_dir, cli, result, *, actor: str, origin: str):
    """Registra un risultato F028 nello storico; la correlazione è quella in corso."""
    from monthasdevmind.recommendations.history import HistoryError

    repo = _repository(root, state_dir, cli)
    try:
        return repo.record_snapshot(result, actor=actor, origin=origin)
    except HistoryError as error:
        raise cli.CliError(cli.ExitCode.USAGE, "usage", error.code) from None


def summary_counts(summary) -> dict[str, int]:
    return {k: v for k, v in summary.to_json()["counts"].items() if v}


def _analysis_runs(root, state_dir, cli, correlation: str | None) -> list[dict]:
    """Analisi (F027) con questo identificativo; vuoto se non ce ne sono o non si legge."""
    from monthasdevmind import cli_monitor
    from monthasdevmind.monitoring.history import AnalysisHistoryError, HistoryQuery

    if not correlation or not (state_dir / cli_monitor.ANALYSES_DB).is_file():
        return []
    try:
        runs, _ = cli_monitor.open_history(root, state_dir, cli).query(
            HistoryQuery(correlation_id=correlation, limit=10)
        )
    except (AnalysisHistoryError, cli.CliError):
        return []
    keys = ("run_id", "kind", "trigger", "status", "finished_at")
    return [{k: r.to_json()[k] for k in keys} for r in runs]


def _record(args, root, state_dir, cli, result, code) -> int:
    import time
    import uuid
    from datetime import UTC, datetime

    from monthasdevmind import cli_monitor
    from monthasdevmind.monitoring.history import (
        AnalysisHistoryError,
        AnalysisRunRecord,
    )
    from monthasdevmind.observability import CorrelationContext

    started, clock = datetime.now(UTC), time.monotonic()
    summary = record(
        root, state_dir, cli, result, actor=args.actor, origin="cli-record"
    )
    correlation = CorrelationContext.current() or ""
    document = {
        "command": "recommendations",
        "action": "record",
        **summary.to_json(),
        "correlation_id": correlation or None,
        "analysis_run": None,
    }
    # la registrazione a mano è un'analisi conclusa come le altre: entra nello storico
    # F027 con la stessa correlazione degli eventi appena scritti. Se quello storico non
    # scrive, la registrazione resta valida e il documento lo dice.
    try:
        run = AnalysisRunRecord(
            run_id=f"recommendations-{uuid.uuid4().hex[:12]}",
            kind="recommendations",
            trigger="manual",
            status="ok" if summary.complete else "partial",
            started_at=started,
            finished_at=datetime.now(UTC),
            duration_ms=int((time.monotonic() - clock) * 1000),
            snapshot=cli_monitor._head(root),
            counts=summary_counts(summary),
            reason="" if summary.complete else "analysis_partial",
            correlation_id=correlation,
        )
        cli_monitor.open_history(root, state_dir, cli).append(run)
        document["analysis_run"] = run.run_id
    except AnalysisHistoryError as error:
        document["analysis_history_error"] = error.code
    except cli.CliError as error:
        document["analysis_history_error"] = str(error.reason_code)
    counts = document["counts"]
    text = (
        f"Storico aggiornato (snapshot {summary.snapshot_id[:12]}, analisi "
        f"{'completa' if summary.complete else 'PARZIALE'}): {counts}\n"
        "Le raccomandazioni assenti dallo snapshot non sono chiuse da sole.\n"
    )
    if summary.reopened:
        text += (
            f"Accettate tornate aperte perché il contenuto è cambiato: "
            f"{', '.join(summary.reopened)}. Vanno decise di nuovo.\n"
        )
    if summary.skipped:
        text += (
            "NON registrate: "
            + ", ".join(f"{i} ({reason})" for i, reason in summary.skipped)
            + "\n"
        )
    _emit(args, cli, document, text)
    return code


def _history_action(args, root, state_dir, cli) -> int:
    from monthasdevmind.recommendations.generator import plain
    from monthasdevmind.recommendations.history import (
        HistoryError,
        RecommendationQuery,
    )

    repo = _repository(root, state_dir, cli)
    base = {"command": "recommendations", "action": args.action}
    try:
        if args.action == "trend":
            document = {**base, **repo.trend()}
            text = f"Storico: {document['total']} flussi, per stato {document['by_status']}, regressioni {document['regressions']}\n"
        elif args.action == "list":
            page = repo.query(
                RecommendationQuery(
                    status=args.status,
                    category=args.category,
                    rule_id=args.rule,
                    correlation_id=args.correlation,
                    limit=min(args.max, 500),
                    offset=args.offset,
                )
            )
            document = {**base, **page.to_json()}
            if args.correlation:
                document["analysis_runs"] = _analysis_runs(
                    root, state_dir, cli, args.correlation
                )
            for item in document["items"]:
                item.pop("recommendation")
            lines = [
                f"Flussi: {page.total} (da {page.offset}, prossimo {page.next_offset})"
            ]
            lines += [
                f"  {v['stream_id']} v{v['version']} {v['status']:<11} [{v['severity']}] {plain(v['title'])}"
                for v in document["items"]
            ]
            text = "\n".join(lines) + "\n"
        else:
            if not args.id:
                raise cli.CliError(cli.ExitCode.USAGE, "usage", "id_required")
            if args.action == "transition":
                if args.event is None or args.expected_version is None:
                    raise cli.CliError(
                        cli.ExitCode.USAGE,
                        "usage",
                        "event_and_expected_version_required",
                    )
                payload = (
                    {"superseded_by": args.superseded_by}
                    if args.superseded_by
                    else None
                )
                repo.append(
                    args.id,
                    args.event,
                    expected_version=args.expected_version,
                    actor=args.actor,
                    origin="cli",
                    payload=payload,
                )
            view = repo.get(args.id)
            document = {
                **base,
                **view.to_json(),
                "events": [e.to_json() for e in repo.events(args.id)],
            }
            ids = sorted({e["correlation_id"] for e in document["events"]} - {None})
            # per ogni evento nato da un'analisi registrata: quale analisi
            document["analysis_runs"] = {
                cid: runs
                for cid in ids
                if (runs := _analysis_runs(root, state_dir, cli, cid))
            }
            for event in document["events"]:
                event["payload"] = sorted(event["payload"])  # solo le chiavi
            text = (
                f"{view.stream_id} v{view.version} {view.status}: {plain(view.recommendation.title)}\n"
                + "".join(
                    f"  {e['version']}. {e['type']} da {e['actor']} ({e['origin']}) {e['occurred_at']}\n"
                    for e in document["events"]
                )
            )
    except HistoryError as error:
        raise cli.CliError(cli.ExitCode.USAGE, "usage", error.code) from None
    _emit(args, cli, document, text)
    return cli.ExitCode.OK


def _moment(value: str | None, cli):
    from datetime import UTC, datetime

    if value is None:
        return None
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        raise cli.CliError(cli.ExitCode.USAGE, "usage", "invalid_period") from None
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _feedback_action(args, root, state_dir, cli) -> int:
    from monthasdevmind.recommendations.feedback import (
        FeedbackService,
        propose_policy_changes,
    )
    from monthasdevmind.recommendations.history import HistoryError

    base = {"command": "recommendations", "action": args.action}
    try:
        service = FeedbackService(
            _repository(root, state_dir, cli), identity=args.identity
        )
        if args.action == "feedback":
            if not args.id or args.useful is None or args.reason is None:
                raise cli.CliError(
                    cli.ExitCode.USAGE, "usage", "id_useful_reason_required"
                )
            record = service.submit(
                args.id,
                useful=args.useful == "yes",
                reason=args.reason,
                rating=args.rating,
                comment=args.comment,
                actor=args.actor,
            )
            document = {**base, **record.to_json(comment=False)}
            text = (
                f"Feedback {record.feedback_id} su {record.stream_id}: revisione "
                f"{record.revision}, utile {'sì' if record.useful else 'no'} ({record.reason})\n"
            )
        elif args.action == "feedback-export":
            if not args.output:
                raise cli.CliError(cli.ExitCode.USAGE, "usage", "output_required")
            count = service.export(
                Path(args.output),
                fmt=args.format,
                include_comments=args.include_comments,
            )
            document = {**base, "records": count, "format": args.format}
            text = f"Esportati {count} feedback ({args.format}), file nuovo 0600\n"
        else:
            summary = service.summary(
                by=args.by,
                since=_moment(args.since, cli),
                until=_moment(args.until, cli),
            )
            document = {**base, **summary.to_json()}
            if args.action == "feedback-proposals":
                proposals = propose_policy_changes(
                    summary, min_samples=args.min_samples
                )
                document["proposals"] = [p.to_json() for p in proposals]
                document["applied"] = False
                text = "".join(
                    f"  proposta {p.key}: {p.suggestion}\n" for p in proposals
                )
                text = (
                    text
                    or "  nessuna proposta (campioni insufficienti o utilità nella norma)\n"
                )
                text = "Proposte di policy (mai applicate da sole):\n" + text
            else:
                head = (
                    f"Feedback per {summary.by}: {document['denominator']} valutazioni "
                    f"correnti, {summary.superseded_revisions} revisioni superate"
                )
                lines = [head]
                for g in summary.groups:
                    lines.append(
                        f"  {g.key}: utili {g.useful}/{g.denominator} motivi {g.reasons}"
                    )
                text = "\n".join(lines) + "\n"
    except HistoryError as error:
        raise cli.CliError(cli.ExitCode.USAGE, "usage", error.code) from None
    _emit(args, cli, document, text)
    return cli.ExitCode.OK


def _emit(args, cli, document, text: str) -> None:
    if args.json:
        cli._write_json(document)
    else:
        cli._write_text(text)


def _generate_text(doc) -> str:
    counts = doc["counts"]
    head = (
        f"Raccomandazioni: {counts['total']} ({counts['hypotheses']} ipotesi), "
        f"analisi {'completa' if doc['complete'] else 'PARZIALE'}, "
        f"snapshot {doc['snapshot_id'][:12]}"
    )
    tally = (
        f"  per categoria: {counts['by_category']}  doppioni uniti: "
        f"{counts['deduplicated']}  regole ignote: {counts['skipped']}"
    )
    lines = [head, tally]
    for d in doc["diagnostics"]:
        if d["code"] != "unknown_rule":
            lines.append(f"  diagnostica: {d['code']} {d['detail']}".rstrip())
    for r in doc["recommendations"]:
        tag = " [ipotesi]" if r["hypothesis"] else ""
        lines.append(f"  [{r['severity']}] {r['id']} {r['title']}{tag}")
        lines.append(f"      verifica: {r['verification_steps'][0]}")
    if doc["recommendations_truncated"]:
        lines.append(
            f"  … altre {counts['total'] - len(doc['recommendations'])} (usa --max)"
        )
    return "\n".join(lines) + "\n"
