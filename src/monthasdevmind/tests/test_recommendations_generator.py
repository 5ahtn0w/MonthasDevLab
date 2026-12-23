"""F028 — generatore di raccomandazioni."""

from dataclasses import dataclass

import pytest

from monthasdevmind.agents.base import Claim, Evidence
from monthasdevmind.intelligence.dependencies import collect_python_facts
from monthasdevmind.intelligence.graph import build_graph
from monthasdevmind.intelligence.impact import ImpactAnalyzer
from monthasdevmind.intelligence.quality import (
    PluginResult,
    QualityFinding,
    QualityReport,
)
from monthasdevmind.intelligence.symbols import extract_symbols
from monthasdevmind.recommendations.generator import (
    Category,
    Confidence,
    GenerationInput,
    RecommendationGenerator,
    Severity,
    Suggestion,
    dependents_from_graph,
)

FILES = {
    "src/p/__init__.py": "",
    "src/p/base.py": "def normalizza(x):\n    return x\n",
    "src/p/medio.py": "from p.base import normalizza\n\ndef prepara(x):\n    return normalizza(x)\n",
    "src/p/alto.py": "from p.medio import prepara\n\ndef esegue(x):\n    return prepara(x)\n",
    "tests/test_medio.py": "from p.medio import prepara\n\ndef test_prepara():\n    assert prepara(1) == 1\n",
}


UNTESTED = {k: v for k, v in FILES.items() if not k.startswith("tests/")}


def _graph(files=FILES):
    facts = [collect_python_facts(t, p) for p, t in files.items()]
    symbols = {p: extract_symbols(t, p).symbols for p, t in files.items()}
    return build_graph(facts, symbols, "snap")


def _finding(rule, line=10, file="src/p/a.py", message="funzione f troppo lunga", **kw):
    severity = kw.pop("severity", "warning")
    return QualityFinding(
        file,
        line,
        0,
        rule,
        severity,
        message,
        kw.pop("evidence", "x"),
        kw.pop("tool", "ast"),
    )


def _report(*findings, status="ok"):
    return QualityReport(list(findings), [PluginResult("ast", status)])


def _symbol_at(symbols):
    def at(file, line):
        for (f, start, end), name in symbols.items():
            if f == file and start <= line <= end:
                return name
        return None

    return at


SYMBOLS = _symbol_at({("src/p/a.py", 5, 40): "p.a.f", ("src/p/a.py", 50, 90): "p.a.g"})


def _gen(**kw):
    return RecommendationGenerator(symbol_at=kw.pop("symbol_at", SYMBOLS), **kw)


def test_generator_single_finding_gives_actionable_recommendation_with_evidence():
    result = _gen().generate(GenerationInput("s1", quality=_report(_finding("MDM001"))))
    assert result.complete
    (rec,) = result.recommendations
    assert rec.category is Category.MAINTAINABILITY
    assert rec.severity is Severity.MEDIUM
    assert rec.target == "src/p/a.py::p.a.f"
    assert rec.affected_files == ("src/p/a.py",)
    assert rec.evidence[0].line == 10 and rec.evidence[0].ref == "MDM001"
    assert rec.verification_steps and "80 righe" in rec.verification_steps[0]
    assert rec.confidence is Confidence.HIGH and not rec.hypothesis
    assert rec.id.startswith("rec-") and len(rec.id) == 20
    assert "patch" not in rec.to_json()


def test_generator_related_findings_same_rule_same_symbol_merge_into_one():
    report = _report(
        _finding("MDM007", 12, message="except nudo"),
        _finding("MDM007", 30, message="except nudo"),
        _finding("MDM007", 60, message="except nudo"),
    )
    result = _gen().generate(GenerationInput("s1", quality=report))
    by_target = {r.target: r for r in result.recommendations}
    assert set(by_target) == {"src/p/a.py::p.a.f", "src/p/a.py::p.a.g"}
    assert [e.line for e in by_target["src/p/a.py::p.a.f"].evidence] == [12, 30]
    assert by_target["src/p/a.py::p.a.f"].category is Category.ERROR_HANDLING


def test_generator_different_rules_on_same_symbol_stay_distinct():
    report = _report(_finding("MDM001"), _finding("MDM003", message="complessa"))
    result = _gen().generate(GenerationInput("s1", quality=report))
    assert sorted(r.rule_id for r in result.recommendations) == ["MDM001", "complexity"]


def test_generator_equivalent_rules_across_tools_share_canonical_rule():
    report = _report(
        _finding("MDM003", 10, message="complessa"),
        _finding("ruff:C901", 10, tool="ruff", message="too complex"),
        _finding("MDM002", 50, message="parametri"),
        _finding("ruff:PLR0913", 50, tool="ruff", message="too many arguments"),
    )
    result = _gen().generate(GenerationInput("s1", quality=report))
    assert result.skipped == 0
    by_rule = {(r.rule_id, r.target): r for r in result.recommendations}
    assert set(by_rule) == {
        ("complexity", "src/p/a.py::p.a.f"),
        ("parameters", "src/p/a.py::p.a.g"),
    }
    assert len(by_rule[("complexity", "src/p/a.py::p.a.f")].evidence) == 2


