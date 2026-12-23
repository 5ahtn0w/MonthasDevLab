"""F041 — servizio: aggregazione, dati parziali e assenti, paginazione, sola lettura."""

import hashlib
from datetime import UTC, datetime

import pytest

from monthasdevmind.dashboard.service import (
    RECOMMENDATION_SCHEMA,
    SCHEMA,
    DashboardRequestError,
    DashboardService,
    DashboardSources,
    SourceUnavailable,
    local_sources,
)
from monthasdevmind.recommendations.generator import (
    Category,
    Confidence,
    Effort,
    GenerationResult,
    Recommendation,
    Severity,
)
from monthasdevmind.recommendations.history import RecommendationRepository

NOW = datetime(2026, 12, 22, 19, 30, tzinfo=UTC)
XSS = "<script>alert('x')</script>"


def rec(n, severity=Severity.MEDIUM, category=Category.MAINTAINABILITY, title=None):
    return Recommendation(
        id=f"rec-{n:03d}",
        fingerprint=f"fp-{n:03d}",
        snapshot_id="snap-1",
        rule_id="MDM001",
        source="ast",
        category=category,
        severity=severity,
        title=title or f"raccomandazione {n}",
        description="d",
        target=f"pkg/m{n}.py::f",
        affected_files=(f"pkg/m{n}.py",),
        evidence=(),
        proposed_solution="p",
        verification_steps=("v",),
        confidence=Confidence.HIGH,
        hypothesis=False,
        effort=Effort.SMALL,
        impact=n % 5,
        change_risk="low",
    )


@pytest.fixture
def history(tmp_path):
    def build(recommendations):
        repo = RecommendationRepository(
            tmp_path / "recommendations.sqlite", project_id="repo-x", clock=lambda: NOW
        )
        repo.record_snapshot(
            GenerationResult("snap-1", tuple(recommendations), (), True, {}),
            actor="t",
            origin="test",
        )
        return repo

    return build


QUALITY = {
    "complete": True,
    "counts": {"total": 2, "by_severity": {"warning": 2}, "by_tool": {"ast": 2}},
    "tools": [
        {"name": "ast", "status": "ok", "reason": "", "truncated": False, "findings": 2}
    ],
}
ERRORS = [
    {
        "at": "2026-12-22T10:00:00Z",
        "level": "ERROR",
        "operation": "index",
        "code": "x",
        "message": "primo",
        "correlation_id": "c1",
    },
    {
        "at": "2026-12-22T11:00:00Z",
        "level": "DENIED",
        "operation": "git_push",
        "code": "y",
        "message": "secondo",
        "correlation_id": None,
    },
]


def sources(repo=None, **override):
    def missing():
        raise SourceUnavailable("recommendation_history_missing")

    base = {
        "status": lambda: {
            "indexed": True,
            "files": 3,
            "chunks": 10,
            "vectors": 10,
            "complete": True,
        },
        "views": (lambda: repo.views()) if repo else missing,
        "trend": (lambda: repo.trend()) if repo else missing,
        "quality": lambda: QUALITY,
        "errors": lambda: ERRORS,
        "head": lambda: "abc1234",
    }
    base.update(override)
    return DashboardSources(**base)


def service(tmp_path, repo=None, **override):
    return DashboardService(tmp_path, sources(repo, **override), clock=lambda: NOW)


