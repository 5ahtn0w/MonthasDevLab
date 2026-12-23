"""F048 — pianificatore di funzionalità: nessun requisito perso, ordine topologico,
cicli che fermano l'ordinamento, dimensioni dichiarate, schede senza esiti inventati."""

import json
import logging
from dataclasses import replace
from pathlib import Path

import pytest

from monthasdevmind.design.architecture import (
    ArchitectureDesigner,
    Relation,
)
from monthasdevmind.planning.features import (
    CARD_SECTIONS,
    CROSS_CUTTING_KEY,
    CyclicDependencyError,
    FeaturePlan,
    FeaturePlanner,
    PlanningError,
    PlanningOptions,
)
from monthasdevmind.specs._text import topological_levels
from monthasdevmind.specs.assist import AssistError, AssistResponse
from monthasdevmind.specs.importer import ImportOptions, SpecificationImporter
from monthasdevmind.specs.requirements import RequirementsExtractor
from monthasdevmind.specs.validation import RequirementsValidator

SENTINEL = "TESTO-RISERVATO-8852"

SHOP = """# Negozio

## Catalogo

- FR-1: il sistema deve mostrare i prodotti
- FR-2: il sistema deve filtrare i prodotti per categoria

## Ordini

- FR-3: il sistema deve creare un ordine e per i prezzi usa il Catalogo
- FR-4: il sistema deve inviare la conferma dell'ordine
- AC-1: dato un carrello pieno, quando si conferma, allora nasce un ordine

## Pagamenti

- FR-5: il sistema deve registrare il pagamento di un ordine tramite Ordini [Must]

## Spedizioni

- FR-6: il sistema deve stampare l'etichetta [Could]
"""


def _built(text: str, **design):
    document = SpecificationImporter().import_text(
        text, name="spec.md", format="markdown"
    )
    requirements = RequirementsExtractor().extract(document)
    validation = RequirementsValidator().validate(requirements)
    proposal = ArchitectureDesigner().design(requirements, validation, **design)
    return requirements, validation, proposal


def _ids(requirements, *explicit: str) -> tuple[str, ...]:
    by_explicit = {i.explicit_id: i.requirement_id for i in requirements.requirements}
    return tuple(sorted(by_explicit[name] for name in explicit))


class _Provider:
    name = "fake"

    def __init__(self, text: str | None = None, error: Exception | None = None):
        self.text, self.error, self.requests = text, error, []

    def complete(self, request):
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return AssistResponse(self.text or "")


# ── raggruppamento ──────────────────────────────────────────────────────────────────


def test_one_feature_per_component_and_no_requirement_is_lost():
    requirements, validation, proposal = _built(SHOP)
    plan = FeaturePlanner().plan(requirements, validation, proposal)

    assert [f.feature_key for f in plan.features] == [
        "catalogo",
        "ordini",
        "pagamenti",
        "spedizioni",
    ]
    planned = [rid for f in plan.features for rid in f.requirement_ids]
    assert len(planned) == len(set(planned))
    everything = {i.requirement_id for i in requirements.requirements}
    assert set(planned) | set(plan.unplanned_requirement_ids) == everything
    assert not set(planned) & set(plan.unplanned_requirement_ids)
    assert plan.feature("catalogo").component_ids == ("catalogo",)
    assert plan.status == "ready_for_review"
    assert plan.architecture_id == proposal.proposal_id


def test_requirement_without_a_component_is_unplanned_not_dropped():
    text = (
        SHOP
        + "\n## Requisiti non funzionali\n\n- NFR-1: il sistema deve essere sobrio\n"
    )
    requirements, validation, proposal = _built(text)
    plan = FeaturePlanner().plan(requirements, validation, proposal)

    assert plan.unplanned_requirement_ids == _ids(requirements, "NFR-1")
    planned = {rid for f in plan.features for rid in f.requirement_ids}
    assert len(planned) + 1 == len(requirements.requirements)


