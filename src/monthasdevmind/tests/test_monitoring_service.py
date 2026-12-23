"""E05 — giro completo: monitor → storico → stato → dashboard, e comando ``monitor``."""

import json
import os
import subprocess
import threading
from datetime import UTC, datetime, timedelta

import pytest

from monthasdevmind.cli import ExitCode, main
from monthasdevmind.dashboard.service import DashboardService, DashboardSources
from monthasdevmind.monitoring.git_watcher import GitChangeWatcher
from monthasdevmind.monitoring.history import AnalysisHistory
from monthasdevmind.monitoring.scheduler import JobOutcome
from monthasdevmind.monitoring.service import (
    STATE_FILE,
    MonitorService,
    MonitorSettings,
    read_state,
)
from monthasdevmind.private_fs import is_private

T0 = datetime(2026, 12, 23, 6, 0, tzinfo=UTC)


class Clock:
    def __init__(self):
        self.now = T0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)


class FakeGit:
    def __init__(self):
        self.status_value = ""

    def head(self):
        return "h1"

    def status(self):
        return self.status_value

    def changed_between(self, old, new):
        return ""


def monitor(tmp_path, clock, git, index, **settings):
    watcher = GitChangeWatcher(
        tmp_path,
        provider=git,
        clock=clock,
        debounce_seconds=2,
        fingerprint=lambda p: "f0",
    )
    history = AnalysisHistory(tmp_path / "analyses.sqlite", project_id="repo-a")
    service = MonitorService(
        tmp_path,
        watcher=watcher,
        history=history,
        jobs={"index": index, "quality": lambda cancel: JobOutcome("ok")},
        settings=MonitorSettings(watch_interval=30, **settings),
        clock=clock,
    )
    return service, history


def test_startup_indexes_once_and_state_says_fresh(tmp_path):
    clock, calls = Clock(), []

    def index(cancel):
        calls.append(1)
        return JobOutcome("ok", counts={"indexed": 3}, snapshot="h1")

    service, history = monitor(tmp_path, clock, FakeGit(), index)
    service.start()
    assert service.state()["stale"] is True  # finché il primo indice non è finito
    service.step()
    assert service.wait_idle(5)
    service.step()
    state = read_state(tmp_path)
    assert state["stale"] is False and state["watcher"] == "watching"
    assert state["last_index"] == {
        "finished_at": "2026-12-23T06:00:00Z", "status": "ok", "trigger": "startup",
    }  # fmt: skip
    (run,), _ = history.query()
    assert (run.kind, run.trigger, run.status, run.counts) == (
        "index", "startup", "ok", {"indexed": 3},
    )  # fmt: skip
    assert len(run.correlation_id) == 16 and len(calls) == 1
    if os.name == "posix":
        assert is_private(tmp_path / STATE_FILE)
    service.stop()


def test_change_triggers_reindex_after_the_burst_and_failed_index_stays_stale(tmp_path):
    clock, git, outcomes = Clock(), FakeGit(), ["ok", "failed", "ok"]

    def index(cancel):
        return JobOutcome(outcomes.pop(0))

    service, history = monitor(tmp_path, clock, git, index)
    service.start()
    service.step()
    assert service.wait_idle(5)
    git.status_value = " M a.py\0"
    service.step()  # visto, ma la raffica non è finita
    assert len(history.query()[0]) == 1
    assert read_state(tmp_path)["stale"] is True  # già indietro, prima ancora del lotto
    clock.advance(30)
    service.step()
    assert service.wait_idle(5)
    service.step()
    state = read_state(tmp_path)
    assert state["stale"] is True and state["last_index"]["status"] == "failed"
    assert state["last_batch"]["events"] == 1
    git.status_value = " M a.py\0 M b.py\0"
    clock.advance(30)
    service.step()
    clock.advance(30)
    service.step()
    assert service.wait_idle(5)
    service.step()
    assert read_state(tmp_path)["stale"] is False
    assert [(r.trigger, r.status) for r in history.query()[0]] == [
        ("change", "ok"), ("change", "failed"), ("startup", "ok"),
    ]  # fmt: skip
    service.stop()
    assert read_state(tmp_path)["watcher"] == "stopped"


def test_change_arriving_during_an_index_run_keeps_the_index_stale(tmp_path):
    clock, git = Clock(), FakeGit()
    entered, release, second = threading.Event(), threading.Event(), threading.Event()
    calls = []

    def index(cancel):
        calls.append(1)
        if len(calls) == 1:
            entered.set()
            release.wait(5)
        else:
            second.wait(5)
        return JobOutcome("ok")

    service, _history = monitor(tmp_path, clock, git, index)
    service.start()
    service.step()
    assert entered.wait(5)
    git.status_value = " M a.py\0"
    service.step()
    clock.advance(30)
    service.step()  # lotto consegnato mentre il primo indice è ancora in corso
    release.set()
    deadline = 0
    while service.state()["last_index"] is None and deadline < 100:
        threading.Event().wait(0.02)
        deadline += 1
    assert (
        service.state()["stale"] is True
    )  # quel giro era partito prima della modifica
    second.set()
    assert service.wait_idle(5) and service.state()["stale"] is False
    assert len(calls) == 2
    service.stop()


