"""F022 giro completo (comando ``memory`` → strumento ``memory`` → agente) e F030↔F027."""

import argparse
import asyncio
import json
from pathlib import Path

import pytest

from monthasdevmind import cli as cli_module
from monthasdevmind import cli_monitor, cli_recommendations
from monthasdevmind.agents.base import AgentRequest
from monthasdevmind.agents.memory import MEMORY_FILE
from monthasdevmind.agents.specialists import CodeReviewerAgent
from monthasdevmind.agents.tools import TOOL_SPECS, execute_tool
from monthasdevmind.cli import ExitCode, main
from monthasdevmind.config import AppConfig
from monthasdevmind.monitoring.git_watcher import GitChangeWatcher
from monthasdevmind.monitoring.history import (
    AnalysisHistory,
    AnalysisRunRecord,
    HistoryQuery,
)
from monthasdevmind.monitoring.scheduler import JobOutcome
from monthasdevmind.monitoring.service import MonitorService, MonitorSettings
from monthasdevmind.observability import CorrelationContext
from monthasdevmind.private_fs import is_private, private_dir
from monthasdevmind.tests.test_monitoring_service import Clock, FakeGit

BRANCHES = "".join(
    f"    if a == {i}:\n        b += {i}\n    elif c == {i}:\n        b -= {i}\n"
    for i in range(30)
)


def _repo(base: Path, name: str = "repo") -> Path:
    repo = base / name
    (repo / "pkg").mkdir(parents=True)
    (repo / "pkg" / "__init__.py").write_text("")
    (repo / "pkg" / "core.py").write_text(
        f'"""Modulo."""\n\n\ndef tangled(a, b, c):\n{BRANCHES}    return b\n'
    )
    (repo / "pkg" / "clean.py").write_text('"""Pulito."""\n\nVALUE = 1\n')
    (repo / ".env").write_text("TOKEN=segreto\n")
    return repo


def _cli(capsys, *argv):
    code = main(list(argv))
    out = capsys.readouterr().out
    return code, (json.loads(out) if "--json" in argv and out.strip() else out)


