import os
import subprocess
import sys
import traceback
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from monthasdevmind.knowledge import _strict_linux as linux
from monthasdevmind.knowledge import _strict_source as strict
from monthasdevmind.knowledge.policy import FileAccessPolicy, PolicyConfig


def _policy(path):
    return FileAccessPolicy(PolicyConfig(path.resolve(strict=True)))


def _forbidden(*args, **kwargs):
    pytest.fail("A prohibited operation was attempted.")


@pytest.mark.parametrize(
    ("platform", "category", "message"),
    [
        (
            "darwin",
            "unsupported_platform",
            "Strict protected source access is unsupported on this platform.",
        ),
        (
            "linux",
            "unqualified_platform",
            "Strict protected source access is not qualified on Linux.",
        ),
    ],
)
def test_strict_gate_rejects_before_policy_or_external_effects(
    monkeypatch, platform, category, message
):
    from monthasdevmind.knowledge import protected_io, state_store
    from monthasdevmind.knowledge.embeddings import ProviderRegistry
    from monthasdevmind.knowledge.store import SQLiteKnowledgeStore

    monkeypatch.setattr(strict, "sys", SimpleNamespace(platform=platform))
    for name in ("policy_fingerprint", "_root", "_opened", "_readable"):
        monkeypatch.setattr(strict, name, _forbidden)
    monkeypatch.setattr(linux._Linux, "__init__", _forbidden)
    monkeypatch.setattr(protected_io, "open_protected_binary", _forbidden)
    monkeypatch.setattr(state_store.RepositoryStateStore, "load_baseline", _forbidden)
    monkeypatch.setattr(state_store.RepositoryStateStore, "commit_baseline", _forbidden)
    monkeypatch.setattr(SQLiteKnowledgeStore, "open", _forbidden)
    monkeypatch.setattr(SQLiteKnowledgeStore, "create", _forbidden)
    monkeypatch.setattr(ProviderRegistry, "resolve", _forbidden)
    for action in (
        strict._backend,
        lambda: strict._strict_inventory(object()),
        lambda: strict._StrictInventory.read(object(), "not-read.py"),
        lambda: strict._StrictInventory.verified_absent(object(), "not-checked.py"),
    ):
        try:
            raise RuntimeError("active-caller-secret")
        except RuntimeError:
            with pytest.raises(strict._StrictSourceError) as failure:
                action()
        error = failure.value
        assert error.category == category
        assert str(error) == message
        assert error.__cause__ is error.__context__ is None
        assert "active-caller-secret" not in "".join(traceback.format_exception(error))


def test_linux_native_methods_cannot_bypass_gate(monkeypatch):
    class NoNativeAccess:
        __getattr__ = _forbidden

    monkeypatch.setattr(linux, "os", NoNativeAccess())
    monkeypatch.setattr(linux, "ct", NoNativeAccess())
    backend = object.__new__(linux._Linux)

    def enumerate_root():
        with backend._root_entries(-1):
            pytest.fail("A prohibited root enumeration was attempted.")

    for action in (
        linux._Linux,
        lambda: backend.anchor(object()),
        lambda: backend.child(-1, "unused", data=True),
        lambda: backend._open(-1, "unused", 0, 0),
        lambda: backend.exact_root(-1, (), None, 1),
        enumerate_root,
        lambda: backend.metadata(-1),
        lambda: next(backend.names(-1)),
        lambda: backend.read(-1, 1),
        lambda: backend.close(-1),
    ):
        try:
            raise RuntimeError("active-caller-secret")
        except RuntimeError:
            with pytest.raises(strict._StrictSourceError) as failure:
                action()
        assert failure.value.category == "unqualified_platform"
        assert failure.value.__cause__ is failure.value.__context__ is None


