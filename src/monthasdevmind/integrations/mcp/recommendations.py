"""Classifica in sola lettura per snapshot, senza processi esterni."""

from pathlib import Path
from typing import Any

from ...cli_intelligence import quality_report
from ...cli_recommendations import _symbol_at
from ...knowledge.local_index import StaleGraphError, graph_database, load_code_graph
from ...recommendations.generator import (
    GenerationInput,
    RecommendationGenerator,
    dependents_from_graph,
)
from ...recommendations.scoring import PROFILES, RecommendationScorer, scored_document


def ranked_recommendations(root: Path, state: Path, limit: int) -> dict[str, Any]:
    if graph_database(state, root).is_symlink():
        return {"error": "index_invalid"}
    try:
        graph = load_code_graph(root, state)
    except FileNotFoundError:
        return {"error": "index_missing"}
    except StaleGraphError:
        return {"error": "graph_stale"}
    result = RecommendationGenerator(symbol_at=_symbol_at(root)).generate(
        GenerationInput(
            graph.snapshot_id,
            quality=quality_report(root, state, ruff=False),
            dependents=dependents_from_graph(graph),
        )
    )
    policy = PROFILES["default"]
    ranked = RecommendationScorer(policy).rank(result.recommendations)
    doc = scored_document(ranked, policy)
    doc.update(
        snapshot_id=result.snapshot_id,
        complete=result.complete,
        total=len(ranked),
        ranked_truncated=len(ranked) > limit,
    )
    doc["ranked"] = doc["ranked"][:limit]
    evidence = []
    for row, item in zip(doc["ranked"], ranked[:limit], strict=True):
        rec = item.recommendation.to_json()
        row.update(title=rec["title"], recommendation=rec)
        evidence.extend(
            {"recommendation_id": rec["id"], **ref} for ref in rec["evidence"]
        )
    return {
        "content": doc,
        "evidence": evidence,
        "diagnostics": [d.code for d in result.diagnostics],
    }
