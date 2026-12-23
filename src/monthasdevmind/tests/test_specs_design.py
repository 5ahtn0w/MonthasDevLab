"""F047 — progettista dell'architettura: copertura calcolata, cicli, rifiuto di una
validazione non pronta, tecnologie mai approvate, modalità assistita che può solo
aggiungere."""

import json
import logging
from dataclasses import dataclass, replace

import pytest

from monthasdevmind.design.architecture import (
    ARCHITECTURE_STYLES,
    ArchitectureDesigner,
    ArchitectureProposal,
    DecisionRecord,
    DesignConstraints,
    DesignError,
    DesignOptions,
    UnknownStyleError,
    ValidationNotReadyError,
    theme_of,
)
from monthasdevmind.specs._text import find_cycles, safe_text, slugify
from monthasdevmind.specs.assist import AssistError, AssistResponse
from monthasdevmind.specs.importer import ImportOptions, SpecificationImporter
from monthasdevmind.specs.requirements import RequirementsExtractor
from monthasdevmind.specs.validation import RequirementsValidator

SENTINEL = "TESTO-RISERVATO-7741"

SHOP = """# Negozio

## Catalogo

- FR-1: il sistema deve mostrare i prodotti
- FR-2: il sistema deve filtrare i prodotti per categoria

## Ordini

- FR-3: il sistema deve creare un ordine e per i prezzi usa il Catalogo
- FR-4: il sistema deve inviare la conferma dell'ordine

## Pagamenti

- FR-5: il sistema deve registrare il pagamento di un ordine tramite Ordini [Must]

## Criteri di accettazione

- AC-1: dato un ordine pagato, quando si apre il riepilogo, allora compare la ricevuta
"""

CYCLE = SHOP.replace(
    "- FR-2: il sistema deve filtrare i prodotti per categoria",
    "- FR-2: il sistema deve filtrare i prodotti e per le giacenze usa gli Ordini",
)

LOOSE = """# Servizio

## Rubrica

- FR-1: il sistema deve salvare i contatti

## Requisiti non funzionali

- NFR-1: il sistema deve cifrare i dati dei clienti
- NFR-2: il sistema deve essere manutenibile da una persona sola
"""


def _built(text: str):
    document = SpecificationImporter().import_text(
        text, name="spec.md", format="markdown"
    )
    requirements = RequirementsExtractor().extract(document)
    return requirements, RequirementsValidator().validate(requirements)


def _ids(requirements, *explicit: str) -> tuple[str, ...]:
    by_explicit = {
        item.explicit_id: item.requirement_id for item in requirements.requirements
    }
    return tuple(sorted(by_explicit[name] for name in explicit))


@dataclass
class _Graph:
    nodes: tuple[str, ...]
    edges: tuple[tuple[str, str], ...]


class _Provider:
    name = "fake"

    def __init__(self, text: str | None = None, error: Exception | None = None):
        self.text, self.error, self.requests = text, error, []

    def complete(self, request):
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return AssistResponse(self.text or "")


def _component(proposal: ArchitectureProposal, component_id: str):
    return next(c for c in proposal.components if c.component_id == component_id)


# ── componenti e copertura ──────────────────────────────────────────────────────────


def test_every_requirement_is_mapped_to_a_component_or_listed_as_uncovered():
    requirements, validation = _built(SHOP)
    proposal = ArchitectureDesigner().design(requirements, validation)

    assert proposal.status == "draft"
    assert [c.component_id for c in proposal.components] == [
        "catalogo",
        "negozio",
        "ordini",
        "pagamenti",
    ]
    assert _component(proposal, "catalogo").requirement_ids == _ids(
        requirements, "FR-1", "FR-2"
    )
    mapped = {rid for c in proposal.components for rid in c.requirement_ids}
    everything = {item.requirement_id for item in requirements.requirements}
    assert mapped | set(proposal.uncovered_requirement_ids) == everything
    assert not mapped & set(proposal.uncovered_requirement_ids)
    assert proposal.coverage == {
        "requirements": 6,
        "covered": 6,
        "uncovered": 0,
        "decided_only": 0,
        "orphan_components": 0,
    }


