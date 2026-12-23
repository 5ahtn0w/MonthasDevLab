"""F052 — validazione di accettazione: nessun verdetto positivo senza una prova passata
e corrente per ogni criterio; «accettato» non esiste."""

import json
import logging
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from monthasdevmind.acceptance import (
    AcceptanceError,
    AcceptanceOptions,
    AcceptanceReport,
    AcceptanceValidator,
    Evidence,
    EvidenceBundle,
    VerdictStatus,
    evidence_id_for,
)
from monthasdevmind.specs.importer import SpecificationImporter
from monthasdevmind.specs.requirements import RequirementsExtractor
from monthasdevmind.traceability import (
    InMemoryTraceStore,
    TraceabilityService,
    TraceLink,
    link_id_for,
)

SPEC = """# Negozio

## Ordini

- FR-1: il sistema deve creare un ordine dal carrello
- FR-2: il sistema deve annullare un ordine non spedito
- FR-3: il sistema deve inviare la conferma dell'ordine
- AC-1: dato un carrello pieno, quando si conferma, allora nasce l'ordine di cui a FR-1
- AC-2: dato un carrello vuoto, quando si conferma, allora FR-1 rifiuta l'ordine
- AC-3: dato un ordine non spedito, quando si annulla, allora vale FR-2
"""
NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
HASH = "a" * 64
T1, T2, T3 = (
    "tests/test_o.py::test_crea",
    "tests/test_o.py::test_vuoto",
    "tests/test_o.py::test_annulla",
)


def _requirements():
    document = SpecificationImporter().import_text(
        SPEC, name="spec.md", format="markdown"
    )
    return RequirementsExtractor().extract(document)


def _id(requirements, explicit: str) -> str:
    return next(
        i.requirement_id for i in requirements.requirements if i.explicit_id == explicit
    )


def _matrix(requirements, *, extra=(), sources=None):
    """AC-1→test_crea, AC-2→test_vuoto, AC-3→test_annulla, tutti dichiarati."""
    service = TraceabilityService(InMemoryTraceStore(), clock=lambda: NOW)
    pairs = [
        ("AC-1", T1, "declared"),
        ("AC-2", T2, "declared"),
        ("AC-3", T3, "declared"),
        *extra,
    ]
    for explicit, test, provenance in pairs:
        rid = _id(requirements, explicit)
        service.record(
            TraceLink(
                link_id_for(rid, "test", test, provenance, "f"),
                rid,
                "test",
                test,
                provenance,
                "f",
                NOW,
                source_path="tests/test_o.py",
            )
        )
    return service.matrix(
        requirements,
        sources={"tests/test_o.py": "f"} if sources is None else sources,
        symbols=(),
    )


def _ev(
    reference, status="passed", *, digest=HASH, at=NOW, kind="test", env="linux-py3.13"
):
    code = {"passed": 0, "failed": 1}.get(status)
    return Evidence(
        evidence_id_for(kind, reference, status, digest, at) + env[:1],
        kind,
        status,
        digest,
        at,
        code,
        reference,
        env,
    )


def _validate(
    evidence, *, requirements=None, matrix=None, options=None, complete=True, now=NOW
):
    requirements = requirements or _requirements()
    matrix = matrix or _matrix(requirements)
    bundle = (
        None if evidence is None else EvidenceBundle(tuple(evidence), complete=complete)
    )
    validator = AcceptanceValidator(options, clock=lambda: now)
    return validator.validate(requirements, matrix, bundle, current_source_sha256=HASH)


def _verdict(report, explicit: str):
    return next(item for item in report.verdicts if item.explicit_id == explicit)


# ── stati ───────────────────────────────────────────────────────────────────────────


