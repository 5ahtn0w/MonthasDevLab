"""Windows qualification against disposable synthetic storage only."""

import ctypes as ct
import multiprocessing
import os
import pickle
import sqlite3
import sys
import traceback
from contextlib import closing, contextmanager
from ctypes import wintypes as wt
from dataclasses import replace

import pytest

from monthasdevmind.knowledge._strict_windows import _bind
from monthasdevmind.knowledge.indexing import IndexingError
from monthasdevmind.knowledge.indexing._manifest_codec import (
    _decode_manifest,
    _encode_manifest,
)
from monthasdevmind.tests.support_broker_gate import (
    _DB,
    _DELETE,
    _GATE,
    _GATE_ACCESS,
    _JOURNAL,
    _READ_SECURITY,
    _WRITE_DATA,
    _enroll,
    _FixtureOperation,
    _Gate,
    _GateNative,
    _Handoff,
    _open_gate,
)
from monthasdevmind.tests.support_manifest_persistence import (
    _DEST,
    _STATES,
    _TEMP,
    _disposable,
    _Fixture,
    _fixture_root,
    _Native,
    _require,
    _storage_fixture,  # noqa: F401 - pytest fixture
)
from monthasdevmind.tests.test_incremental_indexing_manifest import (
    binding,  # noqa: F401 - requested by the shared known_empty fixture
)
from monthasdevmind.tests.test_incremental_indexing_manifest import (
    known_empty as _shared_manifest,  # noqa: F401 - pytest fixture
)
from monthasdevmind.tests.test_incremental_indexing_manifest_persistence import (
    _PROCESS_TIMEOUT,
    _directory_worker,
    _finished,
    _receive,
)

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Native NTFS fixture")


@pytest.fixture(name="known_empty")
def _empty_manifest(request):
    return request.getfixturevalue("_shared_manifest")


@pytest.fixture(name="enrolled")
def _enrolled_gate(fixture):
    return _enroll(fixture)


def _operation(fixture, gate, manifest):
    return _FixtureOperation(fixture, gate, manifest.binding.policy_fingerprint)


def _persist(fixture, gate, manifest, operation):
    job = _operation(fixture, gate, manifest)
    return job.install(job.prepare(operation), manifest, operation)


def test_gate_lifetime_and_pinned_identity(fixture, enrolled):
    with (
        _open_gate(fixture._fd, enrolled) as first,
        _open_gate(fixture._fd, enrolled) as second,
    ):
        first.acquire()
        epoch = first.held()
        with pytest.raises(IndexingError, match="store_unavailable"):
            first.acquire()
        assert first.held() is epoch
        with pytest.raises(IndexingError, match="not_ready"):
            second.acquire()
        with pytest.raises(PermissionError):
            (fixture.path / _GATE).rename(fixture.path / "retired-lock")
        first.release()
        with pytest.raises(IndexingError, match="store_unavailable"):
            first.held()
        second.acquire()
        assert second.native._check(second.fd)[0] == enrolled.gate
        native, closed = second.native, second.fd
    with pytest.raises(OSError):
        native.source.metadata(closed)


@pytest.mark.parametrize("defect", ["invalid", "wrong", "replaced"])
def test_gate_rejects_invalid_or_unenrolled_object(fixture, enrolled, defect):
    if defect == "invalid":
        gate = _Gate(_GateNative(), fixture._fd, 0, enrolled)
        with pytest.raises(IndexingError, match="store_unavailable"):
            gate.acquire()
    elif defect == "wrong":
        native = _GateNative()
        fd = native._create(fixture._fd, _DB, directory=False)
        try:
            gate = _Gate(native, fixture._fd, fd, enrolled)
            with pytest.raises(IndexingError, match="store_unavailable"):
                gate.acquire()
        finally:
            native.source.close(fd)
    else:
        (fixture.path / _GATE).rename(fixture.path / "retired-lock")
        fresh = _enroll(fixture)
        assert fresh.gate != enrolled.gate
        with (
            _open_gate(fixture._fd, enrolled) as gate,
            pytest.raises(IndexingError, match="store_unavailable"),
        ):
            gate.acquire()
        with _open_gate(fixture._fd, fresh) as gate:
            gate.acquire()


