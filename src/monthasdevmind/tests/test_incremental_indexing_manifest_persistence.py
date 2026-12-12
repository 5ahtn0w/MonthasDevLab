"""Disposable native fixtures, never a production lifecycle integration."""

import ctypes as ct
import multiprocessing
import os
import subprocess
import sys
import traceback
from contextlib import contextmanager, nullcontext
from dataclasses import replace
from functools import partial

import pytest

from monthasdevmind.knowledge.indexing import IndexingError
from monthasdevmind.knowledge.indexing._manifest_codec import (
    _decode_manifest,
    _encode_manifest,
)
from monthasdevmind.knowledge.indexing._manifest_wire import _MAX_BYTES
from monthasdevmind.tests.support_manifest_persistence import (
    _ACCESS_ALL,
    _CONTENDER,
    _DEST,
    _DIRECTORY,
    _STATES,
    _TEMP,
    _Capability,
    _disposable,
    _Fixture,
    _fixture_root,
    _Native,
    _storage_fixture,  # noqa: F401 - pytest fixture
)
from monthasdevmind.tests.test_incremental_indexing_manifest import (
    binding,  # noqa: F401 - requested by the shared known_empty fixture
)
from monthasdevmind.tests.test_incremental_indexing_manifest import (
    known_empty as _shared_manifest,  # noqa: F401 - pytest fixture
)

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Native NTFS fixture")
_PROCESS_TIMEOUT = 20


@pytest.fixture(name="known_empty")
def _empty_manifest(request):
    return request.getfixturevalue("_shared_manifest")


def _install(fixture, manifest, fault=None):
    return fixture.install(fixture.capability("write"), manifest, fault=fault)


def _read(fixture):
    return fixture.read(fixture.capability("read"))


def test_native_same_volume_creation_and_replacement(fixture, known_empty):
    assert _install(fixture, known_empty).states == _STATES
    first = fixture._expected
    assert _read(fixture) == (known_empty, _encode_manifest(known_empty))
    changed = replace(known_empty, sequence=2)
    result = _install(fixture, changed)
    assert result.states == _STATES and result.outcome == "observed"
    assert "DEPLOYMENT_DURABILITY_QUALIFIED" not in result.states
    assert fixture._expected[0] == first[0] == fixture._identity[0]
    assert fixture._expected != first
    assert _read(fixture) == (changed, _encode_manifest(changed))
    assert not (fixture.path / _TEMP).exists()
    for authority in ("owner", "authorization", "readiness", "receipt", "durable"):
        assert not hasattr(result, authority)


def test_parent_flush_access_and_independent_identity(fixture, known_empty):
    native = fixture._native
    result = _install(fixture, known_empty)
    assert result.outcome == "observed" and result.states == _STATES
    with _fixture_root(native, fixture.path.parent) as (root, volume):
        readonly = native._relative(root, _DIRECTORY, directory=True)
        try:
            assert native._check(readonly, directory=True)[0] == fixture._identity
            assert not native.flush(readonly)
            assert ct.get_last_error() == 5  # ERROR_ACCESS_DENIED
            assert native.flush(fixture._fd)
            assert native._check(readonly, directory=True)[0] == fixture._identity
            assert set(native.source.names(readonly)) == {_DEST}
            with native._open_destination(readonly) as installed:
                identity, _ = native._check(installed)
                assert identity == fixture._expected and identity[0] == volume
                assert native._read(installed, identity) == _encode_manifest(
                    known_empty
                )
        finally:
            native.source.close(readonly)


def test_native_parent_flush_denial_stays_uncertain(fixture, known_empty, monkeypatch):
    native = fixture._native
    flush = native.flush
    with _fixture_root(native, fixture.path.parent) as (root, _):
        readonly = native._relative(root, _DIRECTORY, directory=True)
        try:
            monkeypatch.setattr(
                native, "flush", lambda fd: flush(readonly if fd == fixture._fd else fd)
            )
            result = _install(fixture, known_empty)
        finally:
            native.source.close(readonly)
    assert result.outcome == "uncertain" and result.states == _STATES[:6]
    assert result.error.category == "not_ready"
    assert (fixture.path / _DEST).read_bytes() == _encode_manifest(known_empty)
    assert not (fixture.path / _TEMP).exists()
    with pytest.raises(IndexingError, match="store_unavailable"):
        fixture.capability("write")


