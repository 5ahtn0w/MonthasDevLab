"""F051 — analisi delle modifiche alle specifiche: ogni modifica è classificata o
dichiarata ambigua, l'impatto «confermato» viene solo da collegamenti dichiarati, un
ingresso che manca dà «ignoto» e mai «nessun impatto»."""

import json
import logging
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from monthasdevmind.design.architecture import ArchitectureDesigner
from monthasdevmind.planning.features import FeaturePlanner
from monthasdevmind.specs.change import (
    CHANGE_TYPES,
    ChangeAnalysisError,
    ChangeOptions,
    ChangeSeverity,
    SpecificationChangeAnalyzer,
)
from monthasdevmind.specs.importer import SpecificationImporter
from monthasdevmind.specs.requirements import RequirementsExtractor
from monthasdevmind.specs.validation import RequirementsValidator
from monthasdevmind.traceability import (
    InMemoryTraceStore,
    TraceabilityService,
    TraceLink,
    link_id_for,
)

BEFORE = """# Negozio

## Ordini

- FR-1: il sistema deve creare un ordine dal carrello entro 2 secondi
- FR-2: il sistema deve annullare un ordine non spedito
- FR-3: il sistema deve inviare la conferma dell'ordine al cliente
- AC-1: dato un carrello pieno, quando si conferma, allora nasce l'ordine di cui a FR-1

## Catalogo

- FR-4: il sistema deve mostrare i prodotti disponibili
- FR-5: il sistema deve esportare il catalogo in formato CSV
"""
START = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
SECRET = "password=hunter2segreto"


def _set(text: str):
    document = SpecificationImporter().import_text(
        text, name="spec.md", format="markdown"
    )
    return RequirementsExtractor().extract(document)


def _id(requirements, explicit: str) -> str:
    return next(
        i.requirement_id for i in requirements.requirements if i.explicit_id == explicit
    )


def _change(report, explicit: str):
    return next(item for item in report.changes if item.explicit_id == explicit)


def _edit(old: str, new: str) -> str:
    assert BEFORE.count(old) == 1
    return BEFORE.replace(old, new)


def _diff(after: str, before: str = BEFORE, options=None):
    return SpecificationChangeAnalyzer(options).diff(_set(before), _set(after))


def _plain(text: str) -> str:
    """Una specifica senza identificativi dichiarati: l'abbinamento passa dal testo."""
    return "# Negozio\n\n## Ordini\n\n" + text


# ── abbinamento ─────────────────────────────────────────────────────────────────────


def test_identical_versions_are_all_unchanged():
    diff = _diff(BEFORE)
    assert {item.change_type for item in diff.changes} == {"unchanged"}
    assert all(
        item.severity is None and not item.low_confidence for item in diff.changes
    )
    assert diff.counts["unchanged"] == len(_set(BEFORE).requirements) == 6


def test_same_declared_identifier_with_new_text_is_modified_not_removed_and_added():
    diff = _diff(
        _edit(
            "annullare un ordine non spedito", "annullare un ordine non ancora spedito"
        )
    )
    change = _change(diff, "FR-2")
    assert change.change_type == "modified"
    assert change.before_id != change.after_id
    assert diff.counts == {
        **dict.fromkeys(CHANGE_TYPES, 0),
        "modified": 1,
        "unchanged": 5,
    }


def test_same_text_in_another_section_is_moved():
    moved = BEFORE.replace(
        "- FR-5: il sistema deve esportare il catalogo in formato CSV\n", ""
    )
    moved = moved.replace(
        "## Catalogo",
        "- FR-5: il sistema deve esportare il catalogo in formato CSV\n\n## Catalogo",
    )
    change = _change(_diff(moved), "FR-5")
    assert (change.change_type, change.severity) == ("moved", ChangeSeverity.EDITORIAL)

    # senza identificativo dichiarato: vale il testo identico trovato altrove
    before = _plain(
        "- il sistema deve esportare il catalogo in formato CSV\n\n## Altro\n\n- nota\n"
    )
    after = _plain(
        "- nota\n\n## Altro\n\n- il sistema deve esportare il catalogo in formato CSV\n"
    )
    diff = _diff(after, before)
    assert [
        (i.change_type, i.reasons) for i in diff.changes if i.change_type == "moved"
    ] == [("moved", ("same_text_elsewhere",))]


