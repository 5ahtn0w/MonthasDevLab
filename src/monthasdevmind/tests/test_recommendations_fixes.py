"""M7 — regressioni dalla revisione: ogni test fallisce senza la correzione corrispondente."""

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
    GenerationInput,
    RecommendationGenerator,
    Severity,
    Suggestion,
    dependents_from_graph,
)
from monthasdevmind.recommendations.history import RecommendationRepository

FILES = {
    "src/p/__init__.py": "",
    "src/p/base.py": "def normalizza(x):\n    return x\n",
    "src/p/medio.py": "from p.base import normalizza\n\ndef prepara(x):\n    return normalizza(x)\n",
    "src/p/solo.py": "X = 1\n",
}


def _graph():
    facts = [collect_python_facts(t, p) for p, t in FILES.items()]
    symbols = {p: extract_symbols(t, p).symbols for p, t in FILES.items()}
    return build_graph(facts, symbols, "snap")


def _report(*findings, status="ok"):
    return QualityReport(list(findings), [PluginResult("ast", status)])


def _f(rule, line=10, file="a.py", tool="ast"):
    return QualityFinding(file, line, 0, rule, "warning", "m", "x", tool)


def test_fix_testing_claim_tool_evidence_is_not_a_file_and_impact_not_measured():
    claim = Claim(
        "tests_for:helper", "not_covered", (Evidence("tool", "impact", detail="t"),)
    )
    (rec,) = (
        RecommendationGenerator()
        .generate(
            GenerationInput("s", claims=[("testing", claim)], dependents={"impact": 3})
        )
        .recommendations
    )
    assert rec.affected_files == ()
    assert rec.impact is None


def test_fix_agent_claim_and_impact_report_on_same_target_are_one_recommendation():
    graph = _graph()
    report = ImpactAnalyzer(graph, search=lambda n: []).analyze(["normalizza"])
    claim = Claim("tests_for:normalizza", "not_covered", (Evidence("tool", "impact"),))
    result = RecommendationGenerator().generate(
        GenerationInput(
            "s",
            impacts=[report],
            claims=[("testing", claim)],
            target_aliases={"normalizza": ",".join(report.targets)},
        )
    )
    assert len(result.recommendations) == 1


def test_fix_known_and_unknown_test_coverage_share_fingerprint():
    unknown = Claim("tests_for:t", "unknown", (Evidence("tool", "impact"),))
    missing = Claim("tests_for:t", "not_covered", (Evidence("tool", "impact"),))
    gen = RecommendationGenerator()
    (a,) = gen.generate(
        GenerationInput("s1", claims=[("testing", unknown)])
    ).recommendations
    (b,) = gen.generate(
        GenerationInput("s2", claims=[("testing", missing)])
    ).recommendations
    assert a.fingerprint == b.fingerprint
    assert a.hypothesis and not b.hypothesis


class _Adapter:
    name = "llm"

    def suggest(self, recommendations):
        return [
            Suggestion(
                Category.STYLE,
                Severity.LOW,
                "t",
                "descrizione",
                "x",
                (),
                "soluzione concreta",
                ("verifica",),
            )
        ]


def test_fix_adapter_proposed_solution_is_kept():
    result = RecommendationGenerator(adapter=_Adapter()).generate(GenerationInput("s"))
    assert result.recommendations[0].proposed_solution == "soluzione concreta"


def test_fix_truncated_impact_without_tests_is_hypothesis():
    graph = _graph()
    report = ImpactAnalyzer(graph, search=lambda n: []).analyze(["normalizza"])
    report.truncated = True
    (rec,) = (
        RecommendationGenerator()
        .generate(GenerationInput("s", impacts=[report]))
        .recommendations
    )
    assert rec.hypothesis and rec.change_risk is None


def test_fix_skipped_unknown_rule_makes_result_incomplete():
    result = RecommendationGenerator().generate(
        GenerationInput("s", quality=_report(_f("MDM001"), _f("XYZ9")))
    )
    assert not result.complete


def test_fix_verification_uses_original_rule_ids_and_all_findings():
    report = _report(_f("MDM003"), _f("ruff:C901", tool="ruff"))
    (rec,) = (
        RecommendationGenerator()
        .generate(GenerationInput("s", quality=report))
        .recommendations
    )
    step = rec.verification_steps[0]
    assert "MDM003" in step and "ruff:C901" in step and "--max-findings 10000" in step
    assert "nessun finding complexity" not in step


def test_fix_duplicate_evidence_counted_as_deduplicated():
    result = RecommendationGenerator().generate(
        GenerationInput("s", quality=_report(_f("MDM001"), _f("MDM001")))
    )
    assert result.deduplicated == 1


