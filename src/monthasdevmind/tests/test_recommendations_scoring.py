"""F029 — punteggio delle raccomandazioni."""

import dataclasses
import json
import math

import pytest

from monthasdevmind.recommendations.generator import (
    Category,
    Confidence,
    Effort,
    Recommendation,
    Severity,
)
from monthasdevmind.recommendations.scoring import (
    PROFILES,
    RecommendationScorer,
    ScoringConfigError,
    ScoringPolicy,
)

WEIGHTS = {"severity": 35, "confidence": 20, "impact": 20, "cost": 10, "risk": 15}


def _rec(rid="rec-a", **kw):
    base = {
        "id": rid,
        "fingerprint": "f-" + rid,
        "snapshot_id": "s",
        "rule_id": "MDM001",
        "source": "ast",
        "category": Category.MAINTAINABILITY,
        "severity": Severity.HIGH,
        "title": "titolo segreto da non esporre",
        "description": "d",
        "target": "a.py::f",
        "affected_files": ("a.py",),
        "evidence": (),
        "proposed_solution": "p",
        "verification_steps": ("v",),
        "confidence": Confidence.HIGH,
        "hypothesis": False,
        "effort": Effort.SMALL,
        "impact": 3,
        "change_risk": "high",
    }
    base.update(kw)
    return Recommendation(**base)


def _policy(**kw):
    return ScoringPolicy(
        kw.pop("profile", "t"), kw.pop("weights", WEIGHTS), impact_cap=15, **kw
    )


def test_scoring_formula_matches_hand_computation():
    (s,) = RecommendationScorer(_policy()).rank([_rec()])
    # severity 0.8·35 + confidence 1·20 + impact log2(4)/log2(16)=0.5·20 + cost 1·10 + risk 1·15
    assert s.score == 83.0
    by = {f.name: f for f in s.breakdown.factors}
    assert by["impact"].value == 0.5 and by["impact"].contribution == 10.0
    assert s.breakdown.recompute() == s.score
    assert s.priority == "P1"
    assert s.breakdown.policy_version == "scoring-1"


def test_scoring_missing_factors_are_neutral_flagged_and_penalized():
    rec = _rec(impact=None, change_risk=None)
    plain = RecommendationScorer(_policy()).rank([rec])[0]
    by = {f.name: f for f in plain.breakdown.factors}
    assert (
        by["impact"].missing and by["impact"].value == 0.5 and by["impact"].raw is None
    )
    assert by["risk"].missing and not by["severity"].missing
    assert plain.score == 28 + 20 + 10 + 10 + 7.5
    assert "non misurati: impact, risk" in plain.rank_reason
    penalized = RecommendationScorer(_policy(missing_penalty=5)).rank([rec])[0]
    assert penalized.score == plain.score - 10
    assert penalized.breakdown.recompute() == penalized.score


@pytest.mark.parametrize(
    ("weights", "code"),
    [
        ({**WEIGHTS, "severity": math.nan}, "invalid_weight"),
        ({**WEIGHTS, "severity": math.inf}, "invalid_weight"),
        ({**WEIGHTS, "severity": True}, "invalid_weight"),
        ({**WEIGHTS, "severity": "35"}, "invalid_weight"),
        ({**WEIGHTS, "severity": -1}, "negative_weight"),
        (dict.fromkeys(WEIGHTS, 0), "zero_weights"),
        (
            {k: v for k, v in WEIGHTS.items() if k != "risk"},
            "weights_must_cover_factors",
        ),
        ({**WEIGHTS, "eta": 1}, "weights_must_cover_factors"),
    ],
)
def test_scoring_invalid_weights_rejected(weights, code):
    with pytest.raises(ScoringConfigError) as error:
        ScoringPolicy("x", weights)
    assert error.value.code == code


