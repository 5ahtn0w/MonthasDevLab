import dataclasses
import errno
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from monthasdevmind.knowledge import policy as policy_module
from monthasdevmind.knowledge.models import FileMetadata
from monthasdevmind.knowledge.policy import (
    ConfigurationError,
    ExclusionRule,
    FileAccessPolicy,
    PolicyConfig,
    PolicyDecision,
    ReasonCode,
    RuleScope,
    SymlinkPolicy,
)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    return repo.resolve()


def make_policy(root: Path, **overrides) -> FileAccessPolicy:
    return FileAccessPolicy(PolicyConfig(root=root, **overrides))


def write(path: Path, content: bytes = b"x = 1\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def make_metadata(root: Path, path: Path, size: int | None = None) -> FileMetadata:
    stats = path.stat()
    return FileMetadata(
        absolute_path=path,
        relative_path=path.relative_to(root),
        extension=path.suffix.lower(),
        size_bytes=stats.st_size if size is None else size,
        last_modified=datetime.fromtimestamp(stats.st_mtime, tz=UTC),
    )


def symlink_or_skip(link: Path, target: Path, *, directory: bool = False) -> None:
    try:
        os.symlink(target, link, target_is_directory=directory)
    except (OSError, NotImplementedError):
        pytest.skip("symlink non disponibili su questo filesystem")


def assert_denied(decision: PolicyDecision, code: ReasonCode) -> None:
    assert decision.allowed is False
    assert decision.reason_code == code


def assert_allowed(decision: PolicyDecision) -> None:
    assert decision.allowed is True
    assert decision.reason_code == ReasonCode.ALLOWED


# A. Default exclusions


@pytest.mark.parametrize(
    "directory", [".git", ".venv", ".sertor", "node_modules", "__pycache__"]
)
def test_evaluate_path_default_excluded_directory_is_denied(root, directory):
    policy = make_policy(root)
    file_path = write(root / directory / "a.py")

    assert_denied(policy.evaluate_path(file_path), ReasonCode.EXCLUDED_DIRECTORY)


def test_evaluate_path_nested_excluded_directory_is_denied(root):
    policy = make_policy(root)
    file_path = write(root / "src" / "node_modules" / "pkg" / "index.js")

    assert_denied(policy.evaluate_path(file_path), ReasonCode.EXCLUDED_DIRECTORY)


def test_evaluate_directory_default_excluded_directory_is_denied(root):
    policy = make_policy(root)
    (root / ".git").mkdir()

    assert_denied(
        policy.evaluate_directory(root / ".git"), ReasonCode.EXCLUDED_DIRECTORY
    )


@pytest.mark.parametrize(
    "name", [".env", ".env.local", ".env.json", "a.pem", "a.key", "a.pfx", "A.PEM"]
)
def test_evaluate_path_sensitive_filename_is_denied(root, name):
    policy = make_policy(root)
    file_path = write(root / name, b"SECRET=hunter2")

    assert_denied(policy.evaluate_path(file_path), ReasonCode.SENSITIVE_FILE)


@pytest.mark.parametrize("name", [".environment", "keys.py", "pem.txt", "main.py"])
def test_evaluate_path_similar_but_safe_names_are_allowed(root, name):
    policy = make_policy(root)

    assert_allowed(policy.evaluate_path(write(root / name)))


@pytest.mark.parametrize("name", [".env.", ".ENV", ".env::$DATA", ".env . "])
def test_evaluate_path_windows_name_variants_are_denied_without_touching_disk(
    root, name
):
    policy = make_policy(root)

    assert_denied(policy.evaluate_path(root / name), ReasonCode.SENSITIVE_FILE)


def test_evaluate_path_case_sensitive_config_does_not_fold_names(root):
    policy = make_policy(root, case_sensitive=True)

    assert_allowed(policy.evaluate_path(write(root / ".ENV")))


def test_evaluate_path_relative_path_is_resolved_against_root(root):
    policy = make_policy(root)
    write(root / "src" / "a.py")

    assert_allowed(policy.evaluate_path(Path("src") / "a.py"))
    assert_denied(
        policy.evaluate_path(Path(".git") / "config"),
        ReasonCode.EXCLUDED_DIRECTORY,
    )


# B. Custom glob rules


def test_evaluate_path_custom_file_glob_is_denied_with_user_rule(root):
    policy = make_policy(root, extra_rules=[ExclusionRule("*.log", RuleScope.FILE)])

    assert_denied(policy.evaluate_path(write(root / "app.log")), ReasonCode.USER_RULE)
    assert_allowed(policy.evaluate_path(write(root / "app.py")))


def test_evaluate_path_custom_directory_rule_applies_to_nested_files(root):
    policy = make_policy(
        root, extra_rules=[ExclusionRule("build", RuleScope.DIRECTORY)]
    )

    assert_denied(
        policy.evaluate_path(write(root / "build" / "out" / "a.py")),
        ReasonCode.USER_RULE,
    )


def test_evaluate_path_custom_rule_keeps_custom_reason_code(root):
    rule = ExclusionRule("*.tmp", RuleScope.FILE, reason_code="temporary_file")
    policy = make_policy(root, extra_rules=(rule,))

    decision = policy.evaluate_path(write(root / "a.tmp"))

    assert decision.allowed is False
    assert decision.reason_code == "temporary_file"


# C. Rule precedence


def test_precedence_builtin_sensitive_wins_over_user_rule(root):
    policy = make_policy(root, extra_rules=[ExclusionRule(".env", RuleScope.FILE)])

    assert_denied(policy.evaluate_path(write(root / ".env")), ReasonCode.SENSITIVE_FILE)


def test_precedence_exclusion_wins_over_not_found(root):
    policy = make_policy(root)

    assert_denied(
        policy.evaluate_path(root / ".git" / "missing"),
        ReasonCode.EXCLUDED_DIRECTORY,
    )


def test_precedence_outside_root_wins_over_exclusions(root, tmp_path):
    policy = make_policy(root)
    outside = write(tmp_path / "other" / ".env")

    assert_denied(policy.evaluate_path(outside), ReasonCode.OUTSIDE_ROOT)


def test_weakened_default_allows_only_that_pattern(root):
    policy = make_policy(root, weakened_defaults={"*.pem"})

    assert_allowed(policy.evaluate_path(write(root / "cert.pem")))
    assert_denied(policy.evaluate_path(write(root / ".env")), ReasonCode.SENSITIVE_FILE)


def test_weakened_default_cannot_override_user_rule(root):
    policy = make_policy(
        root,
        weakened_defaults={"*.pem"},
        extra_rules=[ExclusionRule("*.pem", RuleScope.FILE)],
    )

    assert_denied(policy.evaluate_path(write(root / "cert.pem")), ReasonCode.USER_RULE)


def test_root_confinement_cannot_be_weakened(root, tmp_path):
    everything = set(policy_module.DEFAULT_EXCLUDED_DIRECTORIES) | set(
        policy_module.DEFAULT_SENSITIVE_FILE_PATTERNS
    )
    policy = make_policy(root, weakened_defaults=everything)

    assert_denied(
        policy.evaluate_path(write(tmp_path / "outside.py")), ReasonCode.OUTSIDE_ROOT
    )


# D. File size boundaries


def test_evaluate_metadata_size_boundaries(root):
    policy = make_policy(root, max_file_size_bytes=100)
    file_path = write(root / "a.py")

    assert_allowed(policy.evaluate_metadata(make_metadata(root, file_path, size=0)))
    assert_allowed(policy.evaluate_metadata(make_metadata(root, file_path, size=99)))
    assert_allowed(policy.evaluate_metadata(make_metadata(root, file_path, size=100)))
    assert_denied(
        policy.evaluate_metadata(make_metadata(root, file_path, size=101)),
        ReasonCode.TOO_LARGE,
    )


def test_evaluate_metadata_negative_size_is_invalid(root):
    policy = make_policy(root)
    file_path = write(root / "a.py")

    assert_denied(
        policy.evaluate_metadata(make_metadata(root, file_path, size=-1)),
        ReasonCode.INVALID_METADATA,
    )


def test_evaluate_metadata_default_limit_is_one_mebibyte(root):
    policy = make_policy(root)
    file_path = write(root / "a.py")

    assert_allowed(
        policy.evaluate_metadata(make_metadata(root, file_path, size=1_048_576))
    )
    assert_denied(
        policy.evaluate_metadata(make_metadata(root, file_path, size=1_048_577)),
        ReasonCode.TOO_LARGE,
    )


# E. Binary extension


@pytest.mark.parametrize("name", ["logo.png", "LOGO.PNG", "lib.dll", "a.zip"])
def test_evaluate_metadata_binary_extension_is_denied(root, name):
    policy = make_policy(root)
    file_path = write(root / name)

    assert_denied(
        policy.evaluate_metadata(make_metadata(root, file_path)),
        ReasonCode.BINARY_EXTENSION,
    )


def test_evaluate_metadata_custom_binary_extensions(root):
    policy = make_policy(root, binary_extensions={".DAT"})

    assert_denied(
        policy.evaluate_metadata(make_metadata(root, write(root / "a.dat"))),
        ReasonCode.BINARY_EXTENSION,
    )
    assert_allowed(policy.evaluate_metadata(make_metadata(root, write(root / "a.png"))))


def test_evaluate_metadata_forged_extension_cannot_hide_binary_path(root):
    policy = make_policy(root)
    file_path = write(root / "tool.exe")
    forged = dataclasses.replace(make_metadata(root, file_path), extension=".py")

    assert_denied(policy.evaluate_metadata(forged), ReasonCode.BINARY_EXTENSION)


def test_evaluate_metadata_forged_relative_path_cannot_hide_sensitive_name(root):
    policy = make_policy(root)
    file_path = write(root / "safe.py")
    forged = dataclasses.replace(
        make_metadata(root, file_path), relative_path=Path(".env")
    )

    assert_denied(policy.evaluate_metadata(forged), ReasonCode.SENSITIVE_FILE)


def test_evaluate_metadata_relative_path_with_traversal_is_invalid(root):
    policy = make_policy(root)
    file_path = write(root / "safe.py")
    forged = dataclasses.replace(
        make_metadata(root, file_path), relative_path=Path("..") / "x.py"
    )

    assert_denied(policy.evaluate_metadata(forged), ReasonCode.INVALID_METADATA)


def test_evaluate_metadata_applies_path_rules(root):
    policy = make_policy(root)
    file_path = write(root / ".env")

    assert_denied(
        policy.evaluate_metadata(make_metadata(root, file_path)),
        ReasonCode.SENSITIVE_FILE,
    )


# F, G, H. Binary probe, Unicode, empty content


def test_evaluate_probe_nul_byte_is_binary(root):
    decision = make_policy(root).evaluate_probe(b"abc\x00def")

    assert_denied(decision, ReasonCode.BINARY_CONTENT)


def test_evaluate_probe_utf8_text_is_allowed(root):
    text = "àèìòù — 日本語 🚀\n".encode()

    assert_allowed(make_policy(root).evaluate_probe(text))


def test_evaluate_probe_empty_content_is_allowed(root):
    assert_allowed(make_policy(root).evaluate_probe(b""))


def test_evaluate_probe_utf16_text_is_rejected_for_nul_bytes(root):
    assert_denied(
        make_policy(root).evaluate_probe("ciao".encode("utf-16-le")),
        ReasonCode.BINARY_CONTENT,
    )


def test_evaluate_probe_inspects_only_probe_window(root):
    policy = make_policy(root, binary_probe_bytes=4)

    assert_allowed(policy.evaluate_probe(b"abcd\x00"))
    assert_denied(policy.evaluate_probe(b"abc\x00"), ReasonCode.BINARY_CONTENT)


def test_evaluate_probe_accepts_bytearray_and_memoryview(root):
    policy = make_policy(root)

    assert_allowed(policy.evaluate_probe(bytearray(b"ok")))
    assert_denied(
        policy.evaluate_probe(memoryview(b"a\x00")), ReasonCode.BINARY_CONTENT
    )


def test_evaluate_metadata_empty_file_and_unicode_name_are_allowed(root):
    policy = make_policy(root)
    file_path = write(root / "è à.py", b"")

    assert_allowed(policy.evaluate_metadata(make_metadata(root, file_path)))


# I, J. Path traversal and external paths


def test_evaluate_path_parent_traversal_is_outside_root(root, tmp_path):
    policy = make_policy(root)
    write(tmp_path / "outside.py")

    assert_denied(
        policy.evaluate_path(root / ".." / "outside.py"), ReasonCode.OUTSIDE_ROOT
    )
    assert_denied(
        policy.evaluate_path(Path("..") / "outside.py"), ReasonCode.OUTSIDE_ROOT
    )
    assert_denied(
        policy.evaluate_path(Path("src") / ".." / ".." / "outside.py"),
        ReasonCode.OUTSIDE_ROOT,
    )


def test_evaluate_path_inner_parent_segments_are_normalized(root):
    policy = make_policy(root)
    write(root / "main.py")
    (root / "src").mkdir()

    assert_allowed(policy.evaluate_path(root / "src" / ".." / "main.py"))


def test_evaluate_path_sibling_with_same_prefix_is_outside_root(root, tmp_path):
    policy = make_policy(root)
    sibling = write(tmp_path / "repo-evil" / "a.py")

    assert_denied(policy.evaluate_path(sibling), ReasonCode.OUTSIDE_ROOT)


def test_evaluate_path_absolute_external_path_is_outside_root(root, tmp_path):
    policy = make_policy(root)

    assert_denied(
        policy.evaluate_path(write(tmp_path / "external.py")), ReasonCode.OUTSIDE_ROOT
    )


def test_evaluate_directory_external_directory_is_outside_root(root, tmp_path):
    policy = make_policy(root)
    (tmp_path / "elsewhere").mkdir()

    assert_denied(
        policy.evaluate_directory(tmp_path / "elsewhere"), ReasonCode.OUTSIDE_ROOT
    )


def test_evaluate_path_nul_byte_in_path_is_invalid(root):
    policy = make_policy(root)

    assert_denied(policy.evaluate_path(root / "a\x00.py"), ReasonCode.INVALID_PATH)


# K, L, M. Symlinks


def test_evaluate_path_internal_symlink_is_allowed_by_default(root):
    policy = make_policy(root)
    target = write(root / "real.py")
    symlink_or_skip(root / "link.py", target)

    assert_allowed(policy.evaluate_path(root / "link.py"))


def test_evaluate_path_internal_symlink_denied_with_deny_all(root):
    policy = make_policy(root, symlink_policy=SymlinkPolicy.DENY_ALL)
    target = write(root / "real.py")
    symlink_or_skip(root / "link.py", target)

    assert_denied(policy.evaluate_path(root / "link.py"), ReasonCode.SYMLINK_DENIED)


def test_evaluate_path_internal_symlink_to_sensitive_target_is_denied(root):
    policy = make_policy(root)
    target = write(root / ".env", b"SECRET=1")
    symlink_or_skip(root / "innocent.txt", target)

    assert_denied(
        policy.evaluate_path(root / "innocent.txt"), ReasonCode.SENSITIVE_FILE
    )


def test_evaluate_path_external_symlink_is_denied(root, tmp_path):
    policy = make_policy(root)
    target = write(tmp_path / "external.py")
    symlink_or_skip(root / "link.py", target)

    assert_denied(policy.evaluate_path(root / "link.py"), ReasonCode.SYMLINK_EXTERNAL)


def test_evaluate_path_file_below_external_directory_symlink_is_denied(root, tmp_path):
    policy = make_policy(root)
    write(tmp_path / "ext" / "a.py")
    symlink_or_skip(root / "linked", tmp_path / "ext", directory=True)

    assert_denied(
        policy.evaluate_path(root / "linked" / "a.py"), ReasonCode.SYMLINK_EXTERNAL
    )


def test_evaluate_directory_internal_directory_symlink_is_not_followed(root):
    policy = make_policy(root)
    (root / "real").mkdir()
    symlink_or_skip(root / "linked", root / "real", directory=True)

    assert_denied(policy.evaluate_directory(root / "linked"), ReasonCode.SYMLINK_DENIED)


def test_evaluate_path_broken_symlink_is_denied_with_controlled_code(root):
    policy = make_policy(root)
    symlink_or_skip(root / "broken.py", root / "missing.py")

    assert_denied(policy.evaluate_path(root / "broken.py"), ReasonCode.BROKEN_SYMLINK)


# N. Invalid configuration


def test_config_missing_root_raises_configuration_error(tmp_path):
    with pytest.raises(ConfigurationError):
        PolicyConfig(root=tmp_path / "missing")


def test_config_root_that_is_a_file_raises_configuration_error(root):
    with pytest.raises(ConfigurationError):
        PolicyConfig(root=write(root / "file.txt"))


def test_config_root_must_be_a_path(root):
    with pytest.raises(ConfigurationError):
        PolicyConfig(root=str(root))  # type: ignore[arg-type]


@pytest.mark.parametrize("value", [0, -1, True, 1.5, "10"])
def test_config_invalid_max_file_size_raises(root, value):
    with pytest.raises(ConfigurationError):
        PolicyConfig(root=root, max_file_size_bytes=value)


@pytest.mark.parametrize("value", [0, -8192, False])
def test_config_invalid_probe_size_raises(root, value):
    with pytest.raises(ConfigurationError):
        PolicyConfig(root=root, binary_probe_bytes=value)


@pytest.mark.parametrize("pattern", ["", "   ", "a/b", "a\\b", "[abc", "x[", "a\x00"])
def test_exclusion_rule_invalid_pattern_raises(pattern):
    with pytest.raises(ConfigurationError):
        ExclusionRule(pattern)


def test_exclusion_rule_valid_bracket_pattern_is_accepted():
    assert ExclusionRule("file[0-9].py").pattern == "file[0-9].py"


def test_exclusion_rule_invalid_scope_raises():
    with pytest.raises(ConfigurationError):
        ExclusionRule("*.log", scope="file")  # type: ignore[arg-type]


def test_config_invalid_symlink_policy_raises(root):
    with pytest.raises(ConfigurationError):
        PolicyConfig(root=root, symlink_policy="deny_all")  # type: ignore[arg-type]


def test_config_extra_rules_must_be_exclusion_rules(root):
    with pytest.raises(ConfigurationError):
        PolicyConfig(root=root, extra_rules=["*.log"])  # type: ignore[list-item]


@pytest.mark.parametrize("extensions", [{"png"}, {"."}, {"a/b"}, "png"])
def test_config_invalid_binary_extensions_raise(root, extensions):
    with pytest.raises(ConfigurationError):
        PolicyConfig(root=root, binary_extensions=extensions)


def test_config_unknown_weakened_default_raises(root):
    with pytest.raises(ConfigurationError):
        PolicyConfig(root=root, weakened_defaults={"*.txt"})


def test_config_collections_are_normalized_to_immutable_types(root):
    config = PolicyConfig(
        root=root,
        extra_rules=[ExclusionRule("*.log")],
        binary_extensions=[".PNG"],
        weakened_defaults=["*.pem"],
    )

    assert isinstance(config.extra_rules, tuple)
    assert config.binary_extensions == frozenset({".png"})
    assert config.weakened_defaults == frozenset({"*.pem"})


def test_config_and_decision_are_immutable(root):
    config = PolicyConfig(root=root)
    decision = PolicyDecision(True, ReasonCode.ALLOWED)

    with pytest.raises(dataclasses.FrozenInstanceError):
        config.max_file_size_bytes = 1  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        decision.allowed = False  # type: ignore[misc]
    assert not hasattr(decision, "__dict__")


def test_config_defaults_match_documented_values(root):
    config = PolicyConfig(root=root)

    assert config.max_file_size_bytes == 1_048_576
    assert config.binary_probe_bytes == 8192
    assert config.symlink_policy is SymlinkPolicy.DENY_EXTERNAL
    assert config.extra_rules == ()
    assert config.weakened_defaults == frozenset()


# O, P. Permission errors and fail-closed behavior


def _patch_stat(monkeypatch, target: Path, error: OSError, *, name: str = "stat"):
    original = getattr(os, name)

    def fake(path, *args, **kwargs):
        if os.fspath(path) == os.fspath(target):
            raise error
        return original(path, *args, **kwargs)

    monkeypatch.setattr(os, name, fake)


@pytest.mark.parametrize("function", ["stat", "lstat"])
def test_evaluate_path_permission_error_is_denied(root, monkeypatch, function):
    policy = make_policy(root)
    file_path = write(root / "a.py")
    _patch_stat(
        monkeypatch, file_path, PermissionError(errno.EACCES, "denied"), name=function
    )

    decision = policy.evaluate_path(file_path)

    assert_denied(decision, ReasonCode.PERMISSION_DENIED)
    assert decision.detail == "PermissionError"


def test_evaluate_path_generic_os_error_is_denied_as_io_error(root, monkeypatch):
    policy = make_policy(root)
    file_path = write(root / "a.py")
    _patch_stat(monkeypatch, file_path, OSError(errno.EIO, "secret-path-info"))

    decision = policy.evaluate_path(file_path)

    assert_denied(decision, ReasonCode.IO_ERROR)
    assert "secret-path-info" not in repr(decision)


def test_evaluate_path_resolve_failure_is_denied(root, monkeypatch):
    policy = make_policy(root)
    file_path = write(root / "a.py")

    def boom(self, strict=False):
        raise RuntimeError("symlink loop")

    monkeypatch.setattr(Path, "resolve", boom)

    assert_denied(policy.evaluate_path(file_path), ReasonCode.IO_ERROR)


def test_evaluate_path_missing_file_is_not_found(root):
    assert_denied(
        make_policy(root).evaluate_path(root / "missing.py"), ReasonCode.NOT_FOUND
    )


def test_evaluate_path_directory_is_not_a_regular_file(root):
    (root / "src").mkdir()

    assert_denied(
        make_policy(root).evaluate_path(root / "src"), ReasonCode.NOT_REGULAR_FILE
    )


def test_evaluate_path_root_itself_is_not_a_regular_file(root):
    assert_denied(make_policy(root).evaluate_path(root), ReasonCode.NOT_REGULAR_FILE)


def test_evaluate_directory_root_is_allowed(root):
    assert_allowed(make_policy(root).evaluate_directory(root))


def test_evaluate_directory_regular_file_is_not_a_directory(root):
    assert_denied(
        make_policy(root).evaluate_directory(write(root / "a.py")),
        ReasonCode.NOT_A_DIRECTORY,
    )


def test_evaluate_metadata_deleted_file_is_not_found(root):
    policy = make_policy(root)
    file_path = write(root / "a.py")
    metadata = make_metadata(root, file_path)
    file_path.unlink()

    assert_denied(policy.evaluate_metadata(metadata), ReasonCode.NOT_FOUND)


@pytest.mark.skipif(os.name != "posix", reason="named pipes require POSIX")
def test_evaluate_path_fifo_is_not_a_regular_file(root):
    fifo = root / "pipe.py"
    os.mkfifo(fifo)

    assert_denied(make_policy(root).evaluate_path(fifo), ReasonCode.NOT_REGULAR_FILE)


# Q, R. Stable reason codes, determinism, safety properties


def test_reason_codes_are_stable():
    assert {code.name: code.value for code in ReasonCode} == {
        "ALLOWED": "allowed",
        "INVALID_PATH": "invalid_path",
        "OUTSIDE_ROOT": "outside_root",
        "EXCLUDED_DIRECTORY": "excluded_directory",
        "SENSITIVE_FILE": "sensitive_file",
        "USER_RULE": "user_rule",
        "SYMLINK_DENIED": "symlink_denied",
        "SYMLINK_EXTERNAL": "symlink_external",
        "BROKEN_SYMLINK": "broken_symlink",
        "NOT_FOUND": "not_found",
        "NOT_REGULAR_FILE": "not_regular_file",
        "NOT_A_DIRECTORY": "not_a_directory",
        "BINARY_EXTENSION": "binary_extension",
        "TOO_LARGE": "too_large",
        "BINARY_CONTENT": "binary_content",
        "INVALID_METADATA": "invalid_metadata",
        "PERMISSION_DENIED": "permission_denied",
        "IO_ERROR": "io_error",
    }


def test_decisions_are_deterministic_across_repeated_calls(root):
    policy = make_policy(root)
    cases = [
        write(root / "a.py"),
        write(root / ".env"),
        root / "missing.py",
        root / ".git" / "x",
    ]

    first = [policy.evaluate_path(case) for case in cases]
    second = [policy.evaluate_path(case) for case in cases]

    assert first == second


def test_two_policies_with_same_config_agree(root):
    file_path = write(root / "a.pem")

    assert make_policy(root).evaluate_path(file_path) == make_policy(
        root
    ).evaluate_path(file_path)


def test_evaluation_never_opens_files_or_modifies_them(root, monkeypatch):
    policy = make_policy(root)
    file_path = write(root / "a.py", b"SECRET_TOKEN=abc123")
    before = (file_path.read_bytes(), file_path.stat().st_mtime_ns)

    def forbidden(*args, **kwargs):
        raise AssertionError("il file non deve essere aperto")

    monkeypatch.setattr("builtins.open", forbidden)
    monkeypatch.setattr(Path, "open", forbidden)
    monkeypatch.setattr(Path, "read_bytes", forbidden)
    monkeypatch.setattr(Path, "read_text", forbidden)
    monkeypatch.setattr(os, "open", forbidden)

    assert_allowed(policy.evaluate_path(file_path))
    assert_allowed(policy.evaluate_metadata(make_metadata(root, file_path)))
    monkeypatch.undo()

    assert (file_path.read_bytes(), file_path.stat().st_mtime_ns) == before


def test_decisions_never_contain_file_content(root):
    policy = make_policy(root)
    secret = b"PASSWORD=super-secret-value"
    decisions = [
        policy.evaluate_path(write(root / ".env", secret)),
        policy.evaluate_path(write(root / "a.py", secret)),
        policy.evaluate_probe(secret + b"\x00"),
    ]

    assert all("super-secret-value" not in repr(d) for d in decisions)


def test_module_import_is_independent_from_scanner_reader_and_sertor():
    code = (
        "import sys, monthasdevmind.knowledge.policy;"
        "bad = [m for m in sys.modules if m.startswith(('sertor',"
        " 'monthasdevmind.knowledge.scanner',"
        " 'monthasdevmind.knowledge.reader'))];"
        "sys.exit(1 if bad else 0)"
    )

    result = subprocess.run([sys.executable, "-c", code], check=False)

    assert result.returncode == 0