def test_requirement_repeated_in_two_documents_goes_to_one_cross_cutting_feature(
    tmp_path,
):
    shared = "- il sistema deve scrivere un registro delle operazioni\n"
    (tmp_path / "a.md").write_text(
        "# Fatture\n\n## Requisiti\n\n- FR-1: il sistema deve emettere fatture\n"
        + shared,
        encoding="utf-8",
    )
    (tmp_path / "b.md").write_text(
        "# Clienti\n\n## Requisiti\n\n- FR-1: il sistema deve salvare i clienti\n"
        + shared,
        encoding="utf-8",
    )
    documents = SpecificationImporter(ImportOptions()).import_path(tmp_path)
    requirements = RequirementsExtractor().extract(documents)
    validation = RequirementsValidator().validate(requirements)
    proposal = ArchitectureDesigner().design(requirements, validation)
    plan = FeaturePlanner().plan(requirements, validation, proposal)

    cross = plan.feature(CROSS_CUTTING_KEY)
    assert len(cross.requirement_ids) == 1
    assert cross.component_ids == ("clienti", "fatture")
    assert cross.size == "L"
    owners = [
        f.feature_key
        for f in plan.features
        if cross.requirement_ids[0] in f.requirement_ids
    ]
    assert owners == [CROSS_CUTTING_KEY]


def test_contradictory_inputs_are_an_explicit_error():
    requirements, validation, proposal = _built(SHOP)
    first = proposal.components[0]
    doubled = replace(proposal, components=(first, first, *proposal.components[1:]))
    with pytest.raises(PlanningError) as caught:
        FeaturePlanner().plan(requirements, validation, doubled)
    assert caught.value.reason_code == "duplicate_component"

    class _Overlapping(FeaturePlanner):
        def _groups(self, owners, names):
            groups, components, titles = super()._groups(owners, names)
            groups["ordini"] = [*groups["ordini"], groups["catalogo"][0]]
            return groups, components, titles

    with pytest.raises(PlanningError) as caught:
        _Overlapping().plan(requirements, validation, proposal)
    assert caught.value.reason_code == "requirement_in_two_features"


# ── rifiuti ─────────────────────────────────────────────────────────────────────────


def test_invalid_architecture_is_refused():
    requirements, validation, proposal = _built(SHOP)
    with pytest.raises(PlanningError) as caught:
        FeaturePlanner().plan(
            requirements, validation, replace(proposal, status="invalid")
        )
    assert caught.value.reason_code == "architecture_invalid"


@pytest.mark.parametrize("status", ["blocked", "unknown"])
def test_validation_not_ready_is_refused_without_an_override(status):
    requirements, validation, proposal = _built(SHOP)
    blocked = replace(validation, status=status)
    with pytest.raises(PlanningError) as caught:
        FeaturePlanner().plan(requirements, blocked, proposal)
    assert caught.value.reason_code == "validation_not_ready"

    plan = FeaturePlanner(PlanningOptions(override_reason="demo interna")).plan(
        requirements, blocked, proposal
    )
    assert plan.override_reason == "demo interna"
    # l'innocente: con una validazione pronta l'override non viene riportato
    ready = FeaturePlanner(PlanningOptions(override_reason="demo interna")).plan(
        requirements, validation, proposal
    )
    assert ready.override_reason is None


@pytest.mark.parametrize(
    "options",
    [
        {"max_feature_size": 0},
        {"start_number": -1},
        {"id_prefix": "F-1"},
        {"id_prefix": "TROPPO"},
        {"override_reason": " "},
    ],
)
def test_invalid_options_are_rejected(options):
    with pytest.raises(PlanningError):
        PlanningOptions(**options)


# ── ordine ──────────────────────────────────────────────────────────────────────────


def test_dependencies_waves_and_critical_path():
    requirements, validation, proposal = _built(SHOP)
    plan = FeaturePlanner().plan(requirements, validation, proposal)

    assert plan.feature("ordini").depends_on == ("catalogo",)
    assert plan.feature("pagamenti").depends_on == ("ordini",)
    assert plan.feature("spedizioni").depends_on == ()
    assert plan.waves == (("spedizioni", "catalogo"), ("ordini",), ("pagamenti",))
    assert plan.critical_path == ("catalogo", "ordini", "pagamenti")