def test_snapshot_aggregates_every_section_with_complete_data(tmp_path, history):
    repo = history([rec(1, Severity.HIGH), rec(2, Severity.LOW)])
    doc = service(tmp_path, repo).snapshot().to_json()
    assert doc["schema"] == SCHEMA and doc["generated_at"] == "2026-12-22T19:30:00Z"
    assert doc["repository"] == {
        "name": tmp_path.name,
        "root": str(tmp_path),
        "head": "abc1234",
    }
    assert doc["degraded"] == [] and doc["refresh_seconds"] == 5
    s = doc["sections"]
    assert list(s) == [
        "status",
        "recommendations",
        "trend",
        "quality",
        "recent_analyses",
        "pending_approvals",
        "errors",
    ]
    assert s["status"] == {
        "state": "ok",
        "diagnostics": ["freshness_unchecked"],
        "data": {
            "indexed": True,
            "files": 3,
            "chunks": 10,
            "vectors": 10,
            "mode": "semantic",
        },
    }
    assert s["recommendations"]["state"] == "ok"
    assert s["recommendations"]["page"] == {
        "limit": 50,
        "next_cursor": None,
        "total": 2,
    }
    first, second = s["recommendations"]["data"]
    assert (first["rank"], second["rank"]) == (1, 2)
    assert first["severity"] == "high" and first["score"] > second["score"]
    assert set(first) == {
        "stream_id",
        "status",
        "category",
        "severity",
        "rule_id",
        "title",
        "target",
        "hypothesis",
        "updated_at",
        "regression",
        "score",
        "priority",
        "rank",
        "rank_reason",
        "breakdown",
    }
    assert first["updated_at"] == "2026-12-22T19:30:00Z"
    assert s["trend"]["state"] == "ok" and s["trend"]["data"]["total"] == 2
    assert s["trend"]["data"]["created_per_day"] == {"2026-12-22": 2}
    assert s["trend"]["data"]["by_category_status"] == [
        {"category": "maintainability", "status": "open", "count": 2}
    ]
    assert s["quality"]["state"] == "ok" and s["quality"]["data"]["complete"] is True
    assert s["errors"]["state"] == "ok"
    assert [e["message"] for e in s["errors"]["data"]] == ["secondo", "primo"]
    assert s["errors"]["data"][0]["correlation_id"] == ""


def test_sections_not_connected_yet_are_unavailable_never_empty(tmp_path):
    s = service(tmp_path).snapshot().to_json()["sections"]
    assert s["recent_analyses"] == {
        "state": "unavailable",
        "diagnostics": ["analysis_history_missing"],
        "data": [],
    }
    assert s["pending_approvals"] == {
        "state": "unavailable",
        "diagnostics": ["autonomy_missing"],
        "data": [],
    }


def test_absent_source_is_unavailable_and_existing_empty_source_is_empty(
    tmp_path, history
):
    absent = service(tmp_path).snapshot().to_json()
    assert absent["sections"]["recommendations"]["state"] == "unavailable"
    assert absent["sections"]["recommendations"]["diagnostics"] == [
        "recommendation_history_missing"
    ]
    assert absent["sections"]["trend"]["state"] == "unavailable"
    assert absent["degraded"] == [
        {
            "code": "recommendation_history_missing",
            "detail": "recommendations",
            "hint_command": "monthasdevmind recommendations record",
        }
    ]
    empty = service(tmp_path, history([]), errors=list).snapshot().to_json()
    assert empty["sections"]["recommendations"]["state"] == "empty"
    assert empty["sections"]["recommendations"]["diagnostics"] == []
    assert empty["sections"]["trend"]["state"] == "empty"
    assert empty["sections"]["errors"]["state"] == "empty"
    assert empty["degraded"] == []


def test_partial_backend_degrades_one_section_and_keeps_the_others(tmp_path, history):
    def broken():
        raise OSError("disco")

    partial_quality = {
        **QUALITY,
        "complete": False,
        "tools": [
            *QUALITY["tools"],
            {"name": "graph", "status": "unavailable", "reason": "StaleGraphError"},
            {"name": "ruff", "status": "unavailable", "reason": "not_installed"},
        ],
    }
    doc = (
        service(
            tmp_path,
            history([rec(1)]),
            quality=lambda: partial_quality,
            errors=broken,
            status=lambda: {
                "indexed": True,
                "files": 1,
                "chunks": 4,
                "vectors": 0,
                "complete": False,
            },
        )
        .snapshot()
        .to_json()
    )
    s = doc["sections"]
    assert s["quality"]["state"] == "partial"
    assert s["quality"]["diagnostics"] == [
        "tool_unavailable:graph",
        "tool_unavailable:ruff",
        "graph_stale",
    ]
    assert s["errors"]["state"] == "error"
    assert s["errors"]["diagnostics"] == ["read_failed:OSError"]
    assert s["status"]["state"] == "partial"
    assert s["status"]["diagnostics"] == ["index_incomplete", "freshness_unchecked"]
    assert s["status"]["data"]["mode"] == "lexical"
    assert s["recommendations"]["state"] == "ok"
    assert [d["code"] for d in doc["degraded"]] == ["index_incomplete", "graph_stale"]


