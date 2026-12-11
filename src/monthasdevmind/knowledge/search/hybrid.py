"""F011 domain records and public search contracts."""

import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum
from math import gcd
from pathlib import Path
from types import NotImplementedType
from typing import Literal

from monthasdevmind.knowledge.changes import normalize_relative_path
from monthasdevmind.knowledge.embeddings import EmbeddingSpace, ProviderRegistry
from monthasdevmind.knowledge.store import KnowledgeStore, StoreToken

from .hybrid_errors import (
    HybridAccessDeniedError,
    HybridCancelledError,
    HybridConfigurationError,
    HybridDependencyError,
    HybridIndexCorruptionError,
    HybridLimitError,
    HybridNotReadyError,
    HybridPolicyChangedError,
    HybridSearchError,
    HybridSourceChangedError,
    HybridTimeoutError,
    HybridUnavailableError,
    IncompatibleHybridSpaceError,
    IncompleteHybridCoverageError,
    InvalidHybridArgumentError,
    InvalidHybridQueryError,
    InvalidHybridQueryVectorError,
    StaleHybridReadinessError,
    StaleHybridSearchError,
    _raise_redacted,
)
from .semantic import ReadinessDescriptor, SemanticHitMetadata

__all__ = [
    "HybridAccessDeniedError",
    "HybridCancelledError",
    "HybridConfigurationError",
    "HybridDependencyError",
    "HybridIndexCorruptionError",
    "HybridLimitError",
    "HybridNotReadyError",
    "HybridPolicyChangedError",
    "HybridReadinessDescriptor",
    "HybridSearch",
    "HybridSearchError",
    "HybridSourceChangedError",
    "HybridTimeoutError",
    "HybridUnavailableError",
    "IncompatibleHybridSpaceError",
    "IncompleteHybridCoverageError",
    "InvalidHybridArgumentError",
    "InvalidHybridQueryError",
    "InvalidHybridQueryVectorError",
    "LexicalHit",
    "LexicalReadinessDescriptor",
    "LexicalSearch",
    "RankFusionStrategy",
    "SearchHit",
    "StaleHybridReadinessError",
    "StaleHybridSearchError",
]

_PATH_TYPE = type(Path())
_CHUNK_ID = re.compile(r"c1:[0-9a-f]{64}")
_UNSAFE_COMPONENT = re.compile(r'[<>:"|?*\x00-\x1f]|[. ]$')
_DEVICE_NAME = re.compile(
    r"(?:con|prn|aux|nul|com[1-9\u00b9\u00b2\u00b3]|lpt[1-9\u00b9\u00b2\u00b3]"
    r"|conin\$|conout\$)"
)
_SHORT_ALIAS = re.compile(r"~[0-9]+$")
_MAX_DEPTH = 100
_MAX_EXCERPT = 240
_RRF_CONSTANT = 60


def _validate_path(path: Path) -> None:
    if type(path) is not _PATH_TYPE:
        _raise_redacted(InvalidHybridArgumentError())
    wire = path.as_posix()
    try:
        normalize_relative_path(wire)
        size = len(wire.encode("utf-8"))
    except ValueError:
        _raise_redacted(InvalidHybridArgumentError())
    if size > 4096:
        _raise_redacted(InvalidHybridArgumentError())
    # Match F008's conservative wire rules without importing its private validator.
    for part in wire.split("/"):
        stem = part.partition(".")[0]
        if (
            len(part.encode("utf-8")) > 255
            or _UNSAFE_COMPONENT.search(part)
            or _DEVICE_NAME.fullmatch(stem.rstrip(" ").casefold())
            or _SHORT_ALIAS.search(stem)
        ):
            _raise_redacted(InvalidHybridArgumentError())


def _scope_key(path: Path | None, suffix: str | None) -> tuple[str | None, str | None]:
    return (None if path is None else path.as_posix(), suffix)


def _validate_scope(path: Path | None, suffix: str | None) -> None:
    if path is not None:
        _validate_path(path)
    if suffix is not None and (
        type(suffix) is not str
        or len(suffix) < 2
        or not suffix.startswith(".")
        or any(
            char in "./\\"
            or char.isspace()
            or unicodedata.category(char) in {"Cc", "Cs"}
            for char in suffix[1:]
        )
    ):
        _raise_redacted(InvalidHybridArgumentError())


def _validate_rank(rank: int) -> None:
    if type(rank) is not int or not 1 <= rank <= _MAX_DEPTH:
        _raise_redacted(InvalidHybridArgumentError())


