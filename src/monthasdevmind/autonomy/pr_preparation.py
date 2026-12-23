"""F037. Bozza deterministica sul ramo isolato esistente, senza scritture SCM."""

import os
from dataclasses import asdict, dataclass
from typing import Any

from ..observability import redact
from .approval import ApprovalError, ApprovalService
from .proposals import ChangeProposal
from .store import AutonomyStore
from .validation import _tool_of
from .workspace import WorkspaceManager

_CHECKS = {
    "binding",
    "scope",
    "forbidden_files",
    "tests",
    "ruff",
    "new_tests",
    "security_policy",
    "impact_review",
    "workspace_drift",
}


def _safe(value: str) -> str:
    return " ".join(redact(value).split())


def _same_path(reported: str, expected: Any) -> bool:
    """Git scrive i percorsi con la barra dritta anche su Windows: si confrontano normalizzati."""
    return os.path.normcase(os.path.normpath(reported)) == os.path.normcase(
        os.path.normpath(str(expected))
    )


@dataclass(frozen=True)
class PullRequestDraft:
    """Il ramo esiste già. I messaggi sono suggerimenti, non commit eseguiti."""

    title: str
    body: str
    labels: tuple[str, ...]
    commits: tuple[str, ...]
    base: str
    base_sha: str
    head: str
    head_tree: str
    proposal_id: str
    approval_request: str
    checks: tuple[dict[str, Any], ...]
    test_evidence: tuple[str, ...]
    rollback: str
    schema_version: int = 1
    dry_run: bool = True

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


class ScmWriteGateway:
    """In modalità 5B nessuna scrittura è disponibile, neppure con un grant."""

    def __init__(self, manager: WorkspaceManager) -> None:
        self.manager = manager

    def verify(self, proposal: ChangeProposal, run: dict[str, Any], target: str) -> str:
        """Confronta indice e file con l'albero approvato senza usare add o write-tree."""
        m = self.manager
        lease = m.lease(proposal.id)
        if (
            not lease
            or lease.to_json() != run["workspace"]
            or lease.base_sha != proposal.base_sha
        ):
            raise ApprovalError("workspace_unavailable")
        path = m._active(lease)
        if lease.branch != m._paths(proposal.id)[2] or target == lease.branch:
            raise ApprovalError("branch_mismatch")
        env = {
            "GIT_OPTIONAL_LOCKS": "0",
            "GIT_ALLOW_PROTOCOL": "",
            "GIT_NO_LAZY_FETCH": "1",
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "core.fsmonitor",
            "GIT_CONFIG_VALUE_0": "false",
        }
        for cwd, branch in [(m.repository, target), (path, lease.branch)]:

            def read(*args: str, cwd=cwd) -> str:
                return m._git(*args, cwd=cwd, env=env).stdout.strip()

            if (
                not _same_path(read("rev-parse", "--show-toplevel"), cwd)
                or read("rev-parse", "--verify", "HEAD") != proposal.base_sha
            ):
                raise ApprovalError("base_stale")
            if read("symbolic-ref", "--short", "HEAD") != branch:
                raise ApprovalError("branch_mismatch")
            status = read(
                "status",
                "--porcelain=v1",
                "--untracked-files=all",
                "--ignore-submodules=none",
            )
            if cwd == m.repository:
                if status:
                    raise ApprovalError("repository_dirty")
                continue
            if any(line.startswith("??") for line in status.splitlines()):
                raise ApprovalError("workspace_dirty")
            for mode in (["--cached", run["head_tree"]], []):
                if m._git(
                    "diff",
                    "--no-ext-diff",
                    "--no-textconv",
                    "--quiet",
                    "--ignore-submodules=none",
                    *mode,
                    "--",
                    cwd=cwd,
                    env=env,
                    check=False,
                ).returncode:
                    raise ApprovalError("workspace_dirty")
        return lease.branch