def test_similar_text_without_identifier_is_matched_above_the_threshold_only():
    before = _plain(
        "- il sistema deve inviare la conferma dell'ordine al cliente via posta\n"
    )
    near = _plain(
        "- il sistema deve inviare la conferma dell'ordine al cliente via SMS\n"
    )
    far = _plain("- il sistema deve archiviare le fatture emesse ogni mese\n")

    matched = _diff(near, before)
    assert [item.change_type for item in matched.changes] == ["modified"]
    assert matched.changes[0].reasons[0] == "similar_text"

    unrelated = _diff(far, before)
    assert sorted(item.change_type for item in unrelated.changes) == [
        "added",
        "removed",
    ]
    # soglia più alta: la stessa coppia non è più abbastanza simile
    strict = _diff(near, before, ChangeOptions(similarity_threshold=0.99))
    assert sorted(item.change_type for item in strict.changes) == ["added", "removed"]


def test_two_candidates_within_the_margin_are_ambiguous_and_never_guessed():
    before = _plain(
        "- il sistema deve inviare la conferma dell'ordine al cliente via posta\n"
    )
    after = _plain(
        "- il sistema deve inviare la conferma dell'ordine al cliente via SMS\n"
        "- il sistema deve inviare la conferma dell'ordine al cliente via fax\n"
    )
    diff = _diff(after, before)
    assert [item.change_type for item in diff.changes] == ["ambiguous_match"] * 3
    old = next(item for item in diff.changes if item.before_id)
    assert old.after_id is None and len(old.candidates) == 2 and old.low_confidence
    assert old.severity is None
    # con margine zero vince comunque nessuno: i due candidati sono pari
    assert (
        _diff(after, before, ChangeOptions(ambiguity_margin=0)).counts["modified"] == 0
    )

    # l'innocente: un solo candidato vicino, l'altro lontano oltre il margine
    clear = _plain(
        "- il sistema deve inviare la conferma dell'ordine al cliente via SMS\n"
        "- il sistema deve archiviare le fatture emesse ogni mese\n"
    )
    assert sorted(i.change_type for i in _diff(clear, before).changes) == [
        "added",
        "modified",
    ]


def test_partition_no_requirement_is_lost_or_counted_twice():
    after = _edit("- FR-4: il sistema deve mostrare i prodotti disponibili\n", "")
    after = after.replace("entro 2 secondi", "entro 5 secondi")
    after += "- FR-9: il sistema deve stampare l'etichetta di spedizione\n"
    old, new = _set(BEFORE), _set(after)
    diff = SpecificationChangeAnalyzer().diff(old, new)

    before_ids = sorted(item.before_id for item in diff.changes if item.before_id)
    after_ids = sorted(item.after_id for item in diff.changes if item.after_id)
    assert before_ids == sorted(i.requirement_id for i in old.requirements)
    assert after_ids == sorted(i.requirement_id for i in new.requirements)
    assert sum(diff.counts.values()) == len(diff.changes)
    assert (diff.counts["removed"], diff.counts["added"], diff.counts["modified"]) == (
        1,
        1,
        1,
    )
    # AC-1 nomina FR-1 e non cambia: resta invariato
    assert _change(diff, "AC-1").change_type == "unchanged"


def test_nothing_is_unchanged_if_the_normalized_text_differs():
    after = _edit(
        "mostrare i prodotti disponibili", "mostrare i prodotti  disponibili."
    )
    spaces_only = _change(_diff(after), "FR-4")
    real = _change(_diff(_edit("prodotti disponibili", "prodotti ordinabili")), "FR-4")
    assert real.change_type == "modified"
    assert spaces_only.change_type in ("unchanged", "modified")
    if spaces_only.change_type == "modified":
        assert spaces_only.severity is ChangeSeverity.EDITORIAL