def test_quality_job_is_scheduled_only_when_configured(tmp_path):
    clock = Clock()
    service, history = monitor(
        tmp_path, clock, FakeGit(), lambda cancel: JobOutcome("ok"),
        quality_daily_at="07:30", timezone="Europe/Rome",
    )  # fmt: skip
    service.start()
    service.step()
    assert service.wait_idle(5)
    clock.advance(1800)  # 06:30 UTC = 07:30 a Roma
    service.step()
    assert service.wait_idle(5)
    assert sorted(r.kind for r in history.query()[0]) == ["index", "quality"]
    service.stop()


# ── dashboard ──


def dashboard(tmp_path, *, state=None, analyses=None, now=T0):
    def unavailable():
        raise RuntimeError("non usato")

    sources = DashboardSources(
        status=lambda: {"indexed": True, "files": 3, "chunks": 10, "vectors": 0, "complete": True},
        views=unavailable, trend=unavailable, quality=unavailable, errors=unavailable,
        monitor=lambda: state, analyses=analyses,
    )  # fmt: skip
    return DashboardService(tmp_path, sources, clock=lambda: now)


def fresh_state(**override):
    return {
        "schema": "monitor-state/1", "checked_at": "2026-12-23T06:00:00Z",
        "interval_seconds": 30, "watcher": "watching", "stale": False,
        "last_index": {"finished_at": "2026-12-23T05:59:00Z", "status": "ok"},
        **override,
    }  # fmt: skip


def test_dashboard_status_is_unchecked_without_a_monitor(tmp_path):
    section = dashboard(tmp_path).status().to_json()
    assert section["diagnostics"] == ["freshness_unchecked"]
    assert "freshness" not in section["data"]


def test_dashboard_status_is_fresh_when_the_monitor_just_checked(tmp_path):
    section = dashboard(tmp_path, state=fresh_state()).status().to_json()
    assert section["diagnostics"] == []
    assert section["data"]["freshness"] == {
        "checked_at": "2026-12-23T06:00:00Z", "stale": False, "watcher": "watching",
        "last_index_at": "2026-12-23T05:59:00Z", "last_index_status": "ok",
    }  # fmt: skip


def test_dashboard_status_says_stale_when_changes_are_not_indexed(tmp_path):
    section = dashboard(tmp_path, state=fresh_state(stale=True)).status().to_json()
    assert section["diagnostics"] == ["index_stale"]


@pytest.mark.parametrize(
    "state",
    [
        fresh_state(checked_at="2026-12-23T05:58:00Z"),  # monitor fermo da due minuti
        fresh_state(watcher="stopped"),
        fresh_state(watcher="degraded"),
        {"schema": "monitor-state/1"},
    ],
)
def test_dashboard_never_trusts_a_monitor_that_is_not_watching(tmp_path, state):
    section = dashboard(tmp_path, state=state).status().to_json()
    assert section["diagnostics"] == ["freshness_unchecked"]


def test_dashboard_recent_analyses_lists_concluded_runs(tmp_path):
    history = AnalysisHistory(tmp_path / "analyses.sqlite", project_id="repo-a")
    assert dashboard(tmp_path).recent_analyses().to_json() == {
        "state": "unavailable", "diagnostics": ["analysis_history_missing"], "data": [],
    }  # fmt: skip
    rows = lambda: [r.to_json() for r in history.query()[0]]
    assert dashboard(tmp_path, analyses=rows).recent_analyses().state == "empty"
    from monthasdevmind.monitoring.history import AnalysisRunRecord

    history.append(
        AnalysisRunRecord(
            run_id="index-1",
            kind="index",
            trigger="change",
            status="ok",
            started_at=T0,
            finished_at=T0 + timedelta(seconds=4),
            duration_ms=4000,
            counts={"indexed": 2},
        )
    )
    section = dashboard(tmp_path, analyses=rows).recent_analyses().to_json()
    assert section["state"] == "ok" and section["data"] == [
        {
            "run_id": "index-1",
            "kind": "index",
            "trigger": "change",
            "status": "ok",
            "finished_at": "2026-12-23T06:00:04Z",
            "duration_ms": 4000,
            "counts": {"indexed": 2},
            "reason": "",
            "correlation_id": "",
        }
    ]
    history.append(
        AnalysisRunRecord(
            run_id="recs-1",
            kind="recommendations",
            trigger="schedule",
            status="ok",
            started_at=T0 + timedelta(seconds=5),
            finished_at=T0 + timedelta(seconds=6),
            duration_ms=1000,
            counts={"created": 3, "regressions": 1},
            correlation_id="81b192a041e84b2e",
        )
    )
    newest = dashboard(tmp_path, analyses=rows).recent_analyses().data[0]
    assert (newest["kind"], newest["counts"], newest["correlation_id"]) == (
        "recommendations",
        {"created": 3, "regressions": 1},
        "81b192a041e84b2e",
    )


