"""Commit exact typed F008 projections without persisting payload or proving provenance."""

from hashlib import sha256

from .._strict_source import _parts
from ..store._validation import MAX_CHUNKS, MAX_SYMBOLS
from ..store.models import ChunkRecord, DocumentRecord, SymbolRecord
from ._manifest_models import _limit, _require, _wire
from ._manifest_wire import _boundary, _hash


def _span(span):
    return [span.start_offset, span.end_offset, span.start_line, span.end_line]


def _belongs(document, record):
    _require(
        (record.repository_id, record.relative_path.as_posix(), record.generation)
        == (
            document.repository_id,
            document.relative_path.as_posix(),
            document.generation,
        )
    )


def _symbol_projections(document, symbols):
    projection = []
    for index, record in enumerate(sorted(symbols, key=lambda row: row.symbol_index)):
        _belongs(document, record)
        symbol = record.symbol
        _require(
            record.symbol_index == index
            and symbol.span.end_offset <= document.size_bytes
            and (symbol.parent_index is None or 0 <= symbol.parent_index < index)
        )
        projection.append(
            [
                index,
                symbol.symbol_name,
                symbol.symbol_kind.value,
                symbol.parent_index,
                _span(symbol.span),
                symbol.header_end_offset,
                None if symbol.docstring_span is None else _span(symbol.docstring_span),
            ]
        )
    return projection


def _chunk_projections(document, chunks, space):
    ids = set()
    chunk_projection, vector_projection = [], []
    for ordinal, record in enumerate(sorted(chunks, key=lambda row: row.chunk.ordinal)):
        _belongs(document, record)
        chunk, code, vector = record.chunk, record.code, record.embedding
        _require(
            chunk.ordinal == ordinal
            and chunk.chunk_id not in ids
            and chunk.end_offset <= document.size_bytes
            and vector is not None
            and vector.space == document.embedding_space
            and vector.content_hash == chunk.content_hash
            and (code is None) == (document.code is None)
        )
        ids.add(chunk.chunk_id)
        code_projection = None
        if code is not None:
            _require(
                document.code is not None
                and (
                    code.symbol_index is None
                    or code.symbol_index < document.symbol_count
                )
            )
            code_projection = [code.start_line, code.end_line, code.symbol_index]
        chunk_projection.append(
            [
                ordinal,
                chunk.chunk_id,
                chunk.start_offset,
                chunk.end_offset,
                chunk.content_hash,
                code_projection,
            ]
        )
        vector_projection.append(
            [
                ordinal,
                chunk.chunk_id,
                chunk.content_hash,
                space,
                sha256(vector.to_blob()).hexdigest(),
            ]
        )
    return chunk_projection, vector_projection


@_boundary("invalid_plan")
def _document_sha256(
    document: DocumentRecord,
    chunks: tuple[ChunkRecord, ...],
    symbols: tuple[SymbolRecord, ...],
) -> str:
    _require(type(document) is DocumentRecord and not document.metadata)
    _require(type(chunks) is tuple and type(symbols) is tuple)
    _limit(len(chunks), MAX_CHUNKS)
    _limit(len(symbols), MAX_SYMBOLS)
    _require(
        len(chunks) == document.chunk_count
        and len(symbols) == document.symbol_count
        and document.embedding_space is not None
        and all(type(chunk) is ChunkRecord for chunk in chunks)
        and all(type(symbol) is SymbolRecord for symbol in symbols)
    )
    path = document.relative_path.as_posix()
    _parts(path)
    space = _wire(document.embedding_space)
    code = document.code
    symbol_projection = _symbol_projections(document, symbols)
    chunk_projection, vector_projection = _chunk_projections(document, chunks, space)
    return _hash(
        [
            document.repository_id,
            path,
            document.content_hash,
            document.size_bytes,
            document.policy_fingerprint,
            document.pipeline_fingerprint,
            document.generation,
            space,
            document.chunk_count,
            document.symbol_count,
            None
            if code is None
            else [
                code.language,
                code.strategy.value,
                None if code.fallback_reason is None else code.fallback_reason.value,
            ],
            _hash(chunk_projection, domain=b"chunk"),
            _hash(symbol_projection, domain=b"symbol"),
            _hash(vector_projection, domain=b"vector"),
        ],
        domain=b"document",
    )
