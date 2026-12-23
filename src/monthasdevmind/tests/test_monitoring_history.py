"""F027 — storico delle analisi: append, pagine, doppioni, confronto, ritenzione, scope."""

import os
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from monthasdevmind.monitoring.history import (
    AnalysisHistory,
    AnalysisHistoryError,
    AnalysisRunRecord,
    DuplicateRunError,
    HistoryQuery,
)
from monthasdevmind.private_fs import is_private

T0 = datetime(2026, 12, 23, 6, 0, tzinfo=UTC)


def record(n, *, kind="index", status="ok", counts=None, refs=(), minutes=None):
    start = T0 + timedelta(minutes=n if minutes is None else minutes)
    return AnalysisRunRecord(
        run_id=f"run-{n:03d}",
        kind=kind,
        trigger="schedule",
        status=status,
        started_at=start,
        finished_at=start + timedelta(seconds=5),
        duration_ms=5000,
        snapshot="a" * 40,
        counts=counts or {"indexed": n},
        artifact_refs=tuple(refs),
    )


@pytest.fixture
def history(tmp_path):
    return AnalysisHistory(tmp_path / "analyses.sqlite", project_id="repo-a")


def test_append_then_get_returns_the_same_record(history):
    assert history.append(record(1)) is True
    assert history.get("run-001") == record(1)
    assert history.get("assente") is None


def test_query_pages_in_stable_order_from_most_recent(history):
    for n in range(1, 8):
        history.append(record(n))
    first, cursor = history.query(HistoryQuery(limit=3))
    assert [r.run_id for r in first] == ["run-007", "run-006", "run-005"]
    second, cursor = history.query(HistoryQuery(limit=3, cursor=cursor))
    third, end = history.query(HistoryQuery(limit=3, cursor=cursor))
    assert [r.run_id for r in second + third] == [
        "run-004",
        "run-003",
        "run-002",
        "run-001",
    ]
    assert end is None


def test_query_orders_same_instant_by_run_id(history):
    for n in (3, 1, 2):
        history.append(record(n, minutes=0))
    page, _ = history.query(HistoryQuery(limit=2))
    rest, _ = history.query(HistoryQuery(limit=2, cursor=_))
    assert [r.run_id for r in page + rest] == ["run-001", "run-002", "run-003"]


def test_query_filters_by_kind_status_and_interval(history):
    history.append(record(1))
    history.append(record(2, kind="quality"))
    history.append(record(3, status="failed"))
    assert [r.run_id for r in history.query(HistoryQuery(kind="quality"))[0]] == [
        "run-002"
    ]
    assert [r.run_id for r in history.query(HistoryQuery(status="failed"))[0]] == [
        "run-003"
    ]
    window = HistoryQuery(
        since=T0 + timedelta(minutes=2), until=T0 + timedelta(minutes=3)
    )
    assert [r.run_id for r in history.query(window)[0]] == ["run-002"]
    assert history.query(HistoryQuery(snapshot="b" * 40))[0] == []


def test_duplicate_run_id_same_content_is_noop_and_different_content_conflicts(history):
    history.append(record(1))
    assert history.append(record(1)) is False
    with pytest.raises(DuplicateRunError):
        history.append(record(1, status="failed"))
    assert history.get("run-001").status == "ok"


def test_record_rejects_running_status_and_absolute_artifacts():
    with pytest.raises(AnalysisHistoryError, match="status_not_final"):
        record(1, status="running")
    with pytest.raises(AnalysisHistoryError, match="artifact_ref_outside_state"):
        record(1, refs=["../fuori.json"])
    with pytest.raises(AnalysisHistoryError, match="count_not_integer"):
        record(1, counts={"x": 1.5})


def test_compare_two_runs_reports_delta_and_missing_measure_as_none(history):
    history.append(record(1, counts={"findings": 10, "solo_prima": 1}))
    history.append(record(2, counts={"findings": 7}))
    result = history.compare("run-001", "run-002")
    assert result["comparable"] is True
    assert result["counts"]["findings"] == {"first": 10, "second": 7, "delta": -3}
    assert result["counts"]["solo_prima"] == {"first": 1, "second": None, "delta": None}
    with pytest.raises(AnalysisHistoryError, match="run_not_found"):
        history.compare("run-001", "assente")


def test_series_counts_come_from_persisted_records(history):
    history.append(record(1))
    history.append(record(2, status="failed"))
    history.append(record(3, kind="quality"))
    series = history.series()
    assert series == [
        {"day": "2026-12-23", "kind": "index", "runs": 2,
         "by_status": {"failed": 1, "ok": 1}, "duration_ms": 10000},
        {"day": "2026-12-23", "kind": "quality", "runs": 1,
         "by_status": {"ok": 1}, "duration_ms": 5000},
    ]  # fmt: skip
    with sqlite3.connect(history.path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 3


def test_purge_removes_only_records_outside_policy(history):
    for n in range(1, 6):
        history.append(record(n))
    removed = history.purge(before=T0 + timedelta(minutes=4), keep_last=0)
    assert removed == 3
    assert [r.run_id for r in history.query()[0]] == ["run-005", "run-004"]


def test_purge_keeps_the_most_recent_even_if_old(history):
    for n in range(1, 4):
        history.append(record(n))
    assert history.purge(before=T0 + timedelta(days=1), keep_last=2) == 1
    assert [r.run_id for r in history.query()[0]] == ["run-003", "run-002"]


def test_records_are_append_only_outside_purge(history):
    history.append(record(1))
    with sqlite3.connect(history.path) as conn:
        with pytest.raises(sqlite3.DatabaseError, match="append_only"):
            conn.execute("UPDATE runs SET status = 'failed'")
        with pytest.raises(sqlite3.DatabaseError, match="append_only"):
            conn.execute("DELETE FROM runs")
    assert history.get("run-001").status == "ok"


def test_broken_artifact_keeps_the_record_valid(tmp_path):
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "c-e.json").write_text("{}")
    history = AnalysisHistory(tmp_path / "analyses.sqlite", project_id="repo-a")
    item = record(1, refs=["reports/c-e.json", "reports/sparito.json"])
    history.append(item)
    assert history.broken_refs(history.get("run-001")) == ("reports/sparito.json",)
    document = item.to_json(broken=history.broken_refs(item))
    assert document["artifact_refs"] == [
        {"ref": "reports/c-e.json", "broken": False},
        {"ref": "reports/sparito.json", "broken": True},
    ]


def test_projects_in_the_same_file_do_not_see_each_other(tmp_path):
    a = AnalysisHistory(tmp_path / "analyses.sqlite", project_id="repo-a")
    b = AnalysisHistory(tmp_path / "analyses.sqlite", project_id="repo-b")
    a.append(record(1))
    b.append(
        record(1, status="failed")
    )  # stesso run_id, progetto diverso: nessun conflitto
    b.append(record(2))
    assert [r.run_id for r in a.query()[0]] == ["run-001"]
    assert a.get("run-002") is None and a.get("run-001").status == "ok"
    assert a.purge(before=T0 + timedelta(days=1)) == 1
    assert len(b.query()[0]) == 2


def test_history_file_is_private_and_schema_versioned(history):
    if os.name == "posix":
        assert is_private(history.path)
    with sqlite3.connect(history.path) as conn:
        conn.execute("UPDATE meta SET value = '99' WHERE key = 'schema_version'")
    with pytest.raises(AnalysisHistoryError, match="schema_version_unsupported"):
        AnalysisHistory(history.path, project_id="repo-a")