def test_fix_dependents_zero_for_graph_files_none_for_unknown():
    deps = dependents_from_graph(_graph())
    assert deps["src/p/solo.py"] == 0
    gen = RecommendationGenerator()
    known = gen.generate(
        GenerationInput(
            "s", quality=_report(_f("MDM001", file="src/p/solo.py")), dependents=deps
        )
    )
    unknown = gen.generate(
        GenerationInput(
            "s", quality=_report(_f("MDM001", file="fuori.py")), dependents=deps
        )
    )
    assert known.recommendations[0].impact == 0
    assert unknown.recommendations[0].impact is None


def _result(snapshot):
    return RecommendationGenerator().generate(
        GenerationInput(snapshot, quality=_report(_f("MDM001")))
    )


def test_fix_reverted_fix_on_seen_snapshot_is_a_regression_then_idempotent(tmp_path):
    repo = RecommendationRepository(tmp_path / "h.sqlite", project_id="p")
    (stream,) = repo.record_snapshot(_result("s1"), actor="t").created
    repo.append(stream, "accepted", expected_version=1, actor="a", origin="o")
    repo.append(stream, "implemented", expected_version=2, actor="a", origin="o")
    repo.record_snapshot(
        _result("s2"), actor="t"
    )  # snapshot «corretto»: rinasce come regressione
    views = repo.views()
    again = repo.record_snapshot(
        _result("s1"), actor="t"
    )  # correzione annullata: stesso contenuto
    assert again.created == [] and len(repo.views()) == len(views)
    third = repo.record_snapshot(_result("s1"), actor="t")
    assert third.unchanged and not third.regressions


def test_fix_regression_on_seen_snapshot_after_implemented(tmp_path):
    repo = RecommendationRepository(tmp_path / "h.sqlite", project_id="p")
    (stream,) = repo.record_snapshot(_result("s1"), actor="t").created
    repo.append(stream, "accepted", expected_version=1, actor="a", origin="o")
    repo.append(stream, "implemented", expected_version=2, actor="a", origin="o")
    summary = repo.record_snapshot(_result("s1"), actor="t")
    assert len(summary.regressions) == 1
    assert repo.record_snapshot(_result("s1"), actor="t").regressions == []


def test_fix_view_json_status_matches_nested_recommendation(tmp_path):
    repo = RecommendationRepository(tmp_path / "h.sqlite", project_id="p")
    (stream,) = repo.record_snapshot(_result("s1"), actor="t").created
    repo.append(stream, "accepted", expected_version=1, actor="a", origin="o")
    doc = repo.get(stream).to_json()
    assert doc["status"] == doc["recommendation"]["status"] == "accepted"


def test_fix_regression_stream_name_unique_after_purge(tmp_path):
    from datetime import UTC, datetime

    repo = RecommendationRepository(tmp_path / "h.sqlite", project_id="p")
    (first,) = repo.record_snapshot(_result("s1"), actor="t").created
    repo.append(first, "accepted", expected_version=1, actor="a", origin="o")
    repo.append(first, "implemented", expected_version=2, actor="a", origin="o")
    (second,) = repo.record_snapshot(_result("s2"), actor="t").regressions
    repo.append(second, "rejected", expected_version=1, actor="a", origin="o")
    repo.purge_terminal_before(datetime(2100, 1, 1, tzinfo=UTC), actor="owner")
    created = repo.record_snapshot(_result("s3"), actor="t").created
    assert created and created[0] not in (first, second)


def test_fix_security_agent_incomplete_when_claims_capped():
    import asyncio

    from monthasdevmind.agents.base import AgentContext, AgentRequest, run_agent
    from monthasdevmind.agents.specialists import EVIDENCE_CAP, SecurityAgent

    findings = [
        {"file": f"f{i}.py", "line": 1, "rule": "dynamic_eval", "call": "eval"}
        for i in range(EVIDENCE_CAP + 3)
    ]

    class Tools:
        async def call(self, tool, args):
            return {
                "findings": findings,
                "total": len(findings),
                "python_files_scanned": len(findings),
                "unreadable": [],
                "not_covered": [],
            }

        def names(self):
            return ("risky_calls",)

    request = AgentRequest("r1", "sicurezza", {})
    result = asyncio.run(
        run_agent(SecurityAgent(), request, AgentContext(tools=Tools()))
    )
    assert result.complete is False


def test_fix_javascript_calls_unavailable_without_tests_is_hypothesis():
    report = ImpactAnalyzer(_graph(), search=lambda n: []).analyze(["normalizza"])
    report.unavailable = ("javascript_calls",)
    (rec,) = (
        RecommendationGenerator()
        .generate(GenerationInput("s", impacts=[report]))
        .recommendations
    )
    assert rec.hypothesis and rec.change_risk is None