def test_native_error_removes_raw_and_active_caller_exceptions(tmp_path, monkeypatch):
    path = tmp_path / "secret-path-marker"

    def deny():
        raise PermissionError(f"Native marker: {path}")

    monkeypatch.setattr(strict, "_backend", deny)
    try:
        raise RuntimeError("active-caller-secret-marker")
    except RuntimeError:
        with pytest.raises(strict._StrictSourceError) as failure:
            strict._strict_inventory(None)
    error = failure.value
    assert error.category == "source_denied"
    assert error.__cause__ is error.__context__ is None
    rendered = "".join(traceback.format_exception(error))
    assert "secret-marker" not in rendered
    assert "secret-path-marker" not in rendered
    assert "Native marker" not in rendered


def test_import_does_not_start_native_or_external_operations():
    code = """
import ctypes
import sys

def audit(event, args):
    if event == "os.listdir" and sys._getframe(1).f_code.co_filename == "<frozen importlib._bootstrap_external>":
        return
    if event in {"ctypes.dlopen", "os.scandir", "os.listdir", "os.system",
                 "socket.__new__", "sqlite3.connect", "subprocess.Popen"}:
        raise AssertionError(event)

sys.addaudithook(audit)
from monthasdevmind.knowledge import _strict_source
assert "monthasdevmind.knowledge._strict_windows" not in sys.modules
assert "monthasdevmind.knowledge._strict_linux" not in sys.modules
from monthasdevmind.knowledge import _strict_linux
"""
    run = subprocess.run(
        [sys.executable, "-B", "-c", code], check=False, capture_output=True, text=True
    )
    assert run.returncode == 0, run.stderr


class _BoundedFixture:
    def __init__(self, names):
        self._names = names

    def anchor(self, path):
        return "root"

    def names(self, fd):
        yield from self._names

    def child(self, parent, name, **options):
        return name

    def metadata(self, fd):
        return (1, fd, fd == "root", 0, 1, 0, 0)

    def close(self, fd):
        pass


@pytest.mark.parametrize(("size", "accepted"), [(8192, True), (8193, False)])
def test_visited_limit_includes_ineligible_entries(
    tmp_path, monkeypatch, size, accepted
):
    monkeypatch.setattr(
        strict,
        "_backend",
        lambda: _BoundedFixture(f"item-{i}.txt" for i in range(size)),
    )
    if accepted:
        observed = strict._strict_inventory(_policy(tmp_path))
        assert observed.visited_entries == size
        assert observed.files == ()
    else:
        with pytest.raises(strict._StrictSourceError) as failure:
            strict._strict_inventory(_policy(tmp_path))
        assert failure.value.category == "limit"


@pytest.mark.parametrize(("size", "accepted"), [(1024, True), (1025, False)])
def test_eligible_limit_is_inclusive_and_never_truncates(
    tmp_path, monkeypatch, size, accepted
):
    monkeypatch.setattr(
        strict,
        "_backend",
        lambda: _BoundedFixture(f"file-{i:04}.py" for i in range(size)),
    )
    if accepted:
        observed = strict._strict_inventory(_policy(tmp_path))
        assert observed.files == tuple(f"file-{i:04}.py" for i in range(size))
        assert observed.visited_entries == size
    else:
        with pytest.raises(strict._StrictSourceError) as failure:
            strict._strict_inventory(_policy(tmp_path))
        assert failure.value.category == "limit"


class _LinuxRootFixture(linux._Linux):
    def __init__(self, path):
        self.parts = path.parts[1:]
        self.leaf = len(self.parts)
        self.records = {
            parent: ((name, parent + 2),) for parent, name in enumerate(self.parts)
        }
        self.lookups = {
            (parent, name): parent + 1 for parent, name in enumerate(self.parts)
        }
        self.lookups[self.leaf, "source.py"] = self.leaf + 1
        self.stamps = {}
        self.inventory_started = False

    def anchor(self, path):
        return 0

    @contextmanager
    def _root_entries(self, parent):
        yield iter(self.records[parent])

    def child(self, parent, name, *, directory=None, data=False):
        return self.lookups[parent, name]

    def metadata(self, fd):
        return (1, fd + 1, fd <= self.leaf, 0, 1, 0, self.stamps.get(fd, 0))

    def names(self, fd):
        assert fd == self.leaf
        self.inventory_started = True
        yield "source.py"

    read = staticmethod(_forbidden)

    def close(self, fd):
        pass


