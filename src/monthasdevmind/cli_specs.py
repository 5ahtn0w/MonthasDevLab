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

ACTIONS = ("import", "extract", "validate", "design", "plan", "trace")
TRACE_DB = "traceability.sqlite3"


def add_parsers(subparsers: Any) -> None:
    specs = subparsers.add_parser(
        "specs",
        help="specifiche: importa, estrai i requisiti, valida, progetta, pianifica, "
        "traccia (F044-F049)",
        description=(
            "Legge specifiche Markdown, testo e JSON e ne ricava requisiti con "
            "provenienza, una proposta di architettura, un piano di funzionalità e "
            "la matrice di tracciabilità verso il codice. In locale, a regole. "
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
        "--evidence",
        default=None,
        metavar="FILE",
        help='trace: esiti dei test, JSON [{"test": "file::nome", "passed": true}]; '
        "vale anche l'identificativo di pytest (file::Classe::nome)",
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
    for item in scanner.scan_with_metadata():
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


def _same_test(target_ref: str, given: str) -> bool:
    """Lo stesso test, scritto col nome qualificato dal modulo oppure come lo
    scrive pytest (``file::nome`` o ``file::Classe::nome``)."""
    if target_ref == given:
        return True
    path, separator, name = given.partition("::")
    ref_path, _, ref_name = target_ref.partition("::")
    if not separator or not name or path != ref_path:
        return False
    dotted = name.replace("::", ".")
    return ref_name == dotted or ref_name.endswith("." + dotted)


def _trace(args: argparse.Namespace, root: Path, requirements, plan, cli):
    import hashlib

    from monthasdevmind.traceability import (
        InMemoryTraceStore,
        SqliteTraceStore,
        TraceabilityError,
        TraceabilityService,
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
                if link.target_kind != "test" or not _same_test(link.target_ref, test):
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
    return service, matrix, report, scan.problems, skipped, promoted, unmatched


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
    plan = None
    plan_status = "ready_for_review"
    try:
        _, proposal = _design(args, requirements, report, assist, cli)
        _, plan = _plan(args, requirements, report, proposal, assist, cli)
        plan_status = plan.status
    except cli.CliError as error:
        if error.exit_code != cli.ExitCode.PARTIAL:
            raise
        plan_status = f"unavailable:{error.kind}"
    service, matrix, summary, problems, skipped, promoted, unmatched = _trace(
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