def test_uncovered_requirements_are_listed_and_never_dropped():
    requirements, validation = _built(LOOSE)
    proposal = ArchitectureDesigner().design(requirements, validation)

    assert [c.component_id for c in proposal.components] == ["rubrica"]
    assert proposal.uncovered_requirement_ids == _ids(requirements, "NFR-1", "NFR-2")
    assert proposal.coverage["covered"] == 1
    assert "uncovered_requirements:2" in proposal.risks


def test_non_functional_requirement_goes_to_a_decision_or_becomes_a_risk():
    requirements, validation = _built(LOOSE)
    proposal = ArchitectureDesigner().design(requirements, validation)

    security = next(
        d for d in proposal.decisions if d.decision_id == "ADR-nfr-security"
    )
    assert security.requirement_ids == _ids(requirements, "NFR-1")
    assert security.status == "proposed"
    assert proposal.decided_requirement_ids == _ids(requirements, "NFR-1")
    # NFR-2 non ha una categoria riconoscibile: nessuna destinazione, rischio esplicito
    assert "nfr_without_destination:1" in proposal.risks


def test_non_functional_requirement_of_a_component_section_stays_with_it():
    text = LOOSE.replace(
        "## Rubrica\n\n", "## Rubrica\n\n- NFR-9: la rubrica deve cifrare i numeri\n"
    )
    requirements, validation = _built(text)
    proposal = ArchitectureDesigner().design(requirements, validation)

    assert (
        _ids(requirements, "NFR-9")[0]
        in _component(proposal, "rubrica").requirement_ids
    )


def test_theme_of_skips_generic_headings_only_inside_one_document():
    path = ("App", "3. Requisiti funzionali", "Fatture")
    assert theme_of(path, single_document=True) == "Fatture"
    assert theme_of(path, single_document=False) == "App"
    assert theme_of(("App", "Requisiti"), single_document=True) == "App"
    assert theme_of((), single_document=True) == ""


def test_with_more_documents_each_document_is_a_component(tmp_path):
    (tmp_path / "a.md").write_text(
        "# Fatture\n\n## Requisiti\n\n- FR-1: il sistema deve emettere fatture\n",
        encoding="utf-8",
    )
    (tmp_path / "b.md").write_text(
        "# Clienti\n\n## Requisiti\n\n- FR-1: il sistema deve salvare i clienti e "
        "richiede Fatture\n",
        encoding="utf-8",
    )
    documents = SpecificationImporter(ImportOptions()).import_path(tmp_path)
    requirements = RequirementsExtractor().extract(documents)
    proposal = ArchitectureDesigner().design(
        requirements, RequirementsValidator().validate(requirements)
    )

    assert [c.component_id for c in proposal.components] == ["clienti", "fatture"]
    assert [(r.source, r.target, r.kind) for r in proposal.relations] == [
        ("clienti", "fatture", "depends_on")
    ]


def test_component_ids_are_ascii_slugs_and_colliding_titles_get_a_suffix():
    text = (
        "# App\n\n## Città & Paesi\n\n- FR-1: il sistema deve elencare le città\n\n"
        "## Citta paesi\n\n- FR-2: il sistema deve elencare i paesi\n"
    )
    requirements, validation = _built(text)
    proposal = ArchitectureDesigner().design(requirements, validation)

    assert [c.component_id for c in proposal.components] == [
        "citta-paesi",
        "citta-paesi-2",
    ]
    assert slugify("../../etc/passwd") == "etc-passwd"
    assert slugify("???") == "senza-nome"


def test_requirement_text_never_enters_the_proposal():
    text = SHOP.replace("mostrare i prodotti", f"mostrare i prodotti {SENTINEL}")
    requirements, validation = _built(text)
    designer = ArchitectureDesigner()
    proposal = designer.design(requirements, validation)

    assert SENTINEL not in json.dumps(proposal.to_json(), ensure_ascii=False)
    assert SENTINEL not in designer.to_markdown(proposal)


