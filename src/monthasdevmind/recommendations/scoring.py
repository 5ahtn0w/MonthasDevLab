"""F029 — punteggio delle raccomandazioni: formula trasparente, riproducibile dal breakdown.

Formula (``POLICY_VERSION`` = ``scoring-1``, senza machine learning):

1. ogni fattore è portato in [0, 1], più alto = più prioritario:

   | fattore | da | valori |
   |---|---|---|
   | severity | ``Recommendation.severity`` | critical 1.0, high 0.8, medium 0.5, low 0.25, info 0.1 |
   | confidence | ``confidence`` | high 1.0, medium 0.6, low 0.3 |
   | impact | ``impact`` (dipendenti confermati) | log2(1+d) / log2(1+impact_cap), al massimo 1 |
   | cost | ``effort`` (tabella per regola di F028, non stimato) | small 1.0, medium 0.6, large 0.3 |
   | risk | ``change_risk`` (esposizione a regressioni) | high 1.0, medium 0.6, low 0.3 |

2. un fattore non misurato (``None``) vale ``missing_value`` (neutro, default 0.5), è marcato
   ``missing`` nel breakdown e costa ``missing_penalty`` punti: mai una stima inventata;
3. pesi normalizzati ``w_i / Σw``; contributo ``c_i = round(100 · w_i/Σw · v_i, 4)``;
4. ``score = round(clamp(Σc_i − penalità, 0, 100), 2)``: rifacendo la somma dei contributi
   mostrati si ottiene lo stesso numero (``ScoreBreakdown.recompute``);
5. priorità P1–P4 dalle soglie della policy, separata dalla severità; ordine per punteggio
   decrescente e, a pari punteggio, per ID (stabile).

La policy (profili ``default``, ``risk_first``, ``quick_wins``) non tocca la raccomandazione:
il risultato è un oggetto nuovo. Il punteggio non concede alcun permesso (F023/F036) e il
breakdown contiene solo valori di enum e numeri, nessun testo della raccomandazione.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from monthasdevmind.recommendations.generator import Recommendation

__all__ = [
    "FACTORS",
    "POLICY_VERSION",
    "PROFILES",
    "FactorScore",
    "RecommendationScorer",
    "ScoreBreakdown",
    "ScoredRecommendation",
    "ScoringConfigError",
    "ScoringPolicy",
    "scored_document",
]

POLICY_VERSION = "scoring-1"
FACTORS = ("severity", "confidence", "impact", "cost", "risk")
_SEVERITY = {"critical": 1.0, "high": 0.8, "medium": 0.5, "low": 0.25, "info": 0.1}
_CONFIDENCE = {"high": 1.0, "medium": 0.6, "low": 0.3}
_COST = {"small": 1.0, "medium": 0.6, "large": 0.3}
_RISK = {"high": 1.0, "medium": 0.6, "low": 0.3}


class ScoringConfigError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _number(value: Any, code: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ScoringConfigError(code)
    if not math.isfinite(value):
        raise ScoringConfigError(code)
    return float(value)


@dataclass(frozen=True, slots=True)
class ScoringPolicy:
    profile: str
    weights: Mapping[str, float]
    missing_value: float = 0.5
    missing_penalty: float = 0.0
    impact_cap: int = 16
    thresholds: tuple[float, float, float] = (70.0, 50.0, 30.0)  # P1, P2, P3
    version: str = POLICY_VERSION

    def __post_init__(self) -> None:
        if set(self.weights) != set(FACTORS):
            raise ScoringConfigError("weights_must_cover_factors")
        clean = {k: _number(self.weights[k], "invalid_weight") for k in FACTORS}
        if any(w < 0 for w in clean.values()):
            raise ScoringConfigError("negative_weight")
        if sum(clean.values()) <= 0:
            raise ScoringConfigError("zero_weights")
        if not math.isfinite(sum(clean.values())):
            # pesi finiti ma enormi: la somma va a infinito e ogni punteggio diventa zero
            raise ScoringConfigError("invalid_weight")
        object.__setattr__(self, "weights", dict(clean))
        if not 0 <= _number(self.missing_value, "invalid_missing_value") <= 1:
            raise ScoringConfigError("invalid_missing_value")
        if not 0 <= _number(self.missing_penalty, "invalid_missing_penalty") <= 100:
            raise ScoringConfigError("invalid_missing_penalty")
        if isinstance(self.impact_cap, bool) or not isinstance(self.impact_cap, int):
            raise ScoringConfigError("invalid_impact_cap")
        if not 1 <= self.impact_cap <= 100_000:
            raise ScoringConfigError("invalid_impact_cap")
        t = tuple(_number(x, "invalid_thresholds") for x in self.thresholds)
        if len(t) != 3 or not 100 >= t[0] > t[1] > t[2] >= 0:
            raise ScoringConfigError("invalid_thresholds")
        object.__setattr__(self, "thresholds", t)

    @property
    def normalized(self) -> dict[str, float]:
        total = sum(self.weights.values())
        return {k: self.weights[k] / total for k in FACTORS}

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> ScoringPolicy:
        allowed = {
            "profile",
            "weights",
            "missing_value",
            "missing_penalty",
            "impact_cap",
            "thresholds",
        }
        if not isinstance(data, Mapping) or set(data) - allowed:
            raise ScoringConfigError("unknown_policy_key")
        if not isinstance(data.get("weights"), Mapping):
            raise ScoringConfigError("weights_must_cover_factors")
        try:
            return cls(
                profile=str(data.get("profile", "custom")),
                weights=dict(data["weights"]),
                missing_value=data.get("missing_value", 0.5),
                missing_penalty=data.get("missing_penalty", 0.0),
                impact_cap=data.get("impact_cap", 16),
                thresholds=tuple(data.get("thresholds", (70.0, 50.0, 30.0))),
            )
        except TypeError as error:
            raise ScoringConfigError("invalid_policy") from error

    def to_json(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "profile": self.profile,
            "weights": dict(self.weights),
            "missing_value": self.missing_value,
            "missing_penalty": self.missing_penalty,
            "impact_cap": self.impact_cap,
            "thresholds": list(self.thresholds),
        }


PROFILES: Mapping[str, ScoringPolicy] = {
    "default": ScoringPolicy(
        "default",
        {"severity": 35, "confidence": 20, "impact": 20, "cost": 10, "risk": 15},
    ),
    "risk_first": ScoringPolicy(
        "risk_first",
        {"severity": 30, "confidence": 15, "impact": 25, "cost": 0, "risk": 30},
    ),
    "quick_wins": ScoringPolicy(
        "quick_wins",
        {"severity": 20, "confidence": 25, "impact": 10, "cost": 35, "risk": 10},
    ),
}


@dataclass(frozen=True, slots=True)
class FactorScore:
    name: str
    raw: str | int | None  # valore d'ingresso (enum o conteggio), None = non misurato
    value: float
    weight: float  # normalizzato
    contribution: float
    missing: bool

    def to_json(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "raw": self.raw,
            "value": self.value,
            "weight": round(self.weight, 6),
            "contribution": self.contribution,
            "missing": self.missing,
        }


@dataclass(frozen=True, slots=True)
class ScoreBreakdown:
    factors: tuple[FactorScore, ...]
    penalty: float
    policy_version: str
    profile: str

    def recompute(self) -> float:
        total = sum(f.contribution for f in self.factors) - self.penalty
        return round(min(100.0, max(0.0, total)), 2)

    def to_json(self) -> dict[str, Any]:
        return {
            "policy_version": self.policy_version,
            "profile": self.profile,
            "penalty": self.penalty,
            "factors": [f.to_json() for f in self.factors],
        }


@dataclass(frozen=True, slots=True)
class ScoredRecommendation:
    recommendation: Recommendation
    score: float
    priority: str
    rank: int
    rank_reason: str
    breakdown: ScoreBreakdown

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.recommendation.id,
            "rank": self.rank,
            "score": self.score,
            "priority": self.priority,
            "severity": str(self.recommendation.severity),
            "rank_reason": self.rank_reason,
            "breakdown": self.breakdown.to_json(),
        }


class RecommendationScorer:
    def __init__(self, policy: ScoringPolicy = PROFILES["default"]) -> None:
        self.policy = policy

    def _factor(
        self, rec: Recommendation, name: str
    ) -> tuple[str | int | None, float | None]:
        p = self.policy
        if name == "severity":
            return str(rec.severity), _SEVERITY[str(rec.severity)]
        if name == "confidence":
            return str(rec.confidence), _CONFIDENCE[str(rec.confidence)]
        if name == "impact":
            if rec.impact is None:
                return None, None
            # solo interi: NaN supera «< 0» e min(1.0, nan) lo farebbe valere il massimo
            if (
                isinstance(rec.impact, bool)
                or not isinstance(rec.impact, int)
                or rec.impact < 0
            ):
                raise ScoringConfigError("invalid_impact")
            return rec.impact, min(
                1.0, math.log2(1 + rec.impact) / math.log2(1 + p.impact_cap)
            )
        if name == "cost":
            return (
                (str(rec.effort), _COST[str(rec.effort)])
                if rec.effort
                else (None, None)
            )
        if rec.change_risk is None:
            return None, None
        if rec.change_risk not in _RISK:
            raise ScoringConfigError("invalid_change_risk")
        return rec.change_risk, _RISK[rec.change_risk]

    def breakdown(self, rec: Recommendation) -> ScoreBreakdown:
        weights = self.policy.normalized
        factors = []
        for name in FACTORS:
            raw, value = self._factor(rec, name)
            missing = value is None
            value = round(self.policy.missing_value if missing else value, 6)
            factors.append(
                FactorScore(
                    name,
                    raw,
                    value,
                    weights[name],
                    round(100 * weights[name] * value, 4),
                    missing,
                )
            )
        penalty = round(
            self.policy.missing_penalty * sum(f.missing for f in factors), 4
        )
        return ScoreBreakdown(
            tuple(factors), penalty, self.policy.version, self.policy.profile
        )

    def _priority(self, score: float) -> str:
        p1, p2, p3 = self.policy.thresholds
        return (
            "P1"
            if score >= p1
            else "P2"
            if score >= p2
            else "P3"
            if score >= p3
            else "P4"
        )

    def rank(
        self, recommendations: Iterable[Recommendation]
    ) -> tuple[ScoredRecommendation, ...]:
        scored = []
        for rec in recommendations:
            b = self.breakdown(rec)
            scored.append((b.recompute(), rec, b))
        scored.sort(key=lambda item: (-item[0], item[1].id))
        out = []
        for rank, (score, rec, b) in enumerate(scored, start=1):
            top = max(b.factors, key=lambda f: (f.contribution, f.name))
            missing = [f.name for f in b.factors if f.missing]
            reason = f"fattore principale {top.name} ({top.contribution:g} punti)"
            if missing:
                reason += f"; non misurati: {', '.join(missing)}"
            out.append(
                ScoredRecommendation(rec, score, self._priority(score), rank, reason, b)
            )
        return tuple(out)


def scored_document(
    scored: Sequence[ScoredRecommendation], policy: ScoringPolicy
) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for s in scored:
        counts[s.priority] = counts.get(s.priority, 0) + 1
    return {
        "policy": policy.to_json(),
        "by_priority": dict(sorted(counts.items())),
        "ranked": [s.to_json() for s in scored],
    }
