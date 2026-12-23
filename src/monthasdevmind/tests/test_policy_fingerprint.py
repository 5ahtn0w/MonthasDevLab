import json
import re
from pathlib import Path

import pytest

from monthasdevmind.knowledge import policy_fingerprint as module
from monthasdevmind.knowledge.policy import (
    ConfigurationError,
    ExclusionRule,
    FileAccessPolicy,
    PolicyConfig,
    RuleScope,
    SymlinkPolicy,
)
from monthasdevmind.knowledge.policy_fingerprint import policy_fingerprint
from monthasdevmind.knowledge.scanner import RepositoryScanner

FORMAT = re.compile(r"p1:[0-9a-f]{64}")
GOLDEN_DEFAULT = "p1:fcfba13db01eaaea0bdec6f65bece39658f49a70d337788782539fcddc704903"  # 22/12: +.mjs .cjs .jsx .tsx .mts .cts


def make(root: Path, **overrides: object) -> FileAccessPolicy:
    return FileAccessPolicy(PolicyConfig(root=root, **overrides))  # type: ignore[arg-type]


def material(policy: FileAccessPolicy) -> dict:
    return json.loads(module._canonical_json(policy, None, None))


@pytest.fixture
def policy(tmp_path: Path) -> FileAccessPolicy:
    return make(tmp_path)


def test_format_and_determinism(policy: FileAccessPolicy) -> None:
    first = policy_fingerprint(policy)
    assert FORMAT.fullmatch(first)
    assert policy_fingerprint(policy) == first
    assert policy_fingerprint(make(policy.config.root)) == first


def test_golden_default_fingerprint(policy: FileAccessPolicy) -> None:
    assert policy_fingerprint(policy) == GOLDEN_DEFAULT


def test_root_is_not_part_of_fingerprint(tmp_path: Path) -> None:
    first = tmp_path / "one"
    second = tmp_path / "two" / "nested"
    first.mkdir()
    second.mkdir(parents=True)
    assert policy_fingerprint(make(first)) == policy_fingerprint(make(second))
    for root in (first, second):
        assert str(root) not in module._canonical_json(make(root), None, None)


def test_canonical_material_is_sorted_and_compact(policy: FileAccessPolicy) -> None:
    text = module._canonical_json(policy, None, None)
    data = json.loads(text)
    assert text == json.dumps(
        data, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    )
    assert data["algorithm_version"] == module.ALGORITHM_VERSION
    for key in ("binary_extensions", "default_excluded_directories"):
        assert data["policy"][key] == sorted(data["policy"][key])
    assert data["scanner"]["supported_extensions"] == sorted(
        RepositoryScanner.SUPPORTED_EXTENSIONS
    )


def test_unordered_collections_do_not_change_fingerprint(tmp_path: Path) -> None:
    a = make(
        tmp_path,
        binary_extensions=[".zip", ".png", ".bin"],
        weakened_defaults=["*.pem", ".env"],
    )
    b = make(
        tmp_path,
        binary_extensions=(".bin", ".png", ".zip", ".png"),
        weakened_defaults=(".env", "*.pem"),
    )
    assert policy_fingerprint(a) == policy_fingerprint(b)
    assert policy_fingerprint(
        a, supported_extensions=[".py", ".md"], excluded_directories=["x", "y"]
    ) == policy_fingerprint(
        b, supported_extensions=(".md", ".py"), excluded_directories=("y", "x")
    )


def test_rule_precedence_is_preserved(tmp_path: Path) -> None:
    one = ExclusionRule("*.tmp", RuleScope.FILE, "first")
    two = ExclusionRule("*.tmp", RuleScope.FILE, "second")
    ordered = policy_fingerprint(make(tmp_path, extra_rules=(one, two)))
    reversed_ = policy_fingerprint(make(tmp_path, extra_rules=(two, one)))
    assert ordered != reversed_


def test_redundant_duplicate_rules_are_equivalent(tmp_path: Path) -> None:
    rule = ExclusionRule("*.tmp")
    single = policy_fingerprint(make(tmp_path, extra_rules=(rule,)))
    repeated = policy_fingerprint(make(tmp_path, extra_rules=(rule, rule)))
    assert single == repeated