class PullRequestPreparer:
    """Rilegge il registro locale senza consumare il permesso di applicazione."""

    def __init__(
        self, store: AutonomyStore, approvals: ApprovalService, scm: ScmWriteGateway
    ) -> None:
        self.store = store
        self.approvals = approvals
        self.scm = scm

    def prepare(self, proposal: ChangeProposal) -> PullRequestDraft:
        grant = self.approvals.active_grant(proposal.id)
        if grant is None:
            raise ApprovalError("no_valid_grant")
        run = self.store.latest("run", proposal.id)
        if not run:
            raise ApprovalError("run_required")
        try:
            if (
                grant.request_id != run["approval_request"]
                or grant.action != "apply_working_tree"
                or grant.proposal_id != proposal.id
                or grant.base_sha != proposal.base_sha
                or grant.head_tree != run["head_tree"]
                or grant.target == "detached"
            ):
                raise ApprovalError("grant_mismatch")
            _validate(proposal, run)
            summary = self.approvals.get(grant.request_id).summary
            v = run["validation"]
            if summary != {
                "diff_summary": [
                    f"{kind}:{path}" for path, kind in run["changed_files"]
                ],
                "tests": [
                    {key: r[key] for key in ("argv", "status", "exit_code")}
                    for r in run["tests"]["results"]
                ],
                "blockers": v["blockers"],
                "unknown": v["unknown"],
                "risks": v["residual_risks"],
            }:
                raise ApprovalError("approval_summary_mismatch")
            head = self.scm.verify(proposal, run, grant.target)
            if self.approvals.active_grant(proposal.id) != grant:
                raise ApprovalError("no_valid_grant")
            return _draft(proposal, run, grant.target, head)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise ApprovalError("invalid_validation_record") from exc


def _validate(p: ChangeProposal, run: dict[str, Any]) -> None:
    v = run["validation"]
    checks = v["checks"]
    if (
        v["blockers"]
        or v["recommendation"] != "ready_for_review"
        or any(c["blocker"] for c in checks)
        or len(checks) != len(_CHECKS)
        or {c["id"] for c in checks} != _CHECKS
    ):
        raise ApprovalError("validation_blocked")
    if (
        run["proposal_id"] != p.id
        or v["proposal_id"] != p.id
        or v["base_sha"] != p.base_sha
        or not run["tests"]["results"]
        or not run["head_tree"]
        == run["tree_after_tests"]
        == v["head_tree"]
        == run["tests"]["workspace_tree"]
        or sorted(run["changed_files"])
        != sorted([c.path, str(c.kind)] for c in p.changes)
    ):
        raise ApprovalError("validation_mismatch")


def _draft(
    p: ChangeProposal, run: dict[str, Any], base: str, head: str
) -> PullRequestDraft:
    v = run["validation"]
    tests = []
    for name, key in (("Base", "baseline"), ("Proposta", "tests")):
        report = run[key]
        if report is None:
            tests.append(f"{name}: non eseguita")
            continue
        for i, r in enumerate(report["results"], 1):
            tool, sub = _tool_of(r["argv"])
            label = (
                "ruff check"
                if (tool, sub) == ("ruff", "check")
                else tool
                if tool in ("pytest", "ruff")
                else "comando"
            )
            tests.append(f"{name} #{i}: {r['status']} (exit {r['exit_code']}, {label})")
    checks = []
    for c in v["checks"]:
        refs = (
            [_safe(x) for x in c["evidence"]]
            if c["id"] not in ("tests", "ruff")
            else [_safe(x.split(" -> ")[-1]) for x in c["evidence"] if " -> " in x]
        )
        checks.append(
            {
                "id": c["id"],
                "status": c["status"],
                "summary": _safe(c["summary"]),
                "evidence": refs,
            }
        )
    scope = _safe(p.intent)
    title = f"{p.id}: {scope[:80]}"
    rollback = "Prima del commit, scartare la bozza e usare autonomy cleanup sulla copia isolata dopo aver verificato le modifiche."
    lines = [
        "## Scopo",
        scope,
        "## Modifiche",
        *[f"- {kind}: {_safe(path)}" for path, kind in run["changed_files"]],
        "## Test",
        *tests,
        "## Controlli",
    ]
    for c in checks:
        lines.append(f"- {c['id']} [{c['status']}]: {c['summary']}")
        lines.extend("  - " + x for x in c["evidence"])
    lines.extend(
        [
            "## Rischi",
            f"Livello: {p.risk_level}",
            *[_safe(x) for x in v["residual_risks"]],
            "## Checklist",
            "- [ ] Riesaminare diff e controlli incerti",
            "- [ ] Verificare il ramo di destinazione e le protezioni prima di pubblicare",
            "## Riferimenti",
            p.id,
            p.recommendation_id,
            run["approval_request"],
            p.base_sha,
            run["head_tree"],
            "## Ripristino",
            rollback,
        ]
    )
    return PullRequestDraft(
        title,
        "\n".join(lines),
        ("review", f"risk-{p.risk_level}"),
        (title,),
        _safe(base),
        p.base_sha,
        head,
        run["head_tree"],
        p.id,
        run["approval_request"],
        tuple(checks),
        tuple(tests),
        rollback,
    )