def test_closed_parent_handle_cannot_dispatch(fixture, known_empty):
    native = fixture._native
    with _fixture_root(native, fixture.path.parent) as (root, _):
        readonly = native._relative(root, _DIRECTORY, directory=True)
        try:
            stale = _Fixture(native, readonly, None)
            capability = stale.capability("write")
        finally:
            native.source.close(readonly)
        with pytest.raises(IndexingError, match="store_unavailable"):
            stale.install(capability, known_empty)
    assert next(native.source.names(fixture._fd), None) is None


def test_open_destination_blocks_native_replace_and_redacts_error(fixture, known_empty):
    assert _install(fixture, known_empty).outcome == "observed"
    native, directory, original = fixture._native, fixture._fd, fixture._expected
    changed = replace(known_empty, sequence=2)
    marker = "SYNTHETIC_ACTIVE_CALLER_SECRET"
    with native._open_destination(directory) as pinned:
        try:
            raise RuntimeError(marker)
        except RuntimeError:
            result = _install(fixture, changed)
        assert result.states == _STATES[:4] and result.outcome == "uncertain"
        assert native._check(pinned)[0] == original
        assert native._read(pinned, original) == _encode_manifest(known_empty)
    error = result.error
    assert str(error) == "F012 indexing failed: not_ready."
    assert error.__cause__ is error.__context__ is error.__traceback__ is None
    diagnostic = "".join(traceback.format_exception(error))
    for sensitive in (marker, str(fixture.path), original[1].hex()):
        assert sensitive not in diagnostic
    assert (fixture.path / _DEST).read_bytes() == _encode_manifest(known_empty)
    assert (fixture.path / _TEMP).read_bytes() == _encode_manifest(changed)
    with pytest.raises(IndexingError, match="store_unavailable"):
        fixture.capability("write")


def test_no_overwrite_uses_native_collision_guard(fixture):
    native, directory = fixture._native, fixture._fd
    unknown = fixture.path / _DEST
    unknown.write_bytes(b"synthetic foreign destination")
    candidate = native._create(directory, _TEMP, directory=False)
    try:
        native._write(candidate, b"synthetic replacement")
        with pytest.raises(OSError):
            native._install(candidate, directory, replace=False)
    finally:
        native.source.close(candidate)
    assert unknown.read_bytes() == b"synthetic foreign destination"
    assert (fixture.path / _TEMP).read_bytes() == b"synthetic replacement"


def test_rejects_foreign_destination_and_never_adopts_orphan(fixture, known_empty):
    orphan = fixture.path / _TEMP
    orphan.write_bytes(_encode_manifest(known_empty))
    result = _install(fixture, known_empty)
    assert result.outcome == "stopped" and not result.states
    assert not (fixture.path / _DEST).exists()
    assert orphan.read_bytes() == _encode_manifest(known_empty)
    with pytest.raises(IndexingError, match="store_unavailable"):
        fixture.capability("write")


def test_rejects_existing_manifest_even_with_matching_bytes(fixture, known_empty):
    destination = fixture.path / _DEST
    raw = _encode_manifest(known_empty)
    destination.write_bytes(raw)
    result = _install(fixture, known_empty)
    assert result.outcome == "stopped" and result.states == ()
    assert destination.read_bytes() == raw
    assert not (fixture.path / _TEMP).exists()


def test_rejects_destination_identity_drift(fixture, known_empty):
    _install(fixture, known_empty)
    destination = fixture.path / _DEST
    destination.rename(fixture.path / "original")
    destination.write_bytes(_encode_manifest(known_empty))
    with pytest.raises(IndexingError, match="store_unavailable"):
        _read(fixture)
    assert _install(fixture, known_empty).outcome == "stopped"


def test_rejects_hard_link_and_unexpected_file_type(fixture, known_empty):
    _install(fixture, known_empty)
    destination, link = fixture.path / _DEST, fixture.path / "extra"
    os.link(destination, link)
    with pytest.raises(IndexingError, match="store_unavailable"):
        _read(fixture)
    link.unlink()
    destination.unlink()
    destination.mkdir()
    with pytest.raises(IndexingError, match="store_unavailable"):
        _read(fixture)


def test_reparse_destination_is_not_followed(fixture, known_empty):
    _install(fixture, known_empty)
    destination, target = fixture.path / _DEST, fixture.path / "safe"
    destination.rename(target)
    try:
        destination.symlink_to(target)
    except OSError as error:
        if error.winerror == 1314:
            pytest.skip("This Windows token cannot create a symlink fixture")
        raise
    with pytest.raises(IndexingError, match="store_unavailable"):
        _read(fixture)
    assert target.read_bytes() == _encode_manifest(known_empty)


