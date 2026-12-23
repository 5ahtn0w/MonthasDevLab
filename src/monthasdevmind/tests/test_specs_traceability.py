"""F049 — tracciabilità dei requisiti: provenienze mai confuse, collegamenti obsoleti
visibili, deposito in sola aggiunta, esportazioni che non diventano formule."""

import csv
import hashlib
import io
import json
import logging
import os
import sqlite3
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta

import pytest

from monthasdevmind.design.architecture import ArchitectureDesigner
from monthasdevmind.planning.features import FeaturePlanner
from monthasdevmind.private_fs import is_private
from monthasdevmind.specs.importer import SpecificationImporter
from monthasdevmind.specs.requirements import RequirementsExtractor
from monthasdevmind.specs.validation import RequirementsValidator
from monthasdevmind.traceability import (
    CoverageStatus,
    InMemoryTraceStore,
    SqliteTraceStore,
    TraceabilityError,
    TraceabilityService,
    TraceLink,
    link_id_for,
    neutralize_cell,
)
from monthasdevmind.traceability.store import SCHEMA_VERSION

SENTINEL = "TESTO-RISERVATO-9963"

SPEC = """# Negozio

## Ordini

- FR-1: il sistema deve creare un ordine dal carrello
- FR-2: il sistema deve annullare un ordine non spedito
- FR-3: il sistema deve inviare la conferma dell'ordine
- AC-1: dato un carrello pieno, quando si conferma, allora nasce l'ordine di cui a FR-1
- AC-2: dato un ordine non spedito, quando si annulla, allora torna il credito
"""

START = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)


class _Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        self.now += timedelta(seconds=1)
        return self.now


@dataclass(frozen=True)
class _Symbol:
    file: str
    qualified_name: str
    start_line: int
    end_line: int
    kind: str = "function"


def _requirements(text: str = SPEC):
    document = SpecificationImporter().import_text(
        text, name="spec.md", format="markdown"
    )
    return RequirementsExtractor().extract(document)


def _rid(requirements, explicit: str) -> str:
    return next(
        i.requirement_id for i in requirements.requirements if i.explicit_id == explicit
    )


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _service(store=None) -> TraceabilityService:
    return TraceabilityService(store or InMemoryTraceStore(), clock=_Clock())


def _row(matrix, requirement_id: str):
    return next(row for row in matrix.rows if row.requirement_id == requirement_id)


def _code(requirements) -> dict[str, str]:
    fr1, fr2 = _rid(requirements, "FR-1"), _rid(requirements, "FR-2")
    return {
        "app/ordini.py": f"# req: {fr1}\ndef crea():\n    return 1\n\n\ndef annulla():\n    # req: {fr2}\n    return 0\n",
        "tests/test_ordini.py": f"def test_crea():\n    # req: {fr1}\n    assert True\n",
    }


SYMBOLS = (
    _Symbol("app/ordini.py", "app.ordini", 1, 22, kind="module"),
    _Symbol("app/ordini.py", "crea", 2, 3),
    _Symbol("app/ordini.py", "annulla", 6, 8),
    _Symbol("app/ordini.py", "orfano", 20, 22),
    _Symbol("tests/test_ordini.py", "test_crea", 1, 3),
    _Symbol("tests/test_ordini.py", "test_senza_requisito", 9, 10),
)


def _hashes(texts: dict[str, str]) -> dict[str, str]:
    return {path: _sha(text) for path, text in texts.items()}


# ── annotazioni ─────────────────────────────────────────────────────────────────────


def test_annotations_become_declared_links_with_symbol_hash_and_time():
    requirements = _requirements()
    texts = _code(requirements)
    service = _service()
    links = service.scan_annotations(texts, symbols=SYMBOLS)

    found = {(link.requirement_id, link.target_kind, link.target_ref) for link in links}
    fr1, fr2 = _rid(requirements, "FR-1"), _rid(requirements, "FR-2")
    assert found == {
        (fr1, "symbol", "app/ordini.py::crea"),  # commento sopra la definizione
        (fr2, "symbol", "app/ordini.py::annulla"),
        (fr1, "test", "tests/test_ordini.py::test_crea"),
    }
    for link in links:
        assert link.provenance == "declared"
        assert link.source_sha256 == _sha(texts[link.source_path])
        assert link.recorded_at.tzinfo is UTC and link.recorded_at > START
        assert link.link_id == link_id_for(
            link.requirement_id,
            link.target_kind,
            link.target_ref,
            "declared",
            link.source_sha256,
        )
        assert link.link_id.startswith("LNK-") and len(link.link_id) == 16


