"""Comando ``specs`` (E09): importa specifiche (F044), estrae i requisiti (F045), li
valida (F046), propone un'architettura (F047) e un piano di funzionalità (F048) e
costruisce la matrice di tracciabilità (F049).

La sorgente è letta attraverso la policy di accesso ai file, radicata nella cartella
delle specifiche. ``import``, ``extract``, ``validate``, ``design`` e ``plan`` non
scrivono nulla: proposta e piano escono sullo standard output e basta. ``trace`` legge
i sorgenti del repository come testo, senza eseguirli, e registra i collegamenti
trovati nella directory di stato (fuori dal repository); con ``--no-record`` non scrive
nemmeno lì. Tutto lavora a regole in locale; un modello è interpellato solo se
``specs.assist`` è acceso in configurazione e un provider è stato iniettato da chi
incorpora il comando (la CLI da sola non ne ha: in quel caso l'esito dichiara
``assist_status: unavailable``).

Il testo di un requisito è stampato con i segreti riconoscibili oscurati
(``"redacted": true`` nel JSON): la specifica resta com'è, ma il comando non ricopia
una credenziale su un terminale o in un log. Identificativi e provenienza non cambiano.

Exit 0 = risultato completo (``validate``: stato ``ready``; ``design``: ``draft``;
``plan``: ``ready_for_review``; ``trace``: matrice completa); 7 = risultato parziale,
specifica non pronta o proposta non valida (lo stato è nel documento); 8 = nessuna
specifica importabile; 2 = sorgente, regola, stile o argomento non valido.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from monthasdevmind.private_fs import open_private

ACTIONS = (
    "import",
    "extract",
    "validate",
    "design",
    "plan",
    "trace",
    "diff",
    "accept",
    "bootstrap",
)
BOOTSTRAP_AUDIT = "bootstrap-audit.jsonl"
TRACE_DB = "traceability.sqlite3"


def add_parsers(subparsers: Any) -> None:
    specs = subparsers.add_parser(
        "specs",
        help="specifiche: importa, estrai i requisiti, valida, progetta, pianifica, "
        "traccia, confronta due versioni, valuta l'accettazione, prepara lo scheletro "
        "(F044-F052)",
        description=(
            "Legge specifiche Markdown, testo e JSON e ne ricava requisiti con "
            "provenienza, una proposta di architettura, un piano di funzionalità e "
            "la matrice di tracciabilità verso il codice; confronta due versioni "
            "(diff --before), valuta le prove di accettazione (accept --evidence) e "
            "prepara lo scheletro di un progetto (bootstrap: anteprima, scrive solo "
            "con --write --approve). In locale, a regole. "
            "Exit 0 = completo e pronto; 7 = parziale, da chiarire o non valido."
        ),
        epilog="Esempio: monthasdevmind specs validate --source docs/specifiche --json",
    )
    specs.add_argument("action", choices=ACTIONS)
    specs.add_argument(
        "--source", required=True, metavar="PERCORSO", help="file o cartella"
    )
    specs.add_argument("--repository", default=None, metavar="ROOT")
    specs.add_argument(
        "--full",
        action="store_true",
        help="import: includi il testo delle sezioni nel JSON",
    )
    specs.add_argument(
        "--disable-rule",
        action="append",
        default=[],
        metavar="ID",
        help="validate: regola da spegnere (ripetibile)",
    )
    specs.add_argument(
        "--glossary",
        action="append",
        default=[],
        metavar="TERMINE",
        help="validate: termine da considerare definito (ripetibile)",
    )
    specs.add_argument(
        "--style",
        default=None,
        metavar="STILE",
        help="design, plan, trace: stile architetturale (senza, ne viene proposto uno)",
    )
    specs.add_argument(
        "--override-reason",
        default=None,
        metavar="MOTIVO",
        help="design, plan: motivo scritto per procedere con una validazione "
        "bloccata o ignota",
    )
    specs.add_argument(
        "--existing-id",
        action="append",
        default=[],
        metavar="ID",
        help="plan: identificativo di funzionalità già in uso (ripetibile)",
    )
    specs.add_argument(
        "--card",
        default=None,
        metavar="CHIAVE",
        help="plan: stampa la bozza di scheda di una funzionalità",
    )
    specs.add_argument(
        "--max-evidence-age-days",
        type=float,
        metavar="GIORNI",
        help="accept: oltre questa età una prova non è più corrente, anche se i "
        "sorgenti non sono cambiati (senza, vale finché non cambia nulla)",
    )
    specs.add_argument(
        "--evidence",
        default=None,
        metavar="FILE",
        help='trace: esiti dei test, JSON [{"test": "file::nome", "passed": true}]; '
        "vale anche l'identificativo di pytest (file::Classe::nome). accept: lo "
        'stesso elenco, oppure {"source_sha256", "environment", "executed_at", '
        '"complete", "results": [...]}',
    )
    specs.add_argument(
        "--before",
        default=None,
        metavar="PERCORSO",
        help="diff: la versione di prima delle specifiche (--source è quella nuova)",
    )
    specs.add_argument("--name", default=None, help="bootstrap: nome del progetto")
    specs.add_argument(
        "--package", default=None, help="bootstrap: nome del pacchetto Python"
    )
    specs.add_argument(
        "--destination",
        default=None,
        metavar="DIR",
        help="bootstrap: cartella nuova o vuota in cui scrivere, fuori dal repository; "
        "senza --write mostra solo il codice di approvazione",
    )
    specs.add_argument(
        "--write",
        action="store_true",
        help="bootstrap: scrive lo scheletro (senza, solo anteprima)",
    )
    specs.add_argument(
        "--approve",
        default=None,
        metavar="CODICE",
        help="bootstrap --write: il codice di approvazione mostrato dall'anteprima "
        "fatta con --destination; vale per quel piano e quella destinazione",
    )
    specs.add_argument(
        "--verify",
        action="store_true",
        help="bootstrap --write: avvia i comandi di verifica nello scheletro, senza rete",
    )
    specs.add_argument(
        "--ci", action="store_true", help="bootstrap: aggiunge il file di CI"
    )
    specs.add_argument("--state-dir", default=None, metavar="DIR")
    specs.add_argument(
        "--no-record",
        action="store_true",
        help="trace: non registra i collegamenti nella directory di stato",
    )
    specs.add_argument(
        "--markdown", action="store_true", help="design, trace: output Markdown"
    )
    specs.add_argument("--csv", action="store_true", help="trace: output CSV")
    specs.add_argument("--json", action="store_true", help="output JSON")


def _import(args: argparse.Namespace, cli):
    from monthasdevmind.specs.importer import ImportOptions, SpecificationImporter
    from monthasdevmind.specs.models import (
        InvalidImportOptionsError,
        NoSpecificationsFoundError,
    )

    config = args.app_config.specs
    options = ImportOptions(
        max_file_bytes=config.max_file_bytes,
        max_total_bytes=config.max_total_bytes,
        max_files=config.max_files,
    )
    try:
        return SpecificationImporter(options).import_path(Path(args.source))
    except NoSpecificationsFoundError as error:
        reason = error.rejected[0].reason_code if error.rejected else None
        raise cli.CliError(
            cli.ExitCode.SOURCE_DENIED, "specification", error.reason_code, reason
        ) from None
    except InvalidImportOptionsError:
        raise cli.CliError(
            cli.ExitCode.USAGE, "usage", "specification_source_invalid"
        ) from None


def _extract(args: argparse.Namespace, specifications, assist):
    from monthasdevmind.specs.requirements import (
        ExtractionOptions,
        RequirementsExtractor,
    )

    config = args.app_config.specs
    options = ExtractionOptions(
        assist=config.assist,
        near_duplicate_threshold=config.near_duplicate_percent / 100,
        max_requirements=config.max_requirements,
    )
    return RequirementsExtractor(options, assist=assist).extract(specifications)


def _validate(args: argparse.Namespace, requirements, assist, cli):
    from monthasdevmind.specs.validation import (
        InvalidValidationOptionsError,
        RequirementsValidator,
        ValidationOptions,
    )

    config = args.app_config.specs
    configured = [item.strip() for item in config.disabled_rules.split(",")]
    disabled = tuple(dict.fromkeys([*filter(None, configured), *args.disable_rule]))
    try:
        options = ValidationOptions(
            disabled_rules=disabled,
            assist=config.assist,
            max_findings=config.max_findings,
            glossary=tuple(args.glossary),
        )
        validator = RequirementsValidator(options, assist=assist)
    except InvalidValidationOptionsError as error:
        kind = (
            "unknown_rule"
            if error.reason_code == "unknown_rule"
            else "invalid_argument"
        )
        raise cli.CliError(cli.ExitCode.USAGE, "usage", kind) from None
    return validator.validate(requirements)


def _redacted(requirement: dict[str, Any]) -> dict[str, Any]:
    """Il testo in uscita, con i segreti riconoscibili oscurati."""
    from monthasdevmind.observability import redact

    text = redact(requirement["text"], home="")
    if text == requirement["text"]:
        return requirement
    return {**requirement, "text": text, "redacted": True}


def _design(args: argparse.Namespace, requirements, report, assist, cli):
    from monthasdevmind.design.architecture import (
        ArchitectureDesigner,
        DesignConstraints,
        DesignError,
        DesignOptions,
        ValidationNotReadyError,
    )

    config = args.app_config.specs
    try:
        constraints = DesignConstraints(style=args.style or config.design_style or None)
        options = DesignOptions(
            assist=config.assist, override_reason=args.override_reason
        )
    except DesignError as error:
        raise cli.CliError(cli.ExitCode.USAGE, "usage", error.reason_code) from None
    designer = ArchitectureDesigner(options, assist=assist)
    try:
        return designer, designer.design(requirements, report, constraints)
    except ValidationNotReadyError as error:
        raise cli.CliError(
            cli.ExitCode.PARTIAL, "specification", error.reason_code, error.status
        ) from None


def _plan(args: argparse.Namespace, requirements, report, proposal, assist, cli):
    from monthasdevmind.planning.features import (
        FeaturePlanner,
        PlanningError,
        PlanningOptions,
    )

    config = args.app_config.specs
    try:
        options = PlanningOptions(
            max_feature_size=config.max_feature_size,
            assist=config.assist,
            override_reason=args.override_reason,
        )
    except PlanningError as error:
        raise cli.CliError(cli.ExitCode.USAGE, "usage", error.reason_code) from None
    planner = FeaturePlanner(options, assist=assist)
    try:
        plan = planner.plan(
            requirements,
            report,
            proposal,
            existing_feature_ids=tuple(args.existing_id),
        )
    except PlanningError as error:
        raise cli.CliError(
            cli.ExitCode.PARTIAL, "specification", error.reason_code
        ) from None
    return planner, plan


def _sources(root: Path):
    """Sorgenti del repository letti in modo protetto: testi, simboli, file saltati."""
    from monthasdevmind.intelligence.symbols import extract_symbols, extractor_for
    from monthasdevmind.knowledge.policy import (
        AccessDeniedError,
        FileAccessPolicy,
        PolicyConfig,
    )
    from monthasdevmind.knowledge.reader import ContentReader
    from monthasdevmind.knowledge.scanner import RepositoryScanner

    policy = FileAccessPolicy(PolicyConfig(root=root))
    reader = ContentReader(policy)
    texts: dict[str, str] = {}
    symbols: list[Any] = []
    skipped = 0
    scanner = RepositoryScanner(repository_path=str(root), policy=policy)
    listed = scanner.scan_with_metadata()
    kept = {item.relative_path.as_posix() for item in listed}
    # un sorgente scartato per dimensione o per un errore non deve sparire in silenzio
    for path in scanner.scan():
        relative = Path(path).relative_to(root).as_posix()
        if relative not in kept and extractor_for(relative) is not None:
            skipped += 1
    for item in listed:
        relative = item.relative_path.as_posix()
        if extractor_for(relative) is None:
            continue
        try:
            text = reader.read(root / relative)
        except (AccessDeniedError, OSError, UnicodeDecodeError, ValueError):
            skipped += 1
            continue
        texts[relative] = text
        symbols.extend(extract_symbols(text, relative).symbols)
    return texts, symbols, skipped


def _evidence(args: argparse.Namespace, cli) -> list[tuple[str, bool]]:
    """Esiti dei test dal file indicato, letto attraverso la policy di accesso."""
    import json

    from monthasdevmind.knowledge.policy import (
        AccessDeniedError,
        FileAccessPolicy,
        PolicyConfig,
    )
    from monthasdevmind.knowledge.reader import ContentReader

    def invalid() -> Exception:
        return cli.CliError(cli.ExitCode.USAGE, "usage", "evidence_invalid")

    try:
        path = Path(args.evidence).resolve(strict=True)
        policy = FileAccessPolicy(PolicyConfig(root=path.parent))
        payload = json.loads(ContentReader(policy).read(path))
    except (AccessDeniedError, OSError, ValueError):
        raise invalid() from None
    if not isinstance(payload, list) or len(payload) > 100_000:
        raise invalid()
    results: list[tuple[str, bool]] = []
    for entry in payload:
        if not isinstance(entry, dict):
            raise invalid()
        test, passed = entry.get("test"), entry.get("passed")
        if not isinstance(test, str) or not isinstance(passed, bool):
            raise invalid()
        results.append((test, passed))
    return results


def _trace(args: argparse.Namespace, root: Path, requirements, plan, cli):
    import hashlib

    from monthasdevmind.traceability import (
        InMemoryTraceStore,
        SqliteTraceStore,
        TraceabilityError,
        TraceabilityService,
        same_test,
    )

    evidence = _evidence(args, cli) if args.evidence else []
    texts, symbols, skipped = _sources(root)
    try:
        if args.no_record:
            store: Any = InMemoryTraceStore()
        else:
            state_dir = cli._usable_state_dir(args.state_dir, root)
            store = SqliteTraceStore(state_dir / TRACE_DB)
        service = TraceabilityService(store)
        scan = service.scan(texts, symbols=symbols)
        service.scan_annotations(texts, symbols=symbols)
        hashes = {
            path: hashlib.sha256(text.encode("utf-8")).hexdigest()
            for path, text in texts.items()
        }
        promoted = 0
        unmatched = 0
        for test, passed in evidence:
            matched = False
            for link in service.effective():
                if link.target_kind != "test" or not same_test(link.target_ref, test):
                    continue
                matched = True
                current = hashes.get(link.source_path, "")
                if service.promote_with_evidence(
                    link.requirement_id,
                    link.target_ref,
                    passed=passed,
                    source_sha256=current,
                ):
                    promoted += 1
            # un esito che non trova il suo test si dichiara, non si tace
            unmatched += not matched
        matrix = service.matrix(requirements, plan, sources=hashes, symbols=symbols)
        report = service.report(matrix)
    except TraceabilityError as error:
        raise cli.CliError(
            cli.ExitCode.CONFIGURATION, "configuration", error.reason_code
        ) from None
    return service, matrix, report, scan.problems, skipped, promoted, unmatched, hashes


def run_specs(
    args: argparse.Namespace, cli, *, assist=None, root: Path | None = None
) -> int:
    """``assist`` è un ``AssistProvider`` iniettato da chi incorpora il comando; è usato
    solo se ``specs.assist`` è acceso in configurazione. ``root`` è il repository i cui
    sorgenti ``trace`` legge."""
    specifications = _import(args, cli)
    document: dict[str, Any] = {
        "command": "specs",
        "action": args.action,
        "schema_version": 1,
        "import": {
            "complete": specifications.complete,
            "documents": len(specifications.documents),
            "rejected": [item.to_json() for item in specifications.rejected],
        },
    }
    if args.action == "import":
        document["complete"] = specifications.complete
        if args.full:
            document["specifications"] = specifications.to_json()
        else:
            document["documents"] = [
                {
                    "document_id": item.document_id,
                    "relative_path": item.relative_path,
                    "format": item.format,
                    "sha256": item.sha256,
                    "title": item.title,
                    "sections": len(item.sections),
                }
                for item in specifications.documents
            ]
        _emit(args, cli, document)
        return cli.ExitCode.OK if specifications.complete else cli.ExitCode.PARTIAL

    requirements = _extract(args, specifications, assist)
    if args.action == "extract":
        document["complete"] = requirements.complete
        document.update(requirements.to_json())
        document["requirements"] = [
            _redacted(item) for item in document["requirements"]
        ]
        _emit(args, cli, document)
        return cli.ExitCode.OK if requirements.complete else cli.ExitCode.PARTIAL

    report = _validate(args, requirements, assist, cli)
    document["requirements"] = len(requirements.requirements)
    if args.action == "validate":
        document.update(report.to_json())
        _emit(args, cli, document)
        ready = report.status == "ready" and report.complete
        return cli.ExitCode.OK if ready else cli.ExitCode.PARTIAL
    document["validation"] = {"status": report.status, "complete": report.complete}

    if args.action == "trace":
        return _run_trace(args, cli, document, requirements, report, assist, root)
    if args.action == "diff":
        return _run_diff(args, cli, document, requirements, report, assist, root)
    if args.action == "accept":
        return _run_accept(args, cli, document, requirements, report, assist, root)

    designer, proposal = _design(args, requirements, report, assist, cli)
    if args.action == "design":
        if args.markdown:
            cli._write_text(designer.to_markdown(proposal))
        else:
            document.update(proposal.to_json())
            _emit(args, cli, document)
        ready = proposal.status == "draft" and proposal.complete
        return cli.ExitCode.OK if ready else cli.ExitCode.PARTIAL

    planner, plan = _plan(args, requirements, report, proposal, assist, cli)
    if args.action == "bootstrap":
        return _run_bootstrap(args, cli, document, proposal, plan, root)
    if args.card is not None:
        try:
            feature = plan.feature(args.card)
        except KeyError:
            raise cli.CliError(cli.ExitCode.USAGE, "usage", "unknown_feature") from None
        cli._write_text(planner.render_feature_card(feature, plan))
    else:
        document.update(plan.to_json())
        _emit(args, cli, document)
    ready = plan.status == "ready_for_review" and plan.complete
    return cli.ExitCode.OK if ready else cli.ExitCode.PARTIAL


def _run_trace(args, cli, document, requirements, report, assist, root) -> int:
    """La matrice si costruisce anche senza piano: se progetto o piano non sono
    possibili, lo dice e le colonne di funzionalità e componenti restano vuote."""
    if root is None:
        raise cli.CliError(cli.ExitCode.USAGE, "usage", "invalid_argument")
    plan, plan_status = _optional_plan(args, requirements, report, assist, cli)
    service, matrix, summary, problems, skipped, promoted, unmatched, _ = _trace(
        args, root, requirements, plan, cli
    )
    complete = matrix.complete and not skipped
    if args.csv:
        cli._write_text(service.export_csv(matrix))
    elif args.markdown:
        cli._write_text(service.export_markdown(matrix))
    else:
        document.update(summary.to_json())
        document["complete"] = complete
        document["plan_status"] = plan_status
        document["recorded"] = not args.no_record
        document["skipped_files"] = skipped
        document["promoted"] = promoted
        document["evidence_unmatched"] = unmatched
        document["annotation_problems"] = [item.to_json() for item in problems]
        if args.json:
            document["matrix"] = matrix.to_json()
        _emit(args, cli, document)
    return cli.ExitCode.OK if complete else cli.ExitCode.PARTIAL


def _optional_plan(args, requirements, report, assist, cli):
    """Il piano, se progetto e piano sono possibili; altrimenti ``None`` e il motivo."""
    try:
        _, proposal = _design(args, requirements, report, assist, cli)
        _, plan = _plan(args, requirements, report, proposal, assist, cli)
    except cli.CliError as error:
        if error.exit_code != cli.ExitCode.PARTIAL:
            raise
        return None, f"unavailable:{error.kind}"
    return plan, plan.status


def _read_only(args: argparse.Namespace, **changes: Any) -> argparse.Namespace:
    """Copia degli argomenti per un giro che non deve registrare né promuovere nulla."""
    values = {**vars(args), "no_record": True, "evidence": None, **changes}
    return argparse.Namespace(**values)


def _run_diff(args, cli, document, requirements, report, assist, root) -> int:
    """``--before`` è la versione di prima, ``--source`` quella nuova. La matrice è
    quella corrente: costruita sui requisiti di prima e sui sorgenti così come sono."""
    from monthasdevmind.specs.change import (
        ChangeAnalysisError,
        SpecificationChangeAnalyzer,
    )

    if not args.before:
        raise cli.CliError(cli.ExitCode.USAGE, "usage", "before_required")
    old_args = _read_only(args, source=args.before)
    old_specifications = _import(old_args, cli)
    old_requirements = _extract(old_args, old_specifications, assist)
    old_report = _validate(old_args, old_requirements, assist, cli)
    matrix = None
    skipped = 0
    if root is not None:
        old_plan, _ = _optional_plan(
            old_args, old_requirements, old_report, assist, cli
        )
        traced = _trace(old_args, root, old_requirements, old_plan, cli)
        matrix, skipped = traced[1], traced[4]
    plan, plan_status = _optional_plan(args, requirements, report, assist, cli)
    planned = (
        None
        if plan is None
        else [rid for feature in plan.features for rid in feature.requirement_ids]
    )
    analyzer = SpecificationChangeAnalyzer()
    try:
        impact = analyzer.analyze(
            old_requirements,
            requirements,
            matrix,
            planned_after=planned,
            sources_complete=not skipped,
        )
    except ChangeAnalysisError as error:
        raise cli.CliError(
            cli.ExitCode.CONFIGURATION, "configuration", error.reason_code
        ) from None
    decisions = len(impact.needs_decision)
    if args.markdown:
        cli._write_text(analyzer.to_markdown(impact))
    elif args.json:
        document["before"] = {
            "documents": len(old_specifications.documents),
            "requirements": len(old_requirements.requirements),
            "complete": old_requirements.complete,
        }
        document["plan_status"] = plan_status
        document["needs_decision"] = decisions
        document.update(impact.to_json())
        cli._write_json(document)
    else:
        counts = dict(impact.counts)
        lines = [
            f"Modifiche alle specifiche: {len(old_requirements.requirements)} requisiti "
            f"prima, {len(requirements.requirements)} dopo"
            + ("" if impact.complete else " (analisi parziale)"),
            "  " + ", ".join(f"{kind} {count}" for kind, count in counts.items()),
            (
                f"  impatto: {impact.impact_status}; elementi toccati: {len(impact.impacted)}; "
                f"collegamenti da rivedere: {len(impact.proposed_stale_link_ids)}; "
                f"verifiche da ripetere: {len(impact.acceptance_to_rerun)}"
            ),
            (
                f"  aggiunte non pianificate: {len(impact.unplanned_additions)}; "
                f"da decidere a mano: {decisions}"
            ),
        ]
        for item in impact.changes:
            if item.change_type in ("unchanged", "moved"):
                continue
            mark = " (incerto)" if item.low_confidence else ""
            lines.append(
                f"  {item.change_type:<15} {item.severity or '-':<13} "
                f"{item.before_id or '-':<14} -> {item.after_id or '-':<14}{mark}  "
                f"{cli._display(item.excerpt)}"
            )
        cli._write_text("\n".join(lines) + "\n")
    clean = impact.complete and not decisions
    return cli.ExitCode.OK if clean else cli.ExitCode.PARTIAL


_VOLATILE_PARTS = frozenset(
    [
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        ".git",
        "node_modules",
    ]
)


#: motivi per cui un file non si apre affatto (segreti, regole di chi usa lo strumento)
_NEVER_OPENED = frozenset(
    ["sensitive_file", "user_rule", "outside_root", "invalid_path"]
)


def _state_fingerprint(
    root: Path, requirements, exclude: Path | None
) -> tuple[str, bool]:
    """Lo stato su cui una prova vale: ogni file del repository che la politica lascia
    vedere, di qualunque linguaggio e dimensione, più i requisiti. Restano fuori le
    cartelle che i test stessi riscrivono e il file delle prove. Il secondo valore è
    falso se un file non si è potuto leggere."""
    import hashlib
    import os

    from monthasdevmind.knowledge.policy import FileAccessPolicy, PolicyConfig

    policy = FileAccessPolicy(PolicyConfig(root=root))
    lines = []
    whole = True
    paths: list[Path] = []
    # il giro è proprio, non quello dello scanner: lo scanner tiene solo le estensioni
    # che sa analizzare, mentre una prova scade anche se cambia un .go, un .sql o un
    # file di dipendenze. I collegamenti simbolici non si seguono.
    for folder, folders, files in os.walk(root, followlinks=False):
        here = Path(folder)
        folders[:] = sorted(
            name
            for name in folders
            if name not in _VOLATILE_PARTS and not (here / name).is_symlink()
        )
        paths.extend(here / name for name in files)
    for path in sorted(paths):
        relative = path.relative_to(root)
        if path.suffix == ".pyc" or path.is_symlink() or not path.is_file():
            continue
        if exclude is not None and path.resolve() == exclude:
            continue
        decision = policy.evaluate_path(path)
        if not decision.allowed and decision.reason_code in _NEVER_OPENED:
            # un file che la politica vieta di aprire non si apre nemmeno per l'hash
            continue
        digest = hashlib.sha256()
        try:
            with path.open("rb") as handle:
                for block in iter(lambda: handle.read(1 << 20), b""):
                    digest.update(block)
        except OSError:
            whole = False
            continue
        lines.append(f"file:{relative.as_posix()}:{digest.hexdigest()}")
    for item in sorted(requirements.requirements, key=lambda r: r.requirement_id):
        text = hashlib.sha256(item.text.encode("utf-8")).hexdigest()
        lines.append(
            f"requirement:{item.requirement_id}:{item.explicit_id}:{item.kind}:"
            f"{item.priority}:{text}"
        )
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest(), whole


def _evidence_bundle(args: argparse.Namespace, cli):
    """Le prove per ``accept``. Un elenco semplice di esiti non dice su quali sorgenti
    sono stati raccolti: le sue prove non risultano mai correnti."""
    import json
    from datetime import UTC, datetime

    from monthasdevmind.acceptance import (
        AcceptanceError,
        Evidence,
        EvidenceBundle,
        evidence_id_for,
    )
    from monthasdevmind.knowledge.policy import (
        AccessDeniedError,
        FileAccessPolicy,
        PolicyConfig,
    )
    from monthasdevmind.knowledge.reader import ContentReader

    def invalid() -> Exception:
        return cli.CliError(cli.ExitCode.USAGE, "usage", "evidence_invalid")

    try:
        path = Path(args.evidence).resolve(strict=True)
        policy = FileAccessPolicy(PolicyConfig(root=path.parent))
        payload = json.loads(ContentReader(policy).read(path))
    except (AccessDeniedError, OSError, ValueError, RecursionError):
        raise invalid() from None
    header: dict[str, Any] = {}
    if isinstance(payload, dict):
        header, payload = payload, payload.get("results")
    if not isinstance(payload, list) or len(payload) > 100_000:
        raise invalid()
    if header.get("schema_version", 1) != 1:
        raise invalid()
    items = []
    try:
        for entry in payload:
            if not isinstance(entry, dict):
                raise invalid()
            reference = entry.get("test", entry.get("reference"))
            status = entry.get("status")
            flag = entry.get("passed")
            if flag is not None and not isinstance(flag, bool):
                raise invalid()
            if status is None and flag is not None:
                status = "passed" if flag else "failed"
            if flag is not None and (status == "passed") != flag:
                # «status: passed» con «passed: false» si contraddice
                raise invalid()
            digest = entry.get("source_sha256", header.get("source_sha256", ""))
            when = entry.get("executed_at", header.get("executed_at"))
            where = entry.get("environment", header.get("environment"))
            if digest and (when is None or where is None):
                # una prova che dichiara i suoi sorgenti dice anche quando e dove
                raise invalid()
            executed = (
                datetime(1970, 1, 1, tzinfo=UTC)
                if when is None
                else datetime.fromisoformat(str(when))
            )
            environment = entry.get("environment", header.get("environment", "unknown"))
            kind = entry.get("kind", "test")
            code = entry.get("exit_code")
            if (
                not isinstance(reference, str)
                or not isinstance(status, str)
                or not isinstance(digest, str)
                or not isinstance(environment, str)
                or not isinstance(kind, str)
                or (code is not None and not isinstance(code, int))
            ):
                raise invalid()
            identifier = entry.get("evidence_id") or evidence_id_for(
                kind, reference, status, digest, executed
            )
            items.append(
                Evidence(
                    str(identifier),
                    kind,
                    status,
                    digest,
                    executed,
                    code,
                    reference,
                    environment,
                )
            )
        declared = isinstance(header.get("source_sha256"), str) and bool(header)
        complete = header.get("complete") is True and declared
        return EvidenceBundle(tuple(items), complete=complete)
    except (AcceptanceError, ValueError, TypeError):
        raise invalid() from None


def _run_accept(args, cli, document, requirements, report, assist, root) -> int:
    """Verdetto per requisito dalle prove passate con ``--evidence``. Non avvia test."""
    from datetime import timedelta

    from monthasdevmind.acceptance import (
        AcceptanceError,
        AcceptanceOptions,
        AcceptanceValidator,
    )

    if root is None:
        raise cli.CliError(cli.ExitCode.USAGE, "usage", "invalid_argument")
    plan, plan_status = _optional_plan(args, requirements, report, assist, cli)
    traced = _trace(_read_only(args), root, requirements, plan, cli)
    matrix, skipped = traced[1], traced[4]
    given = Path(args.evidence).resolve() if args.evidence else None
    current, whole = _state_fingerprint(root, requirements, given)
    bundle = _evidence_bundle(args, cli) if args.evidence else None
    age = getattr(args, "max_evidence_age_days", None)
    if age is not None and age <= 0:
        raise cli.CliError(cli.ExitCode.USAGE, "usage", "invalid_argument")
    validator = AcceptanceValidator(
        AcceptanceOptions(max_evidence_age=None if age is None else timedelta(days=age))
    )
    try:
        verdict = validator.validate(
            requirements,
            matrix,
            bundle,
            current_source_sha256=current,
            sources_complete=whole and not skipped,
        )
    except AcceptanceError as error:
        raise cli.CliError(cli.ExitCode.USAGE, "usage", "evidence_invalid") from error
    ready = verdict.release_readiness == "ready_for_review"
    if args.markdown:
        cli._write_text(validator.to_markdown(verdict))
    elif args.json:
        document["plan_status"] = plan_status
        document.update(verdict.to_json())
        document["approval_request"] = validator.prepare_approval_request(
            verdict
        ).to_json()
        cli._write_json(document)
    else:
        counts = ", ".join(f"{name} {count}" for name, count in verdict.counts.items())
        lines = [
            f"Accettazione: {verdict.release_readiness}"
            + ("" if verdict.complete else " (rapporto incompleto)")
            + " — la decisione resta a una persona",
            f"  sorgenti: {verdict.source_sha256}",
            "  ambienti delle prove: " + (", ".join(verdict.environments) or "nessuno"),
            f"  requisiti: {counts}",
            "  motivi: " + (", ".join(verdict.readiness_reasons) or "nessuno"),
            f"  prove senza un test dichiarato: {len(verdict.unmatched_evidence_ids)}",
        ]
        for item in verdict.verdicts:
            if item.status.value == "unverified":
                continue
            lines.append(
                f"  {item.status.value:<20} {item.explicit_id or item.requirement_id}  "
                + "; ".join(item.reasons)
            )
        cli._write_text("\n".join(lines) + "\n")
    return cli.ExitCode.OK if ready else cli.ExitCode.PARTIAL


def _audit_sink(path: Path):
    """Registro in sola aggiunta delle operazioni di scrittura del bootstrap."""
    import json
    import os
    from datetime import UTC, datetime

    def write(entry) -> None:
        line = json.dumps(
            {"at": datetime.now(UTC).isoformat(), **entry},
            sort_keys=True,
            ensure_ascii=True,
            default=str,
        )
        descriptor = open_private(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND)
        with os.fdopen(descriptor, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")

    return write


def _approval_code(plan_hash: str, destination: Path) -> str:
    """Il codice che chi lancia il comando copia dall'anteprima: vale per quel piano e
    per quella destinazione, non per un'altra cartella."""
    import hashlib
    import os

    seed = f"{plan_hash}\n{os.path.realpath(destination)}"
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()


