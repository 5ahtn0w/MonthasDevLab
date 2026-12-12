"""Disposable native fixtures, never a production lifecycle integration."""

import multiprocessing
import os
import subprocess
import sys
import traceback
from dataclasses import replace

import pytest

from monthasdevmind.knowledge.indexing import IndexingError
from monthasdevmind.knowledge.indexing._manifest_codec import (
    _decode_manifest,
    _encode_manifest,
)
from monthasdevmind.knowledge.indexing._manifest_wire import _MAX_BYTES
from monthasdevmind.tests.support_manifest_persistence import (
    _DEST,
    _DIRECTORY,
    _STATES,
    _TEMP,
    _Capability,
    _disposable,
    _storage_fixture,  # noqa: F401 - pytest fixture
)
from monthasdevmind.tests.test_incremental_indexing_manifest import (
    binding,  # noqa: F401 - requested by the shared known_empty fixture
)
from monthasdevmind.tests.test_incremental_indexing_manifest import (
    known_empty as _shared_manifest,  # noqa: F401 - pytest fixture
)

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Native NTFS fixture")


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


def _crash_child(test_parent, raw):
    with _disposable(test_parent) as fixture:
        _install(fixture, _decode_manifest(raw), "process_exit")


def test_crash_after_replacement_preserves_fixture_without_replay(
    tmp_path, known_empty
):
    raw = _encode_manifest(known_empty)
    worker = multiprocessing.get_context("spawn").Process(
        target=_crash_child, args=(tmp_path.resolve(strict=True), raw)
    )
    worker.start()
    try:
        worker.join(timeout=25)
        assert worker.exitcode == 79
    finally:
        if worker.is_alive():
            worker.terminate()
            worker.join()
        worker.close()
    fixture = tmp_path / _DIRECTORY
    assert (fixture / _DEST).read_bytes() == raw
    assert not (fixture / _TEMP).exists()
    with pytest.raises(OSError), _disposable(tmp_path.resolve(strict=True)):
        pytest.fail("Existing fixture must never be adopted")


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