def test_every_status_branch():
    stale = _ev(T3, digest="b" * 64)
    report = _validate([_ev(T1), _ev(T2), stale])
    assert _verdict(report, "FR-1").status is VerdictStatus.SATISFIED
    assert _verdict(report, "FR-2").status is VerdictStatus.STALE_EVIDENCE
    assert _verdict(report, "FR-3").status is VerdictStatus.UNVERIFIED
    assert _verdict(report, "FR-3").reasons == ("no_acceptance_criteria",)

    partial = _validate([_ev(T1)])
    assert _verdict(partial, "FR-1").status is VerdictStatus.PARTIALLY_SATISFIED
    failed = _validate([_ev(T1), _ev(T2, "failed")])
    assert _verdict(failed, "FR-1").status is VerdictStatus.NOT_SATISFIED
    assert report.counts == {
        "satisfied": 1,
        "not_satisfied": 0,
        "partially_satisfied": 0,
        "unverified": 1,
        "stale_evidence": 1,
    }
    # i criteri non hanno un verdetto proprio: sono il metro, non la cosa misurata
    assert {item.explicit_id for item in report.verdicts} == {"FR-1", "FR-2", "FR-3"}


def test_satisfied_needs_a_current_passed_evidence_for_every_criterion():
    assert (
        _verdict(_validate([_ev(T1), _ev(T2)]), "FR-1").status
        is VerdictStatus.SATISFIED
    )
    for missing in ([_ev(T1)], [_ev(T2)], []):
        assert (
            _verdict(_validate(missing), "FR-1").status is not VerdictStatus.SATISFIED
        )


@pytest.mark.parametrize("status", ["skipped", "error", "unknown"])
def test_skipped_error_and_unknown_never_count_as_passed(status):
    report = _validate([_ev(T1), _ev(T2), _ev(T3, status)])
    verdict = _verdict(report, "FR-2")
    assert verdict.status is VerdictStatus.UNVERIFIED
    assert verdict.reasons == (f"{verdict.reasons[0].split(':')[0]}:only:{status}",)
    assert len(verdict.evidence_ids) == 1
    assert report.release_readiness == "not_ready"


def test_different_source_hash_is_stale_and_does_not_satisfy():
    report = _validate(
        [_ev(T1, digest="b" * 64), _ev(T2, digest="b" * 64), _ev(T3, digest="")]
    )
    assert {item.status for item in report.verdicts if item.explicit_id != "FR-3"} == {
        VerdictStatus.STALE_EVIDENCE
    }
    assert "stale_evidence:2" in report.readiness_reasons


def test_evidence_older_than_the_maximum_age_is_stale():
    old = NOW - timedelta(hours=5)
    options = AcceptanceOptions(max_evidence_age=timedelta(hours=4))
    fresh_enough = AcceptanceOptions(max_evidence_age=timedelta(hours=6))
    evidence = [_ev(T1, at=old), _ev(T2, at=old)]
    assert (
        _verdict(_validate(evidence, options=options), "FR-1").status
        is VerdictStatus.STALE_EVIDENCE
    )
    assert (
        _verdict(_validate(evidence, options=fresh_enough), "FR-1").status
        is VerdictStatus.SATISFIED
    )
    assert _verdict(_validate(evidence), "FR-1").status is VerdictStatus.SATISFIED
    with pytest.raises(AcceptanceError):
        AcceptanceOptions(max_evidence_age=timedelta(0))


def test_contradictory_evidence_failed_wins_with_an_explicit_reason():
    failed = _ev(T1, "failed", env="windows-py3.13")
    report = _validate([_ev(T1), failed, _ev(T2)])
    verdict = _verdict(report, "FR-1")
    assert verdict.status is VerdictStatus.NOT_SATISFIED
    assert verdict.reasons == (
        f"{_id(_requirements(), 'AC-1')}:failed:{failed.evidence_id}",
    )
    # un fallimento su sorgenti superati non blocca: non è più una prova
    old_failure = _ev(T1, "failed", digest="b" * 64)
    assert (
        _verdict(_validate([_ev(T1), old_failure, _ev(T2)]), "FR-1").status
        is VerdictStatus.SATISFIED
    )


