"""Private exact cosine scorer and bounded, all-or-error Top-K selection."""

import math
import re
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from heapq import heappush, heapreplace
from pathlib import Path

from monthasdevmind.knowledge.embedding_contract import (
    _MAX_DIMENSION,
    _UNIT_TOLERANCE,
    EmbeddingSpace,
    EmbeddingVector,
)
from monthasdevmind.knowledge.store import InvalidPublicationError, StoreLimitError
from monthasdevmind.knowledge.store._validation import MAX_I64, path_wire

from . import errors
from .errors import (
    IncompatibleEmbeddingSpaceError,
    IndexCorruptionError,
    InvalidQueryVectorError,
    InvalidSearchArgumentError,
    SearchDependencyError,
    SearchLimitError,
    SearchTimeoutError,
    SemanticSearchError,
    _raise_search_error,
)

_CHUNK_ID = re.compile(r"c1:[0-9a-f]{64}")
_PATH_TYPE = type(Path())
_MAX_TOP_K = 100
_MAX_CANDIDATES = 10_000
# Valid unit vectors can overshoot by a few binary64 ulps, never by a material amount.
_ENDPOINT_LIMIT = 1.0 + 8 * math.ulp(1.0)


def _validated_norm(vector: EmbeddingVector, error: type[SemanticSearchError]) -> float:
    if type(vector) is not EmbeddingVector:
        _raise_search_error(error)
    space = getattr(vector, "space", None)
    values = getattr(vector, "values", None)
    if (
        type(space) is not EmbeddingSpace
        or type(space.dimension) is not int
        or not 1 <= space.dimension <= _MAX_DIMENSION
        or type(values) is not tuple
        or len(values) != space.dimension
        or any(type(value) is not float or not -1.0 <= value <= 1.0 for value in values)
    ):
        _raise_search_error(error)
    squared_norm = math.fsum(value * value for value in values)
    if abs(squared_norm - 1.0) > _UNIT_TOLERANCE:
        _raise_search_error(error)
    return math.sqrt(squared_norm)


def _is_exact_product(left: float, right: float, product: float) -> bool:
    a, b = left.as_integer_ratio()
    c, d = right.as_integer_ratio()
    p, q = product.as_integer_ratio()
    return a * c * q == p * b * d


def _dot_products(
    query: tuple[float, ...], indexed: tuple[float, ...]
) -> Iterator[float]:
    for left, right in zip(query, indexed, strict=True):
        product = left * right
        # Keep exact subnormals; reject products that lose bits before fsum.
        if (
            left
            and right
            and abs(product) < sys.float_info.min
            and not _is_exact_product(left, right, product)
        ):
            _raise_search_error(IndexCorruptionError)
        yield product


@dataclass(frozen=True, slots=True, init=False, repr=False)
class _CosineScorer:
    """Validate the query once and reuse its norm; never capture query text."""

    _space: EmbeddingSpace
    _query_values: tuple[float, ...]
    _query_norm: float

    def __init__(self, query: EmbeddingVector) -> None:
        norm = _validated_norm(query, InvalidQueryVectorError)
        object.__setattr__(self, "_space", query.space)
        object.__setattr__(self, "_query_values", query.values)
        object.__setattr__(self, "_query_norm", norm)

    def score(self, indexed: EmbeddingVector) -> float:
        norm = _validated_norm(indexed, IndexCorruptionError)
        if indexed.space != self._space:
            _raise_search_error(IncompatibleEmbeddingSpaceError)
        dot = math.fsum(_dot_products(self._query_values, indexed.values))
        denominator = self._query_norm * norm
        score = dot / denominator
        if not -_ENDPOINT_LIMIT <= score <= _ENDPOINT_LIMIT or (
            dot != 0.0
            and abs(score) < sys.float_info.min
            and not _is_exact_product(score, denominator, dot)
        ):
            _raise_search_error(IndexCorruptionError)
        return max(-1.0, min(1.0, score)) if score else 0.0


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class _Candidate:
    """Score and minimal reference for a later authorized winner recheck."""

    chunk_id: str
    score: float
    relative_path: Path
    generation: int
    content_hash: str | None = None

    def __post_init__(self) -> None:
        if (
            type(self.chunk_id) is not str
            or not _CHUNK_ID.fullmatch(self.chunk_id)
            or type(self.score) is not float
            or not -1.0 <= self.score <= 1.0
            or type(self.relative_path) is not _PATH_TYPE
            or type(self.generation) is not int
            or not 1 <= self.generation <= MAX_I64
        ):
            _raise_search_error(IndexCorruptionError)
        try:
            path_wire(self.relative_path)
        except (InvalidPublicationError, StoreLimitError):
            _raise_search_error(IndexCorruptionError)
        if self.score == 0.0:
            object.__setattr__(self, "score", 0.0)

    def __lt__(self, other: "_Candidate") -> bool:
        # A min-heap must expose the worst winner: lowest score, then greatest ID.
        if self.score != other.score:
            return self.score < other.score
        return self.chunk_id > other.chunk_id


def _candidate_stream(candidates: Iterable[_Candidate]) -> Iterator[_Candidate]:
    try:
        yield from candidates
    except SemanticSearchError as exc:
        kind = type(exc)
        if getattr(errors, kind.__name__, None) is kind:
            _raise_search_error(kind)
        _raise_search_error(SearchDependencyError)
    except TimeoutError:
        _raise_search_error(SearchTimeoutError)
    except Exception:  # noqa: BLE001 - never expose raw iterator failures
        _raise_search_error(SearchDependencyError)


def _select_top_k(
    candidates: Iterable[_Candidate], *, top_k: int
) -> tuple[_Candidate, ...]:
    """Consume once, retaining at most K candidates and a bounded set of seen IDs."""
    if type(top_k) is not int or not 1 <= top_k <= _MAX_TOP_K:
        _raise_search_error(InvalidSearchArgumentError)
    heap: list[_Candidate] = []
    seen: set[str] = set()
    for candidate in _candidate_stream(candidates):
        if type(candidate) is not _Candidate or candidate.chunk_id in seen:
            _raise_search_error(IndexCorruptionError)
        if len(seen) == _MAX_CANDIDATES:
            _raise_search_error(SearchLimitError)
        seen.add(candidate.chunk_id)
        if len(heap) < top_k:
            heappush(heap, candidate)
        elif heap[0] < candidate:
            heapreplace(heap, candidate)
    return tuple(sorted(heap, reverse=True))