def _validate_hit(
    chunk_id: str,
    source_file: Path,
    excerpt: str,
    metadata: SemanticHitMetadata,
    rank: int,
) -> None:
    if (
        type(chunk_id) is not str
        or not _CHUNK_ID.fullmatch(chunk_id)
        or type(metadata) is not SemanticHitMetadata
        or type(excerpt) is not str
        or len(excerpt) > _MAX_EXCERPT
        or len(excerpt) >= metadata.end_offset - metadata.start_offset
    ):
        _raise_redacted(InvalidHybridArgumentError())
    _validate_rank(rank)
    _validate_path(source_file)
    try:
        excerpt.encode("utf-8")
    except UnicodeEncodeError:
        _raise_redacted(InvalidHybridArgumentError())


def _hit_payload(
    chunk_id: str,
    source_file: Path,
    excerpt: str,
    metadata: SemanticHitMetadata,
    rank: int,
) -> dict[str, object]:
    return {
        "schema_version": 1,
        "chunk_id": chunk_id,
        "source_file": source_file.as_posix(),
        "excerpt": excerpt,
        "metadata": {
            "generation": metadata.generation,
            "start_offset": metadata.start_offset,
            "end_offset": metadata.end_offset,
            "start_line": metadata.start_line,
            "end_line": metadata.end_line,
        },
        "rank": rank,
    }


class RankFusionStrategy(StrEnum):
    RRF = "rrf-v1"


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class LexicalReadinessDescriptor:
    """Trusted composition input, not authorization or proof of coverage."""

    store_token: StoreToken
    expected_chunks: int
    source_file: Path | None = None
    file_suffix: str | None = None
    tokenizer_version: Literal["unicode-token-v1"] = "unicode-token-v1"

    def __post_init__(self) -> None:
        if (
            type(self.store_token) is not StoreToken
            or type(self.expected_chunks) is not int
            or self.expected_chunks < 0
            or type(self.tokenizer_version) is not str
            or self.tokenizer_version != "unicode-token-v1"
        ):
            _raise_redacted(InvalidHybridArgumentError())
        _validate_scope(self.source_file, self.file_suffix)

    def _identity(self) -> tuple[StoreToken, int, str | None, str | None, str]:
        return (
            self.store_token,
            self.expected_chunks,
            *_scope_key(self.source_file, self.file_suffix),
            self.tokenizer_version,
        )

    def __eq__(self, other: object) -> bool | NotImplementedType:
        if type(other) is not LexicalReadinessDescriptor:
            return NotImplemented
        return self._identity() == other._identity()

    def __hash__(self) -> int:
        return hash(self._identity())


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class HybridReadinessDescriptor:
    """Pair claims for one exact store revision and scope."""

    lexical: LexicalReadinessDescriptor
    semantic: ReadinessDescriptor

    def __post_init__(self) -> None:
        if (
            type(self.lexical) is not LexicalReadinessDescriptor
            or type(self.semantic) is not ReadinessDescriptor
        ):
            _raise_redacted(HybridNotReadyError())
        if self.lexical.store_token != self.semantic.store_token:
            _raise_redacted(StaleHybridReadinessError())
        if self.lexical.expected_chunks != self.semantic.expected_chunks or _scope_key(
            self.lexical.source_file, self.lexical.file_suffix
        ) != _scope_key(self.semantic.source_file, self.semantic.file_suffix):
            _raise_redacted(IncompleteHybridCoverageError())


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class LexicalHit:
    chunk_id: str
    source_file: Path
    excerpt: str
    metadata: SemanticHitMetadata
    lexical_score: int
    rank: int

    def __post_init__(self) -> None:
        _validate_hit(
            self.chunk_id, self.source_file, self.excerpt, self.metadata, self.rank
        )
        if type(self.lexical_score) is not int or not 1 <= self.lexical_score <= 32:
            _raise_redacted(InvalidHybridArgumentError())

    def to_dict(self) -> dict[str, object]:
        payload = _hit_payload(
            self.chunk_id, self.source_file, self.excerpt, self.metadata, self.rank
        )
        payload["lexical_score"] = self.lexical_score
        return payload


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class SearchHit:
    """Ranked authorized projection. Its export is not a log format."""

    chunk_id: str
    source_file: Path
    excerpt: str
    metadata: SemanticHitMetadata
    lexical_score: int | None
    semantic_score: float | None
    lexical_rank: int | None
    semantic_rank: int | None
    combined_numerator: int
    combined_denominator: int
    rank: int

    def __post_init__(self) -> None:
        _validate_hit(
            self.chunk_id, self.source_file, self.excerpt, self.metadata, self.rank
        )
        if (
            (self.lexical_score is None) != (self.lexical_rank is None)
            or (self.semantic_score is None) != (self.semantic_rank is None)
            or (self.lexical_rank is None and self.semantic_rank is None)
        ):
            _raise_redacted(InvalidHybridArgumentError())
        if self.lexical_rank is not None:
            _validate_rank(self.lexical_rank)
            if type(self.lexical_score) is not int or not 1 <= self.lexical_score <= 32:
                _raise_redacted(InvalidHybridArgumentError())
        if self.semantic_rank is not None:
            _validate_rank(self.semantic_rank)
            score = self.semantic_score
            if type(score) not in (int, float) or not -1.0 <= score <= 1.0:
                _raise_redacted(InvalidHybridArgumentError())
            object.__setattr__(self, "semantic_score", float(score) if score else 0.0)
        self._validate_fraction()

    def _validate_fraction(self) -> None:
        # Verify the supplied reduced fraction by cross multiplication; do not rank.
        numerator, denominator = self.combined_numerator, self.combined_denominator
        terms = [
            _RRF_CONSTANT + rank
            for rank in (self.lexical_rank, self.semantic_rank)
            if rank is not None
        ]
        left, right = (terms[0], 1) if len(terms) == 1 else terms
        expected_units = 1 if len(terms) == 1 else left + right
        if (
            type(numerator) is not int
            or type(denominator) is not int
            or not 1 <= numerator <= expected_units
            or not 1 <= denominator <= left * right
            or numerator * left * right != denominator * expected_units
            or gcd(numerator, denominator) != 1
        ):
            _raise_redacted(InvalidHybridArgumentError())

    @property
    def combined_score(self) -> float:
        return self.combined_numerator / self.combined_denominator

    @property
    def reason(self) -> Literal["lexical", "semantic", "both"]:
        if self.lexical_rank is None:
            return "semantic"
        return "lexical" if self.semantic_rank is None else "both"

    def to_dict(self) -> dict[str, object]:
        payload = _hit_payload(
            self.chunk_id, self.source_file, self.excerpt, self.metadata, self.rank
        )
        return payload | {
            "lexical_score": self.lexical_score,
            "semantic_score": self.semantic_score,
            "lexical_rank": self.lexical_rank,
            "semantic_rank": self.semantic_rank,
            "combined_numerator": self.combined_numerator,
            "combined_denominator": self.combined_denominator,
            "combined_score": self.combined_score,
            "reason": self.reason,
        }