def test_disposable_directory_dacl_and_no_parent_substitution(fixture, known_empty):
    assert _install(fixture, known_empty, "file_sync").states == _STATES[:2]
    assert fixture._native._check(fixture._fd, directory=True)[0] == fixture._identity
    fd = fixture._native._relative(fixture._fd, _TEMP)
    try:
        assert fixture._native._check(fd)[0][0] == fixture._identity[0]
    finally:
        fixture._native.source.close(fd)
    with pytest.raises(PermissionError):
        fixture.path.rename(fixture.path.with_name("substitute"))


def test_unsupported_layout_rejected_without_pathname_fallback(fixture):
    with pytest.raises(OSError):
        fixture._native.source._device_name(r"\\example.invalid\remote" + "\\")
    nested = fixture.path / "not-a-pytest-owned-root"
    nested.mkdir()
    with pytest.raises(OSError), _disposable(nested):
        pytest.fail("The prototype must not allow arbitrary empty directories")
    assert not list(nested.iterdir())


@pytest.mark.parametrize(
    ("fault", "count", "installed"),
    [
        ("create", 0, False),
        ("write", 1, False),
        ("partial", 1, False),
        ("buffer_flush", 1, False),
        ("file_sync", 2, False),
        ("before_install", 3, False),
        ("install", 4, False),
        ("interrupted", 4, True),
        ("reopen", 4, True),
        ("identity", 4, True),
        ("before_metadata", 5, True),
        ("metadata", 6, True),
        ("final_verify", 6, True),
    ],
)
def test_faults_preserve_only_observed_states_and_cannot_replay(
    fixture, known_empty, fault, count, installed
):
    result = _install(fixture, known_empty, fault)
    assert result.states == _STATES[:count]
    assert result.outcome == ("uncertain" if count >= 4 else "stopped")
    assert result.error.category == ("not_ready" if count >= 4 else "store_unavailable")
    assert (fixture.path / _DEST).exists() == installed
    orphan = fixture.path / _TEMP
    assert orphan.exists() == (count > 0 and not installed)
    if fault == "partial":
        assert 0 < orphan.stat().st_size < len(_encode_manifest(known_empty))
    with pytest.raises(IndexingError, match="store_unavailable"):
        fixture.capability("write")


@pytest.mark.parametrize(
    "damage",
    ["corrupt", "truncate", "digest", "noncanonical", "version", "size", "size_exact"],
)
def test_protected_read_does_not_repair_corruption(fixture, known_empty, damage):
    assert _install(fixture, known_empty).outcome == "observed"
    destination = fixture.path / _DEST
    raw = destination.read_bytes()
    if damage in ("size", "size_exact"):
        size = _MAX_BYTES + (damage == "size")
        with destination.open("r+b") as output:
            output.truncate(size)
        with pytest.raises(
            IndexingError, match="limit" if damage == "size" else "corrupt"
        ):
            _read(fixture)
        assert destination.stat().st_size == size
        return
    if damage == "corrupt":
        bad = raw.replace(b'"sequence":1', b'"sequence":2', 1)
    elif damage == "truncate":
        bad = raw[:-12]
    elif damage == "digest":
        offset = raw.index(b'"body_sha256":"') + len(b'"body_sha256":"')
        bad = raw[:offset] + (b"0" if raw[offset] != 48 else b"1") + raw[offset + 1 :]
    elif damage == "version":
        bad = raw.replace(b'"schema_version":1', b'"schema_version":2', 1)
    else:
        bad = raw + b"\n"
    destination.write_bytes(bad)
    with pytest.raises(IndexingError, match="corrupt"):
        _read(fixture)
    rejected = _install(fixture, known_empty)
    assert rejected.outcome == "stopped" and not rejected.states
    assert destination.read_bytes() == bad


@contextmanager
def _process(context, target, *args):
    worker = context.Process(target=target, args=args)
    worker.start()
    try:
        yield worker
    finally:
        if worker.is_alive():
            worker.terminate()
            worker.join(timeout=_PROCESS_TIMEOUT)
        assert not worker.is_alive(), "Disposable test process did not exit"
        worker.close()


def _receive(connection):
    assert connection.poll(_PROCESS_TIMEOUT), "Disposable test process timed out"
    return connection.recv()


def _pause_at(connection, boundary, stage):
    if stage == boundary:
        connection.send("paused")
        assert _receive(connection) == "continue"