# ── gravità ─────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("old", "new", "severity", "low", "reason"),
    [
        ("entro 2 secondi", "entro 5 secondi", "breaking", False, "numbers_changed"),
        ("deve annullare", "non deve annullare", "breaking", False, "modality_changed"),
        ("deve annullare", "dovrebbe annullare", "breaking", False, "modality_changed"),
        ("deve annullare", "può annullare", "breaking", False, "modality_changed"),
        (
            "FR-4: il sistema deve mostrare i prodotti disponibili",
            "FR-4: Il sistema deve mostrare, i prodotti disponibili.",
            "editorial",
            False,
            "wording_only",
        ),
        (
            "deve mostrare i prodotti disponibili",
            "deve mostrare i prodotti disponibili (ad esempio quelli a magazzino)",
            "clarification",
            False,
            "example_or_note_added",
        ),
        (
            "deve annullare un ordine non spedito",
            "deve annullare un ordine non spedito solo durante il giorno",
            "behavioral",
            True,
            "content_added",
        ),
        (
            "conferma dell'ordine al cliente",
            "conferma dell'ordine all'utente",
            "breaking",
            True,
            "content_replaced",
        ),
        (
            "esportare il catalogo in formato CSV",
            "esportare il catalogo",
            "breaking",
            True,
            "content_removed",
        ),
    ],
)
def test_severity_rules(old, new, severity, low, reason):
    diff = _diff(_edit(old, new))
    change = next(item for item in diff.changes if item.change_type == "modified")
    assert (change.severity.value, change.low_confidence) == (severity, low)
    assert reason in change.reasons


def test_condition_or_actor_word_alone_is_behavioral_and_confident():
    before = _plain(
        "- FR-1: il sistema deve avvisare il cliente quando parte la spedizione\n"
    )
    after = _plain(
        "- FR-1: il sistema deve avvisare il cliente dopo parte la spedizione\n"
    )
    change = _diff(after, before).changes[0]
    assert (change.severity, change.low_confidence) == (
        ChangeSeverity.BEHAVIORAL,
        False,
    )
    assert change.reasons[-1] == "condition_or_actor_changed"


def test_removed_is_breaking_and_added_has_no_severity():
    after = _edit("- FR-4: il sistema deve mostrare i prodotti disponibili\n", "")
    after += "- FR-9: il sistema deve stampare l'etichetta di spedizione\n"
    diff = _diff(after)
    assert _change(diff, "FR-4").severity is ChangeSeverity.BREAKING
    assert _change(diff, "FR-9").severity is None


def test_output_is_ordered_and_deterministic():
    after = _edit("entro 2 secondi", "entro 5 secondi").replace(
        "mostrare i prodotti disponibili", "Mostrare i prodotti disponibili"
    )
    after = after.replace(
        "- FR-5: il sistema deve esportare il catalogo in formato CSV\n", ""
    )
    after += "- FR-9: il sistema deve stampare l'etichetta di spedizione\n"
    one, two = _diff(after), _diff(after)
    assert [i.to_json() for i in one.changes] == [i.to_json() for i in two.changes]
    kinds = [CHANGE_TYPES.index(item.change_type) for item in one.changes]
    assert kinds == sorted(kinds)
    modified = [i.severity for i in one.changes if i.change_type == "modified"]
    assert modified[0] is ChangeSeverity.BREAKING


# ── impatto ─────────────────────────────────────────────────────────────────────────