@pytest.fixture
def linux_root_fixture(tmp_path, monkeypatch):
    root = tmp_path / "Caf\u00e9"
    root.mkdir()
    policy = _policy(root)
    backend = _LinuxRootFixture(policy.config.root)
    monkeypatch.setattr(strict, "_backend", lambda: backend)
    return backend, policy


def test_linux_exact_record_matches_opened_root(linux_root_fixture):
    backend, policy = linux_root_fixture
    inventory = strict._strict_inventory(policy)
    assert backend.inventory_started
    assert inventory.files == ("source.py",)


@pytest.mark.parametrize(
    "record",
    [("caf\u00e9", None), ("Cafe\u0301", None), ("Caf\u00e9", 0), ("Caf\u00e9", 1)],
    ids=["case-alias", "unicode-alias", "unknown-inode", "wrong-inode"],
)
def test_linux_unverified_root_rejected_before_inventory(linux_root_fixture, record):
    backend, policy = linux_root_fixture
    spelling, inode = record
    if inode is None:
        inode = backend.leaf + 1
    backend.records[backend.leaf - 1] = ((spelling, inode),)
    with pytest.raises(strict._StrictSourceError) as failure:
        strict._strict_inventory(policy)
    assert failure.value.category == "source_denied"
    assert not backend.inventory_started


@pytest.mark.parametrize(
    "event",
    ["rename", "rename-on-reopen", "parent-replaced", "mount-crossing", "drift"],
)
def test_linux_root_chain_change_cannot_produce_inventory(
    linux_root_fixture, monkeypatch, event
):
    backend, policy = linux_root_fixture
    child = backend.child
    leaf_parent = backend.leaf - 1
    opened_leaf = False

    def changing_child(parent, name, **options):
        nonlocal opened_leaf
        if parent == leaf_parent and name == backend.parts[-1]:
            if not opened_leaf:
                opened_leaf = True
                if event == "rename":
                    backend.records[parent] = ((name.lower(), backend.leaf + 1),)
                elif event == "parent-replaced":
                    grandparent = parent - 1
                    backend.records[grandparent] = ((backend.parts[grandparent], 999),)
            elif event == "mount-crossing":
                raise OSError("native fixture refused mount crossing")
            elif event == "rename-on-reopen":
                backend.records[parent] = ((name.lower(), backend.leaf + 1),)
            elif event == "drift":
                backend.stamps[backend.leaf] = 1
        return child(parent, name, **options)

    monkeypatch.setattr(backend, "child", changing_child)
    with pytest.raises(strict._StrictSourceError):
        strict._strict_inventory(policy)
    assert opened_leaf
    assert not backend.inventory_started


def test_linux_root_name_verification_has_bounded_work(linux_root_fixture):
    backend, policy = linux_root_fixture
    backend.records[0] = (("other", 999),) * 8192 + backend.records[0]
    with pytest.raises(strict._StrictSourceError) as failure:
        strict._strict_inventory(policy)
    assert failure.value.category == "source_denied"
    assert not backend.inventory_started


def test_linux_reopen_rejects_renamed_root_without_read_or_absence(linux_root_fixture):
    backend, policy = linux_root_fixture
    inventory = strict._strict_inventory(policy)
    backend.records[backend.leaf - 1] = (("caf\u00e9", backend.leaf + 1),)
    for action, path in (
        (inventory.read, "source.py"),
        (inventory.verified_absent, "not-present.py"),
    ):
        try:
            raise RuntimeError("active-caller-secret")
        except RuntimeError:
            with pytest.raises(strict._StrictSourceError) as failure:
                action(path)
        error = failure.value
        assert error.category == "source_denied"
        assert error.__cause__ is error.__context__ is None
        diagnostic = "".join(traceback.format_exception(error))
        assert "active-caller-secret" not in diagnostic
        assert str(policy.config.root) not in diagnostic