@pytest.mark.parametrize(
    ("kw", "code"),
    [
        ({"missing_value": 1.5}, "invalid_missing_value"),
        ({"missing_value": math.nan}, "invalid_missing_value"),
        ({"missing_penalty": -1}, "invalid_missing_penalty"),
        ({"impact_cap": 0}, "invalid_impact_cap"),
        ({"impact_cap": True}, "invalid_impact_cap"),
        ({"thresholds": (50, 70, 30)}, "invalid_thresholds"),
        ({"thresholds": (110, 50, 30)}, "invalid_thresholds"),
    ],
)
def test_scoring_invalid_policy_ranges_rejected(kw, code):
    with pytest.raises(ScoringConfigError) as error:
        ScoringPolicy("x", WEIGHTS, **kw)
    assert error.value.code == code


def test_scoring_policy_from_mapping_validates_keys():
    policy = ScoringPolicy.from_mapping({"profile": "mio", "weights": WEIGHTS})
    assert policy.normalized["severity"] == 0.35
    with pytest.raises(ScoringConfigError, match="unknown_policy_key"):
        ScoringPolicy.from_mapping({"weights": WEIGHTS, "learn": True})
    with pytest.raises(ScoringConfigError, match="weights_must_cover_factors"):
        ScoringPolicy.from_mapping({"weights": [1, 2]})


def test_scoring_tie_break_by_id_and_stable():
    recs = [_rec("rec-c"), _rec("rec-a"), _rec("rec-b")]
    ranked = RecommendationScorer(_policy()).rank(recs)
    assert [s.recommendation.id for s in ranked] == ["rec-a", "rec-b", "rec-c"]
    assert [s.rank for s in ranked] == [1, 2, 3]
    assert ranked == RecommendationScorer(_policy()).rank(reversed(recs))


def test_scoring_profiles_reorder_without_mutating_recommendations():
    big = _rec("rec-big", severity=Severity.CRITICAL, effort=Effort.LARGE, impact=40)
    quick = _rec("rec-quick", severity=Severity.MEDIUM, effort=Effort.SMALL, impact=0)
    before = [big.to_json(), quick.to_json()]
    risk = RecommendationScorer(PROFILES["risk_first"]).rank([big, quick])
    wins = RecommendationScorer(PROFILES["quick_wins"]).rank([big, quick])
    assert risk[0].recommendation.id == "rec-big"
    assert wins[0].recommendation.id == "rec-quick"
    assert [big.to_json(), quick.to_json()] == before
    assert risk[0].recommendation is big
    with pytest.raises(dataclasses.FrozenInstanceError):
        big.severity = Severity.LOW  # type: ignore[misc]


def test_scoring_boundaries_zero_and_hundred():
    top = _rec(severity=Severity.CRITICAL, impact=10_000)
    assert RecommendationScorer(_policy()).rank([top])[0].score == 100.0
    low = _rec(
        severity=Severity.INFO,
        confidence=Confidence.LOW,
        effort=None,
        impact=None,
        change_risk=None,
    )
    floor = RecommendationScorer(_policy(missing_penalty=100)).rank([low])[0]
    assert floor.score == 0.0 and floor.priority == "P4"
    assert floor.breakdown.recompute() == 0.0


def test_scoring_priority_is_separate_from_severity():
    rec = _rec(
        severity=Severity.CRITICAL,
        confidence=Confidence.LOW,
        effort=Effort.LARGE,
        impact=0,
        change_risk="low",
    )
    s = RecommendationScorer(_policy()).rank([rec])[0]
    assert s.recommendation.severity is Severity.CRITICAL
    assert s.priority != "P1"


def test_scoring_breakdown_exposes_no_recommendation_text():
    s = RecommendationScorer(_policy()).rank([_rec()])[0]
    text = json.dumps(s.breakdown.to_json())
    assert "segreto" not in text and "titolo" not in text


def test_scoring_invalid_recommendation_values_rejected():
    with pytest.raises(ScoringConfigError, match="invalid_impact"):
        RecommendationScorer(_policy()).rank([_rec(impact=-1)])
    with pytest.raises(ScoringConfigError, match="invalid_change_risk"):
        RecommendationScorer(_policy()).rank([_rec(change_risk="enorme")])