def test_non_ntfs_report_rejects_fixture_root_before_mutation(tmp_path, monkeypatch):
    native = _GateNative()

    def report_other_filesystem(*args):
        args[-2].value = "ReFS"
        return 1

    monkeypatch.setattr(native.source, "_volume", report_other_filesystem)
    with pytest.raises(OSError), _fixture_root(native, tmp_path.resolve(strict=True)):
        pytest.fail("A non-NTFS volume must not be admitted")
    assert not list(tmp_path.iterdir())


def _contender(connection, start):
    with connection:
        handle, enrolled = _receive(connection)
        native = _GateNative()
        parent = handle.detach()
        try:
            with _open_gate(parent, enrolled) as gate:
                connection.send("ready")
                assert start.wait(_PROCESS_TIMEOUT)
                try:
                    gate.acquire()
                except IndexingError as error:
                    assert error.category == "not_ready"
                    connection.send("contended")
                    return
                connection.send("held")
                assert _receive(connection) == "release"
                gate.release()
                connection.send("released")
        finally:
            native.source.close(parent)


def test_two_processes_contend_without_waiting_or_retry(fixture, enrolled):
    start = multiprocessing.get_context("spawn").Event()
    with (
        _directory_worker(fixture, _contender, enrolled, start) as first,
        _directory_worker(fixture, _contender, enrolled, start) as second,
    ):
        assert _receive(first[0]) == _receive(second[0]) == "ready"
        start.set()
        replies = (_receive(first[0]), _receive(second[0]))
        assert sorted(replies) == ["contended", "held"]
        for reply, (connection, process) in zip(replies, (first, second), strict=True):
            if reply == "held":
                connection.send("release")
                assert _finished(connection, process) == "released"
            else:
                process.join(timeout=_PROCESS_TIMEOUT)
                assert process.exitcode == 0
    with _open_gate(fixture._fd, enrolled) as gate:
        gate.acquire()
        assert gate.native._check(gate.fd)[0] == enrolled.gate


def test_gate_serializes_cooperative_manifest_replacement(
    fixture, enrolled, known_empty
):
    with _open_gate(fixture._fd, enrolled) as gate:
        gate.acquire()
        assert _persist(fixture, gate, known_empty, "create").states == _STATES
        original = fixture._expected
        changed = replace(known_empty, sequence=2)
        visited = []

        def verify_during_protocol(stage):
            if stage in ("before_create", "rename_returned", _STATES[-1]):
                gate.held()
                visited.append(stage)

        fixture._checkpoint = verify_during_protocol
        start = multiprocessing.get_context("spawn").Event()
        with _directory_worker(fixture, _contender, enrolled, start) as (conn, child):
            assert _receive(conn) == "ready"
            start.set()
            assert _finished(conn, child) == "contended"
        result = _persist(fixture, gate, changed, "replace")
        assert result.outcome == "observed" and result.states == _STATES
        assert visited == ["before_create", "rename_returned", _STATES[-1]]
        assert fixture._expected != original
        with fixture._native._open_destination(fixture._fd) as fd:
            assert fixture._native._read(fd, fixture._expected) == _encode_manifest(
                changed
            )
        gate.release()


@pytest.mark.parametrize(
    "defect",
    ["release", "directory", "destination", "operation", "policy", "reuse", "forgery"],
)
def test_test_handoff_is_fail_closed(fixture, enrolled, known_empty, defect):
    with _open_gate(fixture._fd, enrolled) as gate:
        gate.acquire()
        assert _persist(fixture, gate, known_empty, "create").outcome == "observed"
        changed = replace(known_empty, sequence=2)
        job = _operation(fixture, gate, changed)
        handoff = job.prepare("replace")
        with pytest.raises(TypeError, match="not serializable"):
            pickle.dumps(handoff)
        operation = "replace"
        raw = _encode_manifest(known_empty)
        if defect == "release":
            gate.release()
            gate.acquire()
        elif defect == "directory":
            fixture._identity = (fixture._identity[0], b"\0" * 16)
        elif defect == "destination":
            path = fixture.path / _DEST
            path.rename(fixture.path / "retired-manifest")
            path.write_bytes(raw)
        elif defect == "operation":
            operation = "create"
        elif defect == "policy":
            job.policy = "different-test-policy"
        elif defect == "reuse":
            assert job.install(handoff, changed, operation).outcome == "observed"
            raw = _encode_manifest(changed)
        else:
            handoff = replace(handoff)
        with pytest.raises(IndexingError, match="store_unavailable"):
            job.install(handoff, changed, operation)
        assert (fixture.path / _DEST).read_bytes() == raw
        assert not (fixture.path / _TEMP).exists()


