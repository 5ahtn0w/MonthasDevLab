"""Comando ``autonomy`` (E07): proposta, giro isolato, decisione umana, applicazione.

Separato da cli.py (lì solo gli agganci). Il percorso è uno solo e si ferma da solo:

    propose  →  run  →  decide  →  apply  →  cleanup

``run`` applica il diff in un worktree fuori dalla repository, esegue il piano di test,
valida e apre una richiesta di approvazione: poi si ferma. ``apply`` porta il diff nella
copia di lavoro solo con un grant monouso emesso da ``decide --decision approve``, senza
``git add`` né commit. Nessun comando fa commit, push o merge.

Exit 0 = passo riuscito; 7 = riuscito ma non pronto (proposta senza diff, validazione
bloccata o con ignoti bloccanti); 3 = negato da policy o approvazione; 9 = la repository è
cambiata rispetto alla base; 2 = uso.
"""

from __future__ import annotations

import argparse
import os
import shlex
from datetime import timedelta
from pathlib import Path
from typing import Any

ACTIONS = (
    "propose",
    "list",
    "show",
    "run",
    "decide",
    "apply",
    "revoke",
    "cleanup",
    "prepare-pr",
)
_MAX_PATCH_BYTES = 1_000_000


def _split_command(text: str, *, windows: bool | None = None) -> list[str]:
    """Divide il comando di test in argomenti.

    Su Windows la barra rovescia separa i percorsi: la divisione alla maniera POSIX la
    mangerebbe (``C:\\Python\\python.exe`` diventerebbe ``C:Pythonpython.exe``) e il comando
    non corrisponderebbe più a nessun prefisso ammesso.
    """
    if not (os.name == "nt" if windows is None else windows):
        return shlex.split(text)
    return [
        part[1:-1]
        if len(part) >= 2 and part[0] == part[-1] and part[0] in "\"'"
        else part
        for part in shlex.split(text, posix=False)
    ]


def add_parsers(subparsers: Any) -> None:
    auto = subparsers.add_parser(
        "autonomy",
        help="sviluppo autonomo: proposta (F032), giro isolato (F033-F035), approvazione (F036)",
        description=(
            "Applica una proposta in una copia isolata, esegue i test, valida e si ferma "
            "in attesa di una decisione umana. Mai commit, push o merge."
        ),
        epilog=(
            "Esempio: monthasdevmind autonomy propose --repository . "
            "--recommendation rh-… --patch modifica.diff"
        ),
    )
    auto.add_argument("action", choices=ACTIONS)
    auto.add_argument("--repository", default=None, metavar="ROOT")
    auto.add_argument(
        "--state-dir", default=None, metavar="DIR", help="directory di stato"
    )
    auto.add_argument("--id", default=None, help="proposta (cp-…)")
    auto.add_argument(
        "--recommendation",
        default=None,
        metavar="ID",
        help="flusso dello storico (rh-…)",
    )
    auto.add_argument("--patch", default=None, metavar="FILE", help="diff unificato")
    auto.add_argument("--intent", default="", help="intento, se diverso dal titolo")
    auto.add_argument(
        "--test",
        action="append",
        default=[],
        metavar="CMD",
        help="comando del piano di test (ripetibile); default pytest e ruff check",
    )
    auto.add_argument(
        "--baseline", action="store_true", help="esegue il piano anche sulla base (run)"
    )
    auto.add_argument(
        "--enable", action="store_true", help="abilita E07 per questa esecuzione"
    )
    auto.add_argument(
        "--decision", default=None, choices=("approve", "reject", "request_changes")
    )
    auto.add_argument(
        "--actor", default=None, help="chi decide (obbligatorio per decide)"
    )
    auto.add_argument("--comment", default="", help="al massimo 500 caratteri")
    auto.add_argument(
        "--discard",
        action="store_true",
        help="cleanup anche se il workspace è stato modificato a mano",
    )
    auto.add_argument("--json", action="store_true", help="output JSON")


def _emit(args, cli, document, text: str) -> None:
    if args.json:
        cli._write_json(document)
    else:
        cli._write_text(text)