def _kernel_floor():
    if sys.platform != "linux":
        return False
    version = os.uname().release.split(".", 2)
    return (
        version[0].isdigit()
        and version[1].isdigit()
        and tuple(map(int, version[:2])) >= (7, 2)
    )


if sys.platform == "linux" and not _kernel_floor():

    def test_linux_native_constructor_denies_old_kernel(monkeypatch):
        monkeypatch.setattr(linux, "_require_linux_qualification", lambda: None)
        with pytest.raises(OSError):
            linux._Linux()


@pytest.fixture
def native_strict_backend(monkeypatch):
    if sys.platform == "linux":
        # Native qualification tests alone can reach the dormant implementation.
        monkeypatch.setattr(linux, "_require_linux_qualification", lambda: None)
        monkeypatch.setattr(strict, "_backend", linux._Linux)


if sys.platform == "win32" or _kernel_floor():

    @pytest.mark.usefixtures("native_strict_backend")
    def test_native_reads_exact_content_and_checks_confined_absence(tmp_path):
        target = tmp_path / "folder"
        target.mkdir()
        filename = "caf\u00e9.py"
        raw = b"\xef\xbb\xbfalpha\r\n"
        (target / filename).write_bytes(raw)
        (tmp_path / "plain.py").write_bytes(b"already here")
        (tmp_path / ".git").mkdir()
        (tmp_path / ".git" / "ignored.py").write_bytes(b"ignored")
        observed = strict._strict_inventory(_policy(tmp_path))
        assert observed.files == (f"folder/{filename}", "plain.py")
        assert observed.visited_entries == 4
        assert observed.read(f"folder/{filename}") == raw
        assert observed.verified_absent("folder/missing.py") == {"folder/missing.py"}
        assert observed.verified_absent("plain.py/child.py") == {"plain.py/child.py"}
        for path in (
            ".git/ignored.py",
            "folder/CAf\u00c9.py",
            "folder/cafe\u0301.py",
            "plain.py",
        ):
            with pytest.raises(strict._StrictSourceError):
                observed.verified_absent(path)

    @pytest.mark.usefixtures("native_strict_backend")
    def test_native_denies_hard_links_without_content_access(tmp_path, monkeypatch):
        target = tmp_path / "original.py"
        target.write_bytes(b"not read")
        (tmp_path / "alias.py").hardlink_to(target)
        backend = strict._backend()
        monkeypatch.setattr(type(backend), "read", _forbidden)
        with pytest.raises(strict._StrictSourceError) as failure:
            strict._strict_inventory(_policy(tmp_path))
        assert failure.value.category == "source_denied"

    @pytest.mark.usefixtures("native_strict_backend")
    def test_native_rejects_unverifiable_link_count_without_content_access(
        tmp_path, monkeypatch
    ):
        (tmp_path / "target.py").write_bytes(b"not read")
        backend = strict._backend()
        original = type(backend).metadata

        def metadata(self, fd):
            info = original(self, fd)
            return info if info[2] else (*info[:4], 0, *info[5:])

        monkeypatch.setattr(type(backend), "metadata", metadata)
        monkeypatch.setattr(type(backend), "read", _forbidden)
        with pytest.raises(strict._StrictSourceError) as failure:
            strict._strict_inventory(_policy(tmp_path))
        assert failure.value.category == "source_denied"

    @pytest.mark.parametrize("kind", ["file", "directory"])
    @pytest.mark.usefixtures("native_strict_backend")
    def test_native_does_not_follow_symlink(tmp_path, monkeypatch, kind):
        repo = tmp_path / "repo"
        repo.mkdir()
        if kind == "file":
            target = tmp_path / "outside.py"
            target.write_bytes(b"outside")
        else:
            target = tmp_path / "outside"
            target.mkdir()
        (repo / "alias.py").symlink_to(target, target_is_directory=kind == "directory")
        backend = strict._backend()
        monkeypatch.setattr(type(backend), "read", _forbidden)
        with pytest.raises(strict._StrictSourceError):
            strict._strict_inventory(_policy(repo))

    @pytest.mark.usefixtures("native_strict_backend")
    def test_native_replaced_source_and_stale_parent_cannot_produce_results(
        tmp_path, monkeypatch
    ):
        repo = tmp_path / "repo"
        directory = repo / "sub"
        directory.mkdir(parents=True)
        source = directory / "file.py"
        source.write_bytes(b"original")
        policy = _policy(repo)
        observed = strict._strict_inventory(policy)
        replacement = tmp_path / "swap.py"
        replacement.write_bytes(b"replaced")
        replacement.replace(source)
        backend = strict._backend()
        monkeypatch.setattr(type(backend), "read", _forbidden)
        with pytest.raises(strict._StrictSourceError) as failure:
            observed.read("sub/file.py")
        assert failure.value.category == "source_changed"
        directory.rename(tmp_path / "old-sub")
        directory.mkdir()
        with pytest.raises(strict._StrictSourceError) as failure:
            observed.verified_absent("sub/missing.py")
        assert failure.value.category == "source_changed"

    @pytest.mark.usefixtures("native_strict_backend")
    def test_detected_drift_during_native_read_discards_buffer(tmp_path, monkeypatch):
        (tmp_path / "source.py").write_bytes(b"not returned")
        observed = strict._strict_inventory(_policy(tmp_path))
        backend = strict._backend()
        cls = type(backend)
        read, metadata = cls.read, cls.metadata
        read_started = False

        def read_then_mark(self, fd, size):
            nonlocal read_started
            result = read(self, fd, size)
            read_started |= bool(result)
            return result

        def changed(self, fd):
            info = metadata(self, fd)
            return (
                (*info[:5], info[5] + 1, info[6])
                if read_started and not info[2]
                else info
            )

        monkeypatch.setattr(cls, "read", read_then_mark)
        monkeypatch.setattr(cls, "metadata", changed)
        with pytest.raises(strict._StrictSourceError) as failure:
            observed.read("source.py")
        assert read_started
        assert failure.value.category == "source_changed"

    @pytest.mark.usefixtures("native_strict_backend")
    def test_incomplete_walk_never_returns_absence(tmp_path, monkeypatch):
        (tmp_path / "here.py").write_bytes(b"visible entry")
        backend = strict._backend()
        names = type(backend).names

        def interrupted(self, fd):
            yield next(iter(names(self, fd)))
            raise PermissionError("private enumeration diagnostic")

        monkeypatch.setattr(type(backend), "names", interrupted)
        with pytest.raises(strict._StrictSourceError) as failure:
            strict._strict_inventory(_policy(tmp_path))
        assert failure.value.category == "source_denied"
        assert "private enumeration" not in str(failure.value)

    @pytest.mark.usefixtures("native_strict_backend")
    def test_native_directory_replacement_cannot_redirect_traversal(
        tmp_path, monkeypatch
    ):
        root = tmp_path / "source"
        nested = root / "nested"
        nested.mkdir(parents=True)
        (nested / "original.py").write_bytes(b"original")
        replacement = tmp_path / "replacement"
        replacement.mkdir()
        (replacement / "unexpected.py").write_bytes(b"replacement")
        cls = type(strict._backend())
        names = cls.names
        enumeration_reached = False

        def replace_while_enumerating(self, fd):
            nonlocal enumeration_reached
            for name in names(self, fd):
                if name == "original.py":
                    enumeration_reached = True
                    if sys.platform == "win32":
                        with pytest.raises(PermissionError):
                            nested.rename(tmp_path / "old-nested")
                    else:
                        nested.rename(tmp_path / "old-nested")
                        replacement.rename(nested)
                yield name

        monkeypatch.setattr(cls, "names", replace_while_enumerating)
        if sys.platform == "win32":
            assert strict._strict_inventory(_policy(root)).files == (
                "nested/original.py",
            )
        else:
            with pytest.raises(strict._StrictSourceError):
                strict._strict_inventory(_policy(root))
        assert enumeration_reached

    @pytest.mark.usefixtures("native_strict_backend")
    def test_native_source_replacement_during_read_is_blocked_or_discarded(
        tmp_path, monkeypatch
    ):
        root = tmp_path / "repo"
        root.mkdir()
        target = root / "source.py"
        target.write_bytes(b"stable")
        replacement = tmp_path / "replacement.py"
        replacement.write_bytes(b"untrusted")
        observed = strict._strict_inventory(_policy(root))
        cls = type(strict._backend())
        read = cls.read
        attempted = False

        def attempt_replacement(self, fd, size):
            nonlocal attempted
            data = read(self, fd, size)
            if data and not attempted:
                attempted = True
                if sys.platform == "win32":
                    with pytest.raises(PermissionError):
                        replacement.replace(target)
                else:
                    replacement.replace(target)
            return data

        monkeypatch.setattr(cls, "read", attempt_replacement)
        if sys.platform == "win32":
            assert observed.read("source.py") == b"stable"
        else:
            with pytest.raises(strict._StrictSourceError) as failure:
                observed.read("source.py")
            assert failure.value.category == "source_changed"
        assert attempted