def test_repository_never_indexed_says_so(tmp_path):
    doc = service(tmp_path, status=lambda: {"indexed": False}).snapshot().to_json()
    assert doc["sections"]["status"] == {
        "state": "empty",
        "diagnostics": ["index_missing"],
        "data": {"indexed": False},
    }
    assert doc["degraded"][0]["hint_command"] == "monthasdevmind index"


def test_recommendations_pagination_walks_every_item_once_in_rank_order(
    tmp_path, history
):
    svc = service(tmp_path, history([rec(n) for n in range(1, 8)]))
    seen, cursor, pages = [], None, 0
    while True:
        page = svc.recommendations(cursor=cursor, limit=3).to_json()
        assert page["page"]["total"] == 7 and page["page"]["limit"] == 3
        seen += [r["rank"] for r in page["data"]]
        pages += 1
        cursor = page["page"]["next_cursor"]
        if cursor is None:
            break
    assert seen == [1, 2, 3, 4, 5, 6, 7] and pages == 3
    assert svc.recommendations().to_json()["page"]["next_cursor"] is None


def test_recommendations_filters_rank_inside_the_filtered_set(tmp_path, history):
    repo = history(
        [rec(1, category=Category.SECURITY), rec(2), rec(3, category=Category.SECURITY)]
    )
    svc = service(tmp_path, repo)
    only = svc.recommendations(category="security").to_json()
    assert [r["category"] for r in only["data"]] == ["security", "security"]
    assert [r["rank"] for r in only["data"]] == [1, 2] and only["page"]["total"] == 2
    assert svc.recommendations(status="accepted").to_json()["state"] == "empty"
    assert svc.recommendations(status="open").to_json()["page"]["total"] == 3


def test_recommendation_detail_joins_the_rank_row_with_the_engine_document(
    tmp_path, history
):
    repo = history([rec(n) for n in range(1, 8)])
    svc = service(tmp_path, repo)
    listed = svc.recommendations(limit=3, cursor="3").data[1]  # oltre la prima pagina
    detail = svc.recommendation(id=listed["stream_id"])
    document = detail.pop("recommendation")
    assert detail.pop("schema") == RECOMMENDATION_SCHEMA
    assert (
        detail == listed
    )  # stessa riga, stessa posizione della classifica senza filtri
    assert document["proposed_solution"] == "p"
    assert document["verification_steps"] == ["v"]
    assert document["evidence"] == [] and document["affected_files"]


def test_recommendation_detail_absent_is_none_and_bad_id_is_refused(tmp_path, history):
    svc = service(tmp_path, history([rec(1)]))
    assert svc.recommendation(id="rh-0000000000000000") is None
    assert service(tmp_path).recommendation(id="rh-1") is None  # storico mai scritto
    for bad in ("", "../x", "a b", "<script>", "x" * 129):
        with pytest.raises(DashboardRequestError) as refused:
            svc.recommendation(id=bad)
        assert refused.value.code == "invalid_id"


def test_recommendation_detail_read_failure_is_not_reported_as_absent(tmp_path):
    def broken():
        raise OSError("disco")

    with pytest.raises(OSError):
        service(tmp_path, views=broken).recommendation(id="rh-1")


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({"limit": 0}, "invalid_limit"),
        ({"limit": 101}, "invalid_limit"),
        ({"limit": "dieci"}, "invalid_limit"),
        ({"cursor": "-1"}, "invalid_cursor"),
        ({"cursor": "abc"}, "invalid_cursor"),
        ({"cursor": "999"}, "invalid_cursor"),
        ({"status": "inventato"}, "invalid_filter"),
        ({"category": "<b>"}, "invalid_filter"),
    ],
)
def test_invalid_page_requests_are_refused(tmp_path, history, kwargs, code):
    svc = service(tmp_path, history([rec(1)]))
    with pytest.raises(DashboardRequestError) as caught:
        svc.recommendations(**kwargs)
    assert caught.value.code == code