def _fail(cli, code, kind: str):
    category = {
        cli.ExitCode.USAGE: "usage",
        cli.ExitCode.POLICY_DENIED: "policy_denied",
        cli.ExitCode.CONFIGURATION: "configuration",
        cli.ExitCode.SOURCE_CHANGED: "source_changed",
    }[code]
    return cli.CliError(code, category, kind)


def _forbidden(root: Path):
    """Vero se la policy F004 nega il percorso per ciò che è (non perché ancora non esiste)."""
    from monthasdevmind.knowledge.policy import FileAccessPolicy, PolicyConfig

    policy = FileAccessPolicy(PolicyConfig(root=root))

    def check(path: str) -> bool:
        decision = policy.evaluate_path(root / path)
        return not decision.allowed and decision.reason_code != "not_found"

    return check


def _context(args, root: Path, state_dir: Path, cli):
    from monthasdevmind.autonomy.approval import ApprovalError, ApprovalService
    from monthasdevmind.autonomy.store import AutonomyStore, StoreError
    from monthasdevmind.autonomy.workspace import WorkspaceError, WorkspaceManager
    from monthasdevmind.cli_recommendations import project_id

    config = args.app_config.autonomy
    project = project_id(root)
    workspaces = (
        config.workspaces_dir or state_dir / "autonomy" / "workspaces" / project
    )
    try:
        return (
            config,
            AutonomyStore(state_dir / "autonomy.sqlite", project_id=project),
            ApprovalService(state_dir / "autonomy.sqlite", project_id=project),
            WorkspaceManager(root, workspaces),
        )
    except (StoreError, ApprovalError, WorkspaceError) as error:
        raise _fail(cli, cli.ExitCode.CONFIGURATION, error.code) from None


def _proposal(args, store, cli):
    from monthasdevmind.autonomy.proposals import ChangeProposal

    if not args.id:
        raise _fail(cli, cli.ExitCode.USAGE, "id_required")
    data = store.latest("proposal", args.id)
    if data is None:
        raise _fail(cli, cli.ExitCode.USAGE, "proposal_not_found")
    return ChangeProposal.from_json(data)


def run_autonomy(args: argparse.Namespace, root: Path, state_dir: Path, cli) -> int:
    from monthasdevmind.autonomy.approval import ApprovalError
    from monthasdevmind.autonomy.proposals import ProposalError
    from monthasdevmind.autonomy.testing import TestExecutionError
    from monthasdevmind.autonomy.workspace import WorkspaceError

    config, store, approvals, manager = _context(args, root, state_dir, cli)
    if args.action in ("run", "apply") and not (config.enabled or args.enable):
        raise _fail(cli, cli.ExitCode.USAGE, "autonomy_disabled")
    handler = {
        "propose": _propose,
        "list": _list,
        "show": _show,
        "run": _run,
        "decide": _decide,
        "apply": _apply,
        "revoke": _revoke,
        "cleanup": _cleanup,
        "prepare-pr": _prepare_pr,
    }[args.action]
    try:
        return handler(args, root, state_dir, cli, config, store, approvals, manager)
    except ProposalError as error:
        raise _fail(cli, cli.ExitCode.USAGE, error.code) from None
    except WorkspaceError as error:
        code = (
            cli.ExitCode.POLICY_DENIED if error.conflict else cli.ExitCode.CONFIGURATION
        )
        raise _fail(cli, code, error.code) from None
    except ApprovalError as error:
        raise _fail(cli, cli.ExitCode.POLICY_DENIED, error.code) from None
    except TestExecutionError as error:
        raise _fail(cli, cli.ExitCode.CONFIGURATION, error.code) from None


def _require_accepted(root, state_dir, cli, proposal) -> None:
    """La proposta vale finché la raccomandazione da cui nasce è ancora accettata, con lo
    stesso contenuto. Riletto dallo storico a ogni passo che agisce (run, apply): ritirata,
    riaperta da un contenuto nuovo o non più leggibile = fermo, non «era accettata ieri»."""
    from monthasdevmind.cli_recommendations import _repository
    from monthasdevmind.recommendations.history import HistoryError

    try:
        views = _repository(root, state_dir, cli).views()
    except HistoryError as error:
        raise _fail(cli, cli.ExitCode.POLICY_DENIED, error.code) from None
    if not any(
        view.recommendation.id == proposal.recommendation_id
        and str(view.status) == "accepted"
        for view in views
    ):
        raise _fail(cli, cli.ExitCode.POLICY_DENIED, "recommendation_not_accepted")


