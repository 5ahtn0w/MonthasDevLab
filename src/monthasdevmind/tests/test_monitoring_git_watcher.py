"""F024 — watcher git: parsing, coalescenza, debounce, esclusi, overflow, degrado."""

import subprocess
import threading
from datetime import UTC, datetime, timedelta

import pytest

from monthasdevmind.monitoring.git_watcher import (
    GitChangeEvent,
    GitChangeWatcher,
    GitUnavailableError,
    GitWatcherConfigError,
    SubprocessGit,
    parse_name_status,
    parse_porcelain,
)


class FakeGit:
    def __init__(self):
        self.head_value = "h1"
        self.status_value = ""
        self.between = ""
        self.fail = None
        self.calls = []

    def head(self):
        self.calls.append("head")
        if self.fail:
            raise GitUnavailableError(self.fail)
        return self.head_value

    def status(self):
        self.calls.append("status")
        return self.status_value

    def changed_between(self, old, new):
        self.calls.append(f"diff {old} {new}")
        return self.between


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 23, 6, 0, tzinfo=UTC)

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)


def watcher(tmp_path, git, clock, **options):
    prints = options.pop("prints", {})
    return GitChangeWatcher(
        tmp_path,
        provider=git,
        clock=clock,
        fingerprint=lambda path: prints.get(path, "f0"),
        debounce_seconds=2,
        **options,
    )


def z(*entries):
    return "".join(entry + "\0" for entry in entries)


def test_parse_porcelain_fixture_covers_every_kind():
    text = z(
        " M src/a.py", "A  src/b.py", " D old.py", "R  new.py", "was.py", "?? note.txt"
    )
    events, ambiguous = parse_porcelain(text)
    assert ambiguous is False
    assert events == {
        "src/a.py": GitChangeEvent("src/a.py", "modified"),
        "src/b.py": GitChangeEvent("src/b.py", "added"),
        "old.py": GitChangeEvent("old.py", "deleted"),
        "new.py": GitChangeEvent("new.py", "renamed", "was.py"),
        "note.txt": GitChangeEvent("note.txt", "untracked"),
    }


def test_parse_porcelain_marks_conflicts_and_garbage_as_ambiguous():
    assert parse_porcelain(z("UU src/a.py"))[1] is True
    assert parse_porcelain(z("riga strana"))[1] is True
    assert parse_porcelain(z("M  con spazio.py"))[0]["con spazio.py"].kind == "modified"


def test_parse_name_status_reads_rename_add_delete():
    events = parse_name_status(
        z("M", "a.py", "A", "b.py", "D", "c.py", "R100", "old.py", "new.py")
    )
    assert [(e.path, e.kind, e.old_path) for e in sorted(events.values())] == [
        ("a.py", "modified", ""),
        ("b.py", "added", ""),
        ("c.py", "deleted", ""),
        ("new.py", "renamed", "old.py"),
    ]


def test_dirty_state_at_start_is_the_baseline_and_produces_no_event(tmp_path):
    git, clock = FakeGit(), Clock()
    git.status_value = z(" M a.py")
    w = watcher(tmp_path, git, clock)
    w.start()
    assert w.poll() == 0 and w.drain() is None


def test_burst_becomes_one_deterministic_batch_after_debounce(tmp_path):
    git, clock = FakeGit(), Clock()
    w = watcher(tmp_path, git, clock)
    w.start()
    git.status_value = z(" M b.py")
    w.poll()
    clock.advance(1)
    git.status_value = z(" M b.py", " M a.py")
    w.poll()
    clock.advance(1)
    assert (
        w.drain() is None
    )  # la raffica non è finita: l'ultimo cambio è di un secondo fa
    clock.advance(2)
    batch = w.drain()
    assert [e.path for e in batch.events] == ["a.py", "b.py"]
    assert batch.fallback == "" and batch.head == "h1"
    assert w.drain() is None

    again = watcher(tmp_path, FakeGit(), Clock())
    again.start()
    again._provider.status_value = z(" M a.py", " M b.py")
    again.poll()
    again._clock.advance(5)
    assert again.drain().batch_id == batch.batch_id  # dipende solo dal contenuto


def test_second_edit_of_an_already_modified_file_is_seen(tmp_path):
    git, clock, prints = FakeGit(), Clock(), {}
    git.status_value = z(" M a.py")
    w = watcher(tmp_path, git, clock, prints=prints)
    w.start()
    prints["a.py"] = "f1"
    assert w.poll() == 1


def test_coalescence_keeps_only_the_final_state(tmp_path):
    git, clock = FakeGit(), Clock()
    w = watcher(tmp_path, git, clock)
    w.start()
    git.status_value = z("?? nuovo.py", " M tenuto.py", " D via.py")
    w.poll()
    git.status_value = z(
        " M tenuto.py", "?? via.py"
    )  # nuovo.py sparito, via.py ricreato
    w.poll()
    clock.advance(3)
    batch = w.drain()
    assert [(e.path, e.kind) for e in batch.events] == [
        ("tenuto.py", "modified"),
        ("via.py", "modified"),
    ]


