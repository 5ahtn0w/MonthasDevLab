"""Modello di dominio e gerarchia di errori del chunking testuale (F006).

Il chunker stesso (TextChunker, chunk_file) non è in questo modulo: è una fase successiva.
"""

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any, ClassVar

from monthasdevmind.knowledge.changes import normalize_relative_path

CHUNK_SCHEMA_VERSION = 1

_SHA256_HEX = re.compile(r"[0-9a-f]{64}")
_CHUNK_ID_PREFIX = "c1:"


class ChunkingError(Exception):
    """Errore base del chunking. `category` è un codice stabile e non sensibile."""

    _allowed_categories: ClassVar[frozenset[str]] = frozenset({"unsplittable_boundary"})

    def __init__(self, category: str) -> None:
        if (
            not isinstance(category, str)
            or category not in type(self)._allowed_categories
        ):
            raise ValueError("categoria di errore non ammessa")
        self._category = category
        super().__init__(f"Chunking failed: {category}")

    @property
    def category(self) -> str:
        return self._category


class ChunkingLimitError(ChunkingError, ValueError):
    """Un limite di dimensione (D3, X4) è stato superato."""

    _allowed_categories: ClassVar[frozenset[str]] = frozenset(
        {"input_too_large", "too_many_chunks", "output_too_large"}
    )


class ChunkSourceError(ChunkingError):
    """La sorgente non può essere letta; il messaggio contiene solo la categoria."""

    _allowed_categories: ClassVar[frozenset[str]] = frozenset(
        {
            "file_not_found",
            "not_a_file",
            "permission_denied",
            "decode_error",
            "io_error",
        }
    )


def _require_int(name: str, value: object, minimum: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} deve essere int")
    if value < minimum:
        raise ValueError(f"{name} non è valido")


def _is_utf8_encodable(value: str) -> bool:
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _is_normalized_relative_path(value: str) -> bool:
    try:
        return normalize_relative_path(value) == value
    except ValueError:
        return False


def _sha256_hex(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _compute_chunk_id(
    source_file: str, start_offset: int, end_offset: int, content_hash: str
) -> str:
    payload = {
        "content_hash": content_hash,
        "end_offset": end_offset,
        "source_file": source_file,
        "start_offset": start_offset,
    }
    canonical = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    )
    return _CHUNK_ID_PREFIX + hashlib.sha256(canonical.encode("ascii")).hexdigest()


@dataclass(frozen=True, slots=True)
class Chunk:
    """Porzione immutabile di un testo, con offset in code point e hash verificabile."""

    chunk_id: str
    source_file: str
    ordinal: int
    start_offset: int
    end_offset: int
    content: str = field(repr=False)
    content_hash: str

    def __post_init__(self) -> None:
        if not isinstance(self.source_file, str):
            raise TypeError("source_file deve essere str")
        if not _is_utf8_encodable(self.source_file):
            raise ValueError("source_file non è codificabile in UTF-8")
        if not _is_normalized_relative_path(self.source_file):
            raise ValueError(
                "source_file deve essere un percorso relativo POSIX normalizzato"
            )

        _require_int("ordinal", self.ordinal, 0)
        _require_int("start_offset", self.start_offset, 0)
        _require_int("end_offset", self.end_offset, 0)
        if self.end_offset <= self.start_offset:
            raise ValueError("end_offset deve essere maggiore di start_offset")

        if not isinstance(self.content, str):
            raise TypeError("content deve essere str")
        if not self.content:
            raise ValueError("content non può essere vuoto")
        if not _is_utf8_encodable(self.content):
            raise ValueError("content non è codificabile in UTF-8")
        if len(self.content) != self.end_offset - self.start_offset:
            raise ValueError("la lunghezza del contenuto non coincide con gli offset")

        if not isinstance(self.content_hash, str):
            raise TypeError("content_hash deve essere str")
        if not _SHA256_HEX.fullmatch(self.content_hash):
            raise ValueError("content_hash deve essere SHA-256 esadecimale minuscolo")
        if self.content_hash != _sha256_hex(self.content):
            raise ValueError("content_hash non corrisponde al contenuto")

        if not isinstance(self.chunk_id, str):
            raise TypeError("chunk_id deve essere str")
        expected_id = _compute_chunk_id(
            self.source_file, self.start_offset, self.end_offset, self.content_hash
        )
        if self.chunk_id != expected_id:
            raise ValueError("chunk_id non corrisponde ai metadati del chunk")

    def to_dict(self) -> dict[str, Any]:
        """Serializzazione versionata. Contiene il contenuto: non va loggata."""
        return {
            "schema_version": CHUNK_SCHEMA_VERSION,
            "chunk_id": self.chunk_id,
            "source_file": self.source_file,
            "ordinal": self.ordinal,
            "start_offset": self.start_offset,
            "end_offset": self.end_offset,
            "content": self.content,
            "content_hash": self.content_hash,
        }
