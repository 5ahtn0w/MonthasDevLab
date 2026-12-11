"""Private exact F011 fusion of two completed, externally validated channels."""

from dataclasses import dataclass, replace
from fractions import Fraction

from .errors import SemanticSearchError
from .hybrid import LexicalHit
from .hybrid_errors import (
    HybridIndexCorruptionError,
    HybridLimitError,
    HybridNotReadyError,
    HybridSearchError,
    InvalidHybridArgumentError,
    _raise_redacted,
)
from .semantic import SemanticHit, SemanticHitMetadata

_RRF_CONSTANT = 60
_MAX_DEPTH = 100


@dataclass(frozen=True, slots=True, repr=False)
class _FusedCandidate:
    chunk_id: str
    score: Fraction
    lexical_rank: int | None
    semantic_rank: int | None
    rank: int


type _ChannelEntries = dict[str, tuple[int, str, SemanticHitMetadata]]


def _read_channel[Hit: (LexicalHit, SemanticHit)](
    hits: list[Hit] | tuple[Hit, ...], hit_type: type[Hit]
) -> _ChannelEntries:
    if hits is None:
        _raise_redacted(HybridNotReadyError())
    if type(hits) not in (list, tuple):
        _raise_redacted(HybridIndexCorruptionError())
    if len(hits) > _MAX_DEPTH:
        _raise_redacted(HybridLimitError())

    entries: _ChannelEntries = {}
    for rank, hit in enumerate(hits, start=1):
        if rank > _MAX_DEPTH:
            _raise_redacted(HybridLimitError())
        if (
            type(hit) is not hit_type
            or type(getattr(hit, "metadata", None)) is not SemanticHitMetadata
        ):
            _raise_redacted(HybridIndexCorruptionError())
        try:
            # Reuse public record constructors; do not retain excerpts in the union.
            validated = replace(hit, metadata=replace(hit.metadata))
        except (HybridSearchError, SemanticSearchError, AttributeError, TypeError):
            _raise_redacted(HybridIndexCorruptionError())
        if validated.rank != rank or validated.chunk_id in entries:
            _raise_redacted(HybridIndexCorruptionError())
        entries[validated.chunk_id] = (
            rank,
            validated.source_file.as_posix(),
            validated.metadata,
        )
    return entries


def _fuse_candidates(
    lexical: list[LexicalHit] | tuple[LexicalHit, ...],
    semantic: list[SemanticHit] | tuple[SemanticHit, ...],
    *,
    top_k: int = 10,
) -> tuple[_FusedCandidate, ...]:
    """Fuse complete ranked lists; an empty list is not a readiness claim."""
    if type(top_k) is not int or not 1 <= top_k <= _MAX_DEPTH:
        _raise_redacted(InvalidHybridArgumentError())
    lexical_entries = _read_channel(lexical, LexicalHit)
    semantic_entries = _read_channel(semantic, SemanticHit)

    ranked: list[tuple[Fraction, str, int | None, int | None]] = []
    for chunk_id in lexical_entries.keys() | semantic_entries.keys():
        left = lexical_entries.get(chunk_id)
        right = semantic_entries.get(chunk_id)
        if left is not None and right is not None and left[1:] != right[1:]:
            _raise_redacted(HybridIndexCorruptionError())
        lexical_rank = None if left is None else left[0]
        semantic_rank = None if right is None else right[0]
        score = sum(
            (
                Fraction(1, _RRF_CONSTANT + rank)
                for rank in (lexical_rank, semantic_rank)
                if rank is not None
            ),
            start=Fraction(0),
        )
        ranked.append((score, chunk_id, lexical_rank, semantic_rank))
    ranked.sort(key=lambda candidate: (-candidate[0], candidate[1]))
    return tuple(
        _FusedCandidate(chunk_id, score, lexical_rank, semantic_rank, rank)
        for rank, (score, chunk_id, lexical_rank, semantic_rank) in enumerate(
            ranked[:top_k], start=1
        )
    )