def test_rename_delete_add_are_reported_with_their_kind(tmp_path):
    git, clock = FakeGit(), Clock()
    w = watcher(tmp_path, git, clock)
    w.start()
    git.status_value = z("R  b.py", "a.py", " D c.py", "A  d.py")
    w.poll()
    clock.advance(3)
    assert [e.to_json() for e in w.drain().events] == [
        {"path": "b.py", "kind": "renamed", "old_path": "a.py"},
        {"path": "c.py", "kind": "deleted"},
        {"path": "d.py", "kind": "added"},
    ]


def test_excluded_and_internal_paths_never_become_events(tmp_path):
    git, clock = FakeGit(), Clock()
    w = watcher(tmp_path, git, clock, is_excluded=lambda path: path.endswith(".env"))
    w.start()
    git.status_value = z("?? .env", "?? .monthasdevmind/state.json", " M ok.py")
    w.poll()
    clock.advance(3)
    assert [e.path for e in w.drain().events] == ["ok.py"]


def test_untracked_files_declare_the_fallback(tmp_path):
    git, clock = FakeGit(), Clock()
    w = watcher(tmp_path, git, clock)
    w.start()
    git.status_value = z("?? nuovo.py")
    w.poll()
    clock.advance(3)
    assert w.drain().fallback == "untracked"


def test_commit_moves_head_and_reports_files_changed_between(tmp_path):
    git, clock = FakeGit(), Clock()
    git.status_value = z(" M a.py")
    w = watcher(tmp_path, git, clock)
    w.start()
    git.head_value, git.status_value, git.between = (
        "h2",
        "",
        z("M", "a.py", "A", "b.py"),
    )
    w.poll()
    clock.advance(3)
    batch = w.drain()
    assert batch.head == "h2" and "diff h1 h2" in git.calls
    assert [(e.path, e.kind) for e in batch.events] == [
        ("a.py", "modified"),
        ("b.py", "added"),
    ]


def test_overflow_asks_for_a_rescan_instead_of_losing_events(tmp_path):
    git, clock = FakeGit(), Clock()
    w = watcher(tmp_path, git, clock, max_pending=3)
    w.start()
    git.status_value = z(*[f" M f{n}.py" for n in range(5)])
    assert w.poll() == 0
    clock.advance(3)
    batch = w.drain()
    assert batch.fallback == "overflow" and batch.events == ()


def test_git_failure_degrades_without_losing_the_queue(tmp_path):
    git, clock = FakeGit(), Clock()
    w = watcher(tmp_path, git, clock)
    w.start()
    git.status_value = z(" M a.py")
    w.poll()
    git.fail = "git_timeout"
    assert w.poll() == 1
    assert (w.state, w.diagnostic) == ("degraded", "git_timeout")
    git.fail = None
    w.poll()
    assert (w.state, w.diagnostic) == ("watching", "")
    clock.advance(3)
    assert [e.path for e in w.drain().events] == ["a.py"]


def test_start_and_stop_are_idempotent_and_poll_needs_start(tmp_path):
    git, clock = FakeGit(), Clock()
    w = watcher(tmp_path, git, clock)
    with pytest.raises(GitWatcherConfigError, match="watcher_not_started"):
        w.poll()
    w.start()
    w.start()
    assert git.calls.count("head") == 1
    w.stop()
    w.stop()
    assert w.state == "stopped"


def test_run_stops_when_cancelled_and_delivers_batches(tmp_path):
    git, clock, stop, seen = FakeGit(), Clock(), threading.Event(), []
    w = GitChangeWatcher(tmp_path, provider=git, clock=clock, debounce_seconds=0,
                         fingerprint=lambda p: "f0")  # fmt: skip

    def on_batch(batch):
        seen.append(batch)
        stop.set()

    def change_then_wait(self=None):
        git.status_value = z(" M a.py")
        return "h1"

    git.head = lambda: change_then_wait() if w._started and not seen else "h1"
    w.run(on_batch, stop=stop, interval_seconds=0)
    assert len(seen) == 1 and w.state == "stopped"


def test_non_repository_is_a_configuration_error(tmp_path):
    with pytest.raises(GitWatcherConfigError, match="not_a_git_repository"):
        GitChangeWatcher(tmp_path)


def test_real_git_is_read_only_and_sees_a_real_change(tmp_path):
    def git(*arguments):
        subprocess.run(
            ["git", *arguments], cwd=tmp_path, check=True, capture_output=True
        )

    git("init", "-q")
    git("config", "user.email", "prova@example.invalid")
    git("config", "user.name", "Prova")
    (tmp_path / "a.py").write_text("x = 1\n")
    git("add", "a.py")
    git("commit", "-q", "-m", "base")
    index_before = (tmp_path / ".git" / "index").read_bytes()
    clock = Clock()
    w = GitChangeWatcher(tmp_path, clock=clock, debounce_seconds=1)
    w.start()
    (tmp_path / "a.py").write_text("x = 2\n")
    (tmp_path / "b con spazio.py").write_text("y = 1\n")
    w.poll()
    clock.advance(2)
    batch = w.drain()
    assert [(e.path, e.kind) for e in batch.events] == [
        ("a.py", "modified"),
        ("b con spazio.py", "untracked"),
    ]
    assert (tmp_path / ".git" / "index").read_bytes() == index_before
    assert SubprocessGit(tmp_path).head() == batch.head