def test_secret_in_a_section_title_is_redacted_in_the_component_name():
    text = "# App\n\n## Accesso password=hunter2segreto\n\n- FR-1: il sistema deve fare il login\n"
    requirements, validation = _built(text)
    proposal = ArchitectureDesigner().design(requirements, validation)

    dumped = json.dumps(proposal.to_json(), ensure_ascii=False)
    assert "hunter2segreto" not in dumped
    assert "<redacted>" in proposal.components[0].name
    # l'innocente: un titolo senza segreti resta com'è
    assert safe_text("Accesso degli utenti") == "Accesso degli utenti"


# ── relazioni e cicli ───────────────────────────────────────────────────────────────


def test_dependency_wording_makes_a_dependency_and_a_bare_mention_a_reference():
    text = SHOP.replace(
        "- FR-4: il sistema deve inviare la conferma dell'ordine",
        "- FR-4: il sistema deve inviare la conferma; vedi anche Pagamenti",
    )
    requirements, validation = _built(text)
    proposal = ArchitectureDesigner().design(requirements, validation)

    assert [(r.source, r.target, r.kind) for r in proposal.relations] == [
        ("ordini", "catalogo", "depends_on"),
        ("pagamenti", "ordini", "depends_on"),
    ]
    assert _component(proposal, "ordini").requires == ("catalogo.api",)
    assert _component(proposal, "catalogo").requires == ()


def test_a_bare_mention_is_a_reference_and_does_not_enter_the_cycle_check():
    text = SHOP.replace(
        "- FR-2: il sistema deve filtrare i prodotti per categoria",
        "- FR-2: il sistema deve filtrare i prodotti; gli Ordini restano invariati",
    )
    requirements, validation = _built(text)
    proposal = ArchitectureDesigner().design(requirements, validation)

    assert proposal.status == "draft"
    assert ("ordini", "catalogo", "depends_on") in [
        (r.source, r.target, r.kind) for r in proposal.relations
    ]
    # la coppia ha già una dipendenza: la menzione inversa non aggiunge un arco
    assert not [r for r in proposal.relations if r.kind == "references"]


def test_a_bare_mention_that_would_close_a_loop_does_not_make_a_cycle():
    text = SHOP.replace(
        "- FR-2: il sistema deve filtrare i prodotti per categoria",
        "- FR-2: il sistema deve filtrare i prodotti; i Pagamenti restano invariati",
    )
    requirements, validation = _built(text)
    proposal = ArchitectureDesigner().design(requirements, validation)

    kinds = {(r.source, r.target): r.kind for r in proposal.relations}
    assert kinds == {
        ("catalogo", "pagamenti"): "references",
        ("ordini", "catalogo"): "depends_on",
        ("pagamenti", "ordini"): "depends_on",
    }
    assert proposal.status == "draft" and proposal.violations == ()
    assert _component(proposal, "catalogo").requires == ()
    designer = ArchitectureDesigner()
    assert "    c_catalogo -.-> c_pagamenti" in designer.to_markdown(proposal)


def test_passive_wording_reverses_the_dependency():
    text = SHOP.replace(
        "- FR-2: il sistema deve filtrare i prodotti per categoria",
        "- FR-2: il sistema deve esporre i prezzi, usati da Pagamenti",
    )
    requirements, validation = _built(text)
    proposal = ArchitectureDesigner().design(requirements, validation)

    assert ("pagamenti", "catalogo", "depends_on") in [
        (r.source, r.target, r.kind) for r in proposal.relations
    ]
    assert proposal.status == "draft"


def test_a_reference_to_an_identifier_declared_elsewhere_is_a_dependency():
    text = SHOP.replace(
        "- FR-2: il sistema deve filtrare i prodotti per categoria",
        "- FR-2: il sistema deve filtrare i prodotti come stabilito da FR-5",
    )
    requirements, validation = _built(text)
    proposal = ArchitectureDesigner().design(requirements, validation)

    assert ("catalogo", "pagamenti", "depends_on") in [
        (r.source, r.target, r.kind) for r in proposal.relations
    ]


def test_cycle_makes_the_proposal_invalid_with_a_violation_and_no_exception():
    requirements, validation = _built(CYCLE)
    proposal = ArchitectureDesigner().design(requirements, validation)

    assert proposal.status == "invalid"
    assert [(v.kind, v.component_ids) for v in proposal.violations] == [
        ("dependency_cycle", ("catalogo", "ordini"))
    ]
    # l'innocente: la stessa specifica senza l'arco di ritorno resta una bozza
    clean = ArchitectureDesigner().design(*_built(SHOP))
    assert clean.status == "draft" and clean.violations == ()


