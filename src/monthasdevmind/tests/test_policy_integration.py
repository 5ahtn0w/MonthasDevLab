import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from monthasdevmind.knowledge import reader as reader_module
from monthasdevmind.knowledge.policy import (
    AccessDeniedError,
    ConfigurationError,
    ExclusionRule,
    FileAccessPolicy,
    PolicyConfig,
    ReasonCode,
    SymlinkPolicy,
)
from monthasdevmind.knowledge.reader import ContentReader
from monthasdevmind.knowledge.scanner import RepositoryScanner


def make_symlink(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("symlink non supportati su questo filesystem")


def protected_reader(root: Path, **options) -> ContentReader:
    return ContentReader(FileAccessPolicy(PolicyConfig(root=root, **options)))


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    return root


# --- RepositoryScanner ---------------------------------------------------


def test_scanner_default_filters_sensitive_json(repo):
    (repo / "main.py").write_text("x = 1")
    (repo / ".env.json").write_text('{"k": "v"}')
    scanner = RepositoryScanner(str(repo))

    result = scanner.scan()

    assert result == [repo.resolve() / "main.py"]
    assert [(p.name, d.reason_code) for p, d in scanner.denials] == [
        (".env.json", ReasonCode.SENSITIVE_FILE)
    ]


def test_scanner_order_is_deterministic(repo):
    for name in ("b.py", "a.py", "c.md"):
        (repo / name).write_text("x")
    scanner = RepositoryScanner(str(repo))

    first = scanner.scan()

    assert first == sorted(first)
    assert scanner.scan() == first


def test_scanner_denies_external_symlink_without_aborting(repo, tmp_path):
    outside = tmp_path / "outside.py"
    outside.write_text("secret = 1")
    (repo / "ok.py").write_text("x = 1")
    make_symlink(repo / "link.py", outside)
    scanner = RepositoryScanner(str(repo))

    result = scanner.scan()

    assert [p.name for p in result] == ["ok.py"]
    assert [d.reason_code for _, d in scanner.denials] == [ReasonCode.SYMLINK_EXTERNAL]


def test_scanner_allows_internal_symlink(repo):
    (repo / "real.py").write_text("x = 1")
    make_symlink(repo / "alias.py", repo / "real.py")

    names = [p.name for p in RepositoryScanner(str(repo)).scan()]

    assert names == ["alias.py", "real.py"]


def test_scanner_broken_symlink_is_denied_and_scan_continues(repo, tmp_path):
    (repo / "ok.py").write_text("x = 1")
    make_symlink(repo / "broken.py", tmp_path / "missing.py")
    scanner = RepositoryScanner(str(repo))

    metadata = scanner.scan_with_metadata()

    assert [m.relative_path.as_posix() for m in metadata] == ["ok.py"]
    assert [(p.name, d.reason_code) for p, d in scanner.denials] == [
        ("broken.py", ReasonCode.BROKEN_SYMLINK)
    ]


def test_scanner_does_not_follow_directory_symlink(repo, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    (other / "leak.py").write_text("x = 1")
    make_symlink(repo / "linked", other)
    (repo / "ok.py").write_text("x = 1")

    names = [p.name for p in RepositoryScanner(str(repo)).scan()]

    assert names == ["ok.py"]


def test_scanner_metadata_skips_oversized_files(repo):
    (repo / "small.py").write_text("x")
    (repo / "big.py").write_bytes(b"x" * 100)
    policy = FileAccessPolicy(PolicyConfig(root=repo, max_file_size_bytes=10))
    scanner = RepositoryScanner(str(repo), policy)

    metadata = scanner.scan_with_metadata()

    assert [m.relative_path.as_posix() for m in metadata] == ["small.py"]
    assert [(p.name, d.reason_code) for p, d in scanner.denials] == [
        ("big.py", ReasonCode.TOO_LARGE)
    ]


def test_scanner_size_boundary_is_inclusive(repo):
    (repo / "exact.py").write_bytes(b"x" * 10)
    policy = FileAccessPolicy(PolicyConfig(root=repo, max_file_size_bytes=10))

    metadata = RepositoryScanner(str(repo), policy).scan_with_metadata()

    assert len(metadata) == 1


def test_scanner_applies_custom_rules(repo):
    (repo / "keep.py").write_text("x")
    (repo / "drop_me.py").write_text("x")
    rules = (ExclusionRule("drop_*"),)
    policy = FileAccessPolicy(PolicyConfig(root=repo, extra_rules=rules))

    names = [p.name for p in RepositoryScanner(str(repo), policy).scan()]

    assert names == ["keep.py"]


def test_scanner_rejects_policy_with_different_root(repo, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    policy = FileAccessPolicy(PolicyConfig(root=other))

    with pytest.raises(ConfigurationError):
        RepositoryScanner(str(repo), policy)


def test_scanner_invalid_root_still_raises_value_error(tmp_path):
    scanner = RepositoryScanner(str(tmp_path / "missing"))

    with pytest.raises(ValueError):
        scanner.scan()


# --- ContentReader -------------------------------------------------------


def test_unprotected_reader_keeps_f003_behavior(repo):
    secret = repo / ".env"
    secret.write_bytes(b"A=1\r\n")

    assert ContentReader().read(secret) == "A=1\r\n"


def test_protected_reader_preserves_bom_and_newlines(repo):
    target = repo / "a.py"
    target.write_bytes("\ufeffa\r\nè\n".encode())

    assert protected_reader(repo).read(target) == "\ufeffa\r\nè\n"


def test_protected_reader_reads_empty_file(repo):
    (repo / "empty.py").write_bytes(b"")

    assert protected_reader(repo).read(repo / "empty.py") == ""


@pytest.mark.parametrize("name", [".env", "server.pem", "id.key", "c.pfx"])
def test_protected_reader_denies_sensitive_files(repo, name, monkeypatch):
    (repo / name).write_text("TOKEN=x")

    def forbidden(*args, **kwargs):
        raise AssertionError("il file negato non deve essere aperto")

    monkeypatch.setattr(os, "open", forbidden)

    with pytest.raises(AccessDeniedError) as error:
        protected_reader(repo).read(repo / name)

    assert error.value.decision.reason_code == ReasonCode.SENSITIVE_FILE
    assert "TOKEN" not in str(error.value)


def test_protected_reader_denies_outside_root(repo, tmp_path):
    outside = tmp_path / "outside.py"
    outside.write_text("x")

    with pytest.raises(AccessDeniedError) as error:
        protected_reader(repo).read(outside)

    assert error.value.decision.reason_code == ReasonCode.OUTSIDE_ROOT


def test_protected_reader_denies_path_traversal(repo, tmp_path):
    (tmp_path / "outside.py").write_text("x")

    with pytest.raises(AccessDeniedError) as error:
        protected_reader(repo).read(repo / ".." / "outside.py")

    assert error.value.decision.reason_code == ReasonCode.OUTSIDE_ROOT


def test_protected_reader_denies_broken_symlink(repo, tmp_path):
    make_symlink(repo / "broken.py", tmp_path / "missing.py")

    with pytest.raises(AccessDeniedError) as error:
        protected_reader(repo).read(repo / "broken.py")

    assert error.value.decision.reason_code == ReasonCode.BROKEN_SYMLINK


def test_protected_reader_denies_missing_file(repo):
    with pytest.raises(AccessDeniedError) as error:
        protected_reader(repo).read(repo / "missing.py")

    assert error.value.decision.reason_code == ReasonCode.NOT_FOUND


def test_protected_reader_denies_binary_extension(repo):
    (repo / "logo.png").write_bytes(b"text")

    with pytest.raises(AccessDeniedError) as error:
        protected_reader(repo).read(repo / "logo.png")

    assert error.value.decision.reason_code == ReasonCode.BINARY_EXTENSION


def test_protected_reader_denies_nul_in_probe(repo):
    (repo / "data.py").write_bytes(b"abc\x00def")

    with pytest.raises(AccessDeniedError) as error:
        protected_reader(repo).read(repo / "data.py")

    assert error.value.decision.reason_code == ReasonCode.BINARY_CONTENT


def test_protected_reader_denies_nul_beyond_probe(repo):
    (repo / "data.py").write_bytes(b"a" * 10 + b"\x00")

    with pytest.raises(AccessDeniedError) as error:
        protected_reader(repo, binary_probe_bytes=4).read(repo / "data.py")

    assert error.value.decision.reason_code == ReasonCode.BINARY_CONTENT


def test_protected_reader_size_boundary(repo):
    (repo / "exact.py").write_bytes(b"x" * 10)
    (repo / "over.py").write_bytes(b"x" * 11)
    reader = protected_reader(repo, max_file_size_bytes=10)

    assert reader.read(repo / "exact.py") == "x" * 10
    with pytest.raises(AccessDeniedError) as error:
        reader.read(repo / "over.py")
    assert error.value.decision.reason_code == ReasonCode.TOO_LARGE


def test_protected_reader_enforces_actual_bytes_when_stat_lies(repo, monkeypatch):
    target = repo / "grown.py"
    target.write_bytes(b"x" * 50)
    real_fstat = os.fstat

    def lying_fstat(fd):
        real = real_fstat(fd)
        return SimpleNamespace(
            st_mode=real.st_mode, st_dev=real.st_dev, st_ino=real.st_ino, st_size=0
        )

    monkeypatch.setattr(os, "fstat", lying_fstat)

    with pytest.raises(AccessDeniedError) as error:
        protected_reader(repo, max_file_size_bytes=10).read(target)

    assert error.value.decision.reason_code == ReasonCode.TOO_LARGE


def swap_before_open(monkeypatch, target: Path, replacement: Path) -> None:
    """Sostituisce ``target`` con un link a ``replacement`` subito prima di os.open."""
    real_open = os.open
    state = {"done": False}

    def swapping_open(path, *args, **kwargs):
        if not state["done"] and Path(path) == target:
            state["done"] = True
            target.unlink()
            make_symlink(target, replacement)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", swapping_open)


def test_protected_reader_denies_symlink_swapped_in_before_open(
    repo, tmp_path, monkeypatch
):
    outside = tmp_path / "outside.py"
    outside.write_text("secret = 1")
    target = repo / "swap.py"
    target.write_text("x")
    swap_before_open(monkeypatch, target, outside)

    with pytest.raises(AccessDeniedError) as error:
        protected_reader(repo).read(target)

    assert error.value.decision.reason_code == ReasonCode.OUTSIDE_ROOT


def test_protected_reader_denies_link_to_sensitive_file_swapped_before_open(
    repo, monkeypatch
):
    (repo / ".env").write_text("TOKEN=x")
    target = repo / "swap.py"
    target.write_text("x")
    swap_before_open(monkeypatch, target, repo / ".env")

    with pytest.raises(AccessDeniedError) as error:
        protected_reader(repo).read(target)

    assert error.value.decision.reason_code == ReasonCode.SENSITIVE_FILE


def test_protected_reader_deny_all_denies_internal_link_swapped_before_open(
    repo, monkeypatch
):
    (repo / "real.py").write_text("x")
    target = repo / "swap.py"
    target.write_text("x")
    swap_before_open(monkeypatch, target, repo / "real.py")
    reader = protected_reader(repo, symlink_policy=SymlinkPolicy.DENY_ALL)

    with pytest.raises(AccessDeniedError) as error:
        reader.read(target)

    assert error.value.decision.reason_code == ReasonCode.SYMLINK_DENIED


@pytest.mark.parametrize(
    ("actual", "expected"),
    [
        (None, ReasonCode.IO_ERROR),
        ("outside", ReasonCode.OUTSIDE_ROOT),
        (".env", ReasonCode.SENSITIVE_FILE),
    ],
)
def test_protected_reader_fails_closed_on_unverifiable_handle_path(
    repo, tmp_path, monkeypatch, actual, expected
):
    target = repo / "a.py"
    target.write_text("x")
    resolved = {
        None: None,
        "outside": tmp_path / "outside.py",
        ".env": repo / ".env",
    }[actual]
    monkeypatch.setattr(reader_module, "_opened_path", lambda fd: resolved)

    with pytest.raises(AccessDeniedError) as error:
        protected_reader(repo).read(target)

    assert error.value.decision.reason_code == expected


def test_protected_reader_handle_path_matches_real_file(repo):
    target = repo / "a.py"
    target.write_text("x")

    with open(target, "rb") as handle:
        actual = reader_module._opened_path(handle.fileno())

    assert actual is not None
    assert actual.resolve() == target.resolve()


def test_protected_reader_still_raises_unicode_error_for_invalid_utf8(repo):
    (repo / "bad.py").write_bytes(b"\xff\xfe\xfa")

    with pytest.raises(UnicodeDecodeError):
        protected_reader(repo).read(repo / "bad.py")


def test_protected_reader_propagates_permission_error(repo, monkeypatch):
    target = repo / "locked.py"
    target.write_text("x")
    real_open = os.open

    def deny_open(path, *args, **kwargs):
        if Path(path) == target:
            raise PermissionError("negato")
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", deny_open)

    with pytest.raises(PermissionError):
        protected_reader(repo).read(target)


# --- Symlink rotti e consistenza dello scanner ---------------------------


@pytest.mark.parametrize(
    "symlink_policy", [SymlinkPolicy.DENY_ALL, SymlinkPolicy.DENY_EXTERNAL]
)
@pytest.mark.parametrize("target_location", ["internal", "external"])
def test_policy_broken_symlink_reason_for_every_policy(
    repo, tmp_path, symlink_policy, target_location
):
    base = repo if target_location == "internal" else tmp_path
    make_symlink(repo / "broken.py", base / "missing.py")
    policy = FileAccessPolicy(PolicyConfig(root=repo, symlink_policy=symlink_policy))

    decision = policy.evaluate_path(repo / "broken.py")

    assert (decision.allowed, decision.reason_code) == (
        False,
        ReasonCode.BROKEN_SYMLINK,
    )


def test_policy_deny_all_still_denies_working_symlink(repo):
    (repo / "real.py").write_text("x")
    make_symlink(repo / "alias.py", repo / "real.py")
    policy = FileAccessPolicy(
        PolicyConfig(root=repo, symlink_policy=SymlinkPolicy.DENY_ALL)
    )

    assert policy.evaluate_path(repo / "alias.py").reason_code == (
        ReasonCode.SYMLINK_DENIED
    )


def test_scan_lists_oversized_file_but_scan_with_metadata_excludes_it(repo):
    (repo / "small.py").write_text("x")
    (repo / "big.py").write_bytes(b"x" * 100)
    policy = FileAccessPolicy(PolicyConfig(root=repo, max_file_size_bytes=10))
    scanner = RepositoryScanner(str(repo), policy)

    listed = [p.name for p in scanner.scan()]
    with_metadata = [m.relative_path.name for m in scanner.scan_with_metadata()]

    assert listed == ["big.py", "small.py"]
    assert with_metadata == ["small.py"]


def test_scanner_records_unreadable_directory_and_continues(repo, monkeypatch):
    (repo / "ok.py").write_text("x")
    locked = repo / "locked"
    locked.mkdir()
    (locked / "hidden.py").write_text("x")
    (repo / "zzz").mkdir()
    (repo / "zzz" / "other.py").write_text("x")
    real_scandir = os.scandir

    def failing_scandir(path="."):
        if Path(path) == locked.resolve():
            raise PermissionError(13, "dettaglio sensibile", str(path))
        return real_scandir(path)

    monkeypatch.setattr(os, "scandir", failing_scandir)
    scanner = RepositoryScanner(str(repo))

    names = [p.name for p in scanner.scan()]

    assert names == ["ok.py", "other.py"]
    entries = [(p.name, d.reason_code, d.detail) for p, d in scanner.denials]
    assert entries == [("locked", ReasonCode.PERMISSION_DENIED, "PermissionError")]
    assert "sensibile" not in repr(scanner.denials)


# --- Windows junctions ---------------------------------------------------

windows_only = pytest.mark.skipif(
    os.name != "nt", reason="le junction esistono solo su Windows"
)


def make_junction(link: Path, target: Path) -> None:
    import subprocess

    result = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(target)],
        capture_output=True,
        check=False,
    )
    if result.returncode != 0 or not os.path.isjunction(link):
        pytest.skip("impossibile creare junction in questo ambiente")


@pytest.fixture
def junction_world(tmp_path: Path):
    root = tmp_path / "repo"
    root.mkdir()
    outside = tmp_path / "out"
    outside.mkdir()
    (outside / "o.py").write_text("x")
    (root / "ok.py").write_text("x")
    return root, outside


@windows_only
def test_junction_outside_root_is_denied_everywhere(junction_world):
    root, outside = junction_world
    make_junction(root / "ext", outside)
    policy = FileAccessPolicy(PolicyConfig(root=root))

    assert (
        policy.evaluate_directory(root / "ext").reason_code
        == ReasonCode.SYMLINK_EXTERNAL
    )
    assert (
        policy.evaluate_path(root / "ext" / "o.py").reason_code
        == ReasonCode.SYMLINK_EXTERNAL
    )
    scanner = RepositoryScanner(str(root))
    assert [p.name for p in scanner.scan()] == ["ok.py"]
    with pytest.raises(AccessDeniedError):
        protected_reader(root).read(root / "ext" / "o.py")


@windows_only
def test_junction_inside_root_is_denied_as_directory_link(junction_world):
    root, _ = junction_world
    (root / "real").mkdir()
    (root / "real" / "a.py").write_text("x")
    make_junction(root / "alias", root / "real")
    policy = FileAccessPolicy(PolicyConfig(root=root))

    assert not policy.evaluate_directory(root / "alias").allowed
    scanner = RepositoryScanner(str(root))
    assert [p.relative_to(root).as_posix() for p in scanner.scan()] == [
        "ok.py",
        "real/a.py",
    ]


@windows_only
def test_junction_to_excluded_directory_is_denied(junction_world):
    root, _ = junction_world
    (root / "node_modules").mkdir()
    (root / "node_modules" / "m.js").write_text("x")
    make_junction(root / "nm", root / "node_modules")
    policy = FileAccessPolicy(PolicyConfig(root=root))

    assert not policy.evaluate_path(root / "nm" / "m.js").allowed
    assert [p.name for p in RepositoryScanner(str(root)).scan()] == ["ok.py"]
    with pytest.raises(AccessDeniedError):
        protected_reader(root).read(root / "nm" / "m.js")


@windows_only
def test_junction_with_missing_target_is_broken_and_scan_continues(junction_world):
    root, outside = junction_world
    gone = outside / "gone"
    gone.mkdir()
    make_junction(root / "dead", gone)
    gone.rmdir()
    policy = FileAccessPolicy(PolicyConfig(root=root))

    assert not policy.evaluate_directory(root / "dead").allowed
    scanner = RepositoryScanner(str(root))
    assert [p.name for p in scanner.scan()] == ["ok.py"]


@windows_only
def test_protected_reader_denies_junction_swapped_in_before_open(
    junction_world, monkeypatch
):
    root, outside = junction_world
    (root / "d").mkdir()
    (root / "d" / "o.py").write_text("safe")
    real_open = os.open

    def swapping_open(path, flags, *args, **kwargs):
        if Path(path) == root / "d" / "o.py" and (root / "d").is_dir():
            (root / "d" / "o.py").unlink()
            (root / "d").rmdir()
            make_junction(root / "d", outside)
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", swapping_open)

    with pytest.raises(AccessDeniedError):
        protected_reader(root).read(root / "d" / "o.py")
