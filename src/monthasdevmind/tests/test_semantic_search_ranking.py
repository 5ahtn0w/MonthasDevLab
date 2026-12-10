import math
import random
import traceback
from pathlib import Path

import pytest

from monthasdevmind.knowledge.embedding_contract import EmbeddingSpace, EmbeddingVector
from monthasdevmind.knowledge.search import _ranking
from monthasdevmind.knowledge.search._ranking import (
    _Candidate,
    _CosineScorer,
    _select_top_k,
)
from monthasdevmind.knowledge.search.errors import (
    IncompatibleEmbeddingSpaceError,
    IndexCorruptionError,
    InvalidQueryVectorError,
    InvalidSearchArgumentError,
    SearchDependencyError,
    SearchLimitError,
    SearchTimeoutError,
    SearchUnavailableError,
)

_PATH = Path("sensitive_directory/chunk.py")
_HASH = "decaf" * 12 + "feed"
_SECRET = "SENSITIVE_QUERY_SENTINEL"


def _vector(*values: float, version: str = "v1") -> EmbeddingVector:
    return EmbeddingVector(
        space=EmbeddingSpace(
            provider="local", model="fixture", version=version, dimension=len(values)
        ),
        content_hash=_HASH,
        values=values,
    )


def _candidate(identifier: int, score: float) -> _Candidate:
    return _Candidate(
        chunk_id=f"c1:{identifier:064x}",
        score=score,
        relative_path=_PATH,
        generation=7,
    )


@pytest.mark.parametrize(
    ("indexed", "expected"),
    [
        ((1.0, 0.0), 1.0),
        ((-1.0, 0.0), -1.0),
        ((-0.0, 1.0), 0.0),
        ((0.6, 0.8), 0.6),
        ((-0.6, 0.8), -0.6),
    ],
)
def test_cosine_preserves_signed_scores_and_canonical_zero(indexed, expected):
    score = _CosineScorer(_vector(1.0, 0.0)).score(_vector(*indexed))
    assert score == pytest.approx(expected)
    if expected == 0.0:
        assert math.copysign(1.0, score) == 1.0


def test_cosine_uses_both_measured_norms_for_near_unit_vectors():
    query = _vector(1.0 - 4e-13, 0.0)
    indexed = _vector(0.6 * (1.0 - 3e-13), 0.8 * (1.0 - 3e-13))
    dot_only = query.values[0] * indexed.values[0]
    score = _CosineScorer(query).score(indexed)
    assert not math.isclose(score, dot_only, rel_tol=0.0, abs_tol=1e-14)
    assert score == pytest.approx(0.6, abs=1e-15, rel=0.0)


def test_cosine_fsum_preserves_residual_lost_by_ordinary_running_sum():
    large = math.sqrt(0.5)
    tiny = 2.0**-56
    query = _vector(0.5, 0.5, 0.5, 0.5)
    indexed = _vector(large, tiny, -large, 0.0)
    score = _CosineScorer(query).score(indexed)
    assert score > 0.0
    assert score == pytest.approx(tiny / 2.0, rel=1e-15, abs=0.0)


@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_cosine_clamps_only_endpoint_overshoot(sign):
    axis = (0.5, math.sqrt(0.75))
    scorer = _CosineScorer(_vector(*axis))
    assert scorer.score(_vector(*(sign * value for value in axis))) == sign
    near = scorer.score(_vector(0.50001, math.sqrt(1.0 - 0.50001**2)))
    assert 0.999999999 < near < 1.0


@pytest.mark.parametrize(
    "values",
    [
        (),
        (1.0,),
        (0.0, -0.0),
        (1e-300, -1e-300),
        (1e308, 0.0),
        (math.inf, 0.0),
        (0.0, math.nan),
        (0.0, -math.inf),
        (0.7, 0.7),
        (1, 0.0),
        [1.0, 0.0],
    ],
)
def test_cosine_rejects_malformed_query_and_index_vectors(values):
    good = _vector(1.0, 0.0)
    malformed = _vector(1.0, 0.0)
    object.__setattr__(malformed, "values", values)
    with pytest.raises(InvalidQueryVectorError, match="^invalid_query_vector$"):
        _CosineScorer(malformed)
    with pytest.raises(IndexCorruptionError, match="^index_corruption$"):
        _CosineScorer(good).score(malformed)