def test_find_cycles_reports_groups_and_self_loops_in_order():
    assert find_cycles({"a": ["b"], "b": ["c"], "c": ["a"], "d": ["a"]}) == (
        ("a", "b", "c"),
    )
    assert find_cycles({"x": ["x"], "y": ["z"]}) == (("x",),)
    assert find_cycles({"a": ["b"], "b": []}) == ()
    deep = {str(n): [str(n + 1)] for n in range(5000)}
    assert find_cycles(deep) == ()


# ── validazione non pronta ──────────────────────────────────────────────────────────


@pytest.mark.parametrize("status", ["blocked", "unknown"])
def test_design_refuses_a_validation_that_is_not_ready(status):
    requirements, validation = _built(SHOP)
    with pytest.raises(ValidationNotReadyError) as caught:
        ArchitectureDesigner().design(requirements, replace(validation, status=status))
    assert caught.value.reason_code == "validation_not_ready"
    assert caught.value.status == status
    assert isinstance(caught.value, DesignError)


def test_needs_clarification_is_allowed_and_becomes_a_risk():
    requirements, validation = _built(SHOP)
    proposal = ArchitectureDesigner().design(
        requirements, replace(validation, status="needs_clarification")
    )
    assert proposal.status == "draft"
    assert proposal.override_reason is None
    assert "validation_needs_clarification" in proposal.risks


def test_override_reason_is_recorded_in_the_proposal_and_in_the_log(caplog):
    requirements, validation = _built(SHOP)
    designer = ArchitectureDesigner(
        DesignOptions(override_reason="prototipo interno, rischio accettato da Anna")
    )
    with caplog.at_level(logging.INFO):
        proposal = designer.design(requirements, replace(validation, status="blocked"))

    assert proposal.override_reason == "prototipo interno, rischio accettato da Anna"
    assert "validation_override:blocked" in proposal.risks
    assert "Validazione scavalcata" in designer.to_markdown(proposal)
    record = next(r for r in caplog.records if r.getMessage() == "specs_design")
    assert record.fields["override"] is True
    assert record.fields["components"] == 4


def test_override_reason_is_not_reported_when_the_validation_was_ready():
    requirements, validation = _built(SHOP)
    proposal = ArchitectureDesigner(DesignOptions(override_reason="non serve")).design(
        requirements, validation
    )
    assert proposal.override_reason is None
    assert not [
        risk for risk in proposal.risks if risk.startswith("validation_override")
    ]


def test_empty_override_reason_is_rejected():
    with pytest.raises(DesignError) as caught:
        DesignOptions(override_reason="   ")
    assert caught.value.reason_code == "empty_override_reason"


def test_incomplete_input_makes_the_proposal_incomplete():
    requirements, validation = _built(SHOP)
    proposal = ArchitectureDesigner().design(
        replace(requirements, complete=False), validation
    )
    assert proposal.complete is False
    assert "input_incomplete" in proposal.risks


# ── stile e decisioni ───────────────────────────────────────────────────────────────


def test_unknown_style_is_rejected():
    with pytest.raises(UnknownStyleError) as caught:
        DesignConstraints(style="microservizi")
    assert caught.value.reason_code == "unknown_style"


def test_style_is_given_or_proposed_never_implicit():
    requirements, validation = _built(SHOP)
    proposed = ArchitectureDesigner().design(requirements, validation)
    given = ArchitectureDesigner().design(
        requirements, validation, DesignConstraints(style="layered")
    )

    assert (proposed.style, proposed.style_origin) == ("modular_monolith", "proposed")
    assert (given.style, given.style_origin) == ("layered", "given")
    by_id = {d.decision_id: d for d in given.decisions}
    assert by_id["ADR-style"].status == "given"
    assert by_id["ADR-style"].choice == "layered"
    assert set(by_id["ADR-style"].alternatives) == set(ARCHITECTURE_STYLES) - {
        "layered"
    }
    assert {d.decision_id: d for d in proposed.decisions}[
        "ADR-style"
    ].status == "proposed"
    assert {c.layer for c in given.components} == {"domain"}
    assert {c.layer for c in proposed.components} == {None}