class LexicalSearch:
    """Contract for bounded lexical search over a caller-owned F008 handle."""

    __slots__ = ("_readiness", "_store")

    def __init__(
        self,
        *,
        store: KnowledgeStore,
        readiness: LexicalReadinessDescriptor | None = None,
    ) -> None:
        self._store = store
        self._readiness = readiness

    def search(
        self,
        query: str,
        /,
        *,
        top_k: int = 10,
        source_file: Path | None = None,
        file_suffix: str | None = None,
    ) -> list[LexicalHit]:
        """Check static coverage only; execution is not implemented."""
        _validate_scope(source_file, file_suffix)
        ready = self._readiness
        if type(ready) is not LexicalReadinessDescriptor:
            _raise_redacted(HybridNotReadyError())
        if _scope_key(ready.source_file, ready.file_suffix) != _scope_key(
            source_file, file_suffix
        ):
            _raise_redacted(IncompleteHybridCoverageError())
        _raise_redacted(NotImplementedError("lexical_search_not_implemented"))


class HybridSearch:
    """Contract for hybrid search with explicit store, provider and readiness."""

    __slots__ = ("_providers", "_readiness", "_store", "_strategy")

    def __init__(
        self,
        *,
        store: KnowledgeStore,
        providers: ProviderRegistry,
        readiness: HybridReadinessDescriptor | None = None,
        strategy: RankFusionStrategy = RankFusionStrategy.RRF,
    ) -> None:
        if strategy is not RankFusionStrategy.RRF:
            _raise_redacted(InvalidHybridArgumentError())
        self._store = store
        self._providers = providers
        self._readiness = readiness
        self._strategy = strategy

    def search(
        self,
        query: str,
        /,
        *,
        space: EmbeddingSpace,
        top_k: int = 10,
        source_file: Path | None = None,
        file_suffix: str | None = None,
    ) -> list[SearchHit]:
        """Check static coverage and space only; execution is not implemented."""
        if type(space) is not EmbeddingSpace:
            _raise_redacted(InvalidHybridArgumentError())
        _validate_scope(source_file, file_suffix)
        ready = self._readiness
        if type(ready) is not HybridReadinessDescriptor:
            _raise_redacted(HybridNotReadyError())
        if _scope_key(
            ready.lexical.source_file, ready.lexical.file_suffix
        ) != _scope_key(source_file, file_suffix):
            _raise_redacted(IncompleteHybridCoverageError())
        if ready.semantic.space != space:
            _raise_redacted(IncompatibleHybridSpaceError())
        _raise_redacted(NotImplementedError("hybrid_search_not_implemented"))