def test_inferred_links_are_candidates_and_never_evidence():
    requirements = _requirements()
    inferred_test = "tests/test_o.py::test_dedotto"
    matrix = _matrix(requirements, extra=[("AC-3", inferred_test, "inferred")])
    report = _validate([_ev(inferred_test)], requirements=requirements, matrix=matrix)
    verdict = _verdict(report, "FR-2")

    assert verdict.status is VerdictStatus.UNVERIFIED
    assert inferred_test in verdict.candidates_to_confirm
    assert verdict.evidence_ids == ()
    assert len(report.unmatched_evidence_ids) == 1


def test_inferred_criterion_is_a_candidate_not_a_criterion():
    requirements = _requirements()
    matrix = _matrix(requirements)
    fr3, ac3 = _id(requirements, "FR-3"), _id(requirements, "AC-3")
    rows = tuple(
        replace(row, criteria=((ac3, "inferred"),))
        if row.requirement_id == fr3
        else row
        for row in matrix.rows
    )
    report = _validate(
        [_ev(T3)], requirements=requirements, matrix=replace(matrix, rows=rows)
    )
    verdict = _verdict(report, "FR-3")
    assert verdict.status is VerdictStatus.UNVERIFIED
    assert verdict.candidates_to_confirm == (ac3,)
    assert _verdict(report, "FR-2").status is VerdictStatus.SATISFIED


def test_stale_test_link_does_not_carry_evidence():
    requirements = _requirements()
    matrix = _matrix(requirements, sources={"tests/test_o.py": "cambiato"})
    report = _validate(
        [_ev(T1), _ev(T2), _ev(T3)], requirements=requirements, matrix=matrix
    )
    assert _verdict(report, "FR-1").status is VerdictStatus.UNVERIFIED
    assert all(
        "test_link_stale" in reason for reason in _verdict(report, "FR-1").reasons
    )


def test_a_failed_direct_test_blocks_even_with_all_criteria_passed():
    requirements = _requirements()
    direct = "tests/test_o.py::test_diretto"
    matrix = _matrix(requirements, extra=[("FR-1", direct, "declared")])
    good = _validate(
        [_ev(T1), _ev(T2), _ev(direct)], requirements=requirements, matrix=matrix
    )
    bad = _validate(
        [_ev(T1), _ev(T2), _ev(direct, "failed")],
        requirements=requirements,
        matrix=matrix,
    )
    assert _verdict(good, "FR-1").status is VerdictStatus.SATISFIED
    assert _verdict(bad, "FR-1").status is VerdictStatus.NOT_SATISFIED


def test_without_criteria_a_requirement_is_unverified_unless_the_option_allows_direct_tests():
    requirements = _requirements()
    direct = "tests/test_o.py::test_conferma"
    matrix = _matrix(requirements, extra=[("FR-3", direct, "declared")])
    strict = _validate([_ev(direct)], requirements=requirements, matrix=matrix)
    loose = _validate(
        [_ev(direct)],
        requirements=requirements,
        matrix=matrix,
        options=AcceptanceOptions(require_acceptance_criteria=False),
    )
    assert _verdict(strict, "FR-3").status is VerdictStatus.UNVERIFIED
    assert _verdict(loose, "FR-3").status is VerdictStatus.SATISFIED


def test_evidence_written_as_the_test_runner_writes_it_matches():
    requirements = _requirements()
    service_ref = "tests/test_o.py::tests.test_o.TestOrdini.test_annulla"
    matrix = _matrix(requirements, extra=[("AC-3", service_ref, "declared")])
    report = _validate(
        [_ev("tests/test_o.py::TestOrdini::test_annulla"), _ev(T3)],
        requirements=requirements,
        matrix=matrix,
    )
    assert len(_verdict(report, "FR-2").evidence_ids) == 2
    assert report.unmatched_evidence_ids == ()


# ── prontezza ───────────────────────────────────────────────────────────────────────