@pytest.mark.parametrize(
    "indexed", [_vector(1.0, 0.0, 0.0), _vector(1.0, 0.0, version="v2")]
)
def test_cosine_rejects_dimension_or_exact_space_mismatch(indexed):
    with pytest.raises(IncompatibleEmbeddingSpaceError):
        _CosineScorer(_vector(1.0, 0.0)).score(indexed)


def test_cosine_rejects_inexact_product_underflow_but_keeps_exact_subnormal():
    smallest = math.ulp(0.0)
    assert _CosineScorer(_vector(1.0, 0.0)).score(_vector(smallest, 1.0)) == smallest
    scorer = _CosineScorer(_vector(1.0, smallest, 0.0))
    for scale in (0.5, 0.75):
        with pytest.raises(IndexCorruptionError):
            scorer.score(_vector(0.0, scale, math.sqrt(1.0 - scale * scale)))


def test_cosine_rejects_inexact_subnormal_quotient():
    scorer = _CosineScorer(_vector(0.0, 1.0))
    with pytest.raises(IndexCorruptionError):
        scorer.score(_vector(1.0 - 4e-13, math.ulp(0.0)))


@pytest.mark.parametrize("top_k", [1, 10, 100])
def test_top_k_matches_full_sort_oracle_for_multiple_seeded_orders(top_k):
    rng = random.Random(1907)
    scores = [0.0, math.nextafter(0.5, 1.0), 0.5, -0.5, -1.0, 1.0]
    corpus = [_candidate(i, rng.choice(scores)) for i in range(147)]
    oracle = tuple(sorted(corpus, key=lambda row: (-row.score, row.chunk_id))[:top_k])
    assert _select_top_k(iter(corpus), top_k=top_k) == oracle
    for _ in range(4):
        rng.shuffle(corpus)
        assert _select_top_k(iter(corpus), top_k=top_k) == oracle


@pytest.mark.parametrize("dimension", [1, 8, 9, 256, 2048])
def test_seeded_cosine_and_top_k_properties_across_supported_dimensions(dimension):
    rng = random.Random(6811 + dimension)

    def unit_vector():
        coordinates = tuple(rng.uniform(-1.0, 1.0) for _ in range(dimension))
        norm = math.hypot(*coordinates)
        return _vector(*(value / norm for value in coordinates))

    query = unit_vector()
    indexed = [unit_vector() for _ in range(13)]
    indexed += [query, _vector(*(-value for value in query.values)), indexed[2]]
    scorer = _CosineScorer(query)
    candidates = []
    for identifier, vector in enumerate(indexed):
        actual = scorer.score(vector)
        dot = math.fsum(a * b for a, b in zip(query.values, vector.values, strict=True))
        expected = dot / (math.hypot(*query.values) * math.hypot(*vector.values))
        assert actual == pytest.approx(expected, rel=0.0, abs=4e-15)
        assert actual == _CosineScorer(vector).score(query)
        assert math.isfinite(actual) and -1.0 <= actual <= 1.0
        candidates.append(_candidate(identifier, actual))
    assert candidates[2].score == candidates[-1].score
    expected_order = sorted(candidates, key=lambda row: (-row.score, row.chunk_id))
    for _ in range(3):
        rng.shuffle(candidates)
        for top_k in (1, 10, 100):
            assert _select_top_k(iter(candidates), top_k=top_k) == tuple(
                expected_order[:top_k]
            )


def test_ranker_accepts_last_binary64_squared_norm_within_f009_tolerance():
    first_outside = 1.0 + 1e-12
    last_inside = math.nextafter(first_outside, 1.0)
    inside = _vector(1.0, math.sqrt(last_inside - 1.0))
    scorer = _CosineScorer(_vector(1.0, 0.0))
    assert scorer.score(inside) < 1.0
    assert scorer.score(inside) == pytest.approx(
        1.0 / math.sqrt(last_inside), rel=0.0, abs=1e-16
    )
    outside = _vector(*inside.values)
    object.__setattr__(outside, "values", (1.0, math.sqrt(first_outside - 1.0)))
    with pytest.raises(InvalidQueryVectorError):
        _CosineScorer(outside)
    with pytest.raises(IndexCorruptionError):
        scorer.score(outside)