def test_command_line_requirements_propose_the_cli_style_and_kind():
    text = (
        "# Strumento\n\n## Comandi\n\n"
        "- FR-1: il comando deve stampare l'aiuto\n"
        "- FR-2: il comando deve accettare un percorso\n\n"
        "## Archivio\n\n- FR-3: il sistema deve salvare i dati su database\n"
        "- FR-4: il sistema deve salvare lo storico su database\n"
    )
    requirements, validation = _built(text)
    proposal = ArchitectureDesigner().design(requirements, validation)

    assert (proposal.style, proposal.style_origin) == ("cli_tool", "proposed")
    assert _component(proposal, "comandi").kind == "cli"
    assert _component(proposal, "archivio").kind == "store"


def test_a_single_word_does_not_decide_the_kind_of_a_component():
    text = (
        "# App\n\n## Rubrica\n\n"
        "- FR-1: il sistema deve elencare i contatti\n"
        "- FR-2: il sistema deve cercare un contatto\n"
        "- FR-3: il sistema deve unire i doppioni\n"
        "- FR-4: il sistema deve esportare su database esterno\n"
    )
    requirements, validation = _built(text)
    assert ArchitectureDesigner().design(requirements, validation).components[
        0
    ].kind == ("module")


def test_external_technology_is_always_a_proposed_decision():
    text = SHOP.replace(
        "mostrare i prodotti", "mostrare i prodotti letti da PostgreSQL"
    )
    requirements, validation = _built(text)
    proposal = ArchitectureDesigner().design(
        requirements,
        validation,
        DesignConstraints(allowed_technologies=("PostgreSQL",)),
    )

    decision = next(
        d for d in proposal.decisions if d.decision_id == "ADR-tech-postgresql"
    )
    assert decision.external is True
    assert decision.status == "proposed"
    assert decision.requirement_ids == _ids(requirements, "FR-1")
    assert proposal.status == "draft"
    assert all(d.status in ("given", "proposed") for d in proposal.decisions)


def test_an_external_decision_cannot_be_built_with_another_status():
    with pytest.raises(DesignError) as caught:
        DecisionRecord(
            "ADR-x", "t", "c", "s", (), (), (), status="given", external=True
        )
    assert caught.value.reason_code == "external_decision_must_be_proposed"
    with pytest.raises(DesignError):
        DecisionRecord("ADR-x", "t", "c", "s", (), (), (), status="approved")


def test_forbidden_technology_is_a_violation():
    text = SHOP.replace("mostrare i prodotti", "mostrare i prodotti letti da Redis")
    requirements, validation = _built(text)
    forbidden = ArchitectureDesigner().design(
        requirements, validation, DesignConstraints(forbidden_technologies=("redis",))
    )
    allowed = ArchitectureDesigner().design(requirements, validation)

    assert forbidden.status == "invalid"
    assert [(v.kind, v.detail) for v in forbidden.violations] == [
        ("forbidden_technology", "redis")
    ]
    assert allowed.status == "draft"


# ── codice esistente ────────────────────────────────────────────────────────────────


def test_existing_graph_marks_reused_modified_and_new_and_removes_nothing():
    requirements, validation = _built(SHOP)
    graph = _Graph(
        nodes=("app.catalogo", "app.magazzino"),
        edges=(("app.catalogo", "app.magazzino"), ("app.catalogo", "app.fantasma")),
    )
    proposal = ArchitectureDesigner().design(
        requirements, validation, existing_graph=graph
    )

    state = {c.component_id: c.existing for c in proposal.components}
    assert state == {
        "catalogo": "modified",
        "magazzino": "reused",
        "negozio": "new",
        "ordini": "new",
        "pagamenti": "new",
    }
    assert _component(proposal, "magazzino").requirement_ids == ()
    # un componente riusato non è un orfano; un arco verso un nodo assente non entra
    assert proposal.orphan_component_ids == ()
    assert ("catalogo", "magazzino", "depends_on") in [
        (r.source, r.target, r.kind) for r in proposal.relations
    ]
    assert not [r for r in proposal.relations if "fantasma" in (r.source, r.target)]