def test_readiness_is_ready_for_review_only_when_everything_is_satisfied():
    spec = SPEC.replace("- FR-3: il sistema deve inviare la conferma dell'ordine\n", "")
    document = SpecificationImporter().import_text(
        spec, name="spec.md", format="markdown"
    )
    requirements = RequirementsExtractor().extract(document)
    matrix = _matrix(requirements)
    ready = _validate(
        [_ev(T1), _ev(T2), _ev(T3)], requirements=requirements, matrix=matrix
    )
    assert (ready.release_readiness, ready.readiness_reasons) == (
        "ready_for_review",
        (),
    )
    assert ready.complete is True

    partial = _validate([_ev(T1), _ev(T3)], requirements=requirements, matrix=matrix)
    assert partial.readiness_reasons == ("partially_satisfied:1",)
    assert partial.release_readiness == "not_ready"
    unverified = _validate([_ev(T1), _ev(T2)], requirements=requirements, matrix=matrix)
    assert unverified.readiness_reasons == ("unverified:1",)


def test_accepted_does_not_exist():
    report = _validate([_ev(T1), _ev(T2), _ev(T3)])
    assert "accepted" not in json.dumps(report.to_json())
    assert "accepted" not in [status.value for status in VerdictStatus]
    with pytest.raises(AcceptanceError):
        replace(report, release_readiness="accepted")
    with pytest.raises(AcceptanceError):
        AcceptanceReport((), {}, "accepted", (), HASH, True)


def test_incomplete_or_missing_bundle_is_incomplete_and_not_ready():
    partial = _validate([_ev(T1), _ev(T2), _ev(T3)], complete=False)
    assert (partial.complete, partial.release_readiness) == (False, "not_ready")
    assert partial.readiness_reasons[0] == "report_incomplete"
    assert "evidence_incomplete" in partial.warnings

    missing = _validate(None)
    assert missing.complete is False and "evidence_missing" in missing.warnings
    assert {item.status for item in missing.verdicts} == {VerdictStatus.UNVERIFIED}
    assert missing.environments == ()


def test_incomplete_requirements_or_matrix_make_the_report_incomplete():
    requirements = _requirements()
    matrix = _matrix(requirements)
    evidence = [_ev(T1), _ev(T2), _ev(T3)]
    assert (
        _validate(
            evidence, requirements=replace(requirements, complete=False), matrix=matrix
        ).complete
        is False
    )
    assert (
        _validate(
            evidence, requirements=requirements, matrix=replace(matrix, complete=False)
        ).complete
        is False
    )


def test_failed_lint_or_validation_blocks_readiness_and_satisfies_nothing():
    lint_bad = _ev("ruff check", "failed", kind="lint")
    lint_ok = _ev("ruff check", kind="lint")
    bad = _validate([_ev(T1), _ev(T2), _ev(T3), lint_bad])
    good = _validate([_ev(T1), _ev(T2), _ev(T3), lint_ok])
    assert f"lint_failed:{lint_bad.evidence_id}" in bad.readiness_reasons
    assert not [r for r in good.readiness_reasons if r.startswith("lint")]
    only_lint = _validate([lint_ok])
    assert _verdict(only_lint, "FR-1").status is VerdictStatus.UNVERIFIED
    old = _validate([_ev("pytest", "error", kind="validation", digest="b" * 64)])
    assert not [r for r in old.readiness_reasons if r.startswith("validation")]


def test_report_declares_source_hash_and_environments():
    report = _validate([_ev(T1), _ev(T2, env="windows-py3.13"), _ev(T3)])
    assert report.source_sha256 == HASH
    assert report.environments == ("linux-py3.13", "windows-py3.13")
    assert report.evaluated_at == NOW
    dumped = report.to_json()
    assert dumped["source_sha256"] == HASH and dumped["environments"] == list(
        report.environments
    )