def _crash_child(connection, boundary):
    def stop_at(stage):
        if stage == boundary:
            connection.send("paused")
            assert _receive(connection) == "terminate"
            os._exit(79)

    with connection:
        handle, (enrolled, expected, digest, raw) = _receive(connection)
        native = _Native()
        parent = handle.detach()
        try:
            fixture = _Fixture(native, parent, None)
            fixture._expected, fixture._digest = expected, digest
            fixture._checkpoint = stop_at
            with _open_gate(parent, enrolled) as gate:
                stop_at("before_gate")
                gate.acquire()
                stop_at("after_gate")
                job = _operation(fixture, gate, _decode_manifest(raw))
                stop_at("before_observation")
                handoff = job.prepare("replace")
                stop_at("handoff_prepared")
                result = job.install(handoff, _decode_manifest(raw), "replace")
                assert result.outcome == "observed"
                stop_at("before_release")
        finally:
            native.source.close(parent)


@pytest.mark.parametrize(
    ("boundary", "installed", "temporary"),
    [
        ("before_gate", False, False),
        ("after_gate", False, False),
        ("before_observation", False, False),
        ("handoff_prepared", False, False),
        ("before_final_destination_check", False, True),
        ("rename_returned", True, False),
        ("REPLACEMENT_OBSERVED", True, False),
        ("before_release", True, False),
    ],
)
def test_crash_releases_gate_but_does_not_confer_authority(
    fixture, enrolled, known_empty, boundary, installed, temporary
):
    with _open_gate(fixture._fd, enrolled) as gate:
        gate.acquire()
        assert _persist(fixture, gate, known_empty, "create").outcome == "observed"
        gate.release()
        manifest = replace(known_empty, sequence=2)
        raw = _encode_manifest(manifest)
        payload = (enrolled, fixture._expected, fixture._digest, raw)
        with _directory_worker(fixture, _crash_child, payload, boundary) as (
            conn,
            child,
        ):
            assert _receive(conn) == "paused"
            if boundary != "before_gate":
                with pytest.raises(IndexingError, match="not_ready"):
                    gate.acquire()
            conn.send("terminate")
            child.join(timeout=_PROCESS_TIMEOUT)
            assert child.exitcode == 79
        gate.acquire()
        assert gate.native._check(gate.fd)[0] == enrolled.gate
        job = _operation(fixture, gate, manifest)
        fabricated = _Handoff(
            gate.held(), enrolled.directory, fixture._expected, job.policy, "replace"
        )
        with pytest.raises(IndexingError, match="store_unavailable"):
            job.install(fabricated, manifest, "replace")
        if installed:
            with pytest.raises(IndexingError, match="store_unavailable"):
                job.prepare("replace")
        assert (fixture.path / _DEST).read_bytes() == (
            raw if installed else _encode_manifest(known_empty)
        )
        candidate = fixture.path / _TEMP
        assert candidate.exists() == temporary
        if temporary:
            assert candidate.read_bytes() == raw
        with pytest.raises(OSError), _disposable(fixture.path.parent):
            pytest.fail("A prior fixture must not be adopted after crash")