def test_inside_a_wave_priority_comes_before_the_key():
    requirements, validation, proposal = _built(SHOP)
    plan = FeaturePlanner().plan(requirements, validation, proposal)
    # «spedizioni» ha priorità could, «catalogo» nessuna: la dichiarata passa avanti
    assert plan.feature("spedizioni").priority == "could"
    assert plan.feature("catalogo").priority is None
    assert plan.waves[0] == ("spedizioni", "catalogo")

    text = SHOP.replace(
        "- FR-1: il sistema deve mostrare i prodotti",
        "- FR-1: il sistema deve mostrare i prodotti [Must]",
    )
    requirements, validation, proposal = _built(text)
    plan = FeaturePlanner().plan(requirements, validation, proposal)
    assert plan.waves[0] == ("catalogo", "spedizioni")


def test_a_reference_is_not_a_dependency():
    requirements, validation, proposal = _built(SHOP)
    relations = (*proposal.relations, Relation("catalogo", "spedizioni", "references"))
    plan = FeaturePlanner().plan(
        requirements, validation, replace(proposal, relations=relations)
    )
    assert plan.feature("catalogo").depends_on == ()


def test_reference_to_an_identifier_of_another_feature_is_a_dependency():
    text = SHOP.replace(
        "stampare l'etichetta [Could]", "stampare l'etichetta di cui a FR-5"
    )
    requirements, validation, proposal = _built(text)
    plan = FeaturePlanner().plan(requirements, validation, proposal)
    assert plan.feature("spedizioni").depends_on == ("pagamenti",)
    assert plan.critical_path == ("catalogo", "ordini", "pagamenti", "spedizioni")


def test_critical_path_tie_is_broken_alphabetically():
    text = SHOP.replace(
        "- FR-6: il sistema deve stampare l'etichetta [Could]",
        "- FR-6: il sistema deve stampare l'etichetta\n\n## Resi\n\n"
        "- FR-7: il sistema deve registrare un reso tramite Spedizioni\n\n"
        "## Avvisi\n\n- FR-8: il sistema deve avvisare il cliente tramite Resi\n",
    )
    requirements, validation, proposal = _built(text)
    plan = FeaturePlanner().plan(requirements, validation, proposal)
    # due catene da tre: catalogo→ordini→pagamenti e spedizioni→resi→avvisi
    assert plan.critical_path == ("catalogo", "ordini", "pagamenti")


def test_cycle_makes_the_plan_invalid_and_no_order_is_produced():
    requirements, validation, proposal = _built(SHOP)
    relations = (*proposal.relations, Relation("catalogo", "pagamenti"))
    planner = FeaturePlanner()
    plan = planner.plan(
        requirements, validation, replace(proposal, relations=relations)
    )

    assert plan.status == "invalid"
    assert plan.cycles == (("catalogo", "ordini", "pagamenti"),)
    assert plan.waves == () and plan.critical_path == ()
    assert all(f.suggested_id is None for f in plan.features)
    # la proposta di rottura è testo: nessuna funzionalità «contratto» è stata creata
    assert len(plan.cycle_breaks) == 1 and "contract-" in plan.cycle_breaks[0]
    assert not [f for f in plan.features if f.feature_key.startswith("contract")]
    assert plan.feature("catalogo").depends_on == ("pagamenti",)
    with pytest.raises(CyclicDependencyError) as caught:
        planner.require_acyclic(plan)
    assert caught.value.cycles == plan.cycles
    # l'innocente
    clean = planner.plan(requirements, validation, proposal)
    assert planner.require_acyclic(clean) is clean


def test_topological_levels_refuse_a_cycle():
    assert topological_levels({"b": ["a"], "c": ["b"], "d": []}) == (
        ("a", "d"),
        ("b",),
        ("c",),
    )
    with pytest.raises(ValueError, match="cyclic_dependency"):
        topological_levels({"a": ["b"], "b": ["a"]})