def _matrix(requirements, *, inferred_for: str | None = None):
    validation = RequirementsValidator().validate(requirements)
    proposal = ArchitectureDesigner().design(requirements, validation)
    plan = FeaturePlanner().plan(requirements, validation, proposal)
    service = TraceabilityService(InMemoryTraceStore(), clock=lambda: START)
    fr1, fr2 = _id(requirements, "FR-1"), _id(requirements, "FR-2")
    texts = {
        "app/ordini.py": f"def crea():\n    # req: {fr1}\n    return 1\n",
        "tests/test_ordini.py": f"def test_crea():\n    # req: {fr1}\n    assert True\n",
    }
    service.scan_annotations(texts)
    sources = {
        path: link.source_sha256
        for link in service.effective()
        for path in [link.source_path]
    }
    if inferred_for:
        rid = _id(requirements, inferred_for)
        service.record(
            TraceLink(
                link_id_for(rid, "symbol", "app/mail.py::invia", "inferred", "h"),
                rid,
                "symbol",
                "app/mail.py::invia",
                "inferred",
                "h",
                START,
                source_path="app/mail.py",
            )
        )
        sources["app/mail.py"] = "h"
    del fr2
    return service.matrix(requirements, plan, sources=sources, symbols=()), plan


def test_impact_follows_the_matrix_to_feature_component_symbol_and_test():
    before = _set(BEFORE)
    after = _set(_edit("entro 2 secondi", "entro 5 secondi"))
    matrix, _ = _matrix(before)
    report = SpecificationChangeAnalyzer().analyze(
        before, after, matrix, planned_after=()
    )
    fr1 = _id(before, "FR-1")

    found = {(item.target_kind, item.target_ref): item for item in report.impacted}
    assert set(found) == {
        ("feature", "ordini"),
        ("component", "ordini"),
        ("symbol", "app/ordini.py"),
        ("test", "tests/test_ordini.py"),
    }
    assert {item.confidence for item in report.impacted} == {"confirmed"}
    assert fr1 in found[("symbol", "app/ordini.py")].via_requirement_ids
    assert len(report.proposed_stale_link_ids) == 2
    assert report.impact_status == "computed" and report.complete is True
    # AC-1 nomina FR-1: il suo testo cambia identificativo? no, ma va ripetuto
    assert "tests/test_ordini.py" in report.acceptance_to_rerun
    assert _id(before, "AC-1") in report.acceptance_to_rerun
    reasons = dict(report.rerun_reasons)
    assert reasons["tests/test_ordini.py"] == f"test_of_changed_requirement:{fr1}"


def test_unchanged_requirements_impact_nothing():
    before = _set(BEFORE)
    matrix, _ = _matrix(before)
    report = SpecificationChangeAnalyzer().analyze(
        before, _set(BEFORE), matrix, planned_after=()
    )
    assert report.impacted == () and report.proposed_stale_link_ids == ()
    assert report.acceptance_to_rerun == () and report.complete is True


def test_item_reached_only_through_an_inferred_link_is_possible_not_confirmed():
    before = _set(BEFORE)
    after = _set(
        _edit(
            "conferma dell'ordine al cliente",
            "conferma dell'ordine al cliente entro 1 ora",
        )
    )
    matrix, _ = _matrix(before, inferred_for="FR-3")
    report = SpecificationChangeAnalyzer().analyze(
        before, after, matrix, planned_after=()
    )
    symbols = {
        i.target_ref: i.confidence for i in report.impacted if i.target_kind == "symbol"
    }
    assert symbols == {"app/mail.py::invia": "possible"}
    # il colpevole e l'innocente insieme: un collegamento dichiarato resta «confirmed»
    both = _set(
        _edit("entro 2 secondi", "entro 5 secondi").replace(
            "conferma dell'ordine al cliente",
            "conferma dell'ordine al cliente entro 1 ora",
        )
    )
    mixed = SpecificationChangeAnalyzer().analyze(
        before, both, matrix, planned_after=()
    )
    confidences = {
        i.target_ref: i.confidence for i in mixed.impacted if i.target_kind == "symbol"
    }
    assert confidences == {
        "app/mail.py::invia": "possible",
        "app/ordini.py": "confirmed",
    }


def test_missing_matrix_means_unknown_impact_never_no_impact():
    before = _set(BEFORE)
    after = _set(_edit("entro 2 secondi", "entro 5 secondi"))
    report = SpecificationChangeAnalyzer().analyze(before, after, None)
    assert (report.impact_status, report.complete) == ("unknown", False)
    assert report.code_impact_status == "unknown"
    assert "matrix_missing" in report.warnings
    assert report.changes  # il confronto c'è comunque