def test_parent_flush_error_under_gate_stays_uncertain(
    fixture, enrolled, known_empty, monkeypatch
):
    native = fixture._native
    flush = native.flush
    monkeypatch.setattr(native, "flush", lambda fd: fd != fixture._fd and flush(fd))
    with _open_gate(fixture._fd, enrolled) as gate:
        gate.acquire()
        result = _persist(fixture, gate, known_empty, "create")
        assert result.states == _STATES[:6] and result.outcome == "uncertain"
        assert result.error.category == "not_ready"
        assert (fixture.path / _DEST).read_bytes() == _encode_manifest(known_empty)
        with pytest.raises(IndexingError, match="store_unavailable"):
            fixture.capability("write")


@pytest.mark.parametrize("kind", ["hard_link", "reparse"])
def test_gate_rejects_link_ambiguity(fixture, enrolled, kind):
    gate_path = fixture.path / _GATE
    alternate = fixture.path / "original-gate"
    if kind == "hard_link":
        os.link(gate_path, alternate)
    else:
        gate_path.rename(alternate)
        gate_path.symlink_to(alternate)
    with (
        _open_gate(fixture._fd, enrolled) as gate,
        pytest.raises(IndexingError, match="store_unavailable"),
    ):
        gate.acquire()


def test_fixture_dacls_and_real_sqlite_sidecar(
    fixture, enrolled, known_empty, record_property
):
    with _open_gate(fixture._fd, enrolled) as gate:
        gate.acquire()
        native, parent = gate.native, fixture._fd
        volume = enrolled.directory[0]
        assert native._check(parent, directory=True)[0] == enrolled.directory
        assert native._check(gate.fd)[0] == enrolled.gate
        assert _persist(fixture, gate, known_empty, "create").outcome == "observed"
        with fixture._native._open_destination(parent) as fd:
            assert fixture._native._check(fd)[0][0] == volume
        temporary = fixture._native._create(parent, _TEMP, directory=False)
        try:
            assert fixture._native._check(temporary)[0][0] == volume
        finally:
            fixture._native.source.close(temporary)
        db = native._create(parent, _DB, directory=False)
        try:
            expected = native._check(db)[0]
        finally:
            native.source.close(db)
        with closing(sqlite3.connect(fixture.path / _DB)) as sqlite:
            assert sqlite.execute("PRAGMA journal_mode=DELETE").fetchone() == (
                "delete",
            )
            sqlite.execute("CREATE TABLE sample (n INTEGER)")
            sqlite.execute("BEGIN IMMEDIATE")
            sqlite.execute("INSERT INTO sample VALUES (1)")
            with (
                native.opened(parent, _DB, _READ_SECURITY) as db,
                native.opened(parent, _JOURNAL, _READ_SECURITY) as journal,
            ):
                assert native._check(db)[0] == expected
                metadata = native.source.metadata(journal)
                assert metadata[0] == volume and not metadata[2] and metadata[4] == 1
                same_owner, protected, expected_aces = native.security_profile(journal)
                record_property("journal_exact_owner", same_owner)
                record_property("journal_protected_dacl", protected)
                record_property("journal_expected_ace_grants", expected_aces)
                if same_owner and protected:
                    native._check(journal)  # Also require the exact allowed ACEs.
                else:
                    with pytest.raises(OSError):
                        native._check(journal)
            sqlite.rollback()


class _SidAndAttributes(ct.Structure):
    _fields_ = [("sid", ct.c_void_p), ("attributes", wt.DWORD)]


@contextmanager
def _restricted_probe(native):
    security = ct.WinDLL("advapi32", use_last_error=True)
    ptr = ct.c_void_p
    handle, dword = wt.HANDLE, wt.DWORD
    restrict = _bind(
        security,
        "CreateRestrictedToken",
        wt.BOOL,
        handle,
        dword,
        dword,
        ptr,
        dword,
        ptr,
        dword,
        ct.POINTER(_SidAndAttributes),
        ct.POINTER(handle),
    )
    to_sid = _bind(
        security, "ConvertStringSidToSidW", wt.BOOL, wt.LPCWSTR, ct.POINTER(ptr)
    )
    impersonate = _bind(security, "ImpersonateLoggedOnUser", wt.BOOL, handle)
    revert = _bind(security, "RevertToSelf", wt.BOOL)
    token, restricted, sid = handle(), handle(), ptr()
    acl = native.acl
    _require(acl._open_token(acl._process(), 0xA, ct.byref(token)))
    try:
        _require(to_sid("S-1-5-7", ct.byref(sid)))
        constraint = _SidAndAttributes(sid, 0)
        _require(
            restrict(
                token,
                1,
                0,
                None,
                0,
                None,
                1,
                ct.byref(constraint),
                ct.byref(restricted),
            )
        )
        _require(impersonate(restricted))
        try:
            yield
        finally:
            if not revert():
                os._exit(80)
    finally:
        for opened in (restricted, token):
            if opened.value:
                acl._close(opened)
        if sid.value:
            acl._free(sid)