# ── propose ──


def _propose(args, root, state_dir, cli, config, store, approvals, manager) -> int:
    from monthasdevmind.autonomy.proposals import (
        DEFAULT_TEST_PLAN,
        ChangeProposalGenerator,
        ProposalStatus,
    )
    from monthasdevmind.cli_recommendations import _repository
    from monthasdevmind.recommendations.history import HistoryError

    if not args.recommendation:
        raise _fail(cli, cli.ExitCode.USAGE, "recommendation_required")
    try:
        view = _repository(root, state_dir, cli).get(args.recommendation)
    except HistoryError as error:
        raise _fail(cli, cli.ExitCode.USAGE, error.code) from None
    diff = None
    if args.patch:
        patch = Path(args.patch)
        try:
            # solo un file vero: un dispositivo dichiara dimensione zero e non finisce mai
            if not patch.is_file() or patch.stat().st_size > _MAX_PATCH_BYTES:
                raise _fail(cli, cli.ExitCode.USAGE, "diff_too_large")
            diff = patch.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            raise _fail(cli, cli.ExitCode.USAGE, "patch_unreadable") from None
    try:
        plan = [_split_command(c) for c in args.test] or DEFAULT_TEST_PLAN
    except ValueError:
        raise _fail(cli, cli.ExitCode.USAGE, "invalid_test_command") from None
    head = manager.head()
    result = ChangeProposalGenerator(is_denied=_forbidden(root)).generate(
        view.recommendation,
        recommendation_status=str(view.status),
        base_sha=head,
        head_sha=head,
        diff=diff,
        intent=args.intent,
        test_plan=plan,
    )
    document = {"command": "autonomy", "action": "propose", **result.to_json()}
    if result.proposal is None:
        _emit(args, cli, document, f"Proposta non creata: {result.reason}\n")
        return (
            cli.ExitCode.POLICY_DENIED
            if result.status is ProposalStatus.BLOCKED
            else cli.ExitCode.PARTIAL
        )
    proposal = result.proposal
    if store.latest("proposal", proposal.id) is None:
        store.put("proposal", proposal.id, proposal.to_json())
    _emit(args, cli, document, _proposal_text(proposal, result.reason))
    return cli.ExitCode.OK if proposal.executable else cli.ExitCode.PARTIAL


def _proposal_text(proposal, reason: str) -> str:
    lines = [
        f"Proposta {proposal.id} ({'eseguibile' if proposal.executable else 'SOLO PIANO: manca il diff'})",
        f"  intento: {proposal.intent}",
        (
            f"  base: {proposal.base_sha[:12]}  rischio: {proposal.risk_level}  "
            f"fiducia: {proposal.confidence}  origine: {proposal.origin}"
        ),
        "  file:",
    ]
    lines += [
        f"    {c.kind:<6} {c.path}  [{', '.join(c.evidence)}]" for c in proposal.changes
    ]
    lines += ["  piano di test:"] + [f"    {' '.join(c)}" for c in proposal.test_plan]
    lines += ["  rischi:"] + [
        f"    - {r}" for r in proposal.risks or ("nessuno rilevato",)
    ]
    lines.append(
        "  Nulla è stato applicato. Prossimo passo: autonomy run --id " + proposal.id
    )
    return "\n".join(lines) + "\n"


# ── list / show ──


def _state(proposal_id: str, store, approvals) -> str:
    run = store.latest("run", proposal_id)
    if run is None:
        return "proposed"
    applied = store.latest("applied", proposal_id)
    if applied is not None:
        return "applied"
    request = approvals.latest_request(proposal_id)
    if request is None:
        return "validated"
    return f"approval_{approvals.status(request.id)}"