def _writer_child(connection, boundary):
    with connection:
        handle, (expected, digest, raw) = _receive(connection)
        native = _Native()
        directory = handle.detach()
        try:
            # Only the test supervisor transfers a handle to its own disposable store.
            participant = _Fixture(native, directory, None)
            participant._expected, participant._digest = expected, digest
            participant._checkpoint = partial(_pause_at, connection, boundary)
            result = _install(participant, _decode_manifest(raw))
            blocked = False
            if result.error is not None:
                with pytest.raises(IndexingError, match="store_unavailable"):
                    participant.capability("write")
                blocked = True
            connection.send((result.outcome, result.states, blocked))
        finally:
            native.source.close(directory)


@contextmanager
def _directory_worker(fixture, target, payload, *args):
    from multiprocessing.reduction import DupHandle

    context = multiprocessing.get_context("spawn")
    supervisor, child = context.Pipe()
    with supervisor, child, _process(context, target, child, *args) as worker:
        child.close()
        handle = DupHandle(fixture._fd, _ACCESS_ALL, worker.pid)
        supervisor.send((handle, payload))
        yield supervisor, worker


def _writer(fixture, manifest, boundary=None):
    payload = (fixture._expected, fixture._digest, _encode_manifest(manifest))
    return _directory_worker(fixture, _writer_child, payload, boundary)


def _finished(connection, worker):
    result = _receive(connection)
    worker.join(timeout=_PROCESS_TIMEOUT)
    assert worker.exitcode == 0
    return result


@pytest.mark.parametrize("existing", [False, True], ids=["create", "replace"])
def test_two_writers_contend_for_the_same_temporary_name(
    fixture, known_empty, existing
):
    prior = _encode_manifest(known_empty)
    if existing:
        assert _install(fixture, known_empty).outcome == "observed"
    winner = replace(known_empty, sequence=2)
    contender = replace(known_empty, sequence=3)
    with _writer(fixture, winner, "FILE_SYNCED") as (first, winning_process):
        assert _receive(first) == "paused"
        with _writer(fixture, contender) as (second, losing_process):
            assert _finished(second, losing_process) == ("stopped", (), True)
        destination = fixture.path / _DEST
        if existing:
            assert destination.read_bytes() == prior
        else:
            assert not destination.exists()
        first.send("continue")
        assert _finished(first, winning_process) == ("observed", _STATES, False)
    assert destination.read_bytes() == _encode_manifest(winner)
    assert not (fixture.path / _TEMP).exists()


def _native_rename_child(connection, start, replacing):
    with connection:
        handle, (name, raw) = _receive(connection)
        native = _Native()
        directory = handle.detach()
        try:
            parent, _ = native._check(directory, directory=True)
            candidate = native._create(directory, name, directory=False)
            try:
                identity, _ = native._check(candidate)
                assert identity[0] == parent[0]
                native._write(candidate, raw)
                assert (
                    native.flush(candidate) and native._read(candidate, identity) == raw
                )
                connection.send("ready")
                assert start.wait(_PROCESS_TIMEOUT)
                try:
                    native._install(candidate, directory, replace=replacing)
                except OSError:
                    connection.send(False)
                    return
            finally:
                native.source.close(candidate)
            with native._open_destination(directory) as installed:
                assert native._read(installed, identity) == raw
            connection.send(True)
        finally:
            native.source.close(directory)


@pytest.mark.parametrize("replacing", [False, True], ids=["absent", "destination-open"])
def test_two_native_renames_respect_absence_or_open_destination(
    fixture, known_empty, replacing
):
    dest = fixture.path / _DEST
    if replacing:
        assert _install(fixture, known_empty).outcome == "observed"
    pin = fixture._native._open_destination(fixture._fd) if replacing else nullcontext()
    start = multiprocessing.get_context("spawn").Event()
    first = (_TEMP, _encode_manifest(replace(known_empty, sequence=2)))
    second = (_CONTENDER, _encode_manifest(replace(known_empty, sequence=3)))
    with (
        pin as original,
        _directory_worker(fixture, _native_rename_child, first, start, replacing) as (
            one,
            a,
        ),
        _directory_worker(fixture, _native_rename_child, second, start, replacing) as (
            two,
            b,
        ),
    ):
        assert _receive(one) == _receive(two) == "ready"
        assert dest.exists() == replacing
        start.set()
        won = (_finished(one, a), _finished(two, b))
        if replacing:
            assert fixture._native._check(original)[0] == fixture._expected
    assert sum(won) == (0 if replacing else 1)
    if replacing:
        assert _read(fixture) == (known_empty, _encode_manifest(known_empty))
    for (name, raw), installed in zip((first, second), won, strict=True):
        assert (fixture.path / (_DEST if installed else name)).read_bytes() == raw
        if installed:
            assert not (fixture.path / name).exists()