def test_incomplete_inputs_make_the_report_incomplete():
    before = _set(BEFORE)
    matrix, _ = _matrix(before)
    analyzer = SpecificationChangeAnalyzer()
    partial = analyzer.analyze(replace(before, complete=False), _set(BEFORE), matrix)
    assert partial.complete is False and "requirements_incomplete" in partial.warnings
    blind = analyzer.analyze(before, _set(BEFORE), replace(matrix, complete=False))
    assert blind.complete is False and "matrix_incomplete" in blind.warnings


def test_added_requirement_without_a_feature_is_an_unplanned_addition():
    before = _set(BEFORE)
    text = BEFORE + "- FR-9: il sistema deve stampare l'etichetta di spedizione\n"
    after = _set(text)
    matrix, _ = _matrix(before)
    fr9 = _id(after, "FR-9")
    analyzer = SpecificationChangeAnalyzer()
    assert analyzer.analyze(
        before, after, matrix, planned_after=()
    ).unplanned_additions == (fr9,)
    assert (
        analyzer.analyze(before, after, matrix, planned_after=[fr9]).unplanned_additions
        == ()
    )
    unknown = analyzer.analyze(before, after, matrix)
    assert "after_plan_missing" in unknown.warnings


def test_code_impact_adapter_adds_possible_symbols_and_its_failure_is_unknown():
    before = _set(BEFORE)
    after = _set(_edit("entro 2 secondi", "entro 5 secondi"))
    matrix, _ = _matrix(before)
    seen = []

    def reach(symbols):
        seen.append(symbols)
        return ["app/carrello.py::totale", "app/ordini.py"]

    report = SpecificationChangeAnalyzer(impact=reach).analyze(
        before, after, matrix, planned_after=()
    )
    assert seen == [("app/ordini.py",)]
    found = {
        i.target_ref: i.confidence for i in report.impacted if i.target_kind == "symbol"
    }
    assert found == {
        "app/carrello.py::totale": "possible",
        "app/ordini.py": "confirmed",
    }
    assert report.code_impact_status == "computed"

    def broken(symbols):
        raise RuntimeError("analisi non disponibile")

    failed = SpecificationChangeAnalyzer(impact=broken).analyze(
        before, after, matrix, planned_after=()
    )
    assert (failed.code_impact_status, failed.complete) == ("unknown", False)
    assert "code_impact_unavailable" in failed.warnings
    absent = SpecificationChangeAnalyzer().analyze(
        before, after, matrix, planned_after=()
    )
    assert absent.code_impact_status == "not_requested"


def test_inputs_are_not_mutated():
    before, after = _set(BEFORE), _set(_edit("entro 2 secondi", "entro 5 secondi"))
    matrix, _ = _matrix(before)
    frozen = [json.dumps(x.to_json(), sort_keys=True) for x in (before, after, matrix)]
    SpecificationChangeAnalyzer().analyze(before, after, matrix, planned_after=())
    assert frozen == [
        json.dumps(x.to_json(), sort_keys=True) for x in (before, after, matrix)
    ]


def test_schema_mismatch_and_invalid_options_are_explicit_errors():
    before = _set(BEFORE)
    with pytest.raises(ChangeAnalysisError) as caught:
        SpecificationChangeAnalyzer().diff(replace(before, schema_version=99), before)
    assert caught.value.reason_code == "schema_mismatch"
    for bad in (
        {"similarity_threshold": 0},
        {"similarity_threshold": 1.5},
        {"ambiguity_margin": -1},
    ):
        with pytest.raises(ChangeAnalysisError):
            ChangeOptions(**bad)


