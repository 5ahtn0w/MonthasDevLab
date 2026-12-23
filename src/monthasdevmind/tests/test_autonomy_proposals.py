"""F032 — proposte: tipi di modifica, base superata, diff e percorsi invalidi, identità."""

from datetime import UTC, datetime

import pytest

from monthasdevmind.autonomy.proposals import (
    ChangeKind,
    ChangeProposal,
    ChangeProposalGenerator,
    FileChange,
    ProposalError,
    ProposalStatus,
    parse_unified_diff,
    validate_relative_path,
)
from monthasdevmind.recommendations.generator import (
    Category,
    Confidence,
    Effort,
    EvidenceRef,
    Recommendation,
    Severity,
)

NOW = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
BASE = "a" * 40

UPDATE = """diff --git a/pkg/mod.py b/pkg/mod.py
index 1111111..2222222 100644
--- a/pkg/mod.py
+++ b/pkg/mod.py
@@ -1,3 +1,3 @@
 def f():
-    return 1
+    return 2
 # fine
"""
CREATE = """diff --git a/tests/test_mod.py b/tests/test_mod.py
new file mode 100644
index 0000000..3333333
--- /dev/null
+++ b/tests/test_mod.py
@@ -0,0 +1,2 @@
+def test_f():
+    assert True
"""
DELETE = """diff --git a/old.py b/old.py
deleted file mode 100644
index 4444444..0000000
--- a/old.py
+++ /dev/null
@@ -1 +0,0 @@
-x = 1
"""


def rec(**kw):
    base = {
        "id": "rec-1",
        "fingerprint": "fp-1",
        "snapshot_id": "s",
        "rule_id": "MDM001",
        "source": "ast",
        "category": Category.MAINTAINABILITY,
        "severity": Severity.HIGH,
        "title": "funzione troppo complessa",
        "description": "f ha complessità 30",
        "target": "pkg/mod.py::f",
        "affected_files": ("pkg/mod.py",),
        "evidence": (EvidenceRef("finding", "ast", "MDM001", "pkg/mod.py", 1),),
        "proposed_solution": "spezzare f",
        "verification_steps": ("quality senza MDM001 su f",),
        "confidence": Confidence.HIGH,
        "hypothesis": False,
        "effort": Effort.SMALL,
        "impact": 3,
        "change_risk": "low",
    }
    base.update(kw)
    return Recommendation(**base)


def gen(**kw):
    return ChangeProposalGenerator(clock=lambda: NOW, **kw)


def make(diff=UPDATE, status="accepted", base=BASE, head=BASE, generator=None, **kw):
    return (generator or gen()).generate(
        kw.pop("recommendation", rec()),
        recommendation_status=status,
        base_sha=base,
        head_sha=head,
        diff=diff,
        **kw,
    )


def test_proposal_update_ready_with_evidence_and_test_plan():
    result = make()
    assert result.status is ProposalStatus.READY
    proposal = result.proposal
    assert proposal.id.startswith("cp-") and len(proposal.id) == 19
    assert proposal.requires_approval is True
    (change,) = proposal.changes
    assert (change.path, change.kind) == ("pkg/mod.py", ChangeKind.UPDATE)
    assert change.evidence == ("finding|MDM001|pkg/mod.py|1",)
    assert "uv run pytest -q" in change.verification
    assert proposal.test_plan[0] == ("uv", "run", "pytest", "-q")
    assert proposal.risk_level == "low" and proposal.confidence == "high"
    assert proposal.success_criteria[-1] == "quality senza MDM001 su f"


def test_proposal_create_outside_affected_files_cites_recommendation_and_flags_risk():
    proposal = make(diff=UPDATE + CREATE).proposal
    kinds = {c.path: c for c in proposal.changes}
    assert kinds["tests/test_mod.py"].kind is ChangeKind.CREATE
    assert kinds["tests/test_mod.py"].evidence == ("recommendation:rec-1",)
    assert any("tests/test_mod.py: fuori dai file" in r for r in proposal.risks)


def test_proposal_delete_is_high_risk_and_says_so():
    proposal = make(diff=DELETE).proposal
    assert proposal.changes[0].kind is ChangeKind.DELETE
    assert proposal.risk_level == "high"
    assert any("eliminazione" in r for r in proposal.risks)


@pytest.mark.parametrize(
    ("status", "base", "head", "reason"),
    [
        ("open", BASE, BASE, "recommendation_not_accepted"),
        ("accepted", None, BASE, "base_missing"),
        ("accepted", "HEAD", "HEAD", "base_missing"),
        ("accepted", BASE, "b" * 40, "base_stale"),
    ],
)
def test_proposal_blocked_without_valid_fresh_base(status, base, head, reason):
    result = make(status=status, base=base, head=head)
    assert (result.status, result.reason) == (ProposalStatus.BLOCKED, reason)
    assert result.proposal is None


def test_proposal_id_is_deterministic_and_changes_with_base_intent_or_diff():
    first = make().proposal
    assert make().proposal.id == first.id
    assert make(base="c" * 40, head="c" * 40).proposal.id != first.id
    assert make(intent="altro intento").proposal.id != first.id
    assert make(diff=UPDATE.replace("return 2", "return 3")).proposal.id != first.id


def test_proposal_is_immutable_and_roundtrips_json():
    proposal = make(diff=UPDATE + CREATE).proposal
    with pytest.raises(AttributeError):
        proposal.diff = "x"
    assert ChangeProposal.from_json(proposal.to_json()) == proposal
    with pytest.raises(ProposalError, match="unsupported_schema_version"):
        ChangeProposal.from_json({**proposal.to_json(), "schema_version": 99})


