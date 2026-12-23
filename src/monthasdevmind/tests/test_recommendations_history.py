"""F030 — storico delle raccomandazioni (event store append-only)."""

import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from monthasdevmind.intelligence.quality import (
    PluginResult,
    QualityFinding,
    QualityReport,
)
from monthasdevmind.observability import CorrelationContext
from monthasdevmind.private_fs import is_private
from monthasdevmind.recommendations.generator import (
    GenerationInput,
    RecommendationGenerator,
)
from monthasdevmind.recommendations.history import (
    EventType,
    HistoryError,
    InvalidTransitionError,
    RecommendationNotFoundError,
    RecommendationQuery,
    RecommendationRepository,
    VersionConflictError,
)


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)

    def __call__(self):
        self.now += timedelta(minutes=1)
        return self.now


def _result(snapshot, *specs, complete=True):
    """specs: (regola, riga, file); il simbolo è ricavato dalla riga a blocchi di 100."""
    findings = [
        QualityFinding(f, line, 0, rule, "warning", f"m {rule}", "x", "ast")
        for rule, line, f in specs
    ]
    report = QualityReport(
        findings, [PluginResult("ast", "ok" if complete else "failed")]
    )
    gen = RecommendationGenerator(symbol_at=lambda f, line: f"f{line // 100}")
    return gen.generate(GenerationInput(snapshot, quality=report))


@pytest.fixture
def repo(tmp_path):
    return RecommendationRepository(
        tmp_path / "h.sqlite", project_id="p1", clock=Clock()
    )


def _record(repo, result):
    return repo.record_snapshot(result, actor="tester", origin="test")


def test_history_create_and_valid_transitions_rebuild_state(repo, tmp_path):
    summary = _record(repo, _result("s1", ("MDM001", 10, "a.py")))
    (stream,) = summary.created
    repo.append(stream, "accepted", expected_version=1, actor="owner", origin="cli")
    repo.append(
        stream, EventType.IMPLEMENTED, expected_version=2, actor="owner", origin="cli"
    )
    view = repo.get(stream)
    assert str(view.status) == "implemented" and view.version == 3
    events = repo.events(stream)
    assert [str(e.type) for e in events] == ["created", "accepted", "implemented"]
    assert [e.version for e in events] == [1, 2, 3]
    assert all(e.actor and e.origin for e in events)
    assert is_private(tmp_path / "h.sqlite")


@pytest.mark.parametrize(
    ("steps", "bad"),
    [
        ((), "implemented"),  # open -> implemented senza accettazione
        (("rejected",), "accepted"),
        (("dismissed",), "dismissed"),
        (("accepted", "implemented"), "updated"),
    ],
)
def test_history_invalid_transition_is_domain_error(repo, steps, bad):
    (stream,) = _record(repo, _result("s1", ("MDM001", 10, "a.py"))).created
    for i, step in enumerate(steps, start=1):
        repo.append(stream, step, expected_version=i, actor="a", origin="o")
    with pytest.raises(InvalidTransitionError):
        repo.append(stream, bad, expected_version=len(steps) + 1, actor="a", origin="o")
    assert repo.get(stream).version == len(steps) + 1  # nulla scritto


def test_history_rejects_manual_created_unknown_event_and_missing_stream(repo):
    (stream,) = _record(repo, _result("s1", ("MDM001", 10, "a.py"))).created
    with pytest.raises(HistoryError, match="use_record_snapshot"):
        repo.append(stream, "created", expected_version=1, actor="a", origin="o")
    with pytest.raises(HistoryError, match="invalid_event"):
        repo.append(stream, "reopened", expected_version=1, actor="a", origin="o")
    with pytest.raises(RecommendationNotFoundError):
        repo.append("rh-nessuno", "accepted", expected_version=1, actor="a", origin="o")
    with pytest.raises(RecommendationNotFoundError):
        repo.get("rh-nessuno")


def test_history_version_conflict_between_two_connections(repo, tmp_path):
    (stream,) = _record(repo, _result("s1", ("MDM001", 10, "a.py"))).created
    other = RecommendationRepository(tmp_path / "h.sqlite", project_id="p1")
    seen_a, seen_b = repo.get(stream).version, other.get(stream).version
    repo.append(stream, "accepted", expected_version=seen_a, actor="a", origin="o")
    with pytest.raises(VersionConflictError) as error:
        other.append(
            stream, "dismissed", expected_version=seen_b, actor="b", origin="o"
        )
    assert (error.value.expected, error.value.current) == (1, 2)
    assert str(repo.get(stream).status) == "accepted"