def test_errors_pagination_and_limits(tmp_path):
    rows = [
        {"at": f"2026-12-22T10:{m:02d}:00Z", "level": "ERROR", "message": str(m)}
        for m in range(5)
    ]
    svc = service(tmp_path, errors=lambda: rows)
    first = svc.errors(limit=2).to_json()
    assert [e["message"] for e in first["data"]] == ["4", "3"]
    assert first["page"] == {"limit": 2, "next_cursor": "2", "total": 5}
    last = svc.errors(cursor="4", limit=2).to_json()
    assert [e["message"] for e in last["data"]] == ["0"]
    assert last["page"]["next_cursor"] is None
    with pytest.raises(DashboardRequestError):
        svc.errors(limit=1000)


def test_repository_text_stays_text_in_the_snapshot(tmp_path, history):
    doc = service(tmp_path, history([rec(1, title=XSS)])).snapshot().to_json()
    assert doc["sections"]["recommendations"]["data"][0]["title"] == XSS


def test_quality_is_cached_until_the_index_changes_or_the_ttl_expires(tmp_path):
    calls, key, now = [], ["k1"], [0.0]

    def quality():
        calls.append(1)
        return QUALITY

    svc = DashboardService(
        tmp_path,
        sources(quality=quality, quality_key=lambda: key[0]),
        clock=lambda: NOW,
        monotonic=lambda: now[0],
        quality_ttl_seconds=60,
    )
    svc.quality()
    svc.quality()
    assert len(calls) == 1
    key[0] = "k2"  # indice rifatto
    svc.quality()
    assert len(calls) == 2
    now[0] = 61.0
    svc.quality()
    assert len(calls) == 3


def test_quality_failure_is_not_cached(tmp_path):
    state = {"fail": True}

    def quality():
        if state["fail"]:
            raise SourceUnavailable("index_missing")
        return QUALITY

    svc = service(tmp_path, quality=quality)
    assert svc.quality().state == "unavailable"
    state["fail"] = False
    assert svc.quality().state == "ok"


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_local_sources_never_create_or_modify_state(tmp_path, history):
    root, state = tmp_path / "repo", tmp_path / "state"
    root.mkdir()
    state.mkdir()
    svc = DashboardService(
        root, local_sources(root, state, project_id="repo-x"), clock=lambda: NOW
    )
    doc = svc.snapshot().to_json()
    assert list(state.iterdir()) == []  # nulla creato: né storico né indice
    s = doc["sections"]
    assert s["status"]["data"] == {"indexed": False}
    assert s["recommendations"]["state"] == "unavailable"
    assert s["quality"]["diagnostics"] == ["index_missing"]
    assert s["errors"]["diagnostics"] == ["error_log_missing"]
    assert doc["repository"]["head"] is None

    repo = RecommendationRepository(
        state / "recommendations.sqlite", project_id="repo-x", clock=lambda: NOW
    )
    repo.record_snapshot(
        GenerationResult("snap-1", (rec(1, title=XSS),), (), True, {}),
        actor="t",
        origin="t",
    )
    before = _digest(repo.path)
    doc = svc.snapshot().to_json()
    assert doc["sections"]["recommendations"]["data"][0]["title"] == XSS
    assert doc["sections"]["trend"]["data"]["total"] == 1
    assert _digest(repo.path) == before
    assert sorted(p.name for p in state.iterdir()) == ["recommendations.sqlite"]


