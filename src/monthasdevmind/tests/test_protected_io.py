import os
import subprocess
import sys
from pathlib import Path

import pytest

from monthasdevmind.knowledge import protected_io
from monthasdevmind.knowledge import reader as reader_module
from monthasdevmind.knowledge.policy import (
    AccessDeniedError,
    FileAccessPolicy,
    PolicyConfig,
    ReasonCode,
)
from monthasdevmind.knowledge.protected_io import (
    OpenedFileInfo,
    ProtectedBinaryFile,
    open_protected_binary,
)
from monthasdevmind.knowledge.reader import ContentReader


def make_symlink(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("symlink non supportati su questo filesystem")


def make_policy(root: Path, **options) -> FileAccessPolicy:
    return FileAccessPolicy(PolicyConfig(root=root, **options))


def read_all(path: Path, policy: FileAccessPolicy, chunk: int = 4) -> bytes:
    with open_protected_binary(path, policy) as handle:
        return b"".join(handle.iter_chunks(chunk))


def denied_reason(path: Path, policy: FileAccessPolicy) -> str:
    with (
        pytest.raises(AccessDeniedError) as exc_info,
        open_protected_binary(path, policy) as handle,
    ):
        handle.read()
    return exc_info.value.decision.reason_code


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    return root


# --- A. Comportamento normale -------------------------------------------


def test_reads_exact_bytes_including_bom_and_newlines(repo):
    data = b"\xef\xbb\xbfciao\r\nmondo\n"
    (repo / "a.py").write_bytes(data)
    assert read_all(repo / "a.py", make_policy(repo)) == data


def test_reads_empty_file(repo):
    (repo / "a.py").write_bytes(b"")
    policy = make_policy(repo)
    with open_protected_binary(repo / "a.py", policy) as handle:
        assert handle.read() == b""
        assert handle.info.size_bytes == 0
    assert read_all(repo / "a.py", policy) == b""


def test_reads_in_multiple_chunks_and_exact_sizes(repo):
    (repo / "a.py").write_bytes(b"0123456789")
    with open_protected_binary(repo / "a.py", make_policy(repo)) as handle:
        assert list(handle.iter_chunks(4)) == [b"0123", b"4567", b"89"]


def test_read_size_spans_probe_and_file(repo):
    data = bytes(range(32, 127)) * 400
    (repo / "a.py").write_bytes(data)
    policy = make_policy(repo, binary_probe_bytes=64, max_file_size_bytes=len(data))
    with open_protected_binary(repo / "a.py", policy) as handle:
        assert handle.read(10) == data[:10]
        assert handle.read(100) == data[10:110]
        assert handle.read(10**6) == data[110:]
        assert handle.read(10) == b""


def test_reads_non_utf8_bytes_without_decoding(repo):
    data = b"\xff\xfe\xfa abc"
    (repo / "a.py").write_bytes(data)
    assert read_all(repo / "a.py", make_policy(repo)) == data


def test_reads_up_to_the_configured_limit(repo):
    (repo / "a.py").write_bytes(b"x" * 10)
    policy = make_policy(repo, max_file_size_bytes=10)
    assert read_all(repo / "a.py", policy) == b"x" * 10


def test_info_reflects_opened_file(repo):
    (repo / "a.py").write_bytes(b"abc")
    with open_protected_binary(repo / "a.py", make_policy(repo)) as handle:
        info = handle.info
        assert isinstance(info, OpenedFileInfo)
        assert info.size_bytes == 3
        assert info.mtime_ns == (repo / "a.py").stat().st_mtime_ns
        assert handle.is_unchanged()


def test_content_reader_still_reads_text(repo):
    (repo / "a.py").write_text("ciao", encoding="utf-8")
    policy = make_policy(repo)
    assert ContentReader(policy).read(repo / "a.py") == "ciao"
    assert read_all(repo / "a.py", policy) == b"ciao"


# --- B. Sicurezza -------------------------------------------------------


@pytest.mark.parametrize("name", [".env", "server.pem", "id.key", "c.pfx"])
def test_denies_sensitive_files_without_opening(repo, name, monkeypatch):
    (repo / name).write_bytes(b"x")

    def forbidden(*args, **kwargs):
        raise AssertionError("file aperto nonostante il diniego")

    monkeypatch.setattr(os, "open", forbidden)
    assert denied_reason(repo / name, make_policy(repo)) == ReasonCode.SENSITIVE_FILE


def test_denies_external_symlink(repo, tmp_path):
    outside = tmp_path / "outside.py"
    outside.write_bytes(b"x")
    make_symlink(repo / "link.py", outside)
    assert denied_reason(repo / "link.py", make_policy(repo)) == (
        ReasonCode.SYMLINK_EXTERNAL
    )


def test_denies_broken_symlink(repo, tmp_path):
    make_symlink(repo / "broken.py", tmp_path / "missing.py")
    assert denied_reason(repo / "broken.py", make_policy(repo)) == (
        ReasonCode.BROKEN_SYMLINK
    )


def test_denies_binary_extension(repo):
    (repo / "image.png").write_bytes(b"text")
    assert denied_reason(repo / "image.png", make_policy(repo)) == (
        ReasonCode.BINARY_EXTENSION
    )


def test_denies_oversized_file(repo):
    (repo / "a.py").write_bytes(b"x" * 11)
    policy = make_policy(repo, max_file_size_bytes=10)
    assert denied_reason(repo / "a.py", policy) == ReasonCode.TOO_LARGE


def test_denies_path_outside_root_and_traversal(repo, tmp_path):
    (tmp_path / "out.py").write_bytes(b"x")
    policy = make_policy(repo)
    assert denied_reason(tmp_path / "out.py", policy) == ReasonCode.OUTSIDE_ROOT
    with pytest.raises(AccessDeniedError):
        open_protected_binary(repo / ".." / "out.py", policy).__enter__()


def test_denies_nul_in_probe_and_beyond(repo):
    (repo / "a.py").write_bytes(b"ab\x00cd")
    policy = make_policy(repo, binary_probe_bytes=8)
    assert denied_reason(repo / "a.py", policy) == ReasonCode.BINARY_CONTENT

    (repo / "b.py").write_bytes(b"abcdefgh" + b"\x00" + b"ij")
    with pytest.raises(AccessDeniedError) as exc_info:
        read_all(repo / "b.py", policy)
    assert exc_info.value.decision.reason_code == ReasonCode.BINARY_CONTENT


def test_directory_is_not_readable(repo):
    (repo / "sub.py").mkdir()
    with (
        pytest.raises((AccessDeniedError, OSError)),
        open_protected_binary(repo / "sub.py", make_policy(repo)),
    ):
        pass


def test_missing_file_is_denied_or_oserror(repo):
    with (
        pytest.raises((AccessDeniedError, FileNotFoundError)),
        open_protected_binary(repo / "missing.py", make_policy(repo)),
    ):
        pass


def test_permission_error_is_propagated(repo, monkeypatch):
    (repo / "a.py").write_bytes(b"x")

    def deny_open(*args, **kwargs):
        raise PermissionError("negato")

    monkeypatch.setattr(os, "open", deny_open)
    with (
        pytest.raises(PermissionError),
        open_protected_binary(repo / "a.py", make_policy(repo)),
    ):
        pass


def test_fails_closed_when_opened_path_is_unverifiable(repo, monkeypatch):
    (repo / "a.py").write_bytes(b"x")
    monkeypatch.setattr(reader_module, "_opened_path", lambda fd: None)
    assert denied_reason(repo / "a.py", make_policy(repo)) == ReasonCode.IO_ERROR


def test_denies_when_opened_path_is_a_different_file(repo, monkeypatch):
    (repo / "a.py").write_bytes(b"x")
    (repo / ".env").write_bytes(b"x")
    resolved = (repo / ".env").resolve()
    monkeypatch.setattr(reader_module, "_opened_path", lambda fd: resolved)
    assert denied_reason(repo / "a.py", make_policy(repo)) == ReasonCode.SENSITIVE_FILE


def test_denies_symlink_swapped_in_before_open(repo, tmp_path, monkeypatch):
    target = repo / "a.py"
    target.write_bytes(b"x")
    outside = tmp_path / "outside.py"
    outside.write_bytes(b"secret")
    real_open = os.open

    def swapping_open(path, flags, *args, **kwargs):
        if Path(path) == target:
            target.unlink()
            make_symlink(target, outside)
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", swapping_open)
    assert denied_reason(target, make_policy(repo)) in {
        ReasonCode.SYMLINK_EXTERNAL,
        ReasonCode.OUTSIDE_ROOT,
    }


def test_actual_bytes_enforced_when_fstat_lies(repo, monkeypatch):
    (repo / "a.py").write_bytes(b"x" * 20)
    real_fstat = os.fstat

    def lying_fstat(fd):
        real = real_fstat(fd)
        return os.stat_result(
            (
                real.st_mode,
                real.st_ino,
                real.st_dev,
                real.st_nlink,
                real.st_uid,
                real.st_gid,
                1,
                0,
                0,
                0,
            )
        )

    monkeypatch.setattr(os, "fstat", lying_fstat)
    policy = make_policy(repo, max_file_size_bytes=10)
    with pytest.raises(AccessDeniedError) as exc_info:
        read_all(repo / "a.py", policy)
    assert exc_info.value.decision.reason_code == ReasonCode.TOO_LARGE


def test_cumulative_limit_when_file_grows_during_read(repo):
    (repo / "a.py").write_bytes(b"x" * 10)
    policy = make_policy(repo, max_file_size_bytes=10, binary_probe_bytes=4)
    with open_protected_binary(repo / "a.py", policy) as handle:
        assert handle.read(10) == b"x" * 10
        with (repo / "a.py").open("ab") as writer:
            writer.write(b"y" * 5)
        with pytest.raises(AccessDeniedError) as exc_info:
            handle.read(10)
        assert exc_info.value.decision.reason_code == ReasonCode.TOO_LARGE


def test_denial_message_does_not_leak_path(repo):
    (repo / ".env").write_bytes(b"x")
    with pytest.raises(AccessDeniedError) as exc_info:
        open_protected_binary(repo / ".env", make_policy(repo)).__enter__()
    assert str(repo) not in str(exc_info.value)


# --- C. Gestione delle risorse ------------------------------------------


def test_handle_closed_after_context_exit(repo):
    (repo / "a.py").write_bytes(b"abc")
    with open_protected_binary(repo / "a.py", make_policy(repo)) as handle:
        pass
    with pytest.raises(ValueError):
        handle.read()
    with pytest.raises(ValueError):
        handle.iter_chunks()
    with pytest.raises(ValueError):
        handle.is_unchanged()
    assert handle.info.size_bytes == 3


def test_handle_closed_after_exception(repo):
    (repo / "a.py").write_bytes(b"abc")
    captured = []
    with (
        pytest.raises(RuntimeError),
        open_protected_binary(repo / "a.py", make_policy(repo)) as handle,
    ):
        captured.append(handle)
        raise RuntimeError("boom")
    with pytest.raises(ValueError):
        captured[0].read()


@pytest.fixture
def opened_fds(monkeypatch):
    """Registra i descrittori aperti con os.open e le chiamate a os.close."""
    opened: list[int] = []
    closed: list[int] = []
    real_open, real_close = os.open, os.close

    def spy_open(*args, **kwargs):
        fd = real_open(*args, **kwargs)
        opened.append(fd)
        return fd

    def spy_close(fd):
        closed.append(fd)
        return real_close(fd)

    monkeypatch.setattr(os, "open", spy_open)
    monkeypatch.setattr(os, "close", spy_close)
    return opened, closed


def assert_fd_closed(fd: int) -> None:
    with pytest.raises(OSError):
        os.fstat(fd)


def test_descriptor_closed_after_policy_denial(repo, opened_fds):
    opened, _ = opened_fds
    (repo / "a.py").write_bytes(b"x" * 20)
    policy = make_policy(repo, max_file_size_bytes=10)
    assert denied_reason(repo / "a.py", policy) == ReasonCode.TOO_LARGE
    assert len(opened) == 1
    assert_fd_closed(opened[0])


def test_descriptor_closed_if_fdopen_fails_exactly_once(repo, opened_fds, monkeypatch):
    opened, closed = opened_fds
    (repo / "a.py").write_bytes(b"x")

    def failing_fdopen(*args, **kwargs):
        raise OSError("fdopen")

    monkeypatch.setattr(os, "fdopen", failing_fdopen)
    with (
        pytest.raises(OSError, match="fdopen"),
        open_protected_binary(repo / "a.py", make_policy(repo)),
    ):
        pass
    assert len(opened) == 1
    assert_fd_closed(opened[0])
    assert closed.count(opened[0]) == 1


def test_descriptor_closed_once_on_normal_exit(repo, opened_fds):
    opened, _ = opened_fds
    (repo / "a.py").write_bytes(b"abc")
    with open_protected_binary(repo / "a.py", make_policy(repo)) as handle:
        handle.read()
    assert len(opened) == 1
    assert_fd_closed(opened[0])


def test_extra_byte_never_returned_to_caller(repo):
    (repo / "a.py").write_bytes(b"x" * 10)
    policy = make_policy(repo, max_file_size_bytes=10, binary_probe_bytes=4)
    received = b""
    with open_protected_binary(repo / "a.py", policy) as handle:
        with (repo / "a.py").open("ab") as writer:
            writer.write(b"y" * 5)
        with pytest.raises(AccessDeniedError) as exc_info:
            while chunk := handle.read(64):
                received += chunk
        assert exc_info.value.decision.reason_code == ReasonCode.TOO_LARGE
    assert len(received) <= 10
    assert b"y" not in received


def test_extra_byte_not_returned_by_single_large_read(repo):
    (repo / "a.py").write_bytes(b"x" * 10)
    policy = make_policy(repo, max_file_size_bytes=10, binary_probe_bytes=4)
    with open_protected_binary(repo / "a.py", policy) as handle:
        with (repo / "a.py").open("ab") as writer:
            writer.write(b"y")
        with pytest.raises(AccessDeniedError):
            handle.read(10**6)


def test_repeated_one_byte_reads_after_growth_are_capped(repo):
    (repo / "a.py").write_bytes(b"x" * 10)
    policy = make_policy(repo, max_file_size_bytes=10, binary_probe_bytes=4)
    received = b""
    with open_protected_binary(repo / "a.py", policy) as handle:
        with (repo / "a.py").open("ab") as writer:
            writer.write(b"y" * 50)
        with pytest.raises(AccessDeniedError):
            while chunk := handle.read(1):
                received += chunk
        assert len(received) == 10
        assert b"y" not in received
        with pytest.raises(AccessDeniedError):
            handle.read(1)


def test_descriptor_is_closed_after_exit(repo):
    (repo / "a.py").write_bytes(b"abc")
    with open_protected_binary(repo / "a.py", make_policy(repo)) as handle:
        fd = handle._fd
    with pytest.raises(OSError):
        os.fstat(fd)


def test_no_write_seek_or_raw_access_exposed(repo):
    (repo / "a.py").write_bytes(b"abc")
    with open_protected_binary(repo / "a.py", make_policy(repo)) as handle:
        public = {name for name in dir(handle) if not name.startswith("_")}
        assert public == {"info", "read", "iter_chunks", "is_unchanged"}
        for forbidden in ("write", "seek", "fileno", "raw", "buffer", "truncate"):
            assert not hasattr(handle, forbidden)
        assert not hasattr(handle, "__dict__")


def test_protected_file_not_constructible_by_callers():
    with pytest.raises(TypeError):
        ProtectedBinaryFile(object(), None, 0, None, None, b"")  # type: ignore[arg-type]


def test_invalid_arguments(repo):
    (repo / "a.py").write_bytes(b"abc")
    policy = make_policy(repo)
    with pytest.raises(TypeError):
        open_protected_binary(str(repo / "a.py"), policy)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        open_protected_binary(repo / "a.py", None)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        open_protected_binary(repo / "a.py", ContentReader())  # type: ignore[arg-type]
    with open_protected_binary(repo / "a.py", policy) as handle:
        with pytest.raises(ValueError):
            handle.read(-1)
        with pytest.raises(TypeError):
            handle.read("1")  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            handle.read(True)  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            handle.iter_chunks(0)
        with pytest.raises(TypeError):
            handle.iter_chunks(1.5)  # type: ignore[arg-type]
        assert handle.read(0) == b""


def test_is_unchanged_detects_modification(repo):
    (repo / "a.py").write_bytes(b"abc")
    with open_protected_binary(repo / "a.py", make_policy(repo)) as handle:
        assert handle.is_unchanged()
        with (repo / "a.py").open("ab") as writer:
            writer.write(b"d")
        assert not handle.is_unchanged()


def test_is_unchanged_fails_closed_when_fstat_fails(repo, monkeypatch):
    (repo / "a.py").write_bytes(b"abc")
    with open_protected_binary(repo / "a.py", make_policy(repo)) as handle:

        def failing(fd):
            raise OSError("fstat")

        with monkeypatch.context() as patch:
            patch.setattr(os, "fstat", failing)
            assert handle.is_unchanged() is False


def test_replacement_after_open_is_detected_or_denied(repo):
    (repo / "a.py").write_bytes(b"abc")
    (repo / "new.py").write_bytes(b"different content")
    with open_protected_binary(repo / "a.py", make_policy(repo)) as handle:
        try:
            os.replace(repo / "new.py", repo / "a.py")
        except OSError:
            pytest.skip("sostituzione di un file aperto non permessa")
        # L'handle resta sul file originale: i byte letti sono quelli verificati.
        assert handle.read() == b"abc"


# --- D. Parita' con ContentReader ----------------------------------------


@pytest.mark.parametrize(
    "setup",
    ["sensitive", "binary_ext", "too_large", "nul", "outside"],
)
def test_parity_with_content_reader(repo, tmp_path, setup):
    policy = make_policy(repo, max_file_size_bytes=10, binary_probe_bytes=4)
    if setup == "sensitive":
        target = repo / ".env"
        target.write_bytes(b"x")
    elif setup == "binary_ext":
        target = repo / "a.png"
        target.write_bytes(b"x")
    elif setup == "too_large":
        target = repo / "a.py"
        target.write_bytes(b"x" * 20)
    elif setup == "nul":
        target = repo / "a.py"
        target.write_bytes(b"a\x00b")
    else:
        target = tmp_path / "a.py"
        target.write_bytes(b"x")

    with pytest.raises(AccessDeniedError) as legacy:
        ContentReader(policy).read(target)
    assert denied_reason(target, policy) == legacy.value.decision.reason_code


def test_parity_unverifiable_path_uses_same_helper(repo, monkeypatch):
    (repo / "a.py").write_bytes(b"x")
    policy = make_policy(repo)
    monkeypatch.setattr(reader_module, "_opened_path", lambda fd: None)
    with pytest.raises(AccessDeniedError) as legacy:
        ContentReader(policy).read(repo / "a.py")
    assert denied_reason(repo / "a.py", policy) == legacy.value.decision.reason_code


def test_module_has_no_import_side_effects():
    code = (
        "import sys;"
        "import monthasdevmind.knowledge.protected_io as m;"
        "print(hasattr(m, 'open_protected_binary'))"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "True"


def test_chunk_size_constant():
    assert protected_io.DEFAULT_CHUNK_SIZE == 65_536


# --- E. Specifici per piattaforma -----------------------------------------

windows_only = pytest.mark.skipif(os.name != "nt", reason="solo Windows")
linux_only = pytest.mark.skipif(
    not sys.platform.startswith("linux"), reason="solo Linux (/proc/self/fd)"
)
macos_only = pytest.mark.skipif(sys.platform != "darwin", reason="solo macOS")


def _assert_opened_path_matches(repo: Path) -> None:
    target = repo / "a.py"
    target.write_bytes(b"x")
    seen: list[Path | None] = []
    real = reader_module._opened_path

    def spy(fd: int) -> Path | None:
        result = real(fd)
        seen.append(result)
        return result

    original = reader_module._opened_path
    reader_module._opened_path = spy
    try:
        assert read_all(target, make_policy(repo)) == b"x"
    finally:
        reader_module._opened_path = original
    assert seen and seen[0] is not None
    assert os.path.samefile(seen[0], target)


@windows_only
def test_windows_final_path_verified(repo):
    _assert_opened_path_matches(repo)


@linux_only
def test_linux_proc_fd_path_verified(repo):
    _assert_opened_path_matches(repo)


@macos_only
def test_macos_f_getpath_verified(repo):
    _assert_opened_path_matches(repo)


@windows_only
def test_windows_junction_outside_root_denied(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    outside = tmp_path / "out"
    outside.mkdir()
    (outside / "o.py").write_bytes(b"x")
    result = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(root / "ext"), str(outside)],
        capture_output=True,
        check=False,
    )
    if result.returncode != 0 or not os.path.isjunction(root / "ext"):
        pytest.skip("impossibile creare junction in questo ambiente")
    with (
        pytest.raises(AccessDeniedError),
        open_protected_binary(root / "ext" / "o.py", make_policy(root)),
    ):
        pass