def test_generator_duplicate_evidence_counted_once_and_cycle_from_two_sources_deduplicated():
    cycle = _finding(
        "MDM005",
        1,
        file="src/p/ciclo_a.py",
        message="ciclo fra moduli",
        evidence="cycle=p.ciclo_a -> p.ciclo_b",
        tool="graph",
    )
    claim = Claim(
        "module_cycles",
        "present",
        (Evidence("module", "module:p.ciclo_b -> module:p.ciclo_a"),),
    )
    result = _gen().generate(
        GenerationInput(
            "s1",
            quality=_report(cycle, cycle, _finding("MDM001"), _finding("MDM001")),
            claims=[("architect", claim)],
        )
    )
    cycles = [r for r in result.recommendations if r.rule_id == "MDM005"]
    assert len(cycles) == 1
    assert cycles[0].target == "cycle:p.ciclo_a,p.ciclo_b"
    assert {e.kind for e in cycles[0].evidence} == {"finding", "claim"}
    (long,) = [r for r in result.recommendations if r.rule_id == "MDM001"]
    assert len(long.evidence) == 1


def test_generator_dead_code_candidate_is_hypothesis_never_fact():
    result = _gen().generate(
        GenerationInput("s1", quality=_report(_finding("MDM006", severity="info")))
    )
    (rec,) = result.recommendations
    assert rec.hypothesis and rec.confidence is Confidence.LOW
    assert rec.description.startswith("Ipotesi")


def test_generator_impact_without_tests_search_is_hypothesis_not_missing_tests():
    report = ImpactAnalyzer(_graph(UNTESTED)).analyze(["normalizza"])  # ricerca assente
    assert "related_tests_search" in report.unavailable
    result = _gen().generate(GenerationInput("s1", impacts=[report]))
    (rec,) = result.recommendations
    assert rec.rule_id == "IMP001" and rec.hypothesis
    assert "Verificare" in rec.title
    assert rec.change_risk is None
    assert not result.complete


@dataclass
class _Hit:
    path: str
    start_line: int


def test_generator_impact_with_search_and_no_tests_is_factual_with_dependents():
    report = ImpactAnalyzer(_graph(UNTESTED), search=lambda name: []).analyze(
        ["normalizza"]
    )
    assert not report.related_tests and not report.unavailable
    result = _gen().generate(GenerationInput("s1", impacts=[report]))
    (rec,) = result.recommendations
    assert rec.rule_id == "IMP001" and not rec.hypothesis
    assert rec.impact == len(report.confirmed_impacts) >= 2
    assert rec.change_risk == "high"
    assert result.complete


def test_generator_impact_with_tests_found_gives_no_test_recommendation():
    search = lambda name: [_Hit("tests/test_medio.py", 1)]
    report = ImpactAnalyzer(_graph(), search=search).analyze(["normalizza"])
    assert report.related_tests
    assert (
        _gen().generate(GenerationInput("s1", impacts=[report])).recommendations == ()
    )


def test_generator_agent_verdict_unknown_never_becomes_not_covered():
    unknown = Claim("tests_for:f", "unknown", (Evidence("tool", "impact"),))
    missing = Claim("tests_for:g", "not_covered", (Evidence("tool", "impact"),))
    result = _gen().generate(
        GenerationInput("s1", claims=[("testing", unknown), ("testing", missing)])
    )
    by_target = {r.target: r for r in result.recommendations}
    assert by_target["f"].hypothesis and by_target["f"].rule_id == "IMP001"
    assert not by_target["g"].hypothesis and by_target["g"].rule_id == "IMP001"


def test_generator_security_claim_becomes_high_security_recommendation():
    claim = Claim(
        "risk:src/p/a.py:55",
        "dynamic_eval",
        (Evidence("file", "src/p/a.py", 55, "eval"),),
    )
    (rec,) = (
        _gen()
        .generate(GenerationInput("s1", claims=[("security", claim)]))
        .recommendations
    )
    assert rec.category is Category.SECURITY and rec.severity is Severity.HIGH
    assert rec.target == "src/p/a.py::p.a.g"


def test_generator_id_deterministic_within_snapshot_and_fingerprint_survives_line_shift():
    first = _gen().generate(
        GenerationInput("s1", quality=_report(_finding("MDM001", 10)))
    )
    again = _gen().generate(
        GenerationInput("s1", quality=_report(_finding("MDM001", 10)))
    )
    assert first.to_json() == again.to_json()
    shifted = _gen().generate(
        GenerationInput("s2", quality=_report(_finding("MDM001", 14)))
    )
    (a,), (b,) = first.recommendations, shifted.recommendations
    assert a.fingerprint == b.fingerprint
    assert a.id != b.id


def test_generator_unknown_rule_skipped_with_diagnostic():
    result = _gen().generate(GenerationInput("s1", quality=_report(_finding("XYZ9"))))
    assert result.recommendations == ()
    assert result.skipped == 1
    assert [d.code for d in result.diagnostics] == ["unknown_rule"]