def test_local_sources_read_denials_and_error_log_lines(tmp_path):
    root, state = tmp_path / "repo", tmp_path / "state"
    root.mkdir()
    state.mkdir()
    (state / "agents-audit.jsonl").write_text(
        '{"timestamp": "2026-12-22T10:00:00Z", "action": "git_push", "decision": "denied",'
        ' "reason": "hard_deny", "subject": "main", "correlation_id": "c1"}\n'
        '{"timestamp": "2026-12-22T10:01:00Z", "action": "read", "decision": "allowed"}\n'
        "riga rotta\n",
        encoding="utf-8",
    )
    log = state / "app.log"
    log.write_text(
        '{"timestamp": "2026-12-22T11:00:00Z", "level": "ERROR", "component": "index",'
        ' "event": "index_failed", "error": "OSError", "correlation_id": "c2"}\n'
        '{"timestamp": "2026-12-22T11:01:00Z", "level": "INFO", "event": "ok"}\n',
        encoding="utf-8",
    )
    svc = DashboardService(
        root,
        local_sources(root, state, log_file=log, project_id="p"),
        clock=lambda: NOW,
    )
    section = svc.errors().to_json()
    assert section["state"] == "ok" and section["page"]["total"] == 2
    assert section["data"] == [
        {
            "at": "2026-12-22T11:00:00Z",
            "level": "ERROR",
            "operation": "index",
            "code": "OSError",
            "message": "index_failed",
            "correlation_id": "c2",
        },
        {
            "at": "2026-12-22T10:00:00Z",
            "level": "DENIED",
            "operation": "git_push",
            "code": "hard_deny",
            "message": "main",
            "correlation_id": "c1",
        },
    ]
    (state / "agents-audit.jsonl").write_text(
        '{"timestamp": "t", "action": "read", "decision": "allowed"}\n',
        encoding="utf-8",
    )
    log.unlink()
    assert svc.errors().to_json()["state"] == "empty"


def test_pending_approvals_come_from_the_approval_registry_read_only(tmp_path):
    from datetime import timedelta

    from monthasdevmind.autonomy.approval import ApprovalService

    root, state = tmp_path / "repo", tmp_path / "state"
    root.mkdir()
    state.mkdir()
    svc = DashboardService(
        root, local_sources(root, state, project_id="repo-x"), clock=lambda: NOW
    )
    absent = svc.snapshot().to_json()["sections"]["pending_approvals"]
    assert absent == {
        "state": "unavailable",
        "diagnostics": ["autonomy_missing"],
        "data": [],
    }
    assert list(state.iterdir()) == []

    clock = [NOW]
    approvals = ApprovalService(
        state / "autonomy.sqlite", project_id="repo-x", clock=lambda: clock[0]
    )
    live = DashboardService(
        root,
        DashboardSources(
            **{
                **{
                    f: getattr(local_sources(root, state, project_id="repo-x"), f)
                    for f in ("status", "views", "trend", "quality", "errors")
                },
                "approvals": lambda: [r.to_json() for r in approvals.pending()],
            }
        ),
        clock=lambda: NOW,
    )
    assert live.pending_approvals().to_json() == {
        "state": "empty",
        "diagnostics": [],
        "data": [],
    }

    def ask(proposal, blockers=(), status="passed"):
        return approvals.request(
            proposal_id=proposal,
            base_sha="a" * 40,
            head_tree="b" * 40,
            action="apply_working_tree",
            target="feature/x",
            summary={
                "diff_summary": [f"update:{XSS}.py"],
                "tests": [{"argv": ["pytest"], "status": status, "exit_code": 0}],
                "blockers": list(blockers),
                "unknown": [],
                "risks": ["r1"],
            },
            ttl=timedelta(hours=2),
        )

    first = ask("cp-1111111111111111")
    decided = ask("cp-2222222222222222")
    clock[0] = NOW + timedelta(minutes=1)  # ordine per data di richiesta
    blocked = ask("cp-3333333333333333", blockers=["tests"], status="failed")
    approvals.decide(decided.id, "reject", actor="ada")
    before = _digest(approvals.path)
    section = live.pending_approvals().to_json()
    assert section["state"] == "ok"
    assert [r["request_id"] for r in section["data"]] == [first.id, blocked.id]
    row = section["data"][0]
    assert row == {
        "request_id": first.id,
        "proposal_id": "cp-1111111111111111",
        "action": "apply_working_tree",
        "target": "feature/x",
        "requested_at": "2026-12-22T19:30:00Z",
        "expires_at": "2026-12-22T21:30:00Z",
        "changed_files": [f"update:{XSS}.py"],
        "tests_passed": True,
        "blockers": [],
        "unknown": [],
        "risks": ["r1"],
        "decide_command": "monthasdevmind autonomy decide --id cp-1111111111111111",
    }
    assert section["data"][1]["tests_passed"] is False
    assert section["data"][1]["blockers"] == ["tests"]
    assert "nonce" not in str(section)
    assert _digest(approvals.path) == before  # leggere non scrive
    clock[0] = NOW + timedelta(
        hours=3
    )  # scadute senza decisione: non sono più in attesa
    assert live.pending_approvals().to_json()["state"] == "empty"


