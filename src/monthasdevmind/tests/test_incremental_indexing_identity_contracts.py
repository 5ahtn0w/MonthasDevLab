"""Pure structural identity equality (P4-D2) and existing F012 failure mappings (P4-D6)."""

import builtins
import os
import pathlib
import sqlite3

import pytest

from monthasdevmind.knowledge import indexing
from monthasdevmind.knowledge.indexing import (
    IndexingError,
    PublicationReceipt,
    ReadinessPublication,
    _errors,
)
from monthasdevmind.knowledge.indexing._identity_claims import _identity_claim_matches
from monthasdevmind.knowledge.state_store import compute_repository_identity

VALID = "v1:" + "a" * 64
OTHER = "v1:" + "b" * 64


class _StrSubclass(str):
    pass


# Identity claim equality: structural and exact comparison only.


def test_equal_valid_identities_return_true():
    assert _identity_claim_matches(VALID, VALID) is True


def test_different_valid_identities_return_false():
    assert _identity_claim_matches(VALID, OTHER) is False


def test_real_f005_identity_matches_itself_and_not_a_different_root(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    identity = compute_repository_identity(first)
    assert _identity_claim_matches(identity, identity) is True
    assert (
        _identity_claim_matches(identity, compute_repository_identity(second)) is False
    )


@pytest.mark.parametrize(
    "claim",
    [
        "v1:" + "a" * 64 + "x",
        "V1:" + "a" * 64,
        "v2:" + "a" * 64,
        "v1" + "a" * 64,
        "v1;" + "a" * 64,
        "v1:" + "A" * 64,
        "v1:" + "a" * 63,
        "v1:" + "a" * 65,
        "v1:" + "g" * 64,
        "a" * 64,
        "",
        " " + VALID,
        VALID + " ",
        VALID + "\n",
        VALID + "\t",
        "v1:" + "\u0660" * 64,
        "v1:" + "\uff41" * 64,
        "v1:\u00a0" + "a" * 63,
        "v1:\u200b" + "a" * 63,
        "C:\\Repo",
        "/tmp/repo",
    ],
)
def test_malformed_claim_returns_false(claim):
    assert _identity_claim_matches(claim, VALID) is False


@pytest.mark.parametrize(
    "expected",
    [
        "V1:" + "a" * 64,
        "v1:" + "A" * 64,
        "v1:" + "a" * 63,
        "v1:" + "a" * 65,
        "a" * 64,
        "",
        " " + VALID,
        "v1:" + "\u0660" * 64,
    ],
)
def test_malformed_expected_returns_false(expected):
    assert _identity_claim_matches(VALID, expected) is False


def test_missing_expected_returns_false():
    assert _identity_claim_matches(VALID, None) is False


def test_missing_claim_returns_false():
    assert _identity_claim_matches(None, VALID) is False


def test_both_missing_returns_false():
    assert _identity_claim_matches(None, None) is False


def test_both_malformed_identical_values_return_false():
    malformed = "v1:" + "A" * 64
    assert _identity_claim_matches(malformed, malformed) is False


@pytest.mark.parametrize(
    "value",
    [
        1,
        True,
        1.5,
        b"v1:" + b"a" * 64,
        bytearray(b"v1:" + b"a" * 64),
        ["v1:" + "a" * 64],
        ("v1:" + "a" * 64,),
        {"v1": "a" * 64},
        object(),
    ],
)
def test_non_string_values_return_false_on_either_side(value):
    assert _identity_claim_matches(value, VALID) is False
    assert _identity_claim_matches(VALID, value) is False


def test_str_subclass_with_valid_content_returns_false():
    assert _identity_claim_matches(_StrSubclass(VALID), VALID) is False
    assert _identity_claim_matches(VALID, _StrSubclass(VALID)) is False


def test_case_differences_are_not_normalized():
    assert _identity_claim_matches("v1:" + "A" * 64, "v1:" + "a" * 64) is False


def test_result_is_always_a_plain_bool():
    cases = [(VALID, VALID), (VALID, OTHER), (None, VALID), (VALID, None), (1, 2)]
    for claim, expected in cases:
        assert type(_identity_claim_matches(claim, expected)) is bool


def test_repeated_calls_are_deterministic():
    results = {_identity_claim_matches(VALID, VALID) for _ in range(100)}
    mismatches = {_identity_claim_matches(VALID, OTHER) for _ in range(100)}
    assert results == {True}
    assert mismatches == {False}


def test_invalid_inputs_never_raise():
    invalid = [None, 0, "", "x", b"", [], {}, object(), "v1:" + "a" * 63]
    for claim in invalid:
        for expected in invalid:
            assert _identity_claim_matches(claim, expected) is False


def test_structural_equality_is_not_trust_and_is_only_a_boolean():
    forged = "v1:" + "c" * 64
    assert _identity_claim_matches(forged, forged) is True


def test_helper_performs_no_filesystem_or_store_io(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("identity equality must not perform I/O")

    for target in (
        (builtins, "open"),
        (os, "stat"),
        (os, "lstat"),
        (os, "scandir"),
        (os.path, "realpath"),
        (pathlib.Path, "resolve"),
        (pathlib.Path, "stat"),
        (sqlite3, "connect"),
    ):
        monkeypatch.setattr(*target, forbidden)
    assert _identity_claim_matches(VALID, VALID) is True
    assert _identity_claim_matches(VALID, OTHER) is False
    assert _identity_claim_matches(None, VALID) is False


def test_no_trusted_evidence_mutation_authority_or_readiness_is_issued():
    for claim, expected in [(VALID, VALID), (VALID, OTHER), (None, None)]:
        result = _identity_claim_matches(claim, expected)
        assert type(result) is bool
        assert not isinstance(result, (PublicationReceipt, ReadinessPublication))
    with pytest.raises(IndexingError):
        PublicationReceipt()
    with pytest.raises(IndexingError):
        ReadinessPublication()


def test_public_exports_are_unchanged():
    assert set(indexing.__all__) == {
        "IndexingError",
        "IndexingItemResult",
        "IndexingJob",
        "IndexingLimits",
        "IndexingPlan",
        "IndexingReport",
        "PublicationReceipt",
        "ReadinessPublication",
    }


# Existing failure mappings in indexing/_errors.py (separate from identity equality).

PUBLIC_CATEGORIES = frozenset(
    {
        "invalid_plan",
        "configuration",
        "limit",
        "source_denied",
        "mutation_denied",
        "source_changed",
        "policy_changed",
        "conflict",
        "provider_failure",
        "store_unavailable",
        "timeout",
        "cancelled",
        "commit_unknown",
        "not_ready",
        "incomplete",
        "stale",
        "incompatible",
        "corrupt",
    }
)


@pytest.mark.parametrize(
    ("scenario", "category"),
    [
        ("invalid_input", "configuration"),
        ("invalid_plan", "invalid_plan"),
        ("source_denied", "source_denied"),
        ("uncertain_absence", "incomplete"),
        ("policy_changed", "policy_changed"),
        ("path_alias", "conflict"),
        ("cas_conflict", "conflict"),
        ("ambiguous_commit", "commit_unknown"),
        ("ownership_unproven", "not_ready"),
        ("ownership_mismatch", "corrupt"),
        ("observation_stale", "stale"),
        ("pipeline_or_space_mismatch", "incompatible"),
    ],
)
def test_existing_internal_to_public_mapping(scenario, category):
    error = _errors._failure(scenario)
    assert isinstance(error, IndexingError)
    assert error.category == category


def test_mapping_is_deterministic_across_calls():
    categories = [_errors._failure("ownership_mismatch").category for _ in range(3)]
    assert categories == ["corrupt"] * 3


def test_unknown_failure_key_is_rejected_not_substituted():
    with pytest.raises(KeyError):
        _errors._failure("not_a_real_scenario")


def test_every_internal_key_maps_only_to_existing_public_categories():
    assert set(_errors._FAILURES.values()) <= PUBLIC_CATEGORIES
    assert _errors._CATEGORIES == set(_errors._FAILURES.values())


def test_failure_message_is_fixed_and_redacted():
    error = _errors._failure("ownership_mismatch")
    assert str(error) == "F012 indexing failed: corrupt."