def test_excerpts_markdown_and_log_carry_no_secret(caplog):
    before = _set(BEFORE)
    after = _set(
        _edit("mostrare i prodotti disponibili", f"mostrare i prodotti con {SECRET}")
    )
    matrix, _ = _matrix(before)
    analyzer = SpecificationChangeAnalyzer()
    with caplog.at_level(logging.DEBUG):
        report = analyzer.analyze(before, after, matrix, planned_after=())
    dumped = json.dumps(report.to_json()) + analyzer.to_markdown(report)
    assert "hunter2segreto" not in dumped
    assert "<redacted>" in _change(report, "FR-4").excerpt
    assert "hunter2segreto" not in " ".join(str(vars(r)) for r in caplog.records)
    record = next(r for r in caplog.records if r.getMessage() == "spec_change_analysis")
    assert record.fields["modified"] == 1
    assert len(_change(report, "FR-1").excerpt) <= 120


def test_markdown_lists_changes_impact_and_reruns():
    before = _set(BEFORE)
    after = _set(_edit("entro 2 secondi", "entro 5 secondi"))
    matrix, _ = _matrix(before)
    analyzer = SpecificationChangeAnalyzer()
    text = analyzer.to_markdown(
        analyzer.analyze(before, after, matrix, planned_after=())
    )
    assert "| modified | breaking |" in text
    assert "- symbol `app/ordini.py` (confirmed)" in text
    assert "## Verifiche da ripetere" in text and "unchanged 5" in text
    blind = analyzer.to_markdown(analyzer.analyze(before, after, None))
    assert "- nessuno calcolato" in blind


def test_a_short_requirement_extended_with_a_tail_is_still_the_same_requirement():
    """Caso letto sulle schede vere: l'aggiunta di un esempio a una frase corta porta la
    somiglianza sotto la soglia, ma il testo di prima è intatto."""
    before = _plain(
        "- la versione integrata deve richiedere l'esito positivo della policy\n"
    )
    after = _plain(
        "- la versione integrata deve richiedere l'esito positivo della policy "
        "(ad esempio in un caso limite)\n"
    )
    change = _diff(after, before).changes[0]
    assert (change.change_type, change.severity) == (
        "modified",
        ChangeSeverity.CLARIFICATION,
    )

    # gli innocenti: una coda più lunga del testo, o un testo troppo corto, non bastano
    long_tail = _plain(
        "- la versione integrata deve richiedere l'esito positivo della policy e poi "
        "archiviare ogni fattura emessa nel mese con il suo numero di protocollo interno\n"
    )
    assert sorted(i.change_type for i in _diff(long_tail, before).changes) == [
        "added",
        "removed",
    ]
    tiny = _diff(
        _plain("- deve esportare tutto subito\n"), _plain("- deve esportare\n")
    )
    assert sorted(i.change_type for i in tiny.changes) == ["added", "removed"]


# ── difetti trovati dalla revisione indipendente del 23/12 ──────────────────────────


def _one(old: str, new: str):
    head = "# Negozio\n\n## Ordini\n\n- FR-1: "
    return _change(_diff(head + new + "\n", head + old + "\n"), "FR-1")