# ── determinismo ed esportazione ────────────────────────────────────────────────────


def test_output_is_deterministic_and_sorted():
    requirements, validation = _built(SHOP)
    designer = ArchitectureDesigner()
    first = designer.design(requirements, validation)
    second = designer.design(requirements, validation)

    assert first == second
    assert json.dumps(first.to_json()) == json.dumps(second.to_json())
    assert designer.to_markdown(first) == designer.to_markdown(second)
    assert [c.component_id for c in first.components] == sorted(
        c.component_id for c in first.components
    )
    assert list(first.relations) == sorted(first.relations)
    assert [d.decision_id for d in first.decisions] == sorted(
        d.decision_id for d in first.decisions
    )
    assert ArchitectureProposal.from_json(first.to_json()) == first


def test_proposal_id_depends_on_requirements_constraints_and_style():
    requirements, validation = _built(SHOP)
    designer = ArchitectureDesigner()
    base = designer.design(requirements, validation)
    styled = designer.design(
        requirements, validation, DesignConstraints(style="layered")
    )
    other = designer.design(*_built(LOOSE))

    assert base.proposal_id.startswith("ARC-") and len(base.proposal_id) == 14
    assert len({base.proposal_id, styled.proposal_id, other.proposal_id}) == 3


def test_markdown_has_a_mermaid_diagram_and_the_traceability_table():
    requirements, validation = _built(LOOSE)
    designer = ArchitectureDesigner()
    proposal = designer.design(requirements, validation)
    markdown = designer.to_markdown(proposal)

    assert "```mermaid\ngraph TD" in markdown
    assert 'c_rubrica["Rubrica"]' in markdown
    assert "| Requisito | Componenti |" in markdown
    assert f"| {_ids(requirements, 'FR-1')[0]} | rubrica |" in markdown
    assert f"| {_ids(requirements, 'NFR-2')[0]} | **non coperto** |" in markdown
    assert "ADR-nfr-security" in markdown


def test_markdown_arrows_follow_the_relations():
    requirements, validation = _built(SHOP)
    designer = ArchitectureDesigner()
    markdown = designer.to_markdown(designer.design(requirements, validation))
    assert "    c_ordini --> c_catalogo" in markdown


def test_a_hostile_title_cannot_break_the_diagram():
    text = (
        '# App\n\n## Ordini"] --> x["rotto\n\n- FR-1: il sistema deve creare ordini\n'
    )
    requirements, validation = _built(text)
    designer = ArchitectureDesigner()
    markdown = designer.to_markdown(designer.design(requirements, validation))
    node = next(line for line in markdown.splitlines() if line.startswith("    c_"))
    assert node.count('"') == 2 and "-->" not in node