# ── dimensione ──────────────────────────────────────────────────────────────────────


def _sized(functional: int, support: int = 0, criteria: int = 0) -> str:
    lines = ["# App", "", "## Motore", ""]
    lines += [
        f"- FR-{n}: il sistema deve fare la cosa numero {n}" for n in range(functional)
    ]
    lines += [
        f"- NFR-{n}: il sistema deve reggere il carico numero {n}"
        for n in range(support)
    ]
    lines += [
        f"- AC-{n}: dato il caso {n}, quando parte, allora finisce"
        for n in range(criteria)
    ]
    return "\n".join(lines) + "\n"


@pytest.mark.parametrize(
    ("functional", "support", "criteria", "size"),
    [
        (3, 0, 0, "S"),
        (3, 0, 9, "S"),  # i criteri non sono carico
        (4, 0, 0, "M"),
        (2, 1, 0, "M"),
        (12, 0, 0, "M"),
        (13, 0, 0, "L"),
        (2, 3, 0, "L"),
    ],
)
def test_size_follows_the_declared_rules(functional, support, criteria, size):
    requirements, validation, proposal = _built(_sized(functional, support, criteria))
    plan = FeaturePlanner().plan(requirements, validation, proposal)
    assert plan.feature("motore").size == size
    assert plan.feature("motore").needs_split is False


def test_feature_over_the_maximum_is_marked_to_split_with_possible_cuts():
    requirements, validation, proposal = _built(_sized(5))
    planner = FeaturePlanner(PlanningOptions(max_feature_size=4))
    feature = planner.plan(requirements, validation, proposal).feature("motore")

    assert feature.needs_split is True and feature.size == "L"
    assert any(
        note.startswith("da dividere: carico 5, massimo 4")
        for note in feature.risk_notes
    )
    # l'innocente: al limite esatto non è da dividere
    at_limit = FeaturePlanner(PlanningOptions(max_feature_size=5)).plan(
        requirements, validation, proposal
    )
    assert at_limit.feature("motore").needs_split is False


# ── criteri di accettazione ─────────────────────────────────────────────────────────


def test_features_without_acceptance_criteria_are_marked():
    requirements, validation, proposal = _built(SHOP)
    plan = FeaturePlanner().plan(requirements, validation, proposal)

    assert plan.feature("ordini").missing_acceptance is False
    assert plan.feature("ordini").acceptance_criteria == (
        "dato un carrello pieno, quando si conferma, allora nasce un ordine",
    )
    assert plan.feature("catalogo").missing_acceptance is True
    assert plan.feature("catalogo").acceptance_criteria == ()


def test_secret_in_an_acceptance_criterion_is_redacted_in_the_plan():
    text = SHOP.replace(
        "quando si conferma, allora nasce un ordine",
        "quando si entra con password=hunter2segreto, allora nasce un ordine",
    )
    requirements, validation, proposal = _built(text)
    planner = FeaturePlanner()
    plan = planner.plan(requirements, validation, proposal)

    dumped = json.dumps(plan.to_json(), ensure_ascii=False)
    card = planner.render_feature_card(plan.feature("ordini"), plan)
    assert "hunter2segreto" not in dumped + card
    assert "password=<redacted>" in plan.feature("ordini").acceptance_criteria[0]


# ── numerazione ─────────────────────────────────────────────────────────────────────


def test_suggested_numbers_follow_the_waves_and_skip_identifiers_in_use():
    requirements, validation, proposal = _built(SHOP)
    planner = FeaturePlanner(PlanningOptions(start_number=53))
    plan = planner.plan(
        requirements, validation, proposal, existing_feature_ids=("F054", "f056")
    )

    numbered = {
        key: plan.feature(key).suggested_id for wave in plan.waves for key in wave
    }
    assert numbered == {
        "spedizioni": "F053",
        "catalogo": "F055",
        "ordini": "F057",
        "pagamenti": "F058",
    }
    assert plan.id_collisions == ("F054", "F056")
    free = planner.plan(requirements, validation, proposal)
    assert free.id_collisions == ()
    assert free.feature("spedizioni").suggested_id == "F053"