def test_proposal_gives_the_whole_diff_only_while_pending_and_never_writes(tmp_path):
    from datetime import timedelta

    from monthasdevmind.autonomy.approval import ApprovalService
    from monthasdevmind.autonomy.store import AutonomyStore

    root, state = tmp_path / "repo", tmp_path / "state"
    root.mkdir()
    state.mkdir()
    svc = DashboardService(
        root, local_sources(root, state, project_id="repo-x"), clock=lambda: NOW
    )
    pending, decided = "cp-1111111111111111", "cp-2222222222222222"
    assert svc.proposal(pending) is None  # nessun registro
    assert list(state.iterdir()) == []  # e chiedere non lo crea
    for bad in ("", "cp-1", "../autonomy", "cp-111111111111111g", pending + "0"):
        with pytest.raises(DashboardRequestError) as refused:
            svc.proposal(bad)
        assert refused.value.code == "invalid_id"

    path = state / "autonomy.sqlite"
    approvals = ApprovalService(path, project_id="repo-x")

    def ask(proposal):
        return approvals.request(
            proposal_id=proposal,
            base_sha="a" * 40,
            head_tree="b" * 40,
            action="apply_working_tree",
            target="feature/x",
            summary={
                "diff_summary": ["update:x.py"],
                "tests": [],
                "blockers": [],
                "unknown": [],
                "risks": [],
            },
            ttl=timedelta(days=3650),
        )

    ask(pending)
    approvals.decide(ask(decided).id, "reject", actor="ada")
    assert svc.proposal(pending) is None  # richiesta in attesa, archivio senza proposte

    diff = "diff --git a/x.py b/x.py\n" + "\n".join(
        f"+riga {i} {XSS}" for i in range(5000)
    )

    def document(proposal_id, text):
        return {
            "id": proposal_id,
            "intent": XSS,
            "rationale": "perché",
            "base_sha": "a" * 40,
            "risk_level": "low",
            "origin": "supplied",
            "diff": text,
            "evidence": ["non esce da qui"],
        }

    store = AutonomyStore(path, project_id="repo-x")
    store.put("proposal", pending, document(pending, "vecchio"))
    store.put("proposal", pending, document(pending, diff))
    store.put("proposal", decided, document(decided, diff))
    AutonomyStore(path, project_id="altra").put(
        "proposal", "cp-3333333333333333", document("cp-3333333333333333", diff)
    )
    before = _digest(path)
    assert svc.proposal(pending) == {
        "schema": "dashboard-proposal/0",
        "proposal_id": pending,
        "intent": XSS,
        "rationale": "perché",
        "base_sha": "a" * 40,
        "risk_level": "low",
        "origin": "supplied",
        "diff": diff,  # intero: 5001 righe, nessun tetto
    }
    assert svc.proposal(decided) is None  # già decisa: non è più in attesa
    assert (
        svc.proposal("cp-3333333333333333") is None
    )  # altro progetto, nessuna richiesta
    assert svc.proposal("cp-9999999999999999") is None
    store.put("proposal", pending, document(pending, None))  # solo piano, senza diff
    before = _digest(path)
    assert svc.proposal(pending)["diff"] is None
    assert _digest(path) == before  # leggere non scrive