def test_history_events_are_append_only_in_the_database(repo, tmp_path):
    _record(repo, _result("s1", ("MDM001", 10, "a.py")))
    conn = sqlite3.connect(tmp_path / "h.sqlite")
    with pytest.raises(sqlite3.DatabaseError, match="append_only"):
        conn.execute("UPDATE events SET type = 'implemented'")
    with pytest.raises(sqlite3.DatabaseError, match="append_only"):
        conn.execute("DELETE FROM events")
    conn.close()


def test_history_supersede_keeps_history_and_requires_existing_successor(repo):
    s = _record(repo, _result("s1", ("MDM001", 10, "a.py"), ("MDM003", 210, "b.py")))
    old, new = sorted(
        s.created, key=lambda x: repo.get(x).recommendation.rule_id != "MDM001"
    )
    with pytest.raises(HistoryError, match="superseded_by_required"):
        repo.append(old, "superseded", expected_version=1, actor="a", origin="o")
    with pytest.raises(RecommendationNotFoundError):
        repo.append(
            old,
            "superseded",
            expected_version=1,
            actor="a",
            origin="o",
            payload={"superseded_by": "rh-fantasma"},
        )
    repo.append(
        old,
        "superseded",
        expected_version=1,
        actor="a",
        origin="o",
        payload={"superseded_by": new},
    )
    view = repo.get(old)
    assert str(view.status) == "superseded" and view.superseded_by == new
    assert len(repo.events(old)) == 2  # la storia resta
    again = _record(repo, _result("s2", ("MDM001", 10, "a.py")))
    assert again.skipped_superseded == [old] and not again.created


def test_history_same_snapshot_twice_adds_zero_events(repo, tmp_path):
    result = _result("s1", ("MDM001", 10, "a.py"), ("MDM004", 120, "a.py"))
    _record(repo, result)
    conn = sqlite3.connect(tmp_path / "h.sqlite")
    before = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    summary = _record(repo, result)
    assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == before == 2
    assert len(summary.unchanged) == 2 and not summary.created and not summary.updated
    conn.close()


def test_history_recurrence_after_line_shift_links_same_stream(repo):
    (stream,) = _record(repo, _result("s1", ("MDM001", 10, "a.py"))).created
    summary = _record(repo, _result("s2", ("MDM001", 14, "a.py")))  # riga spostata
    assert summary.updated == [stream] and not summary.created
    view = repo.get(stream)
    assert (
        view.snapshots == 2
        and view.first_snapshot == "s1"
        and view.last_snapshot == "s2"
    )
    assert view.recommendation.evidence[0].line == 14


def test_history_recurrence_of_rejected_does_not_reopen(repo):
    (stream,) = _record(repo, _result("s1", ("MDM001", 10, "a.py"))).created
    repo.append(stream, "rejected", expected_version=1, actor="a", origin="o")
    summary = _record(repo, _result("s2", ("MDM001", 10, "a.py")))
    assert summary.observed_closed == [stream]
    assert str(repo.get(stream).status) == "rejected"


def test_history_recurrence_after_implemented_is_a_linked_regression(repo):
    (stream,) = _record(repo, _result("s1", ("MDM001", 10, "a.py"))).created
    repo.append(stream, "accepted", expected_version=1, actor="a", origin="o")
    repo.append(stream, "implemented", expected_version=2, actor="a", origin="o")
    summary = _record(repo, _result("s2", ("MDM001", 10, "a.py")))
    (new,) = summary.regressions
    view = repo.get(new)
    assert (
        view.regression and view.recurrence_of == stream and str(view.status) == "open"
    )
    assert str(repo.get(stream).status) == "implemented"
    assert repo.trend()["regressions"] == 1


def test_history_missing_from_snapshot_is_never_auto_implemented(repo):
    (stream,) = _record(repo, _result("s1", ("MDM001", 10, "a.py"))).created
    _record(repo, _result("s2", complete=False))
    _record(repo, _result("s3"))
    assert str(repo.get(stream).status) == "open"
    assert repo.get(stream).version == 1