def test_annotation_forms_comment_docstring_and_test_name():
    texts = {
        "a.py": "// req: REQ-0123456789, FR-7\n",
        "b.py": 'def f():\n    """Fa.\n\n    Requisito: REQ-aaaaaaaaaa\n    """\n',
        "tests/test_c.py": "def test_login_req_bbbbbbbbbb_ok():\n    pass\n",
    }
    scan = _service().scan(texts)
    assert sorted((link.requirement_id, link.target_kind) for link in scan.links) == [
        ("FR-7", "symbol"),
        ("REQ-0123456789", "symbol"),
        ("REQ-aaaaaaaaaa", "symbol"),
        ("REQ-bbbbbbbbbb", "test"),
    ]
    assert scan.problems == ()


def test_malformed_annotation_is_reported_and_prose_is_not_an_annotation():
    texts = {
        "a.py": "# req:\n# req: REQ-0123456789 pippo\n# req: non-un-id\n",
        "b.py": '"""Requisiti: deve girare su Linux."""\nx = 1  # richiede Python\n',
    }
    scan = _service().scan(texts)

    assert [(p.path, p.line, p.kind) for p in scan.problems] == [
        ("a.py", 1, "malformed_annotation"),
        ("a.py", 2, "malformed_annotation"),
        ("a.py", 3, "malformed_annotation"),
    ]
    # la riga 2 è malformata ma l'identificativo valido non va perso
    assert [link.requirement_id for link in scan.links] == ["REQ-0123456789"]


def test_scan_does_not_execute_or_import_the_code(tmp_path):
    marker = tmp_path / "eseguito"
    texts = {
        "evil.py": f"# req: REQ-0123456789\nopen({str(marker)!r}, 'w').write('x')\n"
        "raise SystemExit(3)\n"
    }
    assert len(_service().scan(texts).links) == 1
    assert not marker.exists()


def test_annotation_outside_every_function_belongs_to_the_module():
    texts = {"app/ordini.py": "x = 1\n" * 11 + "# req: REQ-0123456789\ny = 2\n"}
    scan = _service().scan(texts, symbols=SYMBOLS)
    assert [link.target_ref for link in scan.links] == ["app/ordini.py::app.ordini"]
    bare = _service().scan(texts)
    assert [link.target_ref for link in bare.links] == ["app/ordini.py"]


def test_same_scan_twice_adds_nothing():
    requirements = _requirements()
    texts = _code(requirements)
    store = InMemoryTraceStore()
    service = _service(store)
    first = service.scan_annotations(texts, symbols=SYMBOLS)
    count = len(store.links())
    second = service.scan_annotations(texts, symbols=SYMBOLS)

    assert count == 3 and len(store.links()) == 3
    assert [link.link_id for link in first] == [link.link_id for link in second]


# ── stato per requisito ─────────────────────────────────────────────────────────────


def test_status_of_each_requirement_is_computed_and_explained():
    requirements = _requirements()
    texts = _code(requirements)
    service = _service()
    service.scan_annotations(texts, symbols=SYMBOLS)
    matrix = service.matrix(requirements, sources=_hashes(texts), symbols=SYMBOLS)

    states = {row.explicit_id: row.status for row in matrix.rows}
    assert states == {
        "FR-1": CoverageStatus.TESTED,
        "FR-2": CoverageStatus.DECLARED,
        "FR-3": CoverageStatus.UNTRACED,
        "AC-1": CoverageStatus.UNTRACED,
        "AC-2": CoverageStatus.UNTRACED,
    }
    assert all(row.explanation for row in matrix.rows)
    assert matrix.complete is True and matrix.warnings == ()
    assert [row.requirement_id for row in matrix.rows] == sorted(
        row.requirement_id for row in matrix.rows
    )


