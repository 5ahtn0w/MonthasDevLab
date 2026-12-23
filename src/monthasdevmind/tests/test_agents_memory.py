"""F022 — memoria degli agenti: scope, TTL, dedup, query, rifiuti, store indisponibile."""

import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from monthasdevmind.agents.memory import (
    MemoryError,
    MemoryQuery,
    MemoryRecord,
    MemoryScope,
    MemoryUnavailableError,
    SQLiteAgentMemory,
    open_memory,
    policy_path_check,
)
from monthasdevmind.knowledge.policy import FileAccessPolicy, PolicyConfig
from monthasdevmind.private_fs import is_private


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)

    def __call__(self):
        return self.now


def rec(summary="il modulo cli usa argparse", scope="project", **kw):
    base = {"agent_id": "reviewer@1.0", "provenance": "task:r1"}
    base.update(kw)
    return MemoryRecord(scope=MemoryScope(scope), summary=summary, **base)


def store(tmp_path, project="p1", session="s1", clock=None, **kw):
    kw.setdefault("path_allowed", lambda path: True)
    return SQLiteAgentMemory(
        tmp_path / "mem.sqlite",
        project_id=project,
        session_id=session,
        clock=clock or Clock(),
        **kw,
    )


def test_memory_file_is_private_and_schema_versioned(tmp_path):
    mem = store(tmp_path)
    assert is_private(tmp_path / "mem.sqlite")
    mem.append(rec())
    with sqlite3.connect(tmp_path / "mem.sqlite") as conn:
        conn.execute("UPDATE meta SET value='99' WHERE key='schema_version'")
    with pytest.raises(MemoryError) as err:
        store(tmp_path)
    assert err.value.code == "unsupported_schema_version"


def test_memory_scope_isolation_between_projects_and_sessions(tmp_path):
    a = store(tmp_path, "p1", "s1")
    a.append(rec("decisione di progetto"))
    a.append(rec("appunto di sessione", scope="session"))
    same_project_other_session = store(tmp_path, "p1", "s2")
    other_project = store(tmp_path, "p2", "s1")
    assert sorted(r.summary for r in a.query(MemoryQuery())) == [
        "appunto di sessione",
        "decisione di progetto",
    ]
    assert [r.summary for r in same_project_other_session.query(MemoryQuery())] == [
        "decisione di progetto"
    ]
    assert other_project.query(MemoryQuery()) == []
    record_id = a.query(MemoryQuery(text="decisione"))[0].id
    assert other_project.get(record_id) is None
    assert other_project.delete(record_id) is False
    assert a.get(record_id) is not None


def test_memory_ttl_hidden_before_purge_and_purge_is_deterministic(tmp_path):
    clock = Clock()
    mem = store(tmp_path, clock=clock)
    mem.append(rec("breve", ttl_seconds=60))
    mem.append(rec("lunga", ttl_seconds=3600))
    mem.append(rec("senza scadenza"))
    clock.now += timedelta(seconds=61)
    assert sorted(r.summary for r in mem.query(MemoryQuery())) == [
        "lunga",
        "senza scadenza",
    ]
    assert mem.purge_expired() == 1
    assert mem.purge_expired() == 0
    kept = mem.query(MemoryQuery(text="lunga"))[0]
    assert kept.expires_at == datetime(2026, 12, 22, 11, 0, tzinfo=UTC)


def test_memory_deduplicates_by_fingerprint(tmp_path):
    mem = store(tmp_path)
    first = mem.append(rec("Il  modulo CLI usa argparse", evidence_refs=("file:a.py",)))
    again = mem.append(
        rec("il modulo cli usa   argparse", evidence_refs=("file:a.py",))
    )
    other = mem.append(rec("il modulo cli usa argparse", evidence_refs=("file:b.py",)))
    assert again.deduplicated and again.id == first.id
    assert not other.deduplicated and other.id != first.id
    assert len(mem.query(MemoryQuery())) == 2