def test_top_k_keeps_exact_id_ties_but_not_adjacent_binary64_scores():
    upper = _candidate(9, math.nextafter(0.5, 1.0))
    lower_id = _candidate(1, 0.5)
    higher_id = _candidate(3, 0.5)
    zero = _candidate(2, -0.0)
    negative = _candidate(0, -0.5)
    data = (higher_id, lower_id, zero, negative, upper)
    assert _select_top_k(data, top_k=2) == (upper, lower_id)
    assert _select_top_k(data, top_k=10) == (upper, lower_id, higher_id, zero, negative)
    assert math.copysign(1.0, zero.score) == 1.0
    assert _select_top_k((), top_k=1) == ()


@pytest.mark.parametrize("top_k", [0, -1, 101, True, 1.0])
def test_top_k_rejects_invalid_k_before_consuming_stream(top_k):
    def candidates():
        pytest.fail("invalid K consumed a candidate")
        yield _candidate(0, 0.0)

    with pytest.raises(InvalidSearchArgumentError, match="^invalid_search_argument$"):
        _select_top_k(candidates(), top_k=top_k)


def test_top_k_processes_single_pass_with_heap_never_larger_than_k(monkeypatch):
    pushes = 0
    replacements = 0

    def counted_push(heap, candidate):
        nonlocal pushes
        assert len(heap) < 10
        push(heap, candidate)
        pushes += 1

    def counted_replace(heap, candidate):
        nonlocal replacements
        assert len(heap) == 10
        replace(heap, candidate)
        replacements += 1

    push, replace = _ranking.heappush, _ranking.heapreplace
    monkeypatch.setattr(_ranking, "heappush", counted_push)
    monkeypatch.setattr(_ranking, "heapreplace", counted_replace)

    def candidates():
        for i in range(37):
            assert pushes + replacements == i
            yield _candidate(i, i / 37.0)

    result = _select_top_k(candidates(), top_k=10)
    assert tuple(row.chunk_id for row in result) == tuple(
        f"c1:{i:064x}" for i in range(36, 26, -1)
    )


def test_top_k_rejects_duplicate_even_if_first_candidate_was_evicted():
    with pytest.raises(IndexCorruptionError, match="^index_corruption$"):
        _select_top_k(
            iter((_candidate(1, 0.0), _candidate(2, 1.0), _candidate(1, -1.0))),
            top_k=1,
        )


def test_top_k_caps_seen_ids_and_never_returns_a_truncated_success():
    assert _select_top_k((_candidate(i, 0.0) for i in range(10_000)), top_k=1) == (
        _candidate(0, 0.0),
    )
    with pytest.raises(SearchLimitError, match="^search_limit$"):
        _select_top_k((_candidate(i, 0.0) for i in range(10_001)), top_k=1)


@pytest.mark.parametrize(
    ("failure", "safe_error"),
    [
        (RuntimeError, SearchDependencyError),
        (TimeoutError, SearchTimeoutError),
        (SearchUnavailableError, SearchUnavailableError),
    ],
)
def test_top_k_late_stream_failure_is_sanitized_without_retry_or_result(
    failure, safe_error
):
    consumed = []

    def candidates():
        consumed.append(1)
        yield _candidate(1, 1.0)
        consumed.append(2)
        if failure is SearchUnavailableError:
            raise failure() from RuntimeError(_SECRET)
        raise failure(_SECRET)

    try:
        raise RuntimeError(_SECRET)
    except RuntimeError:
        with pytest.raises(safe_error) as caught:
            _select_top_k(candidates(), top_k=1)
    assert consumed == [1, 2]
    assert caught.value.__cause__ is caught.value.__context__ is None
    assert _SECRET not in "".join(traceback.format_exception(caught.value))


def test_cosine_and_candidate_do_not_expose_payload_in_repr_or_errors():
    query = _vector(0.6, 0.8)
    winner = _candidate(1, 0.5)
    for secret in (_HASH, str(query.values), _PATH.as_posix(), winner.chunk_id):
        assert secret not in repr(_CosineScorer(query))
        assert secret not in repr(winner)
    try:
        raise RuntimeError(_SECRET)
    except RuntimeError:
        with pytest.raises(IndexCorruptionError) as caught:
            _Candidate(
                chunk_id=winner.chunk_id,
                score=winner.score,
                relative_path=Path("/") / _SECRET,
                generation=winner.generation,
            )
    assert caught.value.__cause__ is caught.value.__context__ is None
    assert _SECRET not in "".join(traceback.format_exception(caught.value))