def test_inferred_links_alone_never_go_beyond_inferred_only():
    requirements = _requirements()
    fr3 = _rid(requirements, "FR-3")
    texts = {"tests/test_mail.py": f"def test_invio():\n    # req: {fr3}\n    pass\n"}
    symbols = (_Symbol("tests/test_mail.py", "test_invio", 1, 3),)
    service = _service()
    service.scan_annotations(texts, symbols=symbols)
    hashes = {**_hashes(texts), "app/mail.py": "h1"}
    created = service.infer_from_graph(
        [("tests/test_mail.py::test_invio", "app/mail.py::invia")], hashes
    )
    assert [(link.provenance, link.target_ref) for link in created] == [
        ("inferred", "app/mail.py::invia")
    ]
    # tolto il collegamento dichiarato, resta solo quello dedotto
    declared = next(
        link for link in service.effective() if link.provenance == "declared"
    )
    service.revoke(declared.link_id)
    matrix = service.matrix(requirements, sources=hashes, symbols=symbols)
    row = _row(matrix, fr3)

    assert row.status is CoverageStatus.INFERRED_ONLY
    assert (row.count("declared"), row.count("inferred"), row.count("verified")) == (
        0,
        1,
        0,
    )
    assert (
        service.promote_with_evidence(
            fr3, "app/mail.py::invia", passed=True, source_sha256="h1"
        )
        is None
    )
    assert (
        service.infer_from_graph(
            [("tests/test_mail.py::test_invio", "app/mail.py::invia")], hashes
        )
        == ()
    )


def test_verified_needs_a_passed_test_a_declared_link_and_the_same_hash():
    requirements = _requirements()
    texts = _code(requirements)
    fr1, fr2 = _rid(requirements, "FR-1"), _rid(requirements, "FR-2")
    test_ref = "tests/test_ordini.py::test_crea"
    digest = _sha(texts["tests/test_ordini.py"])
    service = _service()
    service.scan_annotations(texts, symbols=SYMBOLS)

    assert (
        service.promote_with_evidence(fr1, test_ref, passed=False, source_sha256=digest)
        is None
    )
    assert (
        service.promote_with_evidence(fr1, test_ref, passed=True, source_sha256="altro")
        is None
    )
    assert (
        service.promote_with_evidence(fr2, test_ref, passed=True, source_sha256=digest)
        is None
    )
    assert (
        service.promote_with_evidence(
            fr1, "tests/x.py::t", passed=True, source_sha256=digest
        )
        is None
    )
    assert all(link.provenance == "declared" for link in service.effective())

    verified = service.promote_with_evidence(
        fr1, test_ref, passed=True, source_sha256=digest
    )
    assert verified is not None
    assert (verified.provenance, verified.target_kind) == ("verified", "evidence")
    matrix = service.matrix(requirements, sources=_hashes(texts), symbols=SYMBOLS)
    assert _row(matrix, fr1).status is CoverageStatus.VERIFIED
    assert _row(matrix, fr2).status is CoverageStatus.DECLARED


def test_a_passed_test_that_is_only_inferred_does_not_verify():
    requirements = _requirements()
    fr3 = _rid(requirements, "FR-3")
    service = _service()
    service.record(
        TraceLink(
            link_id=link_id_for(fr3, "test", "tests/t.py::t", "inferred", "h"),
            requirement_id=fr3,
            target_kind="test",
            target_ref="tests/t.py::t",
            provenance="inferred",
            source_sha256="h",
            recorded_at=START,
            source_path="tests/t.py",
        )
    )
    assert (
        service.promote_with_evidence(
            fr3, "tests/t.py::t", passed=True, source_sha256="h"
        )
        is None
    )
    matrix = service.matrix(requirements, sources={"tests/t.py": "h"}, symbols=())
    assert _row(matrix, fr3).status is CoverageStatus.INFERRED_ONLY


def test_verified_cannot_be_recorded_by_hand():
    service = _service()
    link = TraceLink(
        link_id="LNK-x",
        requirement_id="REQ-0123456789",
        target_kind="evidence",
        target_ref="tests/t.py::t",
        provenance="verified",
        source_sha256="h",
        recorded_at=START,
    )
    with pytest.raises(TraceabilityError) as caught:
        service.record(link)
    assert caught.value.reason_code == "verified_requires_evidence"
    assert service.effective() == ()
    service.record(replace(link, provenance="inferred", target_kind="symbol"))
    assert len(service.effective()) == 1