def _run_bootstrap(args, cli, document, proposal, plan, root) -> int:
    """Anteprima di default. Scrive solo con ``--write``, una destinazione nuova o
    vuota fuori dal repository e ``--approve`` uguale all'hash del piano mostrato."""
    import os

    from monthasdevmind.bootstrap import (
        ApplicationBootstrapper,
        BootstrapError,
        BootstrapOptions,
        ExplicitPolicy,
        InMemoryApprovals,
        IsolatedDestination,
        SubprocessExecutor,
    )

    def usage(kind: str) -> Exception:
        return cli.CliError(cli.ExitCode.USAGE, "usage", kind)

    if not args.name:
        raise usage("name_required")
    if (args.approve or args.verify) and not args.write:
        # un'approvazione senza --write non deve sembrare una scrittura
        raise usage("write_required")
    try:
        options = BootstrapOptions(args.name, args.package, include_ci=args.ci)
    except BootstrapError:
        raise usage("invalid_bootstrap_options") from None
    destination = None
    guard = None
    protected: list[Path] = []
    if args.write and not args.destination:
        raise usage("destination_required")
    if args.destination:
        destination = Path(os.path.abspath(os.path.expanduser(args.destination)))
        source = Path(args.source).resolve()
        protected = [source if source.is_dir() else source.parent]
        if root is not None:
            # il repository analizzato, e l'albero git che lo contiene se è una sua parte
            protected.append(root)
            protected += [p for p in (root, *root.parents) if (p / ".git").exists()][:1]
        guard = IsolatedDestination(destination.parent, protected=protected)
    approvals = InMemoryApprovals()
    # il registro si apre solo dopo i controlli: un rifiuto non crea nulla
    audit_sink: list[Any] = []

    def audit(entry) -> None:
        for sink in audit_sink:
            sink(entry)

    bootstrapper = ApplicationBootstrapper(
        workspaces=guard,
        approvals=approvals,
        executor=SubprocessExecutor() if args.verify else None,
        policy=ExplicitPolicy(write=args.write, commands=args.verify, network=False),
        audit=audit if args.write else None,
    )
    try:
        skeleton = bootstrapper.plan(proposal, plan, options)
    except BootstrapError as error:
        raise cli.CliError(cli.ExitCode.PARTIAL, "partial", error.reason_code) from None
    document.update(skeleton.to_json())
    document["mode"] = "write" if args.write else "preview"
    result = None
    approval = None
    if destination is not None:
        # nessun collegamento simbolico in nessun punto del percorso: la destinazione
        # scritta deve essere la destinazione vera
        why = guard.check(destination)
        if why is None and os.path.realpath(destination) != str(destination):
            why = "destination_unsafe"
        if why is not None:
            raise cli.CliError(cli.ExitCode.CONFIGURATION, "configuration", why)
        approval = _approval_code(skeleton.plan_hash, destination)
        document["destination"] = str(destination)
        document["approval_code"] = approval
    if args.write:
        if args.approve is None:
            raise usage("approval_required")
        if args.approve != approval:
            raise usage("approval_invalid")
        resolved = cli._resolve_state_dir(args.state_dir)
        forbidden = [*protected, destination]
        if any(cli._is_within(resolved, item) for item in forbidden):
            raise cli.CliError(
                cli.ExitCode.CONFIGURATION, "configuration", "configuration_error"
            )
        state_dir = cli._usable_state_dir(args.state_dir, root or destination)
        audit_sink.append(_audit_sink(state_dir / BOOTSTRAP_AUDIT))
        grant = approvals.issue(skeleton.plan_hash, str(destination.resolve()))
        try:
            result = bootstrapper.apply(skeleton, grant, destination)
        except BootstrapError as error:
            raise cli.CliError(
                cli.ExitCode.CONFIGURATION, "configuration", error.reason_code
            ) from None
        if args.verify and result.status == "applied":
            result = bootstrapper.verify(skeleton, result)
        document["result"] = result.to_json()
    if args.json:
        cli._write_json(document)
    else:
        lines = [
            f"Scheletro {skeleton.plan_id}: {len(skeleton.files)} file, "
            f"{len(skeleton.declared_runtime_dependencies)} dipendenze di esecuzione"
            + ("" if skeleton.complete else " (ingresso parziale)"),
            f"  hash del piano: {skeleton.plan_hash}",
            "  rischi: " + ", ".join(skeleton.risks),
            "  comandi di verifica: "
            + "; ".join(" ".join(argv) for argv in skeleton.commands),
        ]
        lines += [
            f"  {item.relative_path}  ({item.size_bytes} byte, {item.purpose})"
            for item in skeleton.files
        ]
        if result is None and approval is None:
            lines.append(
                "Anteprima: nulla è stato scritto. Per avere il codice di approvazione "
                "ripeti l'anteprima con --destination DIR"
            )
        elif result is None:
            lines.append(
                "Anteprima: nulla è stato scritto. Per scrivere in "
                f"{cli._display(str(destination))}: --write --destination DIR "
                "--approve " + approval
            )
        else:
            lines.append(
                f"Scrittura: {result.status}, {len(result.written)} file in "
                f"{cli._display(result.destination)}; verifica: {result.verification}"
                + (f"; motivo: {result.reason_code}" if result.reason_code else "")
            )
            lines += [
                f"  {' '.join(item.argv)}: {item.status}"
                + ("" if item.exit_code is None else f" (exit {item.exit_code})")
                for item in result.command_results
            ]
        cli._write_text("\n".join(lines) + "\n")
    done = skeleton.complete if result is None else result.status == "applied"
    return cli.ExitCode.OK if done else cli.ExitCode.PARTIAL


