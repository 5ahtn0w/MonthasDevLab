import hashlib
import os
import sys
from pathlib import Path

import pytest

from monthasdevmind.knowledge import hashing, protected_io
from monthasdevmind.knowledge import reader as reader_module
from monthasdevmind.knowledge.changes import FileFingerprint, IncompleteSnapshotError
from monthasdevmind.knowledge.hashing import fingerprint_file
from monthasdevmind.knowledge.policy import (
    AccessDeniedError,
    FileAccessPolicy,
    PolicyConfig,
    ReasonCode,
)
from monthasdevmind.knowledge.protected_io import ProtectedBinaryFile


def make_policy(root: Path, **options) -> FileAccessPolicy:
    return FileAccessPolicy(PolicyConfig(root=root, **options))


def make_symlink(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("symlink non supportati su questo filesystem")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    return root


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --- A. Determinismo ------------------------------------------------------


def test_identical_content_same_hash_and_fingerprint_fields(repo):
    (repo / "a.py").write_bytes(b"hello")
    (repo / "b.py").write_bytes(b"hello")
    policy = make_policy(repo)
    a = fingerprint_file(repo / "a.py", policy)
    b = fingerprint_file(repo / "b.py", policy)
    assert isinstance(a, FileFingerprint)
    assert a.content_hash == b.content_hash == sha(b"hello")
    assert a.relative_path == "a.py"
    assert a.size_bytes == 5
    assert a.mtime_ns == (repo / "a.py").stat().st_mtime_ns


def test_different_content_different_hash(repo):
    (repo / "a.py").write_bytes(b"hello")
    (repo / "b.py").write_bytes(b"hellp")
    policy = make_policy(repo)
    assert (
        fingerprint_file(repo / "a.py", policy).content_hash
        != fingerprint_file(repo / "b.py", policy).content_hash
    )


def test_empty_file(repo):
    (repo / "a.py").write_bytes(b"")
    fp = fingerprint_file(repo / "a.py", make_policy(repo))
    assert fp.content_hash == sha(b"")
    assert fp.size_bytes == 0


def test_unicode_hashed_as_original_bytes(repo):
    data = "caffè ☕ \u00e9".encode()
    (repo / "a.py").write_bytes(data)
    assert fingerprint_file(repo / "a.py", make_policy(repo)).content_hash == sha(data)


def test_crlf_and_lf_differ(repo):
    (repo / "a.py").write_bytes(b"a\r\nb\r\n")
    (repo / "b.py").write_bytes(b"a\nb\n")
    policy = make_policy(repo)
    crlf = fingerprint_file(repo / "a.py", policy)
    lf = fingerprint_file(repo / "b.py", policy)
    assert crlf.content_hash == sha(b"a\r\nb\r\n")
    assert crlf.content_hash != lf.content_hash


def test_hash_is_lowercase_hex_and_non_utf8_supported(repo):
    data = b"\xff\xfe\xfa"
    (repo / "a.py").write_bytes(data)
    value = fingerprint_file(repo / "a.py", make_policy(repo)).content_hash
    assert value == sha(data)
    assert value == value.lower()
    assert len(value) == 64


def test_relative_path_is_posix_and_not_absolute(repo):
    (repo / "pkg").mkdir()
    (repo / "pkg" / "m.py").write_bytes(b"x")
    fp = fingerprint_file(repo / "pkg" / "m.py", make_policy(repo))
    assert fp.relative_path == "pkg/m.py"
    assert str(repo) not in str(fp.to_dict())


# --- B. Streaming ---------------------------------------------------------


def test_large_file_multiple_chunks(repo):
    data = bytes(range(32, 127)) * 5000
    (repo / "a.py").write_bytes(data)
    policy = make_policy(repo, max_file_size_bytes=len(data))
    assert fingerprint_file(repo / "a.py", policy, 1000).content_hash == sha(data)


def test_chunk_sizes_give_identical_hash(repo):
    data = bytes(range(32, 127)) * 100
    (repo / "a.py").write_bytes(data)
    policy = make_policy(repo)
    hashes = {
        fingerprint_file(repo / "a.py", policy, n).content_hash
        for n in (1, 7, 64, 10**6)
    }
    assert hashes == {sha(data)}


def test_reads_never_exceed_chunk_size(repo, monkeypatch):
    (repo / "a.py").write_bytes(b"x" * 1000)
    sizes: list[int] = []
    real_read = ProtectedBinaryFile.read

    def spy(self, size=protected_io.DEFAULT_CHUNK_SIZE):
        sizes.append(size)
        return real_read(self, size)

    monkeypatch.setattr(ProtectedBinaryFile, "read", spy)
    fingerprint_file(repo / "a.py", make_policy(repo), 100)
    assert sizes and set(sizes) == {100}


@pytest.mark.parametrize("bad", [0, -1])
def test_invalid_chunk_size_value(repo, bad):
    (repo / "a.py").write_bytes(b"x")
    with pytest.raises(ValueError):
        fingerprint_file(repo / "a.py", make_policy(repo), bad)


@pytest.mark.parametrize("bad", ["8", 1.5, None, True])
def test_invalid_chunk_size_type(repo, bad):
    (repo / "a.py").write_bytes(b"x")
    with pytest.raises(TypeError):
        fingerprint_file(repo / "a.py", make_policy(repo), bad)


def test_invalid_chunk_size_rejected_before_opening(repo, monkeypatch):
    (repo / "a.py").write_bytes(b"x")

    def forbidden(*args, **kwargs):
        raise AssertionError("file aperto")

    monkeypatch.setattr(os, "open", forbidden)
    with pytest.raises(ValueError):
        fingerprint_file(repo / "a.py", make_policy(repo), 0)


# --- C. Sicurezza -----------------------------------------------------------


def test_env_denied_without_opening(repo, monkeypatch):
    (repo / ".env").write_bytes(b"TOKEN=x")

    def forbidden(*args, **kwargs):
        raise AssertionError("file negato aperto")

    monkeypatch.setattr(os, "open", forbidden)
    with pytest.raises(AccessDeniedError) as exc_info:
        fingerprint_file(repo / ".env", make_policy(repo))
    assert exc_info.value.decision.reason_code == ReasonCode.SENSITIVE_FILE
    assert "TOKEN" not in str(exc_info.value)


def test_external_symlink_denied(repo, tmp_path):
    (tmp_path / "out.py").write_bytes(b"x")
    make_symlink(repo / "link.py", tmp_path / "out.py")
    with pytest.raises(AccessDeniedError):
        fingerprint_file(repo / "link.py", make_policy(repo))


def test_internal_symlink_keeps_link_relative_path(repo):
    (repo / "real.py").write_bytes(b"x")
    make_symlink(repo / "alias.py", repo / "real.py")
    fp = fingerprint_file(repo / "alias.py", make_policy(repo))
    assert fp.relative_path == "alias.py"
    assert fp.content_hash == sha(b"x")


def test_binary_extension_denied(repo):
    (repo / "a.png").write_bytes(b"x")
    with pytest.raises(AccessDeniedError) as exc_info:
        fingerprint_file(repo / "a.png", make_policy(repo))
    assert exc_info.value.decision.reason_code == ReasonCode.BINARY_EXTENSION


def test_oversized_file_denied(repo):
    (repo / "a.py").write_bytes(b"x" * 11)
    with pytest.raises(AccessDeniedError) as exc_info:
        fingerprint_file(repo / "a.py", make_policy(repo, max_file_size_bytes=10))
    assert exc_info.value.decision.reason_code == ReasonCode.TOO_LARGE


def test_outside_root_denied(repo, tmp_path):
    (tmp_path / "out.py").write_bytes(b"x")
    with pytest.raises(AccessDeniedError) as exc_info:
        fingerprint_file(tmp_path / "out.py", make_policy(repo))
    assert exc_info.value.decision.reason_code == ReasonCode.OUTSIDE_ROOT


def test_invalid_argument_types(repo):
    (repo / "a.py").write_bytes(b"x")
    with pytest.raises(TypeError):
        fingerprint_file(str(repo / "a.py"), make_policy(repo))  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        fingerprint_file(repo / "a.py", None)  # type: ignore[arg-type]


def test_no_legacy_reader_fallback(repo, monkeypatch):
    (repo / "a.py").write_bytes(b"x")

    def forbidden(*args, **kwargs):
        raise AssertionError("ContentReader usato")

    monkeypatch.setattr(reader_module.ContentReader, "read", forbidden)
    monkeypatch.setattr(reader_module.ContentReader, "_read_protected", forbidden)
    assert fingerprint_file(repo / "a.py", make_policy(repo)).content_hash == sha(b"x")
    assert not hasattr(hashing, "ContentReader")


def test_unverifiable_opened_path_fails_closed(repo, monkeypatch):
    (repo / "a.py").write_bytes(b"x")
    monkeypatch.setattr(reader_module, "_opened_path", lambda fd: None)
    with pytest.raises(AccessDeniedError) as exc_info:
        fingerprint_file(repo / "a.py", make_policy(repo))
    assert exc_info.value.decision.reason_code == ReasonCode.IO_ERROR


def test_missing_file_and_directory(repo):
    policy = make_policy(repo)
    with pytest.raises((AccessDeniedError, FileNotFoundError)):
        fingerprint_file(repo / "missing.py", policy)
    (repo / "d.py").mkdir()
    with pytest.raises((AccessDeniedError, OSError)):
        fingerprint_file(repo / "d.py", policy)


def test_permission_error_propagated(repo, monkeypatch):
    (repo / "a.py").write_bytes(b"x")

    def deny(*args, **kwargs):
        raise PermissionError("negato")

    monkeypatch.setattr(os, "open", deny)
    with pytest.raises(PermissionError):
        fingerprint_file(repo / "a.py", make_policy(repo))


# --- D. Stabilita' ----------------------------------------------------------


def patch_first_read(monkeypatch, action):
    """Esegue ``action`` dopo la prima lettura dell'handle protetto."""
    real_read = ProtectedBinaryFile.read
    state = {"done": False}

    def wrapper(self, size=protected_io.DEFAULT_CHUNK_SIZE):
        data = real_read(self, size)
        if not state["done"]:
            state["done"] = True
            action()
        return data

    monkeypatch.setattr(ProtectedBinaryFile, "read", wrapper)


def test_file_grows_during_hashing(repo, monkeypatch):
    target = repo / "a.py"
    target.write_bytes(b"x" * 100)

    def grow():
        with target.open("ab") as writer:
            writer.write(b"y" * 10)

    patch_first_read(monkeypatch, grow)
    with pytest.raises(IncompleteSnapshotError):
        fingerprint_file(target, make_policy(repo), 50)


def test_file_shrinks_during_hashing(repo, monkeypatch):
    target = repo / "a.py"
    target.write_bytes(b"x" * 100)

    def shrink():
        with target.open("r+b") as writer:
            writer.truncate(60)

    patch_first_read(monkeypatch, shrink)
    with pytest.raises(IncompleteSnapshotError):
        fingerprint_file(target, make_policy(repo), 50)


def test_metadata_change_without_size_change(repo, monkeypatch):
    target = repo / "a.py"
    target.write_bytes(b"x" * 100)
    before = target.stat()

    def touch():
        os.utime(target, ns=(before.st_atime_ns, before.st_mtime_ns + 5_000_000_000))

    patch_first_read(monkeypatch, touch)
    with pytest.raises(IncompleteSnapshotError):
        fingerprint_file(target, make_policy(repo), 50)


def test_unverifiable_stability_is_not_accepted(repo, monkeypatch):
    (repo / "a.py").write_bytes(b"x" * 10)
    monkeypatch.setattr(ProtectedBinaryFile, "is_unchanged", lambda self: False)
    with pytest.raises(IncompleteSnapshotError) as exc_info:
        fingerprint_file(repo / "a.py", make_policy(repo))
    assert str(repo) not in str(exc_info.value)


def test_file_disappearing_during_access(repo, monkeypatch):
    target = repo / "a.py"
    target.write_bytes(b"x" * 100)

    def remove():
        try:
            target.unlink()
        except OSError:
            pytest.skip("eliminazione di un file aperto non permessa")

    patch_first_read(monkeypatch, remove)
    try:
        fp = fingerprint_file(target, make_policy(repo), 50)
    except IncompleteSnapshotError:
        return
    # Su POSIX l'handle resta valido: l'hash e' quello dei byte verificati.
    assert fp.content_hash == sha(b"x" * 100)


def test_descriptor_closed_after_instability(repo, monkeypatch):
    target = repo / "a.py"
    target.write_bytes(b"x" * 100)
    opened: list[int] = []
    real_open = os.open

    def spy(*args, **kwargs):
        fd = real_open(*args, **kwargs)
        opened.append(fd)
        return fd

    monkeypatch.setattr(os, "open", spy)
    monkeypatch.setattr(ProtectedBinaryFile, "is_unchanged", lambda self: False)
    with pytest.raises(IncompleteSnapshotError):
        fingerprint_file(target, make_policy(repo))
    assert len(opened) == 1
    with pytest.raises(OSError):
        os.fstat(opened[0])


def test_no_retry_and_single_open_on_instability(repo, monkeypatch):
    (repo / "a.py").write_bytes(b"x")
    calls: list[int] = []
    real_open = os.open

    def spy(*args, **kwargs):
        calls.append(1)
        return real_open(*args, **kwargs)

    monkeypatch.setattr(os, "open", spy)
    monkeypatch.setattr(ProtectedBinaryFile, "is_unchanged", lambda self: False)
    with pytest.raises(IncompleteSnapshotError):
        fingerprint_file(repo / "a.py", make_policy(repo))
    assert len(calls) == 1


# --- F. Piattaforma -----------------------------------------------------------


def test_hash_is_platform_independent_for_same_bytes(repo):
    data = b"line1\r\nline2\n\x80\x81"
    (repo / "a.py").write_bytes(data)
    assert fingerprint_file(repo / "a.py", make_policy(repo)).content_hash == sha(data)


@pytest.mark.skipif(sys.platform != "win32", reason="solo Windows")
def test_windows_relative_path_uses_posix_separators(repo):
    (repo / "pkg").mkdir()
    (repo / "pkg" / "m.py").write_bytes(b"x")
    fp = fingerprint_file(repo / "pkg" / "m.py", make_policy(repo))
    assert "\\" not in fp.relative_path