def test_full_cycle_declared_tested_verified_then_stale_when_the_source_changes():
    requirements = _requirements()
    texts = _code(requirements)
    fr1 = _rid(requirements, "FR-1")
    store = InMemoryTraceStore()
    service = _service(store)
    service.scan_annotations(texts, symbols=SYMBOLS)
    service.promote_with_evidence(
        fr1,
        "tests/test_ordini.py::test_crea",
        passed=True,
        source_sha256=_sha(texts["tests/test_ordini.py"]),
    )
    assert (
        _row(
            service.matrix(requirements, sources=_hashes(texts), symbols=SYMBOLS), fr1
        ).status
        is CoverageStatus.VERIFIED
    )

    changed = {path: text + "\n# ritocco\n" for path, text in texts.items()}
    before = len(store.links())
    matrix = service.matrix(requirements, sources=_hashes(changed), symbols=SYMBOLS)
    row = _row(matrix, fr1)

    assert row.status is CoverageStatus.STALE
    assert len(row.stale_link_ids) == len(row.links) == 3
    assert len(store.links()) == before  # obsoleti, non cancellati
    stale = service.report(matrix).stale_link_ids
    assert (
        set(row.stale_link_ids) < set(stale) and len(stale) == 4
    )  # più quello di FR-2

    # una nuova scansione dichiara di nuovo: lo stato torna «tested», non «verified»
    service.scan_annotations(changed, symbols=SYMBOLS)
    again = _row(
        service.matrix(requirements, sources=_hashes(changed), symbols=SYMBOLS), fr1
    )
    assert again.status is CoverageStatus.TESTED
    assert len(again.stale_link_ids) == 3 and len(again.links) == 5


def test_a_link_whose_file_disappeared_is_stale():
    requirements = _requirements()
    texts = _code(requirements)
    service = _service()
    service.scan_annotations(texts, symbols=SYMBOLS)
    matrix = service.matrix(requirements, sources={}, symbols=SYMBOLS)
    assert _row(matrix, _rid(requirements, "FR-2")).status is CoverageStatus.STALE


def test_missing_symbols_or_sources_give_unknown_not_untraced():
    requirements = _requirements()
    texts = _code(requirements)
    fr3 = _rid(requirements, "FR-3")
    service = _service()
    service.scan_annotations(texts, symbols=SYMBOLS)

    blind = service.matrix(requirements)
    assert blind.complete is False
    assert blind.warnings == ("sources_missing", "symbols_missing")
    assert _row(blind, fr3).status is CoverageStatus.UNKNOWN
    assert service.report(blind).complete is False
    assert service.report(blind).untraced == ()

    no_symbols = service.matrix(requirements, sources=_hashes(texts))
    assert no_symbols.warnings == ("symbols_missing",)
    assert _row(no_symbols, fr3).status is CoverageStatus.UNKNOWN

    full = service.matrix(requirements, sources=_hashes(texts), symbols=SYMBOLS)
    assert _row(full, fr3).status is CoverageStatus.UNTRACED


def test_incomplete_requirements_make_the_matrix_incomplete():
    requirements = replace(_requirements(), complete=False)
    matrix = _service().matrix(requirements, sources={}, symbols=())
    assert matrix.complete is False
    assert matrix.warnings == ("requirements_incomplete",)


# ── rinvii e lacune ─────────────────────────────────────────────────────────────────


def test_reference_to_a_missing_requirement_is_dangling_and_creates_nothing():
    requirements = _requirements()
    service = _service()
    texts = {"a.py": "# req: REQ-ffffffffff\n# req: FR-2\n# req: FR-99\n"}
    service.scan_annotations(texts)
    matrix = service.matrix(requirements, sources=_hashes(texts), symbols=())

    assert sorted(link.requirement_id for link in matrix.dangling_references) == [
        "FR-99",
        "REQ-ffffffffff",
    ]
    assert len(matrix.rows) == len(requirements.requirements)
    assert service.report(matrix).dangling_references == ("FR-99", "REQ-ffffffffff")
    # l'innocente: FR-2 è dichiarato da un solo requisito e viene risolto
    assert _row(matrix, _rid(requirements, "FR-2")).status is CoverageStatus.DECLARED


