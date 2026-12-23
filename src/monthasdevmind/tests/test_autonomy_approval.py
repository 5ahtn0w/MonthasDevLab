"""F036 — approvazione: decisioni, scadenza, revoca, monouso, scope, registro immutabile."""

import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from monthasdevmind.autonomy.approval import (
    ApprovalError,
    ApprovalService,
    Decision,
    RequestStatus,
)
from monthasdevmind.private_fs import is_private

T0 = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
SCOPE = {
    "proposal_id": "cp-0123456789abcdef",
    "base_sha": "a" * 40,
    "head_tree": "b" * 40,
    "action": "apply_working_tree",
    "target": "feature/x",
}
SUMMARY = {
    "diff_summary": ["update:pkg/mod.py"],
    "tests": [{"argv": ["uv", "run", "pytest"], "status": "passed", "exit_code": 0}],
    "blockers": [],
    "unknown": [],
    "risks": [],
}


class Clock:
    def __init__(self):
        self.now = T0

    def __call__(self):
        return self.now

    def advance(self, **kw):
        self.now += timedelta(**kw)


@pytest.fixture
def env(tmp_path):
    clock = Clock()
    counter = iter(f"nonce-{i}" for i in range(100))
    service = ApprovalService(
        tmp_path / "state" / "autonomy.sqlite",
        project_id="repo-x",
        clock=clock,
        nonce_factory=lambda: next(counter),
    )
    return service, clock


def ask(service, summary=SUMMARY, hours=72, **scope):
    return service.request(
        **{**SCOPE, **scope}, summary=summary, ttl=timedelta(hours=hours)
    )


def use(service, nonce, **scope):
    return service.consume(nonce, **{**SCOPE, **scope})


def test_approve_issues_scoped_single_use_grant(env):
    service, _ = env
    request = ask(service)
    assert service.status(request.id) is RequestStatus.PENDING
    decision = service.decide(request.id, "approve", actor="ada", comment="ok")
    grant = decision.grant
    assert service.status(request.id) is RequestStatus.APPROVED
    assert {k: getattr(grant, k) for k in SCOPE} == SCOPE
    assert grant.expires_at == T0 + timedelta(hours=1)
    assert service.active_grant(SCOPE["proposal_id"]) == grant
    assert use(service, grant.nonce).allowed
    again = use(service, grant.nonce)
    assert (again.allowed, again.reason) == (False, "grant_already_used")
    assert service.active_grant(SCOPE["proposal_id"]) is None


def test_reject_and_request_changes_issue_no_grant(env):
    service, _ = env
    rejected = service.decide(ask(service).id, Decision.REJECT, actor="ada")
    assert rejected.grant is None
    changes = ask(service)
    assert service.decide(changes.id, "request_changes", actor="ada").grant is None
    assert service.status(changes.id) is RequestStatus.CHANGES_REQUESTED
    assert service.active_grant(SCOPE["proposal_id"]) is None


@pytest.mark.parametrize("actor", [None, "", "   ", "x" * 65])
def test_decision_without_actor_is_refused(env, actor):
    service, _ = env
    request = ask(service)
    with pytest.raises(ApprovalError, match="actor_required"):
        service.decide(request.id, "approve", actor=actor)
    assert service.status(request.id) is RequestStatus.PENDING


def test_no_decision_before_expiry_is_never_an_approval(env):
    service, clock = env
    request = ask(service, hours=2)
    clock.advance(hours=2)
    assert service.status(request.id) is RequestStatus.EXPIRED
    assert service.active_grant(SCOPE["proposal_id"]) is None
    with pytest.raises(ApprovalError, match="request_expired"):
        service.decide(request.id, "approve", actor="ada")
    assert not use(service, "nonce-0").allowed


def test_grant_expires(env):
    service, clock = env
    grant = service.decide(ask(service).id, "approve", actor="ada").grant
    clock.advance(minutes=59)
    assert service.active_grant(SCOPE["proposal_id"]) == grant
    clock.advance(minutes=1)
    assert use(service, grant.nonce).reason == "grant_expired"


def test_grant_never_outlives_its_request(env):
    service, _ = env
    request = ask(service, hours=1)
    grant = service.decide(
        request.id, "approve", actor="ada", grant_ttl=timedelta(days=9)
    ).grant
    assert grant.expires_at == request.expires_at


def test_revoke_invalidates_grant_and_is_counted(env):
    service, _ = env
    grant = service.decide(ask(service).id, "approve", actor="ada").grant
    with pytest.raises(ApprovalError, match="actor_required"):
        service.revoke(SCOPE["proposal_id"], actor="")
    assert service.revoke(SCOPE["proposal_id"], actor="ada") == 1
    assert use(service, grant.nonce).reason == "grant_revoked"
    assert service.revoke(SCOPE["proposal_id"], actor="ada") == 0


