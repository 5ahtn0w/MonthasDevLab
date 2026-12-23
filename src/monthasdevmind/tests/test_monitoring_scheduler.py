"""F025 — scheduler: orologio finto, fusi e ora legale, sovrapposizioni, timeout, riavvio."""

import threading
from datetime import UTC, datetime, timedelta

import pytest

from monthasdevmind.monitoring.scheduler import (
    AnalysisScheduler,
    JobOutcome,
    ProcessLock,
    ScheduledJob,
    SchedulerConfigError,
    next_daily,
)

T0 = datetime(2026, 12, 23, 6, 0, tzinfo=UTC)


class Clock:
    def __init__(self, now=T0):
        self.now = now
        self.mono = 0.0

    def __call__(self):
        return self.now

    def monotonic(self):
        return self.mono

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)
        self.mono += seconds


class Gate:
    """Job che resta in corso finché il test non lo rilascia."""

    def __init__(self):
        self.started = threading.Semaphore(0)
        self.release = threading.Event()
        self.cancels = []

    def __call__(self, cancel):
        self.started.release()
        while not self.release.is_set() and not cancel.is_set():
            cancel.wait(0.01)
        self.cancels.append(cancel.is_set())
        return JobOutcome("ok", counts={"n": 1}, result_ref="r.json")


def build(job, function, clock, **options):
    runs, done = [], threading.Semaphore(0)

    def on_run(run):
        runs.append(run)
        done.release()

    scheduler = AnalysisScheduler(
        [job], {"index": function}, on_run=on_run, clock=clock,
        monotonic=clock.monotonic, **options,
    )  # fmt: skip
    return scheduler, runs, done


def every(seconds, **options):
    return ScheduledJob("j", "index", interval_seconds=seconds, **options)


def test_fake_clock_triggers_at_the_interval_and_records_the_run():
    clock = Clock()
    scheduler, runs, done = build(every(60), lambda cancel: JobOutcome("ok"), clock)
    scheduler.start()
    scheduler.tick()
    assert runs == []  # non ancora a scadenza
    clock.advance(60)
    scheduler.tick()
    assert done.acquire(timeout=5)
    assert (runs[0].status, runs[0].planned_at) == ("ok", T0 + timedelta(seconds=60))
    assert scheduler.next_due("j") == T0 + timedelta(seconds=120)
    scheduler.stop()


@pytest.mark.parametrize(
    ("after", "expected"),
    [
        # giorno normale, Roma è UTC+1 d'inverno
        (
            datetime(2027, 1, 10, 0, 0, tzinfo=UTC),
            datetime(2027, 1, 10, 1, 30, tzinfo=UTC),
        ),
        # 28/03/2027: le 02:30 non esistono, scatta alle 03:30 locali (UTC+2)
        (
            datetime(2027, 3, 27, 12, 0, tzinfo=UTC),
            datetime(2027, 3, 28, 1, 30, tzinfo=UTC),
        ),
        # 31/10/2027: le 02:30 esistono due volte, scatta alla prima (ancora UTC+2)
        (
            datetime(2027, 10, 30, 12, 0, tzinfo=UTC),
            datetime(2027, 10, 31, 0, 30, tzinfo=UTC),
        ),
        # dopo la prima occorrenza non scatta alla seconda: si va al giorno dopo (UTC+1)
        (
            datetime(2027, 10, 31, 0, 30, tzinfo=UTC),
            datetime(2027, 11, 1, 1, 30, tzinfo=UTC),
        ),
    ],
)
def test_daily_schedule_handles_timezone_and_dst(after, expected):
    pytest.importorskip("zoneinfo")
    try:
        __import__("zoneinfo").ZoneInfo("Europe/Rome")
    except Exception:  # noqa: BLE001 - Windows senza tzdata: il caso non è eseguibile
        pytest.skip("archivio dei fusi orari non installato")
    assert next_daily(after, "02:30", "Europe/Rome") == expected


def test_utc_daily_schedule_needs_no_timezone_database():
    assert next_daily(T0, "07:15", "UTC") == T0.replace(hour=7, minute=15)
    assert next_daily(T0.replace(hour=8), "07:15", "UTC") == T0.replace(
        day=24, hour=7, minute=15
    )


def test_invalid_schedule_is_refused_at_bootstrap():
    ok = lambda cancel: JobOutcome("ok")
    cases = {
        "schedule_required": ScheduledJob("j", "index"),
        "invalid_interval": every(0),
        "invalid_overlap_policy": every(60, overlap="boh"),
        "invalid_timeout": every(60, timeout_seconds=0),
        "invalid_daily_at": ScheduledJob("j", "index", daily_at="25:00"),
        "invalid_timezone": ScheduledJob(
            "j", "index", daily_at="02:30", timezone="Luna/Mare"
        ),
        "job_kind_not_allowed": ScheduledJob("j", "rm -rf", interval_seconds=60),
    }
    for code, job in cases.items():
        with pytest.raises(SchedulerConfigError, match=code):
            AnalysisScheduler([job], {"index": ok})
    with pytest.raises(SchedulerConfigError, match="invalid_job_id"):
        AnalysisScheduler([every(60), every(60)], {"index": ok})


def test_overlap_skip_records_a_skipped_run_and_never_runs_twice():
    clock, gate = Clock(), Gate()
    scheduler, runs, done = build(every(60, overlap="skip"), gate, clock)
    scheduler.start()
    clock.advance(60)
    scheduler.tick()
    assert gate.started.acquire(timeout=5)
    clock.advance(60)
    scheduler.tick()
    assert done.acquire(timeout=5)
    assert (runs[0].status, runs[0].reason) == ("skipped", "previous_still_running")
    assert scheduler.running() == ["j"] and not gate.started.acquire(timeout=0.1)
    gate.release.set()
    assert done.acquire(timeout=5)
    assert runs[1].status == "ok" and runs[1].counts == {"n": 1}
    scheduler.stop()


