"""F016 — analisi d'impatto."""

from dataclasses import dataclass

import pytest

from monthasdevmind.intelligence.dependencies import collect_python_facts
from monthasdevmind.intelligence.graph import build_graph
from monthasdevmind.intelligence.impact import (
    AmbiguousTargetError,
    ImpactAnalyzer,
    TargetNotFoundError,
)
from monthasdevmind.intelligence.symbols import extract_symbols

FILES = {
    "src/p/__init__.py": "",
    "src/p/base.py": "def normalizza(x):\n    return x\n\ndef salva(x):\n    return x\n",
    "src/p/medio.py": "from p.base import normalizza\n\ndef prepara(x):\n    return normalizza(x)\n",
    "src/p/alto.py": "from p.medio import prepara\n\ndef esegue(x):\n    return prepara(x)\n",
    "src/p/ciclo_a.py": "import p.ciclo_b\n\ndef salva():\n    return 1\n",
    "src/p/ciclo_b.py": "import p.ciclo_a\n",
    "src/p/classe.py": "class S:\n    def a(self):\n        return self.b()\n    def b(self):\n        return 2\n",
    "tests/test_medio.py": "from p.medio import prepara\n\ndef test_prepara():\n    assert prepara(1) == 1\n",
}


def _graph(files=FILES):
    facts = [collect_python_facts(text, path) for path, text in files.items()]
    symbols = {
        path: extract_symbols(text, path).symbols for path, text in files.items()
    }
    return build_graph(facts, symbols, "snap")


@dataclass
class _Hit:
    path: str
    start_line: int


def test_impact_direct_and_transitive_dependents_are_confirmed_with_a_path():
    report = ImpactAnalyzer(_graph()).analyze(["normalizza"])
    found = {item.node_id: item for item in report.confirmed_impacts}
    assert found["symbol:p.medio.prepara"].depth == 1
    assert found["symbol:p.alto.esegue"].depth == 2
    path = found["symbol:p.alto.esegue"].path
    assert path == (
        "symbol:p.alto.esegue",
        "symbol:p.medio.prepara",
        "symbol:p.base.normalizza",
    )
    assert all(item.confidence == "confirmed" for item in report.confirmed_impacts)


def test_impact_every_confirmed_impact_is_rebuildable_in_the_graph():
    graph = _graph()
    report = ImpactAnalyzer(graph).analyze(["p.base"])
    edges = {(e.source, e.target) for e in graph.edges()}
    for item in report.confirmed_impacts:
        for a, b in zip(item.path, item.path[1:], strict=False):
            assert (a, b) in edges


def test_impact_inferences_are_labelled_potential():
    report = ImpactAnalyzer(_graph()).analyze(["p.classe.S.b"])
    assert not report.confirmed_impacts
    assert [(i.node_id, i.confidence) for i in report.potential_impacts] == [
        ("symbol:p.classe.S.a", "potential")
    ]


def test_impact_cycle_is_reported_as_a_risk_without_looping():
    report = ImpactAnalyzer(_graph()).analyze(["p.ciclo_a"])
    assert any("ciclo" in risk for risk in report.risks)
    assert "module:p.ciclo_b" in {i.node_id for i in report.confirmed_impacts}


def test_impact_ambiguous_and_missing_targets_give_candidates():
    with pytest.raises(AmbiguousTargetError) as ambiguous:
        ImpactAnalyzer(_graph()).analyze(["salva"])
    assert ambiguous.value.candidates == (
        "symbol:p.base.salva",
        "symbol:p.ciclo_a.salva",
    )
    with pytest.raises(TargetNotFoundError) as missing:
        ImpactAnalyzer(_graph()).analyze(["prepar"])
    assert "symbol:p.medio.prepara" in missing.value.candidates


def test_impact_related_tests_by_graph_and_by_search():
    def search(name):
        return [_Hit("tests/test_extra.py", 3), _Hit("docs/guida.md", 7)]

    report = ImpactAnalyzer(_graph(), search=search).analyze(["normalizza"])
    tests = {item.file: item.confidence for item in report.related_tests}
    assert tests == {
        "tests/test_medio.py": "confirmed",
        "tests/test_extra.py": "potential",
    }
    assert [d.file for d in report.documentation] == ["docs/guida.md"]
    assert report.documentation[0].confidence == "potential"
    assert any("tests/test_medio.py" in r for r in report.recommendations)


def test_impact_truncation_is_flagged():
    report = ImpactAnalyzer(_graph()).analyze(["normalizza"], max_depth=1)
    assert report.truncated
    assert "symbol:p.alto.esegue" not in {i.node_id for i in report.confirmed_impacts}


def test_impact_search_backend_unavailable_is_a_section_not_a_conclusion():
    def broken(name):
        raise RuntimeError("indice non pronto")

    for analyzer in (ImpactAnalyzer(_graph()), ImpactAnalyzer(_graph(), search=broken)):
        report = analyzer.analyze(["normalizza"])
        assert report.unavailable == ("documentation", "related_tests_search")
        assert report.confirmed_impacts  # il resto del report c'è


def test_impact_report_is_deterministic():
    first = ImpactAnalyzer(_graph()).analyze(["p.base"]).to_json()
    second = (
        ImpactAnalyzer(_graph(dict(reversed(list(FILES.items())))))
        .analyze(["p.base"])
        .to_json()
    )
    assert first == second


def test_impact_short_names_also_match_modules():
    report = ImpactAnalyzer(_graph()).analyze(["medio"])
    assert report.targets == ("module:p.medio",)
    assert "symbol:p.alto.esegue" in {i.node_id for i in report.confirmed_impacts}