def test_explicit_identifier_declared_twice_is_ambiguous_not_guessed():
    text = (
        SPEC
        + "\n## Resi\n\n- FR-1: il sistema deve accettare un reso entro 14 giorni\n"
    )
    requirements = _requirements(text)
    service = _service()
    texts = {"a.py": "# req: FR-1\n"}
    service.scan_annotations(texts)
    matrix = service.matrix(requirements, sources=_hashes(texts), symbols=())

    assert [link.requirement_id for link in matrix.ambiguous_references] == ["FR-1"]
    assert all(row.links == () for row in matrix.rows)


def test_code_and_tests_without_a_requirement_are_listed():
    requirements = _requirements()
    texts = _code(requirements)
    service = _service()
    service.scan_annotations(texts, symbols=SYMBOLS)
    matrix = service.matrix(requirements, sources=_hashes(texts), symbols=SYMBOLS)
    report = service.report(matrix)

    assert matrix.unlinked_symbols == ("app/ordini.py::orfano",)
    assert matrix.unlinked_tests == ("tests/test_ordini.py::test_senza_requisito",)
    assert (report.unlinked_symbols, report.unlinked_tests) == (1, 1)
    assert report.untraced == tuple(
        sorted(_rid(requirements, name) for name in ("FR-3", "AC-1", "AC-2"))
    )
    assert report.without_tests == (_rid(requirements, "FR-2"),)


def test_coverage_numbers_keep_declared_inferred_and_verified_apart():
    requirements = _requirements()
    texts = _code(requirements)
    fr1 = _rid(requirements, "FR-1")
    service = _service()
    service.scan_annotations(texts, symbols=SYMBOLS)
    hashes = {**_hashes(texts), "app/carrello.py": "h"}
    service.infer_from_graph(
        [("tests/test_ordini.py::test_crea", "app/carrello.py::totale")], hashes
    )
    service.promote_with_evidence(
        fr1,
        "tests/test_ordini.py::test_crea",
        passed=True,
        source_sha256=hashes["tests/test_ordini.py"],
    )
    report = service.report(
        service.matrix(requirements, sources=hashes, symbols=SYMBOLS)
    )

    assert (report.declared, report.inferred, report.verified) == (2, 1, 1)
    assert dict(report.by_status) == {"declared": 1, "untraced": 3, "verified": 1}
    dumped = report.to_json()
    assert dumped["coverage"] == {"declared": 2, "inferred": 1, "verified": 1}
    assert "covered" not in dumped and "total" not in dumped["coverage"]


# ── criteri di accettazione per singolo requisito ───────────────────────────────────


def test_acceptance_criteria_are_linked_to_the_single_requirement():
    requirements = _requirements()
    fr1, fr2, fr3 = (_rid(requirements, name) for name in ("FR-1", "FR-2", "FR-3"))
    ac1, ac2 = _rid(requirements, "AC-1"), _rid(requirements, "AC-2")
    service = _service()
    matrix = service.matrix(requirements, sources={}, symbols=())
    report = service.report(matrix)

    assert _row(matrix, fr1).criteria == ((ac1, "declared"),)  # AC-1 nomina FR-1
    assert _row(matrix, fr2).criteria == ((ac2, "inferred"),)  # parole in comune
    assert _row(matrix, fr3).criteria == ()
    assert _row(matrix, ac1).criteria == ()
    assert report.without_criteria == (fr3,)
    assert report.criteria_inferred_only == (fr2,)


def test_criteria_of_another_document_are_not_linked(tmp_path):
    from monthasdevmind.specs.importer import ImportOptions

    (tmp_path / "a.md").write_text(
        "# A\n\n## Requisiti\n\n- FR-1: il sistema deve annullare un ordine non spedito\n",
        encoding="utf-8",
    )
    (tmp_path / "b.md").write_text(
        "# B\n\n## Criteri di accettazione\n\n"
        "- AC-1: dato un ordine non spedito, quando si annulla, allora torna il credito\n",
        encoding="utf-8",
    )
    documents = SpecificationImporter(ImportOptions()).import_path(tmp_path)
    requirements = RequirementsExtractor().extract(documents)
    matrix = _service().matrix(requirements, sources={}, symbols=())
    assert all(row.criteria == () for row in matrix.rows)


# ── piano ───────────────────────────────────────────────────────────────────────────