def _list(args, root, state_dir, cli, config, store, approvals, manager) -> int:
    items = []
    for proposal_id in store.ids("proposal"):
        data = store.latest("proposal", proposal_id)
        items.append(
            {
                "id": proposal_id,
                "intent": data["intent"],
                "base_sha": data["base_sha"],
                "risk_level": data["risk_level"],
                "executable": data["diff"] is not None,
                "state": _state(proposal_id, store, approvals),
            }
        )
    document = {
        "command": "autonomy",
        "action": "list",
        "total": len(items),
        "items": items,
    }
    lines = [f"Proposte: {len(items)}"]
    lines += [
        f"  {i['id']} {i['state']:<26} [{i['risk_level']}] {i['intent']}" for i in items
    ]
    _emit(args, cli, document, "\n".join(lines) + "\n")
    return cli.ExitCode.OK


def _show(args, root, state_dir, cli, config, store, approvals, manager) -> int:
    proposal = _proposal(args, store, cli)
    run = store.latest("run", proposal.id)
    request = approvals.latest_request(proposal.id)
    events = approvals.proposal_events(proposal.id)
    for event in events:  # il nonce del grant non esce mai da qui
        event["payload"] = sorted(event["payload"])
    document = {
        "command": "autonomy",
        "action": "show",
        "state": _state(proposal.id, store, approvals),
        "proposal": proposal.to_json(),
        "run": run,
        "approval": {
            "request": request.to_json() if request else None,
            "status": str(approvals.status(request.id)) if request else None,
            "events": events,
        },
    }
    text = _proposal_text(proposal, "ok")
    if run is not None:
        text += _run_text(run)
    if request is not None:
        text += f"Approvazione {request.id}: {approvals.status(request.id)}\n"
        text += "".join(
            f"  {e['type']} da {e['actor']} {e['occurred_at']}\n" for e in events
        )
    _emit(args, cli, document, text)
    return cli.ExitCode.OK


# ── run ──


def _dependents(root: Path, state_dir: Path):
    """File → numero di moduli dipendenti, dal grafo F015; None se assente o superato."""
    from monthasdevmind.knowledge.local_index import StaleGraphError, load_code_graph
    from monthasdevmind.recommendations.generator import dependents_from_graph

    try:
        return dependents_from_graph(load_code_graph(root, state_dir))
    except (FileNotFoundError, StaleGraphError):
        return None


def _run(args, root, state_dir, cli, config, store, approvals, manager) -> int:
    from monthasdevmind.autonomy.testing import TestExecutor, TestPlan
    from monthasdevmind.autonomy.validation import ChangeValidator
    from monthasdevmind.autonomy.workspace import WorkspaceError

    proposal = _proposal(args, store, cli)
    if not proposal.executable:
        raise _fail(cli, cli.ExitCode.USAGE, "diff_missing")
    _require_accepted(root, state_dir, cli, proposal)
    if manager.head() != proposal.base_sha:
        raise _fail(cli, cli.ExitCode.SOURCE_CHANGED, "base_stale")
    plan = TestPlan(
        proposal.test_plan,
        timeout_seconds=float(config.command_timeout),
        max_output_bytes=config.max_output_bytes,
    )
    executor = TestExecutor()
    lease = manager.create(proposal.id, proposal.base_sha)
    recorded = False
    try:
        baseline = None
        if args.baseline:
            baseline = executor.run(lease.path, plan, tree=manager.tree(lease))
            if manager.tree(lease) != baseline.workspace_tree:
                # i test della base hanno sporcato il workspace: il confronto non vale più
                manager.cleanup(proposal.id, discard=True)
                raise _fail(
                    cli, cli.ExitCode.CONFIGURATION, "baseline_changed_workspace"
                )
        try:
            head_tree = manager.apply_patch(lease, proposal.diff)
        except WorkspaceError:
            # il diff non si applica: il workspace è ancora la base, non resta in giro
            manager.cleanup(proposal.id)
            raise
        changed = manager.changed_files(lease)
        report = executor.run(lease.path, plan, tree=head_tree)
        after = manager.tree(lease)
        validation = ChangeValidator(is_forbidden=_forbidden(root)).validate(
            proposal,
            base_sha=lease.base_sha,
            head_tree=head_tree,
            changed_files=changed,
            test_report=report,
            tree_after_tests=after,
            baseline_report=baseline,
            dependents=_dependents(root, state_dir),
        )
        target = manager.current_branch() or "detached"
        summary = {
            "diff_summary": [f"{kind}:{path}" for path, kind in changed],
            "tests": [
                {
                    "argv": list(r.argv),
                    "status": str(r.status),
                    "exit_code": r.exit_code,
                }
                for r in report.results
            ],
            "blockers": list(validation.blockers),
            "unknown": list(validation.unknown),
            "risks": list(validation.residual_risks),
        }
        request = approvals.request(
            proposal_id=proposal.id,
            base_sha=lease.base_sha,
            head_tree=head_tree,
            action="apply_working_tree",
            target=target,
            summary=summary,
            ttl=timedelta(hours=config.approval_ttl_hours),
        )
        run = {
            "proposal_id": proposal.id,
            "workspace": lease.to_json(),
            "head_tree": head_tree,
            "tree_after_tests": after,
            "changed_files": [list(c) for c in changed],
            "tests": report.to_json(),
            "baseline": baseline.to_json() if baseline else None,
            "validation": validation.to_json(),
            "approval_request": request.id,
            "git_commands": [c.to_json() for c in manager.commands],
        }
        store.put("run", proposal.id, run)
        recorded = True
    finally:
        if not recorded:
            # giro interrotto prima dell'esito: la copia isolata contiene solo il diff
            # della proposta, quindi non resta in giro a sembrare lavoro a mano
            manager.cleanup(proposal.id, discard=True)
    document = {"command": "autonomy", "action": "run", **run}
    _emit(args, cli, document, _run_text(run))
    return (
        cli.ExitCode.OK
        if validation.recommendation == "ready_for_review"
        else cli.ExitCode.PARTIAL
    )


