"""The backend-independent F008 v1 API and its supporting value types."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from monthasdevmind.knowledge.policy import FileAccessPolicy

from .errors import InvalidPublicationError, _without_implicit_context
from .models import (
    AdmittedSource,
    ChunkRecord,
    DocumentRecord,
    MutationAuthorization,
    Publication,
    RevisionToken,
    StoreToken,
    SymbolRecord,
)

if TYPE_CHECKING:
    from monthasdevmind.knowledge.embedding_contract import EmbeddingSpace


@dataclass(frozen=True, slots=True, repr=False)
class Cursor:
    """Opaque wire token; only a backend can interpret or validate its scope."""

    value: str

    @_without_implicit_context
    def __post_init__(self) -> None:
        if type(self.value) is not str or not self.value:
            raise InvalidPublicationError()


@dataclass(frozen=True, slots=True, repr=False)
class Page[T]:
    items: tuple[T, ...]
    next_cursor: Cursor | None


@dataclass(frozen=True, slots=True, repr=False)
class Upsert:
    publication: Publication
    expected: RevisionToken


@dataclass(frozen=True, slots=True, repr=False)
class Replace:
    publication: Publication
    expected: RevisionToken


@dataclass(frozen=True, slots=True, repr=False)
class Delete:
    path: Path
    expected: RevisionToken


type Mutation = Upsert | Replace | Delete
type MutationResult = DocumentRecord | bool


class KnowledgeStore(Protocol):
    """Backend-neutral store; mutations require explicit revision and authorization."""

    def close(self) -> None: ...

    def observe(self, path: Path, /) -> RevisionToken: ...

    def observe_store(self) -> StoreToken: ...

    def admit_source(self, path: Path, /) -> AdmittedSource: ...

    def upsert_document(
        self,
        publication: Publication,
        /,
        *,
        expected: RevisionToken,
        authorization: MutationAuthorization,
    ) -> DocumentRecord: ...

    def replace_chunks(
        self,
        publication: Publication,
        /,
        *,
        expected: RevisionToken,
        authorization: MutationAuthorization,
    ) -> DocumentRecord: ...

    def delete_document(
        self,
        path: Path,
        /,
        *,
        expected: RevisionToken,
        authorization: MutationAuthorization,
    ) -> bool: ...

    def apply_batch(
        self, changes: Sequence[Mutation], /, *, authorization: MutationAuthorization
    ) -> tuple[MutationResult, ...]: ...

    def get_document(self, path: Path, /) -> DocumentRecord | None: ...

    def get_chunk(
        self, chunk_id: str, /, *, include_embedding: bool = False
    ) -> ChunkRecord | None: ...

    def iterate_chunks(
        self,
        *,
        path: Path | None = None,
        space: EmbeddingSpace | None = None,
        include_embedding: bool = False,
        limit: int = 50,
        cursor: Cursor | None = None,
    ) -> Page[ChunkRecord]: ...

    def iterate_symbols(
        self, path: Path, /, *, limit: int = 50, cursor: Cursor | None = None
    ) -> Page[SymbolRecord]: ...

    def invalidate(
        self,
        new_policy: FileAccessPolicy,
        /,
        *,
        expected: StoreToken,
        authorization: MutationAuthorization,
    ) -> StoreToken: ...