if _kernel_floor() and os.geteuid() != 0:

    @pytest.mark.usefixtures("native_strict_backend")
    def test_linux_source_permission_denial_never_becomes_absence(
        tmp_path, monkeypatch
    ):
        source = tmp_path / "denied.py"
        source.write_bytes(b"not read")
        source.chmod(0)
        monkeypatch.setattr(type(strict._backend()), "read", _forbidden)
        try:
            with pytest.raises(strict._StrictSourceError) as failure:
                strict._strict_inventory(_policy(tmp_path))
            assert failure.value.category == "source_denied"
        finally:
            source.chmod(0o600)


if sys.platform == "win32":

    def test_windows_unsupported_volume_rejected_before_root_traversal(
        tmp_path, monkeypatch
    ):
        backend = strict._backend()

        def non_ntfs(*args):
            args[-2].value = "ReFS"
            return True

        monkeypatch.setattr(backend, "_volume", non_ntfs)
        monkeypatch.setattr(backend, "child", _forbidden)
        monkeypatch.setattr(backend, "read", _forbidden)
        monkeypatch.setattr(strict, "_backend", lambda: backend)
        with pytest.raises(strict._StrictSourceError) as failure:
            strict._strict_inventory(_policy(tmp_path))
        assert failure.value.category == "unavailable"

    def test_windows_native_junction_refused(tmp_path, monkeypatch):
        repo = tmp_path / "repo"
        outside = tmp_path / "outside"
        repo.mkdir()
        outside.mkdir()
        link = repo / "junction"
        subprocess.run(
            [
                os.environ["ComSpec"],
                "/d",
                "/c",
                "mklink",
                "/J",
                str(link),
                str(outside),
            ],
            capture_output=True,
            check=True,
        )
        try:
            backend = strict._backend()
            monkeypatch.setattr(type(backend), "read", _forbidden)
            with pytest.raises(strict._StrictSourceError):
                strict._strict_inventory(_policy(repo))
        finally:
            link.rmdir()

    def test_windows_rejects_unknown_reparse_tag_before_read(tmp_path, monkeypatch):
        (tmp_path / "source.py").write_bytes(b"not read")
        observed = strict._strict_inventory(_policy(tmp_path))
        backend = strict._backend()
        original = type(backend)._get

        def unknown_tag(self, fd, kind, layout):
            if kind == 9 and not original(self, fd, 1, "<qqIBB2x")[-1]:
                return 0x400, 0xA00000FF
            return original(self, fd, kind, layout)

        monkeypatch.setattr(type(backend), "_get", unknown_tag)
        monkeypatch.setattr(type(backend), "read", _forbidden)
        with pytest.raises(strict._StrictSourceError):
            observed.read("source.py")

    def _protected_acl_fixture(path, *, deny_read):
        import ctypes as ct
        from ctypes import wintypes as wt

        from monthasdevmind.knowledge._strict_windows import _bind

        user = (
            subprocess.run(
                ["whoami.exe", "/user", "/fo", "csv", "/nh"],
                capture_output=True,
                text=True,
                check=True,
            )
            .stdout.strip()
            .rsplit('"', 2)[1]
        )
        kernel = ct.WinDLL("kernel32", use_last_error=True)
        advapi = ct.WinDLL("advapi32", use_last_error=True)
        pointer = ct.c_void_p
        dword_ptr = ct.POINTER(wt.DWORD)
        convert = _bind(
            advapi,
            "ConvertStringSecurityDescriptorToSecurityDescriptorW",
            wt.BOOL,
            wt.LPCWSTR,
            wt.DWORD,
            ct.POINTER(pointer),
            dword_ptr,
        )
        file_security = _bind(
            advapi,
            "GetFileSecurityW",
            wt.BOOL,
            wt.LPCWSTR,
            wt.DWORD,
            pointer,
            wt.DWORD,
            dword_ptr,
        )
        create = _bind(
            kernel,
            "CreateFileW",
            wt.HANDLE,
            wt.LPCWSTR,
            wt.DWORD,
            wt.DWORD,
            pointer,
            wt.DWORD,
            wt.DWORD,
            wt.HANDLE,
        )
        free = _bind(kernel, "LocalFree", pointer, pointer)
        close = _bind(kernel, "CloseHandle", wt.BOOL, wt.HANDLE)

        class SecurityAttributes(ct.Structure):
            _fields_ = [
                ("size", wt.DWORD),
                ("descriptor", pointer),
                ("inherit", wt.BOOL),
            ]

        denied = f"(D;;0x1;;;{user})" if deny_read else ""
        sddl = f"D:P{denied}(A;;FA;;;{user})(A;;FA;;;SY)"
        descriptor = pointer()
        assert convert(sddl, 1, ct.byref(descriptor), None)
        try:
            attributes = SecurityAttributes(
                ct.sizeof(SecurityAttributes), descriptor, False
            )
            # CREATE_NEW: the protected DACL is provisioned at creation only.
            fd = create(str(path), 0x40000000, 0, ct.byref(attributes), 1, 0x80, None)
            assert fd not in (None, pointer(-1).value)
            assert close(fd)
        finally:
            free(descriptor)

        def current_dacl():
            size = wt.DWORD()
            file_security(str(path), 4, None, 0, ct.byref(size))
            assert size.value
            data = ct.create_string_buffer(size.value)
            assert file_security(str(path), 4, data, len(data), ct.byref(size))
            return data.raw

        return current_dacl

    @pytest.mark.parametrize("deny_read", [False, True])
    def test_windows_protected_dacl_is_enforced_and_preserved(
        tmp_path, monkeypatch, deny_read
    ):
        target = tmp_path / "source.py"
        current_dacl = _protected_acl_fixture(target, deny_read=deny_read)
        before = current_dacl()
        if deny_read:
            monkeypatch.setattr(type(strict._backend()), "read", _forbidden)
            with pytest.raises(strict._StrictSourceError) as failure:
                strict._strict_inventory(_policy(tmp_path))
            assert failure.value.category == "source_denied"
        else:
            observed = strict._strict_inventory(_policy(tmp_path))
            assert observed.read("source.py") == b""
        assert current_dacl() == before