@pytest.mark.parametrize(
    "overrides",
    [
        {"max_file_size_bytes": 2_000_000},
        {"binary_probe_bytes": 4096},
        {"symlink_policy": SymlinkPolicy.DENY_ALL},
        {"case_sensitive": True},
        {"weakened_defaults": frozenset({".env"})},
        {"weakened_defaults": frozenset({"node_modules"})},
        {"binary_extensions": frozenset({".bin"})},
        {"extra_rules": (ExclusionRule("*.tmp"),)},
        {"extra_rules": (ExclusionRule("*.tmp", RuleScope.DIRECTORY),)},
        {"extra_rules": (ExclusionRule("*.tmp", reason_code="custom"),)},
    ],
)
def test_effective_eligibility_change_changes_fingerprint(
    tmp_path: Path, overrides: dict[str, object]
) -> None:
    assert policy_fingerprint(make(tmp_path, **overrides)) != policy_fingerprint(
        make(tmp_path)
    )


def test_scanner_values_change_fingerprint(policy: FileAccessPolicy) -> None:
    base = policy_fingerprint(policy)
    assert policy_fingerprint(policy, supported_extensions=[".py"]) != base
    assert policy_fingerprint(policy, excluded_directories=["only"]) != base
    assert (
        policy_fingerprint(
            policy,
            supported_extensions=RepositoryScanner.SUPPORTED_EXTENSIONS,
            excluded_directories=RepositoryScanner.EXCLUDED_DIRS,
        )
        == base
    )


def test_scanner_constants_are_read_at_call_time(
    policy: FileAccessPolicy, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = policy_fingerprint(policy)
    monkeypatch.setattr(RepositoryScanner, "SUPPORTED_EXTENSIONS", frozenset({".py"}))
    assert policy_fingerprint(policy) != base
    monkeypatch.undo()
    monkeypatch.setattr(RepositoryScanner, "EXCLUDED_DIRS", frozenset({"x"}))
    assert policy_fingerprint(policy) != base


def test_default_exclusions_are_effective_values(tmp_path: Path) -> None:
    data = material(make(tmp_path, weakened_defaults=frozenset({".env"})))
    assert ".env" not in data["policy"]["default_sensitive_patterns"]
    assert data["policy"]["weakened_defaults"] == [".env"]


def test_wrong_policy_type_rejected() -> None:
    with pytest.raises(TypeError):
        policy_fingerprint(None)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("attribute", "value"),
    [
        ("max_file_size_bytes", -1),
        ("max_file_size_bytes", True),
        ("binary_probe_bytes", 0),
        ("symlink_policy", "deny_all"),
        ("case_sensitive", "yes"),
        ("binary_extensions", "zip"),
        ("binary_extensions", frozenset({"zip"})),
        ("binary_extensions", frozenset({1})),
        ("weakened_defaults", frozenset({"not-a-default"})),
        ("extra_rules", ("*.tmp",)),
        ("extra_rules", "*.tmp"),
    ],
)
def test_unsupported_policy_values_rejected(
    tmp_path: Path, attribute: str, value: object
) -> None:
    policy = make(tmp_path)
    object.__setattr__(policy.config, attribute, value)
    with pytest.raises(ConfigurationError):
        policy_fingerprint(policy)


@pytest.mark.parametrize(
    ("attribute", "value"),
    [("scope", "file"), ("pattern", " "), ("reason_code", "")],
)
def test_unsupported_rule_values_rejected(
    tmp_path: Path, attribute: str, value: object
) -> None:
    rule = ExclusionRule("*.tmp")
    policy = make(tmp_path, extra_rules=(rule,))
    object.__setattr__(rule, attribute, value)
    with pytest.raises(ConfigurationError):
        policy_fingerprint(policy)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"supported_extensions": "py"},
        {"supported_extensions": ["py"]},
        {"supported_extensions": [".py", 3]},
        {"supported_extensions": 5},
        {"excluded_directories": ["a/b"]},
        {"excluded_directories": [""]},
        {"excluded_directories": "node_modules"},
    ],
)
def test_unsupported_scanner_values_rejected(
    policy: FileAccessPolicy, kwargs: dict[str, object]
) -> None:
    with pytest.raises(ConfigurationError):
        policy_fingerprint(policy, **kwargs)  # type: ignore[arg-type]


def test_no_secrets_or_environment_in_material(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("F005_FAKE_SECRET", "s3cr3t-value-xyz")
    text = module._canonical_json(make(tmp_path), None, None)
    assert "s3cr3t-value-xyz" not in text
    assert tmp_path.name not in text
    assert "timestamp" not in text


def test_non_ascii_patterns_are_deterministic(tmp_path: Path) -> None:
    rule = ExclusionRule("caffè*")
    first = policy_fingerprint(make(tmp_path, extra_rules=(rule,)))
    assert first == policy_fingerprint(make(tmp_path, extra_rules=(rule,)))
    assert "caff\\u00e8" in module._canonical_json(
        make(tmp_path, extra_rules=(rule,)), None, None
    )