@pytest.mark.parametrize(
    "override",
    [
        {"proposal_id": "cp-ffffffffffffffff"},
        {"base_sha": "c" * 40},
        {"head_tree": "d" * 40},
        {"action": "merge"},
        {"target": "main"},
    ],
)
def test_scope_mismatch_denies_and_does_not_burn_the_grant(env, override):
    service, _ = env
    grant = service.decide(ask(service).id, "approve", actor="ada").grant
    check = use(service, grant.nonce, **override)
    assert not check.allowed
    assert check.reason in ("grant_scope_mismatch", "grant_unknown")
    assert use(service, grant.nonce).allowed  # lo scope giusto vale ancora


def test_unknown_nonce_is_denied(env):
    service, _ = env
    service.decide(ask(service).id, "approve", actor="ada")
    assert use(service, "inventato").reason == "grant_unknown"


def test_request_changes_invalidates_earlier_grants_of_the_proposal(env):
    service, _ = env
    grant = service.decide(ask(service).id, "approve", actor="ada").grant
    service.decide(ask(service).id, "request_changes", actor="ada")
    assert use(service, grant.nonce).reason == "grant_superseded"


def test_a_request_is_decided_once(env):
    service, _ = env
    request = ask(service)
    service.decide(request.id, "reject", actor="ada")
    with pytest.raises(ApprovalError, match="already_decided"):
        service.decide(request.id, "approve", actor="ada")
    with pytest.raises(ApprovalError, match="invalid_decision"):
        service.decide(ask(service).id, "forse", actor="ada")
    with pytest.raises(ApprovalError, match="request_not_found"):
        service.decide("ar-nonesiste", "approve", actor="ada")


def test_approval_with_blockers_is_refused_but_rejection_is_allowed(env):
    service, _ = env
    request = ask(service, summary={**SUMMARY, "blockers": ["tests"]})
    with pytest.raises(ApprovalError, match="validation_blocked"):
        service.decide(request.id, "approve", actor="ada")
    assert service.decide(request.id, "reject", actor="ada").grant is None


@pytest.mark.parametrize("action", ["merge", "push", "git_commit", "apply"])
def test_merge_and_other_actions_are_never_approvable(env, action):
    service, _ = env
    with pytest.raises(ApprovalError, match="action_not_approvable"):
        ask(service, action=action)


def test_request_needs_the_full_summary_and_a_future_expiry(env):
    service, _ = env
    with pytest.raises(ApprovalError, match="summary_incomplete"):
        ask(service, summary={"diff_summary": []})
    with pytest.raises(ApprovalError, match="invalid_expiry"):
        ask(service, hours=0)
    with pytest.raises(ApprovalError, match="invalid_request"):
        ask(service, target=" ")


def test_audit_is_append_only_with_utc_timestamps(env):
    service, _ = env
    request = ask(service)
    service.decide(request.id, "approve", actor="ada", comment="token=abc123456 visto")
    events = service.events(request.id)
    assert [e["type"] for e in events] == ["requested", "approved"]
    assert events[1]["actor"] == "ada"
    assert events[1]["occurred_at"].endswith("+00:00")
    assert "abc123456" not in events[1]["payload"]["comment"]
    with sqlite3.connect(service.path) as conn:
        for statement in (
            "UPDATE approval_events SET actor = 'altro'",
            "DELETE FROM approval_events",
        ):
            with pytest.raises(sqlite3.DatabaseError, match="append_only"):
                conn.execute(statement)
    assert service.events(request.id) == events


def test_latest_request_and_store_permissions(env):
    service, _ = env
    assert service.latest_request(SCOPE["proposal_id"]) is None
    first = ask(service)
    second = ask(service)
    assert first.id != second.id
    assert service.latest_request(SCOPE["proposal_id"]).id == second.id
    assert is_private(service.path)


def test_later_run_or_rejection_supersedes_an_earlier_grant(env):
    service, _ = env
    grant = service.decide(ask(service).id, "approve", actor="ada").grant
    assert service.active_grant(SCOPE["proposal_id"]) is not None
    second = ask(service)  # un giro nuovo sulla stessa proposta, stesso albero
    assert service.active_grant(SCOPE["proposal_id"]) is None
    service.decide(second.id, "reject", actor="ada")
    assert use(service, grant.nonce).reason == "grant_superseded"
    # l'approvazione dell'ultimo giro, invece, vale
    third = service.decide(ask(service).id, "approve", actor="ada").grant
    assert use(service, third.nonce).allowed