def _writer_probe(connection, restricted):
    with connection:
        handle, payload = _receive(connection)
        native = _GateNative()
        parent = handle.detach()
        try:
            if restricted:
                with _restricted_probe(native):
                    for name, access in (
                        (_DEST, _WRITE_DATA),
                        (_DEST, _DELETE),
                        (_DEST, 0x180000),  # SYNCHRONIZE | WRITE_OWNER
                        (_GATE, _GATE_ACCESS),
                    ):
                        with (
                            pytest.raises(PermissionError),
                            native.opened(parent, name, access),
                        ):
                            pytest.fail(
                                "Restricted token must not receive mutating access"
                            )
                connection.send("custody-denied")
            else:
                with native.opened(parent, _GATE, _GATE_ACCESS) as fd:
                    one = wt.DWORD()
                    assert not native.write(fd, b"x", 1, ct.byref(one), None)
                    assert ct.get_last_error() == 33 and one.value == 0
                with native.opened(parent, _DEST, _GATE_ACCESS) as fd:
                    assert native._check(fd)[0] == payload[0]
                    native._write(fd, payload[1])
                    assert native.flush(fd)
                connection.send("gate-range-denied-manifest-not-protected")
        finally:
            native.source.close(parent)


def test_lock_is_not_custody_and_restricted_token_is_denied(
    fixture, enrolled, known_empty
):
    changed = replace(known_empty, sequence=2)
    raw = _encode_manifest(changed)
    with _open_gate(fixture._fd, enrolled) as gate:
        gate.acquire()
        assert _persist(fixture, gate, known_empty, "create").outcome == "observed"
        previous = _encode_manifest(known_empty)
        assert len(raw) == len(previous)
        with _directory_worker(fixture, _writer_probe, None, True) as (conn, child):
            child.join(timeout=_PROCESS_TIMEOUT)
            assert child.exitcode == 0
            assert _receive(conn) == "custody-denied"
        assert (fixture.path / _DEST).read_bytes() == previous
        job = _operation(fixture, gate, changed)
        handoff = job.prepare("replace")
        with _directory_worker(
            fixture, _writer_probe, (fixture._expected, raw), False
        ) as (
            conn,
            child,
        ):
            child.join(timeout=_PROCESS_TIMEOUT)
            assert child.exitcode == 0
            assert _receive(conn) == "gate-range-denied-manifest-not-protected"
        gate.held()
        assert (fixture.path / _DEST).read_bytes() == raw
        with pytest.raises(IndexingError, match="store_unavailable"):
            job.install(handoff, changed, "replace")
        assert not (fixture.path / _TEMP).exists()


def test_gate_denial_redacts_active_caller_exception(fixture, enrolled):
    marker = "SYNTHETIC_L3_CALLER_SECRET"
    with (
        _open_gate(fixture._fd, enrolled) as first,
        _open_gate(fixture._fd, enrolled) as second,
    ):
        first.acquire()
        try:
            raise RuntimeError(marker)
        except RuntimeError:
            with pytest.raises(
                IndexingError, match=r"^F012 indexing failed: not_ready\.$"
            ) as caught:
                second.acquire()
        error = caught.value
        assert error.__cause__ is error.__context__ is None
        diagnostic = "".join(traceback.format_exception(error))
        for value in (
            marker,
            str(fixture.path),
            enrolled.gate[1].hex(),
            first.native.acl._user,
        ):
            assert value not in diagnostic