def test_matrix_shows_feature_and_components_from_the_plan_without_changing_status():
    requirements = _requirements()
    validation = RequirementsValidator().validate(requirements)
    proposal = ArchitectureDesigner().design(requirements, validation)
    plan = FeaturePlanner().plan(requirements, validation, proposal)
    service = _service()
    with_plan = service.matrix(requirements, plan, sources={}, symbols=())
    without = service.matrix(requirements, sources={}, symbols=())

    row = _row(with_plan, _rid(requirements, "FR-1"))
    assert (row.feature_key, row.component_ids) == ("ordini", ("ordini",))
    assert row.status is CoverageStatus.UNTRACED  # pianificato non vuol dire realizzato
    assert [r.status for r in with_plan.rows] == [r.status for r in without.rows]
    assert _row(without, _rid(requirements, "FR-1")).feature_key is None


# ── interrogazioni ed esportazioni ──────────────────────────────────────────────────


def test_queries_are_deterministic():
    requirements = _requirements()
    texts = _code(requirements)
    fr1 = _rid(requirements, "FR-1")
    first, second = _service(), _service()
    for service in (first, second):
        service.scan_annotations(texts, symbols=SYMBOLS)
    one = first.matrix(requirements, sources=_hashes(texts), symbols=SYMBOLS)
    two = second.matrix(requirements, sources=_hashes(texts), symbols=SYMBOLS)

    assert json.dumps(one.to_json()) == json.dumps(two.to_json())
    assert first.export_csv(one) == second.export_csv(two)
    assert first.export_markdown(one) == second.export_markdown(two)
    assert [link.target_ref for link in one.for_requirement(fr1)] == [
        "app/ordini.py::crea",
        "tests/test_ordini.py::test_crea",
    ]
    assert one.for_requirement("FR-1") == one.for_requirement(fr1)
    assert one.for_requirement("REQ-inesistente") == ()
    assert one.for_symbol("app/ordini.py::crea") == (fr1,)
    assert one.gaps() == tuple(
        sorted(_rid(requirements, name) for name in ("FR-3", "AC-1", "AC-2"))
    )


@pytest.mark.parametrize("start", ["=", "+", "-", "@", "\t", "\r"])
def test_cells_that_look_like_formulas_are_neutralized(start):
    assert neutralize_cell(f"{start}HYPERLINK(1)") == f"'{start}HYPERLINK(1)"


def test_csv_export_cannot_carry_a_formula():
    assert neutralize_cell("FR-1") == "FR-1"
    assert neutralize_cell("") == ""
    requirements = _requirements()
    service = _service()
    fr1 = _rid(requirements, "FR-1")
    service.record(
        TraceLink(
            link_id="LNK-formula",
            requirement_id=fr1,
            target_kind="symbol",
            target_ref='=HYPERLINK("http://x.example","clicca")',
            provenance="declared",
            source_sha256="h",
            recorded_at=START,
            source_path="a.py",
        )
    )
    matrix = service.matrix(requirements, sources={"a.py": "h"}, symbols=())
    rows = list(csv.reader(io.StringIO(service.export_csv(matrix))))

    assert rows[0][:4] == ["requirement_id", "explicit_id", "kind", "status"]
    assert len(rows) == len(requirements.requirements) + 1
    cells = [cell for row in rows[1:] for cell in row]
    assert '\'=HYPERLINK("http://x.example","clicca")' in cells
    assert not [cell for cell in cells if cell.startswith(("=", "+", "-", "@"))]


def test_markdown_export_has_one_row_per_requirement():
    requirements = _requirements()
    service = _service()
    markdown = service.export_markdown(
        service.matrix(requirements, sources={}, symbols=())
    )
    table = [
        line
        for line in markdown.splitlines()
        if line.startswith("| ") and "REQ-" in line
    ]
    assert len(table) == len(requirements.requirements)
    assert "- Completa: sì" in markdown


# ── deposito ────────────────────────────────────────────────────────────────────────


def test_revocation_is_a_new_record_and_history_is_kept():
    requirements = _requirements()
    texts = _code(requirements)
    store = InMemoryTraceStore()
    service = _service(store)
    service.scan_annotations(texts, symbols=SYMBOLS)
    target = service.effective()[0]
    revoked = service.revoke(target.link_id)

    assert revoked.revoked is True and revoked.recorded_at > target.recorded_at
    assert len(store.links()) == 4
    assert store.links()[0].revoked is False  # il record originale è intatto
    assert target.link_id not in [link.link_id for link in service.effective()]
    with pytest.raises(TraceabilityError) as caught:
        service.revoke(target.link_id)
    assert caught.value.reason_code == "unknown_link"
    # una nuova scansione lo dichiara di nuovo, con un altro record
    service.scan_annotations(texts, symbols=SYMBOLS)
    assert len(store.links()) == 5
    assert target.link_id in [link.link_id for link in service.effective()]


