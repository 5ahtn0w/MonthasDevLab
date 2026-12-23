"""F043 — log e osservabilità."""

import asyncio
import io
import json
import logging
import os

import pytest

from monthasdevmind.cli import main
from monthasdevmind.observability import (
    AuditEvent,
    AuditLog,
    CorrelationContext,
    LoggingConfigurator,
    MetricRecorder,
    get_logger,
    log_event,
    operation,
    redact,
)

FAKE_GH = "ghp_" + "A1b2C3d4" * 5
FAKE_SK = "sk-" + "x" * 24


def _json_lines(stream):
    return [json.loads(line) for line in stream.getvalue().splitlines() if line]


def test_logging_configuration_is_idempotent_and_never_touches_root_or_stdout(capsys):
    stream = io.StringIO()
    root_before = list(logging.getLogger().handlers)
    for _ in range(3):
        logger = LoggingConfigurator(
            level="INFO", fmt="json", stream=stream
        ).configure()
    mine = [h for h in logger.handlers if getattr(h, "_monthasdevmind_handler", False)]
    assert len(mine) == 1 and logger.propagate is False
    assert logging.getLogger().handlers == root_before
    log_event(get_logger("cli"), "prova", component="cli")
    assert len(_json_lines(stream)) == 1
    assert capsys.readouterr().out == ""


def test_json_log_is_valid_with_utc_timestamp_and_common_fields():
    stream = io.StringIO()
    LoggingConfigurator(level="INFO", fmt="json", stream=stream).configure()
    with CorrelationContext.start("abc123"):
        log_event(
            get_logger("cli"),
            "index_completed",
            component="cli",
            status="ok",
            duration_ms=12.34,
            files=3,
        )
    (line,) = _json_lines(stream)
    assert line["timestamp"].endswith("Z") and "T" in line["timestamp"]
    assert {
        k: line[k]
        for k in (
            "level",
            "logger",
            "event",
            "correlation_id",
            "component",
            "duration_ms",
            "status",
        )
    } == {
        "level": "INFO",
        "logger": "monthasdevmind.cli",
        "event": "index_completed",
        "correlation_id": "abc123",
        "component": "cli",
        "duration_ms": 12.3,
        "status": "ok",
    }
    assert line["files"] == 3


def test_invalid_format_or_level_fails_at_startup():
    with pytest.raises(ValueError, match="log_format_invalid"):
        LoggingConfigurator(fmt="xml")
    with pytest.raises(ValueError, match="log_level_invalid"):
        LoggingConfigurator(level="CHATTY")


def test_correlation_propagates_into_async_tasks_and_is_isolated():
    async def child():
        await asyncio.sleep(0)
        return CorrelationContext.current()

    async def workflow(name):
        with CorrelationContext.start(name):
            return await asyncio.gather(child(), child())

    async def both():
        return await asyncio.gather(workflow("uno"), workflow("due"))

    assert asyncio.run(both()) == [["uno", "uno"], ["due", "due"]]
    assert CorrelationContext.current() is None


def test_redaction_of_tokens_paths_and_content_fields():
    stream = io.StringIO()
    LoggingConfigurator(level="INFO", fmt="json", stream=stream).configure()
    home = os.path.expanduser("~")
    log_event(
        get_logger("x"),
        "chiamata",
        component="x",
        header=f"Authorization: Bearer {FAKE_SK}",
        url=f"https://h/?token={FAKE_GH}",
        path=f"{home}/progetto/a.py",
        content="def segreto(): return 42",
        prompt="testo utente",
    )
    try:
        raise RuntimeError(f"fallito con password={FAKE_GH}")
    except RuntimeError:
        log_event(
            get_logger("x"), "errore", level=logging.ERROR, component="x", exc_info=True
        )
    out = stream.getvalue()
    for leaked in (FAKE_GH, FAKE_SK, "def segreto", "testo utente", home + "/"):
        assert leaked not in out
    first, second = _json_lines(stream)
    assert first["content"] == "<omitted>" and first["path"] == "~/progetto/a.py"
    assert "<redacted>" in second["exception"]
    assert redact("nessun segreto qui") == "nessun segreto qui"