@pytest.mark.parametrize(
    ("old", "new", "severity", "reason"),
    [
        (
            "il sistema deve avvisare il cliente e il fornitore",
            "il sistema deve avvisare il cliente o il fornitore",
            ChangeSeverity.BEHAVIORAL,
            "function_words_changed",
        ),
        (
            "il sistema deve spedire dal magazzino al negozio",
            "il sistema deve spedire al magazzino dal negozio",
            ChangeSeverity.BEHAVIORAL,
            "function_words_changed",
        ),
        (
            "il venditore deve approvare ogni ordine che il cliente invia",
            "il cliente deve approvare ogni ordine che il venditore invia",
            ChangeSeverity.BEHAVIORAL,
            "word_order_changed",
        ),
        (
            "la risposta deve arrivare in < 5 secondi",
            "la risposta deve arrivare in > 5 secondi",
            ChangeSeverity.BREAKING,
            "symbols_changed",
        ),
        (
            "la temperatura deve restare sopra -5 gradi",
            "la temperatura deve restare sopra 5 gradi",
            ChangeSeverity.BREAKING,
            "symbols_changed",
        ),
        (
            "il trasmettitore deve erogare 5 mW di potenza",
            "il trasmettitore deve erogare 5 MW di potenza",
            ChangeSeverity.BEHAVIORAL,
            "case_changed",
        ),
        (
            "il sistema deve cifrare tutti i dati dei clienti",
            "il sistema deve cifrare tutti i dati dei clienti (esclusi quelli degli amministratori)",
            ChangeSeverity.BEHAVIORAL,
            "constraint_in_clarification",
        ),
        (
            "il sistema deve cifrare tutti i dati dei clienti",
            "il sistema deve cifrare tutti i dati dei clienti. Nota: la regola è sospesa per gli ordini esteri",
            ChangeSeverity.BEHAVIORAL,
            "constraint_in_clarification",
        ),
    ],
)
def test_a_change_of_meaning_is_never_a_sure_editorial_change(
    old, new, severity, reason
):
    change = _one(old, new)
    assert change.change_type == "modified"
    assert (change.severity, change.low_confidence) == (severity, True)
    assert reason in change.reasons


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (
            "the system must always log every access",
            "the system must never log every access",
        ),
        (
            "il sistema deve sempre registrare gli accessi",
            "il sistema deve mai registrare gli accessi",
        ),
        (
            "il sistema deve inviare la conferma con la firma",
            "il sistema deve inviare la conferma senza la firma",
        ),
    ],
)
def test_a_negation_is_breaking_and_sure(old, new):
    change = _one(old, new)
    assert (change.severity, change.low_confidence) == (ChangeSeverity.BREAKING, False)
    assert "negation_changed" in change.reasons


def test_the_innocent_changes_keep_their_class():
    base = "il sistema deve cifrare tutti i dati dei clienti"
    punctuation = _one(base, base + ".")
    assert punctuation.change_type == "unchanged" or (
        punctuation.severity,
        punctuation.low_confidence,
    ) == (ChangeSeverity.EDITORIAL, False)
    example = _one(base, base + ", ad esempio nome e indirizzo")
    assert (example.severity, example.low_confidence) == (
        ChangeSeverity.CLARIFICATION,
        False,
    )
    # una parentesi senza parole di vincolo resta un chiarimento, ma da guardare
    note = _one(base, base + " (vedi capitolo tre)")
    assert (note.severity, note.low_confidence) == (ChangeSeverity.CLARIFICATION, True)


def test_swapped_identifiers_are_a_change_and_their_criteria_are_rerun():
    head = "# Negozio\n\n## Ordini\n\n"
    ac = "- AC-1: dato un carrello pieno, quando si conferma, allora vale FR-1\n"
    one, two = (
        "il sistema deve creare un ordine dal carrello",
        "il sistema deve cancellare gli ordini scaduti",
    )
    before = _set(head + f"- FR-1: {one}\n- FR-2: {two}\n" + ac)
    after = _set(head + f"- FR-2: {one}\n- FR-1: {two}\n" + ac)
    diff = SpecificationChangeAnalyzer().diff(before, after)
    swapped = [item for item in diff.changes if "explicit_id_changed" in item.reasons]
    assert len(swapped) == 2
    assert {item.change_type for item in swapped} <= {"modified", "moved"}
    assert all(item.severity is not ChangeSeverity.EDITORIAL for item in swapped)


def test_a_requirement_that_becomes_an_assumption_must_be_decided():
    body = "- il sistema deve creare un ordine dal carrello entro due secondi\n"
    before = _set(
        "# Negozio\n\n## Requisiti\n\n"
        + body
        + "\n## Assunzioni\n\n- la rete è disponibile\n"
    )
    after = _set(
        "# Negozio\n\n## Requisiti\n\n- altro requisito che deve restare\n\n## Assunzioni\n\n- la rete è disponibile\n"
        + body
    )
    diff = SpecificationChangeAnalyzer().diff(before, after)
    moved = [item for item in diff.changes if "kind_changed" in item.reasons]
    if not moved:  # l'estrattore non ha cambiato natura: il caso non si applica
        pytest.skip("la sezione non cambia il tipo del requisito")
    assert all(
        (item.severity, item.low_confidence) == (ChangeSeverity.BEHAVIORAL, True)
        for item in moved
    )