@pytest.mark.parametrize(
    "changes",
    [
        {"target_kind": "castello"},
        {"provenance": "sicuro"},
        {"requirement_id": ""},
        {"target_ref": ""},
        {"target_ref": "/etc/passwd"},
        {"source_path": "/home/x/a.py"},
        {"source_path": "C:\\Users\\x\\a.py"},
        {"target_ref": "\\\\server\\share\\a.py"},
        {"recorded_at": datetime(2026, 12, 23, 10, 0)},
    ],
)
def test_invalid_links_are_rejected(changes):
    valid = {
        "link_id": "LNK-x",
        "requirement_id": "REQ-0123456789",
        "target_kind": "symbol",
        "target_ref": "a.py::f",
        "provenance": "declared",
        "source_sha256": "h",
        "recorded_at": START,
    }
    TraceLink(**valid)
    with pytest.raises(TraceabilityError) as caught:
        TraceLink(**{**valid, **changes})
    assert caught.value.reason_code == "invalid_link"


def test_failing_store_is_an_explicit_error_never_a_partial_matrix():
    class _Broken:
        def append(self, link):
            raise OSError("disco pieno")

        def links(self):
            raise OSError("disco pieno")

    service = TraceabilityService(_Broken(), clock=_Clock())
    with pytest.raises(TraceabilityError) as caught:
        service.matrix(_requirements(), sources={}, symbols=())
    assert caught.value.reason_code == "store_unavailable"
    with pytest.raises(TraceabilityError):
        service.scan_annotations({"a.py": "# req: REQ-0123456789\n"})


def test_sqlite_store_persists_is_private_and_append_only(tmp_path):
    path = tmp_path / "state" / "trace.sqlite3"
    requirements = _requirements()
    texts = _code(requirements)
    service = _service(SqliteTraceStore(path))
    service.scan_annotations(texts, symbols=SYMBOLS)
    service.revoke(service.effective()[0].link_id)

    reopened = SqliteTraceStore(path)
    links = reopened.links()
    assert len(links) == 4 and links[-1].revoked is True
    assert links[0].recorded_at.tzinfo is not None
    assert len(TraceabilityService(reopened, clock=_Clock()).effective()) == 2
    if os.name == "posix":
        assert is_private(path)
    with sqlite3.connect(path) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        for statement in (
            "UPDATE trace_links SET revoked = 0",
            "DELETE FROM trace_links",
        ):
            with pytest.raises(sqlite3.DatabaseError, match="append_only"):
                conn.execute(statement)
        assert conn.execute("SELECT COUNT(*) FROM trace_links").fetchone()[0] == 4
    conn.close()


def test_sqlite_store_refuses_a_newer_schema_and_an_unusable_path(tmp_path):
    path = tmp_path / "trace.sqlite3"
    SqliteTraceStore(path)
    with sqlite3.connect(path) as conn:
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
    conn.close()
    with pytest.raises(TraceabilityError) as caught:
        SqliteTraceStore(path)
    assert caught.value.reason_code == "unsupported_schema_version"

    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    with pytest.raises(TraceabilityError) as caught:
        SqliteTraceStore(blocker / "trace.sqlite3")
    assert caught.value.reason_code == "store_unavailable"


def test_log_has_counts_and_no_source_content(caplog):
    requirements = _requirements()
    texts = {"a.py": f"# req: {_rid(requirements, 'FR-1')}\nsegreto = '{SENTINEL}'\n"}
    service = _service()
    with caplog.at_level(logging.DEBUG):
        service.scan_annotations(texts)
        service.report(service.matrix(requirements, sources=_hashes(texts), symbols=()))
    scan = next(r for r in caplog.records if r.getMessage() == "trace_scan")
    assert (scan.fields["links"], scan.fields["added"]) == (1, 1)
    assert SENTINEL not in " ".join(str(vars(record)) for record in caplog.records)


def test_similarity_option_is_validated():
    with pytest.raises(TraceabilityError):
        TraceabilityService(InMemoryTraceStore(), criterion_similarity=0)