def test_revalidation_rejects_replacement_after_initial_observation(
    fixture, known_empty
):
    assert _install(fixture, known_empty).outcome == "observed"
    previous = fixture._expected
    winner = replace(known_empty, sequence=2)
    stale = replace(known_empty, sequence=3)
    with _writer(fixture, stale, "before_create") as (first, worker):
        assert _receive(first) == "paused"
        assert _install(fixture, winner).outcome == "observed"
        assert fixture._expected != previous
        first.send("continue")
        assert _finished(first, worker) == ("stopped", _STATES[:3], True)
    assert _read(fixture) == (winner, _encode_manifest(winner))
    assert (fixture.path / _TEMP).read_bytes() == _encode_manifest(stale)
    assert _install(fixture, stale).outcome == "stopped"


def _exit_at(boundary, stage):
    if stage == boundary:
        os._exit(79)


def _crash_child(test_parent, raw, boundary):
    with _disposable(test_parent) as fixture:
        fixture._checkpoint = partial(_exit_at, boundary)
        _install(fixture, _decode_manifest(raw))


@pytest.mark.parametrize(
    ("boundary", "installed"),
    [
        ("TEMP_CREATED", False),
        ("TEMP_WRITTEN", False),
        ("FILE_SYNCED", False),
        ("before_final_destination_check", False),
        ("rename_returned", True),
        ("REPLACEMENT_OBSERVED", True),
        ("flush_returned", True),
        ("METADATA_SYNC_OBSERVED", True),
    ],
)
def test_process_exit_preserves_fixture_without_replay(
    tmp_path, known_empty, boundary, installed
):
    raw = _encode_manifest(known_empty)
    context = multiprocessing.get_context("spawn")
    root = tmp_path.resolve(strict=True)
    with _process(context, _crash_child, root, raw, boundary) as worker:
        worker.join(timeout=_PROCESS_TIMEOUT)
        assert worker.exitcode == 79
    fixture = root / _DIRECTORY
    artifact = _DEST if installed else _TEMP
    assert {entry.name for entry in fixture.iterdir()} == {artifact}
    expected = b"" if boundary == "TEMP_CREATED" else raw
    assert (fixture / artifact).read_bytes() == expected
    with pytest.raises(OSError), _disposable(root):
        pytest.fail("Existing fixture must never be adopted")
    assert (fixture / artifact).read_bytes() == expected


def test_rehashed_bytes_on_expected_identity_are_not_adopted(fixture, known_empty):
    assert _install(fixture, known_empty).outcome == "observed"
    destination = fixture.path / _DEST
    rebuilt = _encode_manifest(replace(known_empty, sequence=2))
    destination.write_bytes(rebuilt)
    with pytest.raises(IndexingError, match="corrupt"):
        _read(fixture)
    assert _install(fixture, known_empty).outcome == "stopped"
    assert destination.read_bytes() == rebuilt


def test_single_use_capability_and_redacted_errors(fixture, known_empty):
    real = fixture.capability("write")
    forged = _Capability(real.directory, real.expected, real.operation)
    marker = "SYNTHETIC_CALLER_SECRET"
    try:
        raise RuntimeError(marker)
    except RuntimeError:
        with pytest.raises(IndexingError) as caught:
            fixture.install(forged, known_empty)
    error = caught.value
    assert error.__cause__ is error.__context__ is None
    diagnostic = "".join(traceback.format_exception(error))
    assert marker not in diagnostic and str(fixture.path) not in diagnostic
    assert fixture.install(real, known_empty).outcome == "observed"
    with pytest.raises(IndexingError, match="store_unavailable"):
        fixture.install(real, known_empty)


def test_production_indexing_does_not_import_prototype():
    command = """
import sys
from monthasdevmind.knowledge import indexing
assert not any('support_manifest_persistence' in name for name in sys.modules)
assert not any('storage' in name.lower() or 'persistence' in name.lower() for name in indexing.__all__)
"""
    result = subprocess.run([sys.executable, "-B", "-c", command], check=False)
    assert result.returncode == 0