@pytest.fixture
def project(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    repo, state = _repo(tmp_path), tmp_path / "state"
    private_dir(state)
    return repo, state, ["--repository", str(repo), "--state-dir", str(state)]


def _index(capsys, repo, state):
    assert main(["index", str(repo), "--no-embeddings", "--state-dir", str(state)]) == 0
    capsys.readouterr()


# ── F022: comando ──


def test_memory_add_records_origin_date_and_expiry(project, capsys):
    _, state, common = project
    add = ["memory", "add", *common, "--summary", "core.py è generato", "--json"]
    code, doc = _cli(capsys, *add, "--evidence", "file:pkg/core.py", "--ttl-days", "3")
    assert code == ExitCode.OK and doc["deduplicated"] is False
    record = doc["record"]
    assert record["provenance"] == "cli" and record["agent_id"] == "user"
    assert record["created_at"].endswith("+00:00") and record["expires_at"]
    assert record["evidence_refs"] == ["file:pkg/core.py"]
    assert is_private(state / MEMORY_FILE)
    # stessa nota due volte: un solo record
    code, again = _cli(
        capsys, *add, "--evidence", "file:pkg/core.py", "--ttl-days", "3"
    )
    assert again["deduplicated"] is True and again["record"]["id"] == record["id"]
    code, listed = _cli(
        capsys, "memory", "list", *common, "--text", "GENERATO", "--json"
    )
    assert [r["id"] for r in listed["records"]] == [record["id"]]
    code, shown = _cli(capsys, "memory", "show", *common, record["id"], "--json")
    assert shown["record"]["summary"] == "core.py è generato"
    code, gone = _cli(capsys, "memory", "delete", *common, record["id"], "--json")
    assert gone["deleted"] is True
    code, _ = _cli(capsys, "memory", "show", *common, record["id"], "--json")
    assert code == ExitCode.USAGE


@pytest.mark.parametrize(
    ("extra", "reason"),
    [
        (["--evidence", "file:.env"], "evidence_path_denied"),
        (["--evidence", "file:../fuori.py"], "evidence_path_denied"),
        (["--scope", "preference"], "preference_not_approved"),
        (["--ttl-days", "0"], "invalid_ttl"),
    ],
)
def test_memory_add_refusals_write_nothing(project, capsys, extra, reason):
    _, _, common = project
    code, doc = _cli(
        capsys, "memory", "add", *common, "--summary", "x", *extra, "--json"
    )
    assert code == ExitCode.USAGE and doc["error"]["kind"] == reason
    _, listed = _cli(capsys, "memory", "list", *common, "--json")
    assert listed["records"] == []
    # il caso buono accanto: la stessa richiesta senza il difetto entra
    code, _ = _cli(capsys, "memory", "add", *common, "--summary", "x", "--json")
    assert code == ExitCode.OK


def test_memory_refuses_a_secret_in_the_summary(project, capsys):
    _, state, common = project
    secret = "password=" + "Zx9" * 8
    code, _ = _cli(capsys, "memory", "add", *common, "--summary", secret, "--json")
    assert code == ExitCode.USAGE
    assert b"Zx9Zx9" not in (state / MEMORY_FILE).read_bytes()


def test_one_project_does_not_read_another(project, capsys, tmp_path):
    _, state, common = project
    _cli(capsys, "memory", "add", *common, "--summary", "nota del primo", "--json")
    other = _repo(tmp_path, "other")
    second = ["--repository", str(other), "--state-dir", str(state)]
    _, listed = _cli(capsys, "memory", "list", *second, "--json")
    assert listed["records"] == []
    assert execute_tool(other, state, "memory", {})["notes"] == []
    _, mine = _cli(capsys, "memory", "list", *common, "--json")
    assert len(mine["records"]) == 1  # il primo la vede: il vuoto sopra non è un guasto


def test_session_notes_stay_in_their_session(project, capsys):
    repo, state, common = project
    add = ["memory", "add", *common, "--json", "--summary"]
    _cli(capsys, *add, "di sessione", "--scope", "session", "--session", "s1")
    # anche la sessione col nome che usa lo strumento degli agenti resta fuori
    _cli(capsys, *add, "sessione omonima", "--scope", "session", "--session", "agents")
    _cli(capsys, *add, "di progetto")
    _, same = _cli(capsys, "memory", "list", *common, "--session", "s1", "--json")
    _, other = _cli(capsys, "memory", "list", *common, "--session", "s2", "--json")
    assert {r["summary"] for r in same["records"]} == {"di sessione", "di progetto"}
    assert {r["summary"] for r in other["records"]} == {"di progetto"}
    notes = execute_tool(repo, state, "memory", {})["notes"]
    assert [n["summary"] for n in notes] == [
        "di progetto"
    ]  # agli agenti mai la sessione


def test_expired_notes_disappear_and_purge_counts_them(project, capsys):
    from datetime import UTC, datetime, timedelta

    from monthasdevmind.agents.memory import MemoryRecord, MemoryScope
    from monthasdevmind.cli_memory import open_store

    repo, state, common = project
    past = datetime.now(UTC) - timedelta(days=2)
    store = open_store(repo, state, "cli")
    store._clock = lambda: past
    store.append(
        MemoryRecord("user", MemoryScope.PROJECT, "vecchia", "cli", ttl_seconds=86400)
    )
    _cli(capsys, "memory", "add", *common, "--summary", "viva", "--json")
    _, listed = _cli(capsys, "memory", "list", *common, "--json")
    assert [r["summary"] for r in listed["records"]] == ["viva"]
    _, purged = _cli(capsys, "memory", "purge", *common, "--json")
    assert purged["removed"] == 1


# ── F022: strumento degli agenti ──


def test_memory_tool_absent_store_is_a_valid_empty_and_is_not_created(project):
    repo, state, _ = project
    assert execute_tool(repo, state, "memory", {}) == {
        "store": "absent",
        "notes": [],
        "truncated": False,
    }
    assert not (state / MEMORY_FILE).exists()


def test_memory_tool_unreadable_store_is_an_error_not_an_empty(project, tmp_path):
    repo, state, _ = project
    (state / MEMORY_FILE).write_bytes(b"non sono un database" * 100)
    assert execute_tool(repo, state, "memory", {})["error"] == "memory_unavailable"
    (state / MEMORY_FILE).unlink()
    (tmp_path / "altrove.sqlite").write_bytes(b"")
    (state / MEMORY_FILE).symlink_to(tmp_path / "altrove.sqlite")
    assert execute_tool(repo, state, "memory", {})["error"] == "memory_unavailable"


def test_memory_tool_truncation_is_declared(project, capsys):
    repo, state, common = project
    for i in range(3):
        _cli(capsys, "memory", "add", *common, "--summary", f"nota {i}", "--json")
    data = execute_tool(repo, state, "memory", {"limit": 2})
    assert len(data["notes"]) == 2 and data["truncated"] is True
    assert execute_tool(repo, state, "memory", {"limit": 3})["truncated"] is False
    assert (
        execute_tool(repo, state, "memory", {"limit": 0})["error"] == "invalid_argument"
    )


def test_memory_tool_is_read_only_knowledge_for_the_policy():
    spec = TOOL_SPECS["memory"]
    assert spec.capability == "search_knowledge" and spec.processes == 0


# ── F022: l'agente la usa ──


QUALITY = {
    "findings": [
        {"severity": "warning", "file": "pkg/core.py", "rule_id": "MDM001", "line": 4}
    ],
    "tools": [{"name": "graph", "status": "ok"}],
    "counts": {"total": 1},
    "complete": True,
}


class _Tools:
    def __init__(self, memory):
        self.memory, self.calls = memory, []

    async def call(self, name, args):
        self.calls.append(name)
        if name == "memory":
            if isinstance(self.memory, Exception):
                raise self.memory
            return self.memory
        return QUALITY


class _Context:
    def __init__(self, memory):
        self.tools = _Tools(memory)
        self.cancellation = argparse.Namespace(raise_if_cancelled=lambda: None)


def _review(memory):
    request = AgentRequest("r1", "revisione").validated()
    return asyncio.run(CodeReviewerAgent().execute(request, _Context(memory)))


def _note(ref, summary="nota"):
    return {"id": "n1", "scope": "project", "summary": summary, "evidence_refs": [ref]}


def test_codereviewer_attaches_only_notes_about_flagged_files():
    memory = {
        "notes": [_note("file:pkg/core.py", "generato"), _note("file:pkg/clean.py")],
        "truncated": False,
    }
    result = _review(memory)
    notes = result.artifacts["memory_notes"]
    assert [(n["summary"], n["files"]) for n in notes] == [
        ("generato", ["pkg/core.py"])
    ]
    assert "note in memoria su quei file: 1" in result.summary
    assert result.complete is True and not result.diagnostics


@pytest.mark.parametrize("memory", [{"error": "memory_unavailable"}, LookupError()])
def test_codereviewer_without_memory_says_so_and_keeps_its_verdict(memory):
    with_memory = _review({"notes": [], "truncated": False})
    result = _review(memory)
    assert [(d.code, d.severity) for d in result.diagnostics] == [
        ("memory_unavailable", "info")
    ]
    assert result.artifacts["memory_notes"] == []
    assert result.complete is with_memory.complete is True
    assert [c.to_json() for c in result.claims] == [
        c.to_json() for c in with_memory.claims
    ]
    assert not with_memory.diagnostics  # il vuoto vero non porta la diagnostica


def test_codereviewer_declares_a_truncated_recall():
    result = _review({"notes": [], "truncated": True})
    assert [d.code for d in result.diagnostics] == ["memory_truncated"]


def test_end_to_end_note_written_from_cli_reaches_the_agent(project, capsys):
    repo, state, common = project
    _index(capsys, repo, state)
    run = ["agents", "run", *common, "--enable", "--agent", "codereviewer", "--json"]
    _, before = _cli(capsys, *run)
    assert before["steps"][0]["result"]["artifacts"]["memory_notes"] == []
    _cli(
        capsys, "memory", "add", *common, "--summary", "core.py è generato",
        "--evidence", "file:pkg/core.py", "--json",
    )  # fmt: skip
    _cli(
        capsys, "memory", "add", *common, "--summary", "clean.py è stabile",
        "--evidence", "file:pkg/clean.py", "--json",
    )  # fmt: skip
    _, after = _cli(capsys, *run)
    result = after["steps"][0]["result"]
    assert [n["summary"] for n in result["artifacts"]["memory_notes"]] == [
        "core.py è generato"
    ]
    assert after["steps"][0]["status"] == "succeeded"
    audit = (state / "agents-audit.jsonl").read_text()
    assert "tool:memory" in audit  # la lettura è passata dal cancello delle policy


# ── F030 ↔ F027 ──


def test_manual_record_links_events_and_analysis_both_ways(project, capsys):
    repo, state, common = project
    _index(capsys, repo, state)
    record = ["recommendations", "record", *common, "--no-ruff", "--json"]
    code, doc = _cli(capsys, *record)
    assert code == ExitCode.OK and doc["counts"]["created"] > 0
    cid, run_id = doc["correlation_id"], doc["analysis_run"]
    assert cid and run_id.startswith("recommendations-")
    history = cli_monitor.open_history(repo, state, cli_module)
    runs, _ = history.query(HistoryQuery(correlation_id=cid))
    assert [(r.run_id, r.kind, r.trigger) for r in runs] == [
        (run_id, "recommendations", "manual")
    ]
    assert runs[0].counts["created"] == doc["counts"]["created"]
    # dall'analisi ai flussi
    _, listed = _cli(
        capsys, "recommendations", "list", *common, "--correlation", cid, "--json"
    )
    assert listed["total"] == doc["counts"]["created"]
    assert [r["run_id"] for r in listed["analysis_runs"]] == [run_id]
    # dal flusso all'analisi
    stream = listed["items"][0]["stream_id"]
    _, shown = _cli(
        capsys, "recommendations", "show", *common, "--id", stream, "--json"
    )
    assert {e["correlation_id"] for e in shown["events"]} == {cid}
    assert [r["run_id"] for r in shown["analysis_runs"][cid]] == [run_id]
    # un identificativo che non esiste non trova nulla, da nessuna delle due parti
    _, none = _cli(
        capsys, "recommendations", "list", *common, "--correlation", "assente", "--json"
    )
    assert none["total"] == 0 and none["analysis_runs"] == []
    assert history.query(HistoryQuery(correlation_id="assente"))[0] == []
    # secondo giro: correlazione nuova, analisi nuova, nessun evento (stesso snapshot)
    _, again = _cli(capsys, *record)
    assert again["correlation_id"] != cid and again["analysis_run"] != run_id
    _, second = _cli(
        capsys, "recommendations", "list", *common,
        "--correlation", again["correlation_id"], "--json",
    )  # fmt: skip
    assert second["total"] == 0 and len(second["analysis_runs"]) == 1


def test_record_survives_an_unwritable_analysis_history(project, capsys):
    repo, state, common = project
    _index(capsys, repo, state)
    (state / cli_monitor.ANALYSES_DB).write_bytes(b"rotto" * 200)
    code, doc = _cli(
        capsys, "recommendations", "record", *common, "--no-ruff", "--json"
    )
    assert code == ExitCode.OK and doc["counts"]["created"] > 0
    assert doc["analysis_run"] is None and doc["analysis_history_error"]


def test_monitor_history_filters_by_correlation(tmp_path, capsys, monkeypatch):
    from datetime import UTC, datetime

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    repo, state = _repo(tmp_path), tmp_path / "state"
    private_dir(state)
    history = cli_monitor.open_history(repo, state, cli_module)
    now = datetime(2026, 12, 23, 8, 0, tzinfo=UTC)
    for name, cid in (("a", "c-uno"), ("b", "c-due"), ("c", "")):
        history.append(
            AnalysisRunRecord(
                run_id=name,
                kind="quality",
                trigger="manual",
                status="ok",
                started_at=now,
                finished_at=now,
                duration_ms=1,
                snapshot="",
                correlation_id=cid,
            )
        )
    common = ["--repository", str(repo), "--state-dir", str(state), "--json"]
    _, doc = _cli(capsys, "monitor", "history", *common, "--correlation", "c-due")
    assert [r["run_id"] for r in doc["runs"]] == ["b"]
    _, everything = _cli(capsys, "monitor", "history", *common)
    assert len(everything["runs"]) == 3


def _job_args(repo):
    return argparse.Namespace(no_ruff=True, app_config=AppConfig())


def test_monitor_recommendations_job_writes_events_under_the_run_correlation(
    project, capsys
):
    repo, state, _ = project
    job = cli_monitor.recommendations_job(_job_args(repo), repo, state, cli_module)
    failed = job(None)
    assert (failed.status, failed.reason) == ("failed", "index_missing")
    _index(capsys, repo, state)
    with CorrelationContext.start() as cid:
        outcome = job(None)
    assert outcome.status == "ok" and outcome.counts["created"] > 0
    repository = cli_recommendations._repository(repo, state, cli_module)
    views = repository.views()
    assert len(views) == outcome.counts["created"]
    for view in views:
        events = repository.events(view.stream_id)
        assert {(e.correlation_id, e.actor, e.origin) for e in events} == {
            (cid, "monitor", "monitor")
        }


def test_service_schedules_recommendations_only_when_configured(tmp_path):
    def build(**settings):
        clock = Clock()
        base = tmp_path / ("on" if settings else "off")
        base.mkdir()
        watcher = GitChangeWatcher(
            base, provider=FakeGit(), clock=clock, debounce_seconds=2,
            fingerprint=lambda p: "f0",
        )  # fmt: skip
        history = AnalysisHistory(base / "analyses.sqlite", project_id="repo-a")
        seen = []

        def recommendations(cancel):
            seen.append(CorrelationContext.current())
            return JobOutcome("ok", counts={"created": 2})

        service = MonitorService(
            base, watcher=watcher, history=history, clock=clock,
            jobs={"index": lambda c: JobOutcome("ok"), "recommendations": recommendations},
            settings=MonitorSettings(watch_interval=30, **settings),
        )  # fmt: skip
        service.start()
        service.step()
        assert service.wait_idle(5)
        clock.advance(1800)
        service.step()
        assert service.wait_idle(5)
        service.stop()
        return history.query()[0], seen

    runs, seen = build(recommendations_daily_at="07:30", timezone="Europe/Rome")
    by_kind = {r.kind: r for r in runs}
    assert sorted(by_kind) == ["index", "recommendations"]
    # il record dell'analisi porta la stessa correlazione che il job ha visto mentre girava
    assert seen and by_kind["recommendations"].correlation_id == seen[0]
    assert by_kind["recommendations"].counts == {"created": 2}
    runs, seen = build()
    assert sorted(r.kind for r in runs) == ["index"] and seen == []