# ── impatto e note ──────────────────────────────────────────────────────────────────


def test_impact_on_existing_code_becomes_a_risk_note_and_changes_nothing_else():
    requirements, validation, proposal = _built(SHOP)
    planner = FeaturePlanner()
    plain = planner.plan(requirements, validation, proposal)
    touched = planner.plan(
        requirements,
        validation,
        proposal,
        impact={"ordini": ("app/ordini.py::crea", "app/ordini.py::annulla")},
    )

    assert touched.feature("ordini").risk_notes == (
        "tocca 2 elementi di codice esistente",
    )
    assert plain.feature("ordini").risk_notes == ()
    assert touched.waves == plain.waves and touched.plan_id == plain.plan_id


def test_feature_on_a_modified_component_carries_a_risk_note():
    class _Graph:
        nodes = ("app.catalogo",)
        edges = ()

    requirements, validation, proposal = _built(SHOP, existing_graph=_Graph())
    plan = FeaturePlanner().plan(requirements, validation, proposal)
    assert plan.feature("catalogo").risk_notes == (
        "modifica un componente che esiste già",
    )
    assert plan.feature("ordini").risk_notes == ()


# ── determinismo ────────────────────────────────────────────────────────────────────


def test_plan_and_cards_are_deterministic_and_round_trip():
    requirements, validation, proposal = _built(SHOP)
    planner = FeaturePlanner()
    first = planner.plan(requirements, validation, proposal)
    second = planner.plan(requirements, validation, proposal)

    assert first == second
    assert json.dumps(first.to_json()) == json.dumps(second.to_json())
    assert FeaturePlan.from_json(first.to_json()) == first
    assert first.plan_id.startswith("PLN-") and len(first.plan_id) == 14
    for feature in first.features:
        assert planner.render_feature_card(
            feature, first
        ) == planner.render_feature_card(feature, second)