def _run_text(run) -> str:
    validation = run["validation"]
    lines = [
        (
            f"Giro nel workspace isolato ({run['workspace']['branch']}): "
            + (
                "PRONTA PER LA REVISIONE"
                if validation["recommendation"] == "ready_for_review"
                else "BLOCCATA"
            )
        ),
        "  test:",
    ]
    for result in run["tests"]["results"]:
        code = "" if result["exit_code"] is None else f" (exit {result['exit_code']})"
        lines.append(f"    {result['status']:<20} {' '.join(result['argv'])}{code}")
    lines.append("  controlli:")
    for check in validation["checks"]:
        mark = " BLOCCANTE" if check["blocker"] else ""
        lines.append(
            f"    {check['status']:<8} {check['id']}: {check['summary']}{mark}"
        )
    lines.append(
        f"  Fermo in attesa di una decisione umana (richiesta {run['approval_request']}).\n"
        f"  Decidi con: autonomy decide --id {run['proposal_id']} "
        "--decision approve|reject|request_changes --actor NOME"
    )
    return "\n".join(lines) + "\n"


# ── decide / apply / revoke / cleanup ──


def _decide(args, root, state_dir, cli, config, store, approvals, manager) -> int:
    proposal = _proposal(args, store, cli)
    if args.decision is None:
        raise _fail(cli, cli.ExitCode.USAGE, "decision_required")
    request = approvals.latest_request(proposal.id)
    if request is None:
        raise _fail(cli, cli.ExitCode.USAGE, "approval_request_not_found")
    decision = approvals.decide(
        request.id, args.decision, actor=args.actor, comment=args.comment
    )
    document = {"command": "autonomy", "action": "decide", **decision.to_json()}
    if document["grant"]:
        document["grant"].pop("nonce")  # resta nel registro locale, non in uscita
    text = f"Decisione registrata: {decision.decision} da {decision.actor}\n"
    if decision.grant is not None:
        text += (
            f"  Permesso monouso valido fino a {decision.grant.expires_at.isoformat()} "
            f"per: {decision.grant.action} su {decision.grant.target}\n"
            f"  Applica con: autonomy apply --id {proposal.id} --enable\n"
        )
    _emit(args, cli, document, text)
    return cli.ExitCode.OK


