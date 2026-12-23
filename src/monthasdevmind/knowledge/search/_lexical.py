"""Private F011 Unicode matching over an in-memory stream of chunk projections."""

import re
import unicodedata
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from heapq import heappush, heapreplace

from .hybrid_errors import (
    HybridDependencyError,
    HybridIndexCorruptionError,
    HybridLimitError,
    HybridSearchError,
    InvalidHybridArgumentError,
    InvalidHybridQueryError,
    _raise_redacted,
)

_CHUNK_ID = re.compile(r"c1:[0-9a-f]{64}")
_MAX_QUERY_BYTES = 8_192
_MAX_QUERY_OCCURRENCES = 32
_MAX_QUERY_TOKEN = 128
# 22/12: 10_000 cadeva su questa stessa repo (228 file, 10_561 frammenti): il tetto difende
# da indici fuori misura, non deve misurare una repo normale. Il vincolo di memoria vero
# resta _MAX_TEXT_BYTES.
_MAX_CHUNKS = 100_000
_MAX_TEXT_BYTES = 64 * 1024**2
_MAX_DEPTH = 100


@dataclass(frozen=True, slots=True, repr=False)
class _LexicalQuery:
    original: str
    terms: frozenset[str]


def _tokens(text: str) -> Iterator[str]:
    projected = unicodedata.normalize(
        "NFC", unicodedata.normalize("NFC", text).casefold()
    )
    start = None
    for index, char in enumerate(projected):
        category = unicodedata.category(char)[0]
        if category in ("L", "N") or char == "_":
            if start is None:
                start = index
        elif start is not None and category != "M":
            yield projected[start:index]
            start = None
    if start is not None:
        yield projected[start:]


def _utf8_size(text: str, budget: int, invalid: type[HybridSearchError]) -> int:
    if len(text) > budget:
        _raise_redacted(HybridLimitError())
    try:
        size = len(text.encode("utf-8"))
    except UnicodeEncodeError:
        _raise_redacted(invalid())
    if size > budget:
        _raise_redacted(HybridLimitError())
    return size


def _prepare_query(query: str) -> _LexicalQuery:
    if type(query) is not str or not query or query.isspace():
        _raise_redacted(InvalidHybridQueryError())
    _utf8_size(query, _MAX_QUERY_BYTES, InvalidHybridQueryError)
    terms: set[str] = set()
    for occurrence, token in enumerate(_tokens(query), start=1):
        if occurrence > _MAX_QUERY_OCCURRENCES or len(token) > _MAX_QUERY_TOKEN:
            _raise_redacted(HybridLimitError())
        terms.add(token)
    return _LexicalQuery(query, frozenset(terms))


def _score(text: str, terms: frozenset[str]) -> int:
    if not terms:
        return 0
    remaining = set(terms)
    for token in _tokens(text):
        remaining.discard(token)
        if not remaining:
            break
    return len(terms) - len(remaining)


@dataclass(frozen=True, slots=True, repr=False)
class _LexicalCandidate:
    chunk_id: str
    score: int

    def __lt__(self, other: "_LexicalCandidate") -> bool:
        # A lower score or larger ID is worse and belongs closer to the heap root.
        if self.score != other.score:
            return self.score < other.score
        return self.chunk_id > other.chunk_id


def _chunk_stream(chunks: Iterable[tuple[str, str]]) -> Iterator[tuple[str, str]]:
    try:
        iterator = iter(chunks)
    except Exception:  # noqa: BLE001 - never expose a producer exception
        _raise_redacted(HybridDependencyError())
    while True:
        try:
            chunk = next(iterator)
        except StopIteration:
            return
        except Exception:  # noqa: BLE001 - never expose a producer exception
            _raise_redacted(HybridDependencyError())
        yield chunk


def _select_lexical_candidates(
    query: _LexicalQuery,
    chunks: Iterable[tuple[str, str]],
    *,
    top_k: int = _MAX_DEPTH,
) -> tuple[_LexicalCandidate, ...]:
    """Consume `(chunk_id, content)` projections once and return only on success."""
    if type(top_k) is not int or not 1 <= top_k <= _MAX_DEPTH:
        _raise_redacted(InvalidHybridArgumentError())
    return tuple(
        candidate
        for candidate, _ in _best_lexical(_scored_projections(query, chunks), top_k)
    )


def _scored_projections(
    query: _LexicalQuery, chunks: Iterable[tuple[str, str]]
) -> Iterator[tuple[_LexicalCandidate, None]]:
    seen: set[str] = set()
    remaining_bytes = _MAX_TEXT_BYTES
    for projection in _chunk_stream(chunks):
        if len(seen) == _MAX_CHUNKS:
            _raise_redacted(HybridLimitError())
        if type(projection) is not tuple or len(projection) != 2:
            _raise_redacted(HybridIndexCorruptionError())
        chunk_id, text = projection
        if (
            type(chunk_id) is not str
            or not _CHUNK_ID.fullmatch(chunk_id)
            or chunk_id in seen
            or type(text) is not str
            or not text
        ):
            _raise_redacted(HybridIndexCorruptionError())
        remaining_bytes -= _utf8_size(text, remaining_bytes, HybridIndexCorruptionError)
        seen.add(chunk_id)
        score = _score(text, query.terms)
        if score:
            yield _LexicalCandidate(chunk_id, score), None


def _best_lexical[Ref](
    matches: Iterable[tuple[_LexicalCandidate, Ref]], top_k: int
) -> list[tuple[_LexicalCandidate, Ref]]:
    """Keep only the best matches and their references; inputs have unique IDs."""
    heap: list[tuple[_LexicalCandidate, Ref]] = []
    for match in matches:
        if len(heap) < top_k:
            heappush(heap, match)
        elif heap[0][0] < match[0]:
            heapreplace(heap, match)
    return sorted(heap, key=lambda match: match[0], reverse=True)