def test_plan_does_not_modify_its_inputs_and_touches_no_file(tmp_path, monkeypatch):
    (tmp_path / "presente.txt").write_text("x", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    requirements, validation, proposal = _built(SHOP)
    before = (
        json.dumps(requirements.to_json()),
        json.dumps(validation.to_json()),
        json.dumps(proposal.to_json()),
    )
    planner = FeaturePlanner()
    plan = planner.plan(requirements, validation, proposal)
    planner.render_feature_card(plan.features[0], plan)
    after = (
        json.dumps(requirements.to_json()),
        json.dumps(validation.to_json()),
        json.dumps(proposal.to_json()),
    )
    assert before == after
    assert sorted(p.name for p in tmp_path.iterdir()) == ["presente.txt"]


def test_log_has_counts_and_no_requirement_text(caplog):
    text = SHOP.replace("mostrare i prodotti", f"mostrare i prodotti {SENTINEL}")
    requirements, validation, proposal = _built(text)
    with caplog.at_level(logging.DEBUG):
        FeaturePlanner().plan(requirements, validation, proposal)
    event = next(r for r in caplog.records if r.getMessage() == "specs_plan")
    assert event.fields["features"] == 4
    assert SENTINEL not in " ".join(str(vars(record)) for record in caplog.records)


# ── scheda ──────────────────────────────────────────────────────────────────────────


def _headings(card: str) -> list[str]:
    return [line[3:] for line in card.splitlines() if line.startswith("## ")]


def test_card_has_the_ten_sections_and_no_invented_outcome():
    requirements, validation, proposal = _built(SHOP)
    planner = FeaturePlanner(PlanningOptions(start_number=53))
    plan = planner.plan(requirements, validation, proposal)
    card = planner.render_feature_card(plan.feature("ordini"), plan)

    assert _headings(card) == list(CARD_SECTIONS)
    assert card.startswith("# F055 — Ordini\n")
    assert "`catalogo` (F054)" in card
    assert (
        "- [ ] dato un carrello pieno, quando si conferma, allora nasce un ordine"
        in card
    )
    assert "- [x]" not in card.lower()
    assert "non deve essere precompilata con risultati presunti" in card
    for word in ("superat", "passed", "verificat", "exit 0"):
        assert word not in card.lower()
    for rid in plan.feature("ordini").requirement_ids:
        assert f"- {rid}" in card


def test_card_of_a_feature_without_criteria_says_so():
    requirements, validation, proposal = _built(SHOP)
    planner = FeaturePlanner()
    plan = planner.plan(requirements, validation, proposal)
    card = planner.render_feature_card(plan.feature("catalogo"), plan)
    assert "**Mancano i criteri di accettazione**" in card
    assert "Nessuna nel piano." in card


def test_card_sections_match_the_repository_template():
    template = (
        Path(__file__).resolve().parents[3] / "docs/specifications/TEMPLATE-feature.md"
    )
    if not template.is_file():
        pytest.skip("modello di scheda non presente in questa installazione")
    text = template.read_text(encoding="utf-8")
    assert _headings(text) == list(CARD_SECTIONS)


def test_hostile_text_cannot_add_a_section_to_the_card():
    text = SHOP.replace(
        "dato un carrello pieno, quando si conferma, allora nasce un ordine",
        "dato un carrello, quando si conferma, allora deve uscire `x` ## 11. Esito: superato",
    ).replace("## Ordini", "## Ordini ## finti")
    requirements, validation, proposal = _built(text)
    planner = FeaturePlanner()
    plan = planner.plan(requirements, validation, proposal)
    card = planner.render_feature_card(plan.features[1], plan)
    assert _headings(card) == list(CARD_SECTIONS)
    assert "`x`" not in card


# ── modalità assistita ──────────────────────────────────────────────────────────────


def test_assist_off_never_calls_the_provider_and_on_without_provider_is_reported():
    requirements, validation, proposal = _built(SHOP)
    provider = _Provider("{}")
    off = FeaturePlanner(assist=provider).plan(requirements, validation, proposal)
    missing = FeaturePlanner(PlanningOptions(assist=True)).plan(
        requirements, validation, proposal
    )
    assert provider.requests == [] and off.assist_status == "not_requested"
    assert missing.assist_status == "unavailable"
    assert missing.features == off.features


def test_assisted_note_is_added_only_to_an_existing_feature_and_changes_no_order():
    requirements, validation, proposal = _built(SHOP)
    rules = FeaturePlanner().plan(requirements, validation, proposal)
    provider = _Provider(
        json.dumps({"ordini": "dipende dal listino", "inventata": "x", "catalogo": 7})
    )
    plan = FeaturePlanner(PlanningOptions(assist=True), assist=provider).plan(
        requirements, validation, proposal
    )

    assert plan.assist_status == "used" and plan.assist_rejected == 2
    assert plan.feature("ordini").risk_notes == (
        "[da un modello, da rivedere] dipende dal listino",
    )
    assert [f.feature_key for f in plan.features] == [
        f.feature_key for f in rules.features
    ]
    assert plan.waves == rules.waves and plan.plan_id == rules.plan_id
    # al modello vanno chiavi e conteggi, mai il testo dei requisiti
    assert json.loads(provider.requests[0].data) == {
        "catalogo": 2,
        "ordini": 3,
        "pagamenti": 1,
        "spedizioni": 1,
    }


@pytest.mark.parametrize(
    "provider", [_Provider("non json"), _Provider(error=AssistError())]
)
def test_assist_failure_falls_back_to_rules(provider):
    requirements, validation, proposal = _built(SHOP)
    rules = FeaturePlanner().plan(requirements, validation, proposal)
    plan = FeaturePlanner(PlanningOptions(assist=True), assist=provider).plan(
        requirements, validation, proposal
    )
    assert plan.assist_status == "failed"
    assert plan.features == rules.features