def test_generator_partial_quality_with_zero_recommendations_is_not_complete():
    result = _gen().generate(
        GenerationInput("s1", quality=_report(status="unavailable"))
    )
    assert result.recommendations == ()
    assert not result.complete
    assert "quality_incomplete" in [d.code for d in result.diagnostics]


class _Broken:
    name = "llm"

    def suggest(self, recommendations):
        raise TimeoutError("down")


class _Fake:
    name = "llm"

    def __init__(self, suggestions):
        self.suggestions = suggestions

    def suggest(self, recommendations):
        return self.suggestions


def _suggestion(**kw):
    base = {
        "category": Category.MAINTAINABILITY,
        "severity": Severity.LOW,
        "title": "Rinominare f",
        "description": "nome poco chiaro",
        "target": "src/p/a.py::p.a.f",
        "affected_files": ("src/p/a.py",),
        "proposed_solution": "rinominare",
        "verification_steps": ("grep del vecchio nome: 0",),
    }
    base.update(kw)
    return Suggestion(**base)


def test_generator_failed_adapter_keeps_baseline_and_declares_it():
    result = _gen(adapter=_Broken()).generate(
        GenerationInput("s1", quality=_report(_finding("MDM001")))
    )
    assert [r.rule_id for r in result.recommendations] == ["MDM001"]
    assert [d.code for d in result.diagnostics] == ["adapter_failed"]
    assert not result.complete


def test_generator_adapter_suggestion_without_known_evidence_is_hypothesis():
    base = _gen().generate(GenerationInput("s1", quality=_report(_finding("MDM001"))))
    key = base.recommendations[0].evidence[0].key
    adapter = _Fake(
        [
            _suggestion(),
            _suggestion(target="x", evidence_keys=(key,)),
            _suggestion(target="y", evidence_keys=("finding|inventata|z|1",)),
            _suggestion(target="z", verification_steps=()),
        ]
    )
    result = _gen(adapter=adapter).generate(
        GenerationInput("s1", quality=_report(_finding("MDM001")))
    )
    by_target = {r.target: r for r in result.recommendations if r.source == "llm"}
    assert by_target["src/p/a.py::p.a.f"].hypothesis
    assert not by_target["x"].hypothesis and by_target["x"].evidence[0].key == key
    assert by_target["y"].hypothesis  # evidenza citata ma mai raccolta
    assert "z" not in by_target
    assert "no_verification_steps" in [d.code for d in result.diagnostics]
    assert result.complete


def test_generator_every_recommendation_has_verification_and_evidence_or_hypothesis():
    report = _report(
        _finding("MDM000", 1, severity="error"),
        _finding("MDM001"),
        _finding("MDM006", 60, severity="info"),
        _finding(
            "ruff:F401", 3, severity="error", tool="ruff", message="import inutilizzato"
        ),
        _finding("ruff:S307", 70, tool="ruff", message="eval"),
    )
    impact = ImpactAnalyzer(_graph(UNTESTED)).analyze(["normalizza"])
    result = _gen().generate(GenerationInput("s1", quality=report, impacts=[impact]))
    assert len(result.recommendations) == 6
    for rec in result.recommendations:
        assert rec.verification_steps
        assert rec.evidence or rec.hypothesis
        assert not rec.hypothesis or rec.confidence is Confidence.LOW
    cats = {r.rule_id: r.category for r in result.recommendations}
    assert cats["ruff:F401"] is Category.CORRECTNESS
    assert cats["ruff:S307"] is Category.SECURITY
    severities = [r.severity for r in result.recommendations]
    order = list(Severity)
    assert severities == sorted(severities, key=order.index)


def test_generator_secrets_in_finding_text_are_redacted():
    token = "ghp_" + "A1b2C3d4" * 5
    result = _gen().generate(
        GenerationInput(
            "s1",
            quality=_report(
                _finding("MDM001", message=f"f usa {token}", evidence=token)
            ),
        )
    )
    text = str(result.to_json())
    assert token not in text and "<redacted>" in text


def test_generator_dependents_from_graph_count_distinct_importers():
    deps = dependents_from_graph(_graph())
    assert deps["src/p/base.py"] == 1
    assert deps["src/p/medio.py"] == 2  # alto e il test
    result = _gen().generate(
        GenerationInput(
            "s1",
            quality=_report(_finding("MDM001", file="src/p/medio.py")),
            dependents=deps,
        )
    )
    assert result.recommendations[0].impact == 2
    unmeasured = _gen().generate(
        GenerationInput("s1", quality=_report(_finding("MDM001")))
    )
    assert unmeasured.recommendations[0].impact is None


def test_generator_recommendation_json_roundtrip():
    from monthasdevmind.recommendations.generator import Recommendation

    (rec,) = (
        _gen()
        .generate(GenerationInput("s1", quality=_report(_finding("MDM001"))))
        .recommendations
    )
    assert Recommendation.from_json(rec.to_json()).to_json() == rec.to_json()
    with pytest.raises(ValueError, match="invalid_recommendation"):
        Recommendation.from_json({"id": "x"})