def _apply(args, root, state_dir, cli, config, store, approvals, manager) -> int:
    proposal = _proposal(args, store, cli)
    run = store.latest("run", proposal.id)
    if run is None:
        raise _fail(cli, cli.ExitCode.USAGE, "run_required")
    grant = approvals.active_grant(proposal.id)
    if grant is None or grant.request_id != run["approval_request"]:
        # il permesso vale solo per l'ultimo giro: quello che la persona ha letto
        raise _fail(cli, cli.ExitCode.POLICY_DENIED, "no_valid_grant")
    _require_accepted(root, state_dir, cli, proposal)
    if manager.head() != proposal.base_sha:
        raise _fail(cli, cli.ExitCode.SOURCE_CHANGED, "base_stale")
    if not manager.is_clean():
        raise _fail(cli, cli.ExitCode.SOURCE_CHANGED, "repository_dirty")
    if not manager.check_applies(proposal.diff):
        raise _fail(cli, cli.ExitCode.SOURCE_CHANGED, "patch_does_not_apply")
    pristine = manager.is_clean(untracked=True)
    check = approvals.consume(
        grant.nonce,
        proposal_id=proposal.id,
        base_sha=proposal.base_sha,
        head_tree=run["head_tree"],
        action="apply_working_tree",
        target=manager.current_branch() or "detached",
    )
    if not check.allowed:
        raise _fail(cli, cli.ExitCode.POLICY_DENIED, check.reason)
    manager.apply_to_repository(proposal.diff)
    if pristine:
        verified = manager.repository_tree() == run["head_tree"]
        note = (
            "albero identico a quello validato"
            if verified
            else "ALBERO DIVERSO dal validato"
        )
    else:
        verified = None
        note = "non confrontabile: nella copia di lavoro ci sono file non tracciati"
    applied = {"proposal_id": proposal.id, "verified": verified, "note": note}
    store.put("applied", proposal.id, applied)
    document = {"command": "autonomy", "action": "apply", **applied}
    text = (
        f"Applicata alla copia di lavoro, senza commit: {note}.\n"
        "  Rivedi con git diff; annulla con git checkout -- . (e rimuovi i file nuovi).\n"
    )
    _emit(args, cli, document, text)
    return cli.ExitCode.OK if verified is not False else cli.ExitCode.PARTIAL


def _revoke(args, root, state_dir, cli, config, store, approvals, manager) -> int:
    proposal = _proposal(args, store, cli)
    count = approvals.revoke(proposal.id, actor=args.actor)
    document = {"command": "autonomy", "action": "revoke", "revoked": count}
    _emit(args, cli, document, f"Permessi revocati: {count}\n")
    return cli.ExitCode.OK


def _cleanup(args, root, state_dir, cli, config, store, approvals, manager) -> int:
    proposal = _proposal(args, store, cli)
    run = store.latest("run", proposal.id)
    result = manager.cleanup(
        proposal.id,
        expected_tree=run["tree_after_tests"] if run else None,
        discard=args.discard,
    )
    document = {"command": "autonomy", "action": "cleanup", **result.to_json()}
    text = f"Workspace: {result.state} ({result.reason})\n"
    if result.reason == "workspace_dirty":
        text += "  Contiene modifiche non registrate: ripeti con --discard per eliminarle.\n"
    _emit(args, cli, document, text)
    return (
        cli.ExitCode.OK
        if result.removed or result.reason == "already_clean"
        else (cli.ExitCode.POLICY_DENIED)
    )


def _prepare_pr(args, root, state_dir, cli, config, store, approvals, manager) -> int:
    """Solo anteprima, sul ramo già creato dalla validazione."""
    from monthasdevmind.autonomy.pr_preparation import (
        PullRequestPreparer,
        ScmWriteGateway,
    )

    proposal = _proposal(args, store, cli)
    _require_accepted(root, state_dir, cli, proposal)
    draft = PullRequestPreparer(store, approvals, ScmWriteGateway(manager)).prepare(
        proposal
    )
    text = f"Bozza locale: {draft.head} → {draft.base}\nMessaggio suggerito: {draft.title}\n{draft.body}\n"
    _emit(
        args,
        cli,
        {"command": "autonomy", "action": "prepare-pr", **draft.to_json()},
        text,
    )
    return cli.ExitCode.OK