def test_design_reads_and_writes_no_file(tmp_path, monkeypatch):
    (tmp_path / "presente.txt").write_text("x", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    requirements, validation = _built(SHOP)
    designer = ArchitectureDesigner()
    designer.to_markdown(designer.design(requirements, validation))
    assert sorted(p.name for p in tmp_path.iterdir()) == ["presente.txt"]


def test_log_has_counts_and_no_requirement_text(caplog):
    text = SHOP.replace("mostrare i prodotti", f"mostrare i prodotti {SENTINEL}")
    requirements, validation = _built(text)
    with caplog.at_level(logging.DEBUG):
        ArchitectureDesigner().design(requirements, validation)
    events = [r for r in caplog.records if r.getMessage() == "specs_design"]
    assert events and events[0].fields["uncovered"] == 0
    assert SENTINEL not in " ".join(str(vars(record)) for record in caplog.records)


# ── modalità assistita ──────────────────────────────────────────────────────────────


def test_assist_off_never_calls_the_provider():
    provider = _Provider("{}")
    requirements, validation = _built(LOOSE)
    proposal = ArchitectureDesigner(assist=provider).design(requirements, validation)
    assert provider.requests == []
    assert proposal.assist_status == "not_requested"


def test_assist_on_without_a_provider_falls_back_to_rules():
    requirements, validation = _built(LOOSE)
    rules = ArchitectureDesigner().design(requirements, validation)
    assisted = ArchitectureDesigner(DesignOptions(assist=True)).design(
        requirements, validation
    )
    assert assisted.assist_status == "unavailable"
    assert assisted.components == rules.components


def test_assisted_component_covers_only_what_the_rules_left_open():
    requirements, validation = _built(LOOSE)
    open_id = _ids(requirements, "NFR-2")[0]
    provider = _Provider(
        json.dumps(
            {
                "components": [
                    {
                        "name": "Manutenzione",
                        "kind": "module",
                        "requirement_ids": [open_id],
                    },
                    {"name": "Vuoto", "kind": "module", "requirement_ids": []},
                ],
                "decisions": [
                    {
                        "title": "Cifratura",
                        "choice": "libreria da scegliere",
                        "alternatives": ["nessuna"],
                        "requirement_ids": [open_id],
                    }
                ],
            }
        )
    )
    proposal = ArchitectureDesigner(DesignOptions(assist=True), assist=provider).design(
        requirements, validation
    )

    added = _component(proposal, "manutenzione")
    assert (added.origin, added.needs_review) == ("assisted", True)
    assert proposal.assist_status == "used"
    assert open_id not in proposal.uncovered_requirement_ids
    assert proposal.orphan_component_ids == ("vuoto",)
    assert _component(proposal, "rubrica").origin == "rule"
    decision = next(d for d in proposal.decisions if d.origin == "assisted")
    assert decision.status == "proposed"
    # al modello vanno solo i requisiti scoperti, separati dalle istruzioni
    request = provider.requests[0]
    sent = json.loads(request.data)
    assert [item["id"] for item in sent["requirements"]] == list(
        _ids(requirements, "NFR-1", "NFR-2")
    )
    assert "cifrare" not in request.instructions


@pytest.mark.parametrize(
    "payload",
    [
        "non è json",
        "[]",
        '{"components": [{"name": "Rubrica", "requirement_ids": []}]}',
        '{"components": [{"name": "A", "requirement_ids": ["REQ-inesistente"]}]}',
        '{"components": [{"name": "A", "kind": "castello", "requirement_ids": []}]}',
        (
            '{"components": [{"name": "A", "requirement_ids": []}, '
            '{"name": "a", "requirement_ids": []}]}'
        ),
        '{"decisions": [{"title": "T", "choice": 3}]}',
        '{"components": "tutti"}',
    ],
)
def test_malformed_assisted_proposal_is_discarded_and_reported(payload):
    requirements, validation = _built(LOOSE)
    rules = ArchitectureDesigner().design(requirements, validation)
    proposal = ArchitectureDesigner(
        DesignOptions(assist=True), assist=_Provider(payload)
    ).design(requirements, validation)

    assert proposal.assist_status == "failed"
    assert proposal.assist_rejected == 1
    assert proposal.components == rules.components
    assert proposal.decisions == rules.decisions


def test_assisted_proposal_cannot_take_a_requirement_the_rules_covered():
    requirements, validation = _built(LOOSE)
    covered = _ids(requirements, "FR-1")[0]
    payload = json.dumps(
        {"components": [{"name": "Altro", "requirement_ids": [covered]}]}
    )
    proposal = ArchitectureDesigner(
        DesignOptions(assist=True), assist=_Provider(payload)
    ).design(requirements, validation)
    assert proposal.assist_status == "failed"
    assert [c.component_id for c in proposal.components] == ["rubrica"]


def test_provider_error_falls_back_to_rules():
    requirements, validation = _built(LOOSE)
    proposal = ArchitectureDesigner(
        DesignOptions(assist=True), assist=_Provider(error=AssistError())
    ).design(requirements, validation)
    assert proposal.assist_status == "failed"
    assert [c.component_id for c in proposal.components] == ["rubrica"]


def test_secret_in_a_requirement_is_redacted_before_reaching_the_provider():
    text = LOOSE.replace(
        "essere manutenibile da una persona sola",
        "essere configurabile con password=hunter2segreto",
    )
    requirements, validation = _built(text)
    provider = _Provider("{}")
    ArchitectureDesigner(DesignOptions(assist=True), assist=provider).design(
        requirements, validation
    )
    assert "hunter2segreto" not in provider.requests[0].data
    assert "<redacted>" in provider.requests[0].data