@pytest.mark.parametrize(
    "path",
    [
        "../x.py",
        "/etc/passwd",
        "a/../../x",
        "C:/x.py",
        "a\\b.py",
        ".git/config",
        "",
        "./a.py",
    ],
)
def test_validate_relative_path_rejects_escapes(path):
    with pytest.raises(ProposalError):
        validate_relative_path(path)


def test_validate_relative_path_accepts_normal_paths():
    assert validate_relative_path("src/pkg/mod.py") == "src/pkg/mod.py"


@pytest.mark.parametrize(
    "diff",
    [
        "",
        "non è un diff\n",
        UPDATE.replace("@@ -1,3 +1,3 @@", "@@ -1,4 +1,3 @@"),  # conteggi sbagliati
        UPDATE.replace("b/pkg/mod.py\n@@", "b/../fuori.py\n@@"),
        UPDATE.replace(
            "--- a/pkg/mod.py\n+++ b/pkg/mod.py", "--- a/pkg/mod.py\n+++ b/pkg/altro.py"
        ),
        UPDATE.replace("index 1111111..2222222 100644", "rename from pkg/mod.py"),
        UPDATE.replace(
            "index 1111111..2222222 100644", "old mode 100644\nnew mode 100755"
        ),
        "diff --git a/b.bin b/b.bin\nBinary files a/b.bin and b/b.bin differ\n",
        UPDATE + UPDATE,  # stesso file due volte
        UPDATE.split("@@")[0],  # intestazione senza hunk
    ],
)
def test_parse_unified_diff_rejects_invalid(diff):
    with pytest.raises(ProposalError):
        parse_unified_diff(diff)


def test_parse_unified_diff_lists_files_in_order():
    assert parse_unified_diff(CREATE + UPDATE + DELETE) == (
        ("old.py", ChangeKind.DELETE),
        ("pkg/mod.py", ChangeKind.UPDATE),
        ("tests/test_mod.py", ChangeKind.CREATE),
    )


def test_proposal_rejects_denied_path_and_secret_in_diff():
    with pytest.raises(ProposalError, match="path_forbidden"):
        make(generator=gen(is_denied=lambda p: p == "pkg/mod.py"))
    leaked = UPDATE.replace("return 2", 'return "ghp_' + "a" * 30 + '"')
    with pytest.raises(ProposalError, match="secret_in_proposal"):
        make(diff=leaked)


def test_proposal_requires_test_plan_and_evidence():
    with pytest.raises(ProposalError, match="test_plan_required"):
        make(test_plan=())
    with pytest.raises(ProposalError, match="evidence_required"):
        FileChange("a.py", "update", "perché", (), "pytest")
    with pytest.raises(ProposalError, match="rationale_required"):
        FileChange("a.py", "update", " ", ("e",), "pytest")


def test_proposal_without_diff_is_plan_only_and_ambiguous_target_needs_input():
    plan = make(diff=None)
    assert plan.status is ProposalStatus.PLAN_ONLY and plan.reason == "diff_missing"
    assert plan.proposal.diff is None and not plan.proposal.executable
    assert plan.proposal.origin == "plan"
    ambiguous = make(diff=None, recommendation=rec(affected_files=(), evidence=()))
    assert (ambiguous.status, ambiguous.reason) == (
        ProposalStatus.NEEDS_INPUT,
        "target_ambiguous",
    )


class _Adapter:
    name = "fake"

    def __init__(self, out):
        self.out = out

    def draft(self, recommendation, base_sha):
        if isinstance(self.out, Exception):
            raise self.out
        return self.out


def test_adapter_diff_goes_through_same_validator_and_lowers_confidence():
    good = make(diff=None, generator=gen(adapter=_Adapter(UPDATE))).proposal
    assert good.origin == "adapter:fake" and good.confidence == "low"
    assert any("adapter" in r for r in good.risks)
    with pytest.raises(ProposalError, match="invalid_diff"):
        make(diff=None, generator=gen(adapter=_Adapter("spazzatura")))


def test_adapter_failure_does_not_stop_the_baseline():
    result = make(diff=None, generator=gen(adapter=_Adapter(RuntimeError("giù"))))
    assert result.status is ProposalStatus.PLAN_ONLY
    assert result.diagnostics == ("adapter_failed:RuntimeError",)


# ── il controllo deve vedere esattamente ciò che git applicherebbe ──

HIDDEN = (
    "diff --git a/__pycache__/x.pth b/__pycache__/x.pth\nnew file mode 100644\n"
    "@@ -0,0 +1 @@\n+import os\n"
)


@pytest.mark.parametrize(
    "diff",
    [
        HIDDEN + CREATE.split("\n", 2)[2],  # file nascosto prima delle righe ---/+++
        CREATE.replace(
            "new file mode 100644", "new file mode 120000"
        ),  # link simbolico
        CREATE.replace("new file mode 100644", "new file mode 160000"),  # sottomodulo
        UPDATE.replace("--- a/", "riga qualunque\n--- a/", 1),
        UPDATE.replace("diff --git a/pkg/mod.py", "diff --git a/altro.py", 1),
        UPDATE.replace("+++ b/pkg/mod.py", "+++ b/pkg/mod.py\t2020-01-01", 1),
    ],
)
def test_diff_with_anything_git_would_read_differently_is_refused(diff):
    with pytest.raises(ProposalError) as error:
        parse_unified_diff(diff)
    assert error.value.code == "invalid_diff"


def test_plain_git_headers_are_still_accepted():
    with_index = UPDATE.replace(
        "--- a/pkg/mod.py", "index 1234567..89abcde 100644\n--- a/pkg/mod.py", 1
    )
    assert parse_unified_diff(with_index) == parse_unified_diff(UPDATE)
    executable = CREATE.replace("new file mode 100644", "new file mode 100755")
    assert parse_unified_diff(executable)[0][1] == "create"