def test_history_query_filters_pagination_and_trend(repo):
    specs = [("MDM001", 100 * i + 10, f"m{i}.py") for i in range(5)] + [
        ("MDM004", 10, "x.py")
    ]
    created = _record(repo, _result("s1", *specs)).created
    nesting = next(x for x in created if repo.get(x).recommendation.rule_id == "MDM004")
    repo.append(nesting, "accepted", expected_version=1, actor="a", origin="o")
    first = repo.query(RecommendationQuery(limit=4))
    assert first.total == 6 and len(first.items) == 4 and first.next_offset == 4
    second = repo.query(RecommendationQuery(limit=4, offset=4))
    assert len(second.items) == 2 and second.next_offset is None
    assert {v.stream_id for v in first.items + second.items} == set(created)
    assert repo.query(RecommendationQuery(status="accepted")).total == 1
    assert repo.query(RecommendationQuery(category="complexity")).total == 1
    assert repo.query(RecommendationQuery(rule_id="MDM001")).total == 5
    trend = repo.trend()
    assert trend["by_status"] == {"accepted": 1, "open": 5}
    assert {"category": "maintainability", "status": "open", "count": 5} in trend[
        "by_category_status"
    ]
    with pytest.raises(HistoryError, match="invalid_limit"):
        RecommendationQuery(limit=0)
    with pytest.raises(HistoryError, match="invalid_status"):
        RecommendationQuery(status="chiuso")


def test_history_correlation_id_recorded_and_filterable(repo):
    with CorrelationContext.start("corr-1"):
        (a,) = _record(repo, _result("s1", ("MDM001", 10, "a.py"))).created
    (b,) = _record(repo, _result("s2", ("MDM004", 10, "b.py"))).created
    assert repo.events(a)[0].correlation_id == "corr-1"
    page = repo.query(RecommendationQuery(correlation_id="corr-1"))
    assert [v.stream_id for v in page.items] == [a] and b != a


def test_history_project_scope_isolated_in_same_file(repo, tmp_path):
    (stream,) = _record(repo, _result("s1", ("MDM001", 10, "a.py"))).created
    other = RecommendationRepository(tmp_path / "h.sqlite", project_id="p2")
    assert other.query().total == 0
    with pytest.raises(RecommendationNotFoundError):
        other.get(stream)
    with pytest.raises(RecommendationNotFoundError):
        other.append(stream, "accepted", expected_version=1, actor="a", origin="o")


def test_history_rejects_secret_in_actor_and_payload(repo):
    (stream,) = _record(repo, _result("s1", ("MDM001", 10, "a.py"))).created
    with pytest.raises(HistoryError, match="invalid_actor"):
        repo.append(
            stream, "accepted", expected_version=1, actor="token=abc123", origin="o"
        )
    with pytest.raises(HistoryError, match="secret_in_payload"):
        repo.append(
            stream,
            "accepted",
            expected_version=1,
            actor="a",
            origin="o",
            payload={"note": "ghp_" + "A1b2C3d4" * 5},
        )
    assert repo.get(stream).version == 1


def test_history_retention_removes_only_whole_terminal_streams_and_logs(repo, tmp_path):
    a, b = _record(
        repo, _result("s1", ("MDM001", 10, "a.py"), ("MDM004", 10, "b.py"))
    ).created
    repo.append(a, "rejected", expected_version=1, actor="a", origin="o")
    out = repo.purge_terminal_before(datetime(2027, 1, 1, tzinfo=UTC), actor="owner")
    assert out == {"streams": 1, "events": 2}
    with pytest.raises(RecommendationNotFoundError):
        repo.get(a)
    assert repo.get(b).version == 1  # aperto: intatto
    conn = sqlite3.connect(tmp_path / "h.sqlite")
    assert conn.execute("SELECT streams, events, actor FROM purges").fetchall() == [
        (1, 2, "owner")
    ]
    with pytest.raises(sqlite3.DatabaseError, match="append_only"):
        conn.execute("DELETE FROM purges")
    with pytest.raises(sqlite3.DatabaseError, match="append_only"):
        conn.execute(
            "DELETE FROM events"
        )  # il guardiano si richiude dopo la ritenzione
    conn.close()


def test_history_unsupported_schema_and_unavailable_store(tmp_path):
    path = tmp_path / "h.sqlite"
    RecommendationRepository(path, project_id="p")
    conn = sqlite3.connect(path)
    conn.execute("UPDATE meta SET value = '99' WHERE key = 'schema_version'")
    conn.commit()
    conn.close()
    with pytest.raises(HistoryError, match="unsupported_schema_version"):
        RecommendationRepository(path, project_id="p")
    (tmp_path / "dir.sqlite").mkdir()
    with pytest.raises(HistoryError, match="history_unavailable"):
        RecommendationRepository(tmp_path / "dir.sqlite", project_id="p")