def test_memory_query_text_tags_agent_and_limit(tmp_path):
    clock = Clock()
    mem = store(tmp_path, clock=clock)
    for i in range(5):
        clock.now += timedelta(seconds=1)
        mem.append(rec(f"nota {i} sul parser", tags=("parser", f"n{i}")))
    mem.append(rec("altro argomento", agent_id="architect@1.0", tags=("arch",)))
    got = mem.query(MemoryQuery(text="PARSER nota", limit=3))
    assert [r.summary for r in got] == [
        "nota 4 sul parser",
        "nota 3 sul parser",
        "nota 2 sul parser",
    ]
    assert [r.summary for r in mem.query(MemoryQuery(tags=("parser", "n1")))] == [
        "nota 1 sul parser"
    ]
    assert len(mem.query(MemoryQuery(agent_id="architect@1.0"))) == 1
    for bad in (0, 101):
        with pytest.raises(MemoryError):
            mem.query(MemoryQuery(limit=bad))


@pytest.mark.parametrize(
    ("kw", "code"),
    [
        ({"provenance": ""}, "missing_provenance"),
        ({"agent_id": ""}, "missing_provenance"),
        ({"summary": "   "}, "invalid_summary"),
        ({"summary": "x" * 2001}, "invalid_summary"),
        ({"scope": "preference"}, "preference_not_approved"),
        ({"ttl_seconds": 0}, "invalid_ttl"),
        ({"summary": "la chiave è api_key=abc123def456"}, "secret_in_record"),
        ({"tags": ("ghp_abcdefghijklmnopqrstuvwxyz0123",)}, "secret_in_record"),
        ({"evidence_refs": ("",)}, "invalid_evidence_ref"),
    ],
)
def test_memory_invalid_record_rejected(tmp_path, kw, code):
    mem = store(tmp_path)
    with pytest.raises(MemoryError) as err:
        mem.append(rec(**kw))
    assert err.value.code == code
    assert mem.query(MemoryQuery()) == []


def test_memory_approved_preference_is_accepted(tmp_path):
    mem = store(tmp_path)
    mem.append(rec("risposte in italiano", scope="preference", approved_by="herve"))
    assert mem.query(MemoryQuery(scopes=(MemoryScope.PREFERENCE,)))[0].approved_by == (
        "herve"
    )


def test_memory_rejects_evidence_to_files_denied_by_policy(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "ok.py").write_text("x = 1\n")
    (repo / ".env").write_text("A=1\n")
    check = policy_path_check(repo, FileAccessPolicy(PolicyConfig(root=repo)))
    mem = store(tmp_path, path_allowed=check)
    mem.append(rec("ok", evidence_refs=("file:ok.py",)))
    for ref in ("file:.env", "file:../fuori.py", "file:/etc/passwd"):
        with pytest.raises(MemoryError) as err:
            mem.append(rec("no", evidence_refs=(ref,)))
        assert err.value.code == "evidence_path_denied"


def test_memory_delete_is_explicit_and_verifiable(tmp_path):
    mem = store(tmp_path)
    marker = "MARCATORE-UNICO-7731 da cancellare"
    rid = mem.append(rec(marker)).id
    assert marker.encode() in (tmp_path / "mem.sqlite").read_bytes()
    assert mem.delete(rid) is True
    assert mem.get(rid) is None and mem.delete(rid) is False
    with sqlite3.connect(tmp_path / "mem.sqlite") as conn:
        assert conn.execute("SELECT count(*) FROM records").fetchone()[0] == 0
    raw = (tmp_path / "mem.sqlite").read_bytes()
    assert b"MARCATORE-UNICO-7731" not in raw  # secure_delete: niente resti nel file


def test_memory_store_unavailable_optional_vs_required(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("")
    path = blocker / "mem.sqlite"  # genitore è un file: non si può creare
    memory, diags = open_memory(path, project_id="p", session_id="s", required=False)
    assert memory is None and diags[0].code == "memory_unavailable"
    with pytest.raises(MemoryUnavailableError):
        open_memory(path, project_id="p", session_id="s", required=True)


def test_memory_requires_scope_binding(tmp_path):
    with pytest.raises(MemoryError):
        SQLiteAgentMemory(tmp_path / "m.sqlite", project_id="", session_id="s")