def test_order_is_by_status_then_identifier_and_the_result_is_idempotent():
    evidence = [_ev(T1), _ev(T2, "failed"), _ev(T3)]
    one, two = _validate(evidence), _validate(list(reversed(evidence)))
    assert [v.status for v in one.verdicts] == [
        VerdictStatus.NOT_SATISFIED,
        VerdictStatus.UNVERIFIED,
        VerdictStatus.SATISFIED,
    ]
    assert json.dumps(one.to_json(), sort_keys=True) == json.dumps(
        two.to_json(), sort_keys=True
    )
    assert one.report_hash == two.report_hash
    later = _validate(evidence, now=NOW + timedelta(minutes=1))
    # lo stesso giudizio dà lo stesso hash: l'ora della valutazione non ne fa parte
    assert later.report_hash == one.report_hash
    assert later.to_json()["evaluated_at"] != one.to_json()["evaluated_at"]


# ── errori ──────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("current", ["", "   "])
def test_unknown_current_source_is_refused(current):
    requirements = _requirements()
    with pytest.raises(AcceptanceError) as caught:
        AcceptanceValidator().validate(
            requirements,
            _matrix(requirements),
            EvidenceBundle(()),
            current_source_sha256=current,
        )
    assert caught.value.reason_code == "current_source_unknown"


def test_schema_mismatch_and_duplicate_evidence_are_errors():
    requirements = _requirements()
    matrix = _matrix(requirements)
    validator = AcceptanceValidator()
    with pytest.raises(AcceptanceError) as caught:
        validator.validate(
            requirements,
            matrix,
            EvidenceBundle((), schema_version=2),
            current_source_sha256=HASH,
        )
    assert caught.value.reason_code == "schema_mismatch"
    twice = EvidenceBundle((_ev(T1), _ev(T1)))
    with pytest.raises(AcceptanceError) as caught:
        validator.validate(requirements, matrix, twice, current_source_sha256=HASH)
    assert caught.value.reason_code == "duplicate_evidence"


@pytest.mark.parametrize(
    "changes",
    [
        {"kind": "magia"},
        {"status": "accepted"},
        {"evidence_id": ""},
        {"reference": ""},
        {"environment": ""},
        {"executed_at": datetime(2026, 12, 23, 12, 0)},
        {"command_exit_code": 1},
    ],
)
def test_invalid_evidence_is_rejected(changes):
    valid = {
        "evidence_id": "EV-1",
        "kind": "test",
        "status": "passed",
        "source_sha256": HASH,
        "executed_at": NOW,
        "command_exit_code": 0,
        "reference": T1,
        "environment": "linux-py3.13",
    }
    Evidence(**valid)
    with pytest.raises(AcceptanceError) as caught:
        Evidence(**{**valid, **changes})
    assert caught.value.reason_code == "invalid_evidence"


# ── richiesta di approvazione ───────────────────────────────────────────────────────


def test_approval_request_carries_the_report_and_no_decision():
    report = _validate([_ev(T1), _ev(T2, "failed"), _ev(T3)])
    validator = AcceptanceValidator(clock=lambda: NOW)
    request = validator.prepare_approval_request(report)

    assert request.decision is None and request.to_json()["decision"] is None
    assert request.action == "acceptance.review"
    assert request.report_hash == report.report_hash
    assert request.not_satisfied == (_id(_requirements(), "FR-1"),)
    assert "not_satisfied:1" in request.risks
    assert request.environments == report.environments
    assert request.release_readiness == "not_ready"
    assert validator.prepare_approval_request(report) == request


def test_markdown_and_log_have_states_and_no_test_output(caplog):
    validator = AcceptanceValidator(clock=lambda: NOW)
    requirements = _requirements()
    bundle = EvidenceBundle((_ev(T1), _ev(T2), _ev(T3)))
    with caplog.at_level(logging.DEBUG):
        report = validator.validate(
            requirements, _matrix(requirements), bundle, current_source_sha256=HASH
        )
    text = validator.to_markdown(report)
    assert "| FR-1 | satisfied | 2 | - |" in text
    assert "la decisione resta a una persona" in text and HASH in text
    record = next(
        r for r in caplog.records if r.getMessage() == "acceptance_validation"
    )
    assert (record.fields["satisfied"], record.fields["evidence"]) == (2, 3)
    assert record.fields["readiness"] == "not_ready"