def test_file_rotation_and_fallback_to_stderr(tmp_path):
    log_file = tmp_path / "log" / "mdm.log"
    logger = LoggingConfigurator(
        level="INFO", fmt="json", file=log_file, max_bytes=10_000, backups=2
    ).configure()
    for i in range(400):
        log_event(logger, "riga", component="t", i=i, pad="x" * 50)
    files = sorted(p.name for p in log_file.parent.iterdir())
    assert files == ["mdm.log", "mdm.log.1", "mdm.log.2"]
    assert oct(log_file.stat().st_mode & 0o777) == "0o600"
    blocked = tmp_path / "bloccato"
    blocked.write_text("")  # un file dove servirebbe una directory
    stream = io.StringIO()
    LoggingConfigurator(
        level="INFO", fmt="json", file=blocked / "x.log", stream=stream
    ).configure()
    (warning,) = _json_lines(stream)
    assert (warning["event"], warning["status"]) == (
        "log_file_unavailable",
        "fallback_stderr",
    )
    assert warning["path"].endswith("x.log")


def test_metrics_cardinality_is_capped_and_counted():
    metrics = MetricRecorder(max_series=3)
    for i in range(10):
        metrics.increment("files", path=f"f{i}.py")
    metrics.observe("files", 1.0, path="f0.py")
    snapshot = metrics.snapshot()
    assert len(snapshot["series"]) == 3 and snapshot["dropped_series_updates"] == 7
    assert snapshot["series"][0] == {
        "name": "files",
        "labels": {"path": "f0.py"},
        "count": 2,
        "total": 1.0,
        "min": 1.0,
        "max": 1.0,
    }
    assert MetricRecorder(max_label_length=4)._get("m", {"l": "abcdefgh"}) is not None


def test_operation_logs_start_end_duration_status_and_metrics():
    stream = io.StringIO()
    LoggingConfigurator(level="DEBUG", fmt="json", stream=stream).configure()
    metrics = MetricRecorder()
    with operation("index", component="cli", metrics=metrics) as info:
        info["files"] = 2
    with pytest.raises(KeyError), operation("search", component="cli", metrics=metrics):
        raise KeyError("x")
    events = _json_lines(stream)
    assert [e["event"] for e in events] == [
        "index_started",
        "index_completed",
        "search_started",
        "search_failed",
    ]
    assert (
        events[0]["correlation_id"]
        == events[1]["correlation_id"]
        != events[2]["correlation_id"]
    )
    assert events[1]["files"] == 2 and events[1]["duration_ms"] is not None
    assert events[3]["error"] == "KeyError" and events[3]["status"] == "error"
    names = {
        (s["name"], s["labels"]["operation"]) for s in metrics.snapshot()["series"]
    }
    assert ("operations_failed", "search") in names and (
        "operations_completed",
        "index",
    ) in names


def test_audit_is_separate_private_and_redacted(tmp_path):
    audit = AuditLog(tmp_path / "audit" / "audit.jsonl")
    with CorrelationContext.start("c1"):
        audit.record(
            AuditEvent(
                "read_file",
                "denied",
                "sensitive_file",
                subject=f"{os.path.expanduser('~')}/.env",
            )
        )
    (row,) = audit.read()
    assert (
        row["decision"] == "denied"
        and row["correlation_id"] == "c1"
        and row["subject"] == "~/.env"
    )
    assert oct(audit.path.stat().st_mode & 0o777) == "0o600"


def test_cli_logs_go_to_stderr_with_one_correlation_per_workflow(
    tmp_path, monkeypatch, capsys
):
    root = tmp_path / "repo"
    root.mkdir()
    (root / "a.py").write_text("def f():\n    return 1\n")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("MONTHASDEVMIND_LOGGING_LEVEL", "DEBUG")
    monkeypatch.setenv("MONTHASDEVMIND_LOGGING_FORMAT", "json")
    assert (
        main(
            [
                "index",
                str(root),
                "--state-dir",
                str(tmp_path / "s"),
                "--no-embeddings",
                "--json",
            ]
        )
        == 0
    )
    captured = capsys.readouterr()
    assert json.loads(captured.out)["command"] == "index"  # stdout resta JSON puro
    events = [
        json.loads(line) for line in captured.err.splitlines() if line.startswith("{")
    ]
    assert [e["event"] for e in events] == ["index_started", "index_completed"]
    assert (
        len({e["correlation_id"] for e in events}) == 1 and events[1]["status"] == "ok"
    )