def test_overlap_queue_one_runs_exactly_one_more_after_the_first():
    clock, gate = Clock(), Gate()
    scheduler, runs, done = build(every(60, overlap="queue_one"), gate, clock)
    scheduler.start()
    clock.advance(60)
    scheduler.tick()
    assert gate.started.acquire(timeout=5)
    for _ in range(2):
        clock.advance(60)
        scheduler.tick()
    assert done.acquire(timeout=5)
    assert (runs[0].status, runs[0].reason) == ("skipped", "queue_full")
    gate.release.set()
    assert done.acquire(timeout=5) and done.acquire(timeout=5)
    assert [r.status for r in runs] == ["skipped", "ok", "ok"]
    assert runs[2].planned_at == T0 + timedelta(seconds=120)
    assert not gate.started.acquire(timeout=0.1) or scheduler.running() == []
    scheduler.stop()


def test_overlap_cancel_previous_cancels_then_starts_the_new_run():
    clock, gate = Clock(), Gate()
    scheduler, runs, done = build(every(60, overlap="cancel_previous"), gate, clock)
    scheduler.start()
    clock.advance(60)
    scheduler.tick()
    assert gate.started.acquire(timeout=5)
    clock.advance(60)
    scheduler.tick()
    assert done.acquire(timeout=5)
    assert (runs[0].status, gate.cancels[0]) == ("cancelled", True)
    assert gate.started.acquire(timeout=5)  # il nuovo giro è partito dopo il fermo
    gate.release.set()
    assert done.acquire(timeout=5)
    assert runs[1].status == "ok"
    scheduler.stop()


def test_timeout_marks_the_run_timed_out_and_asks_it_to_stop():
    clock, gate = Clock(), Gate()
    scheduler, runs, done = build(every(600, timeout_seconds=30), gate, clock)
    scheduler.start()
    clock.advance(600)
    scheduler.tick()
    assert gate.started.acquire(timeout=5)
    clock.advance(31)
    scheduler.tick()
    assert done.acquire(timeout=5)
    assert (runs[0].status, runs[0].reason, runs[0].duration_ms) == (
        "timed_out",
        "timeout",
        31000,
    )
    scheduler.stop()


def test_job_exception_is_a_failed_run_and_the_scheduler_continues():
    clock, calls = Clock(), []

    def flaky(cancel):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("segreto-che-non-deve-uscire")
        return JobOutcome("ok")

    scheduler, runs, done = build(every(60), flaky, clock)
    scheduler.start()
    for _ in range(2):
        clock.advance(60)
        scheduler.tick()
        assert done.acquire(timeout=5)
    assert [(r.status, r.reason) for r in runs] == [
        ("failed", "RuntimeError"),
        ("ok", ""),
    ]
    scheduler.stop()


def test_restart_after_downtime_does_not_catch_up_by_default():
    clock = Clock()
    scheduler, runs, done = build(every(60), lambda cancel: JobOutcome("ok"), clock)
    scheduler.start(last_planned={"j": T0 - timedelta(hours=5)})
    scheduler.tick()
    assert runs == [] and scheduler.next_due("j") == T0 + timedelta(seconds=60)
    scheduler.stop()

    eager, runs, done = build(
        every(60), lambda cancel: JobOutcome("ok"), clock, catch_up=True
    )
    eager.start(last_planned={"j": T0 - timedelta(hours=5)})
    eager.tick()
    assert done.acquire(timeout=5) and len(runs) == 1  # uno solo, non trecento
    eager.stop()


def test_process_lock_prevents_double_execution_across_schedulers(tmp_path):
    clock, gate = Clock(), Gate()
    first, _runs, first_done = build(every(60), gate, clock, lock_dir=tmp_path)
    second, runs, done = build(every(60), gate, clock, lock_dir=tmp_path)
    first.start()
    second.start()
    clock.advance(60)
    first.tick()
    assert gate.started.acquire(timeout=5)
    second.tick()
    assert done.acquire(timeout=5)
    assert (runs[0].status, runs[0].reason) == ("skipped", "locked_by_another_process")
    gate.release.set()
    assert first_done.acquire(timeout=5)
    lock = ProcessLock(tmp_path / "j.lock.sqlite")
    assert lock.acquire() is True  # liberato a fine giro
    lock.release()
    first.stop()
    second.stop()


def test_trigger_makes_a_job_due_now_and_unknown_job_is_refused():
    clock = Clock()
    scheduler, runs, done = build(every(3600), lambda cancel: JobOutcome("ok"), clock)
    scheduler.start()
    scheduler.trigger("j")
    scheduler.tick()
    assert done.acquire(timeout=5) and runs[0].status == "ok"
    with pytest.raises(SchedulerConfigError, match="unknown_job"):
        scheduler.trigger("altro")
    scheduler.stop()


def test_start_stop_are_idempotent_and_stop_cancels_running_jobs():
    clock, gate = Clock(), Gate()
    scheduler, runs, done = build(every(60), gate, clock)
    with pytest.raises(SchedulerConfigError, match="scheduler_not_started"):
        scheduler.tick()
    scheduler.start()
    scheduler.start()
    clock.advance(60)
    scheduler.tick()
    assert gate.started.acquire(timeout=5)
    scheduler.stop()
    scheduler.stop()
    assert done.acquire(timeout=5)
    assert runs[0].status == "cancelled" and scheduler.running() == []