# ── comando ──


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()

    def git(*arguments):
        subprocess.run(["git", *arguments], cwd=root, check=True, capture_output=True)

    git("init", "-q")
    git("config", "user.email", "prova@example.invalid")
    git("config", "user.name", "Prova")
    (root / "app.py").write_text("def f():\n    return 1\n")
    git("add", ".")
    git("commit", "-q", "-m", "base")
    return root, tmp_path / "state", git


def run(capsys, *arguments):
    code = main(list(arguments))
    return code, capsys.readouterr().out


def test_monitor_once_indexes_records_and_feeds_the_dashboard(repo, capsys):
    root, state, _git = repo
    base = ["--repository", str(root), "--state-dir", str(state)]
    code, out = run(capsys, "monitor", "status", *base)
    assert code == ExitCode.PARTIAL and "non ha mai girato" in out
    code, out = run(capsys, "monitor", "once", *base, "--no-embeddings", "--json")
    document = json.loads(out)
    assert code == ExitCode.OK and document["last_index"]["status"] == "ok"
    code, out = run(capsys, "monitor", "history", *base, "--json")
    (first,) = json.loads(out)["runs"]
    assert (first["kind"], first["trigger"], first["counts"]["indexed"]) == (
        "index",
        "startup",
        1,
    )
    code, out = run(capsys, "dashboard", *base, "--snapshot")
    sections = json.loads(out)["sections"]
    assert sections["recent_analyses"]["state"] == "ok"
    assert sections["recent_analyses"]["data"][0]["run_id"] == first["run_id"]
    # il monitor si è fermato: la dashboard non dichiara fresco un indice che nessuno guarda
    assert sections["status"]["diagnostics"] == ["freshness_unchecked"]

    (root / "app.py").write_text("def f():\n    return 2\n")
    code, out = run(capsys, "monitor", "once", *base, "--no-embeddings", "--json")
    code, out = run(capsys, "monitor", "history", *base, "--json")
    runs = json.loads(out)["runs"]
    assert [r["counts"]["indexed"] for r in runs] == [1, 1]
    code, out = run(
        capsys,
        "monitor",
        "compare",
        runs[1]["run_id"],
        runs[0]["run_id"],
        *base,
        "--json",
    )
    assert json.loads(out)["counts"]["indexed"]["delta"] == 0
    code, out = run(
        capsys,
        "monitor",
        "purge",
        *base,
        "--older-than-days",
        "1",
        "--keep-last",
        "0",
        "--json",
    )
    assert json.loads(out)["removed"] == 0


def test_monitor_pr_analyzes_two_refs_and_records_the_run(repo, capsys):
    root, state, git = repo
    base = ["--repository", str(root), "--state-dir", str(state)]
    (root / "app.py").write_text(
        "def f():\n    return 1\n\n\ndef g(a, b, c, d, e, f, h, i):\n    return a\n"
    )
    git("add", ".")
    git("commit", "-q", "-m", "testa")
    run(capsys, "monitor", "once", *base, "--no-embeddings")
    code, out = run(
        capsys,
        "monitor",
        "pr",
        "--base",
        "HEAD~1",
        "--head",
        "HEAD",
        *base,
        "--no-ruff",
        "--json",
    )
    report = json.loads(out)
    assert code == ExitCode.OK and report["status"] == "ok"
    assert report["summary"]["files"] == 1 and report["missing_tests"] == ["app.py"]
    assert [f for f in report["findings"] if f["in_diff"]], report["findings"]
    assert all(f["file"] == "app.py" for f in report["findings"])
    code, out = run(
        capsys, "monitor", "history", *base, "--kind", "pull_request", "--json"
    )
    (record,) = json.loads(out)["runs"]
    assert record["artifact_refs"][0]["broken"] is False
    code, out = run(
        capsys, "monitor", "pr", "--base", "HEAD~1", *base, "--no-ruff", "--json"
    )
    assert json.loads(out)["cached"] is True
    code, out = run(capsys, "monitor", "pr", "--base", "non-esiste", *base, "--json")
    assert code == ExitCode.CONFIGURATION and json.loads(out)["status"] == "unavailable"


def test_monitor_refuses_a_directory_that_is_not_a_git_repository(tmp_path, capsys):
    (tmp_path / "plain").mkdir()
    code = main(["monitor", "once", "--repository", str(tmp_path / "plain"),
                 "--state-dir", str(tmp_path / "state"), "--no-embeddings"])  # fmt: skip
    assert code == ExitCode.CONFIGURATION