def _where(ref: dict[str, Any]) -> str:
    lines = str(ref["start_line"])
    if ref["end_line"] != ref["start_line"]:
        lines += f"-{ref['end_line']}"
    return f"{ref['document_id']}:{lines}"


def _emit(args: argparse.Namespace, cli, document: dict[str, Any]) -> None:
    if args.json:
        cli._write_json(document)
        return
    show = cli._display
    imported = document["import"]
    lines = [
        f"Specifiche: {imported['documents']} documenti importati, "
        f"{len(imported['rejected'])} sorgenti rifiutate"
        + ("" if imported["complete"] else " (import parziale)")
    ]
    for item in imported["rejected"]:
        lines.append(
            f"  rifiutato {show(item['relative_path'])}: {item['reason_code']}"
        )
    if document["action"] == "import":
        source = document.get("documents") or document["specifications"]["documents"]
        for item in source:
            sections = item["sections"]
            count = sections if isinstance(sections, int) else len(sections)
            lines.append(
                f"  {item['document_id']}  {show(item['relative_path'])}  "
                f"({item['format']}, {count} sezioni)"
            )
    elif document["action"] == "design":
        coverage = document["coverage"]
        lines.append(
            f"Architettura {document['proposal_id']}: {document['status']}"
            + ("" if document["complete"] else " (ingresso parziale)")
            + f" — stile {document['style']} ({document['style_origin']}); "
            f"{len(document['components'])} componenti, "
            f"{len(document['relations'])} relazioni, "
            f"{len(document['decisions'])} decisioni; modello: "
            f"{document['assist_status']}"
        )
        lines.append(
            f"  requisiti: {coverage['requirements']}, coperti {coverage['covered']}, "
            f"non coperti {coverage['uncovered']} (indirizzati da una decisione: "
            f"{coverage['decided_only']}); componenti senza requisiti: "
            f"{coverage['orphan_components']}"
        )
        if document["override_reason"]:
            lines.append(
                f"  validazione scavalcata: {show(document['override_reason'])}"
            )
        for item in document["violations"]:
            where = ", ".join(item["component_ids"]) or item["detail"]
            lines.append(f"  violazione {item['kind']}: {show(where)}")
        for item in document["components"]:
            lines.append(
                f"  {item['component_id']}  [{item['kind']}]  "
                f"{len(item['requirement_ids'])} requisiti"
                + (
                    f"  richiede {', '.join(item['requires'])}"
                    if item["requires"]
                    else ""
                )
            )
        for risk in document["risks"]:
            lines.append(f"  rischio: {risk}")
    elif document["action"] == "plan":
        lines.append(
            f"Piano {document['plan_id']}: {document['status']}"
            + ("" if document["complete"] else " (ingresso parziale)")
            + f" — {len(document['features'])} funzionalità in "
            f"{len(document['waves'])} ondate; requisiti non pianificati: "
            f"{len(document['unplanned_requirement_ids'])}; modello: "
            f"{document['assist_status']}"
        )
        for cycle in document["cycles"]:
            lines.append("  ciclo: " + " -> ".join(cycle))
        for text in document["cycle_breaks"]:
            lines.append(f"  proposta (non applicata): {show(text)}")
        if document["critical_path"]:
            lines.append(
                "  percorso critico: " + " -> ".join(document["critical_path"])
            )
        if document["id_collisions"]:
            lines.append(
                "  identificativi già in uso, saltati: "
                + ", ".join(document["id_collisions"])
            )
        by_key = {item["feature_key"]: item for item in document["features"]}
        order = [key for wave in document["waves"] for key in wave] or sorted(by_key)
        wave_of = {
            key: number
            for number, wave in enumerate(document["waves"], start=1)
            for key in wave
        }
        for key in order:
            item = by_key[key]
            flags = [
                name
                for name, on in (
                    ("senza criteri", item["missing_acceptance"]),
                    ("da dividere", item["needs_split"]),
                )
                if on
            ]
            lines.append(
                f"  {wave_of.get(key, '-')}  {item['suggested_id'] or '-'}  {key}  "
                f"[{item['size']}]  {len(item['requirement_ids'])} requisiti"
                + (f"  ({', '.join(flags)})" if flags else "")
            )
    elif document["action"] == "trace":
        coverage = document["coverage"]
        states = ", ".join(f"{k} {v}" for k, v in sorted(document["by_status"].items()))
        lines.append(
            f"Tracciabilità: {document['requirements']} requisiti"
            + ("" if document["complete"] else " (matrice parziale)")
            + f" — {states or 'nessuno'}"
        )
        lines.append(
            f"  requisiti con collegamenti validi: dichiarati {coverage['declared']}, "
            f"dedotti {coverage['inferred']}, verificati {coverage['verified']}"
        )
        lines.append(
            f"  senza test: {len(document['without_tests'])}; senza criteri di "
            f"accettazione: {len(document['without_criteria'])} (solo dedotti: "
            f"{len(document['criteria_inferred_only'])}); collegamenti obsoleti: "
            f"{len(document['stale_link_ids'])}"
        )
        lines.append(
            f"  rinvii a requisiti inesistenti: {len(document['dangling_references'])}; "
            f"ambigui: {len(document['ambiguous_references'])}; annotazioni "
            f"malformate: {len(document['annotation_problems'])}; codice senza "
            f"requisito: {document['unlinked_symbols']} simboli, "
            f"{document['unlinked_tests']} test"
        )
        lines.append(
            f"  piano: {document['plan_status']}; registrati: "
            + ("sì" if document["recorded"] else "no")
            + f"; file saltati: {document['skipped_files']}; promossi a verificato: "
            f"{document['promoted']}; esiti senza un test dichiarato: "
            f"{document['evidence_unmatched']}"
        )
        for item in document["annotation_problems"]:
            lines.append(
                f"  annotazione malformata: {show(item['path'])}:{item['line']}"
            )
        for warning in document["warnings"]:
            lines.append(f"  avviso: {warning}")
    elif document["action"] == "extract":
        stats = document["stats"]
        lines.append(
            f"Requisiti: {len(document['requirements'])}"
            + ("" if document["complete"] else " (estrazione parziale)")
            + f"; modello: {stats['assist_status']}"
        )
        for item in document["requirements"]:
            label = item["explicit_id"] or item["requirement_id"]
            lines.append(
                f"  {label}  [{item['kind']}]  {_where(item['refs'][0])}  "
                f"{show(item['text'])}"
            )
    else:
        lines.append(
            f"Validazione: {document['status']} — {len(document['findings'])} "
            f"segnalazioni su {document['requirements']} requisiti"
            + ("" if document["complete"] else " (validazione parziale)")
            + f"; modello: {document['assist_status']}"
        )
        lines.append("  regole eseguite: " + ", ".join(document["rules_run"]))
        if document["rules_disabled"]:
            lines.append("  regole spente: " + ", ".join(document["rules_disabled"]))
        for item in document["findings"]:
            where = _where(item["evidence"][0]) if item["evidence"] else "-"
            question = item["suggested_question"]
            lines.append(
                f"  {item['severity']}  {item['rule_id']}  {where}  {item['message']}"
                + (f" {show(question)}" if question else "")
            )
    cli._write_text("\n".join(lines) + "\n")
