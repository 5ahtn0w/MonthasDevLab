"""Modello di dominio e gerarchia di errori del chunking testuale (F006).

Il chunker stesso (TextChunker, chunk_file) non è in questo modulo: è una fase successiva.
"""

import hashlib
import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

from monthasdevmind.knowledge.changes import normalize_relative_path
from monthasdevmind.knowledge.policy import ConfigurationError, FileAccessPolicy
from monthasdevmind.knowledge.reader import ContentReader

CHUNK_SCHEMA_VERSION = 1
MAX_INPUT_CHARS = 1_048_576
MAX_CHUNKS = 10_000
MAX_OUTPUT_CHARS = 16_777_216

_SHA256_HEX = re.compile(r"[0-9a-f]{64}")
_SURROGATE = re.compile("[\ud800-\udfff]")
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


def _validate_source_file(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError("source_file deve essere str")
    if not _is_utf8_encodable(value):
        raise ValueError("source_file non è codificabile in UTF-8")
    if not _is_normalized_relative_path(value):
        raise ValueError(
            "source_file deve essere un percorso relativo POSIX normalizzato"
        )
    return value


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
        _validate_source_file(self.source_file)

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


def _is_valid_boundary(text: str, position: int) -> bool:
    """Un confine non può cadere tra '\\r' e '\\n' (X5)."""
    if position <= 0 or position >= len(text):
        return True
    return not (text[position - 1] == "\r" and text[position] == "\n")


def _is_acceptable_end(text: str, end: int, overlap: int) -> bool:
    """Un end è accettabile se è un confine valido e anche l'inizio successivo end - overlap lo è."""
    return _is_valid_boundary(text, end) and _is_valid_boundary(text, end - overlap)


def _preferred_end(
    text: str,
    lo: int,
    hi: int,
    window_lo: int,
    overlap: int,
    prefer_boundary: Callable[[int], bool] | None,
) -> int | None:
    def acceptable(end: int) -> bool:
        return _is_acceptable_end(text, end, overlap) and (
            prefer_boundary is None or prefer_boundary(end)
        )

    for end in range(hi, window_lo - 1, -1):
        if text[end - 1] == "\n" and acceptable(end):
            return end
    for end in range(hi, window_lo - 1, -1):
        if text[end - 1].isspace() and acceptable(end):
            return end
    for end in range(hi, lo - 1, -1):
        if acceptable(end):
            return end
    return None


def _select_end(
    text: str,
    start: int,
    chunk_size: int,
    overlap: int,
    *,
    minimum_end: int = 0,
    prefer_boundary: Callable[[int], bool] | None = None,
) -> int:
    """Condivide la scelta del taglio fra F006 e gli intervalli strutturali F007."""
    hi = min(start + chunk_size, len(text))
    if hi == len(text):
        return hi
    lo = max(start + overlap + 1, minimum_end)
    window_lo = max(lo, hi - chunk_size // 4)
    end = _preferred_end(text, lo, hi, window_lo, overlap, prefer_boundary)
    if end is None and prefer_boundary is not None:
        end = _preferred_end(text, lo, hi, window_lo, overlap, None)
    if end is None:
        raise ChunkingError("unsplittable_boundary")
    return end


def _plan_boundaries(text: str, chunk_size: int, overlap: int) -> list[tuple[int, int]]:
    """Calcola tutte le coppie (start, end) prima di creare qualunque Chunk (anti-amplificazione)."""
    plan: list[tuple[int, int]] = []
    total_chars = 0
    start = 0
    while True:
        end = _select_end(text, start, chunk_size, overlap)
        plan.append((start, end))
        if len(plan) > MAX_CHUNKS:
            raise ChunkingLimitError("too_many_chunks")
        total_chars += end - start
        if total_chars > MAX_OUTPUT_CHARS:
            raise ChunkingLimitError("output_too_large")
        if end == len(text):
            return plan
        start = end - overlap


def _build_chunk(
    text: str, source_file: str, ordinal: int, start: int, end: int
) -> Chunk:
    content = text[start:end]
    content_hash = _sha256_hex(content)
    return Chunk(
        chunk_id=_compute_chunk_id(source_file, start, end, content_hash),
        source_file=source_file,
        ordinal=ordinal,
        start_offset=start,
        end_offset=end,
        content=content,
        content_hash=content_hash,
    )


def _relative_source(root: Path, path: Path) -> str | None:
    """Percorso relativo POSIX normalizzato rispetto alla root, o None (senza eccezioni concatenate)."""
    try:
        relative = path.relative_to(root) if path.is_absolute() else path
        return normalize_relative_path(relative)
    except ValueError:
        return None


def _read_protected(reader: ContentReader, absolute: Path) -> str:
    """Legge con il reader protetto F003/F004; le eccezioni di sorgente diventano categorie sicure."""
    try:
        return reader.read(absolute)
    except FileNotFoundError:
        category = "file_not_found"
    except (IsADirectoryError, NotADirectoryError):
        category = "not_a_file"
    except PermissionError:
        category = "permission_denied"
    except UnicodeDecodeError:
        category = "decode_error"
    except OSError:
        category = "io_error"
    raise ChunkSourceError(category)


class TextChunker:
    """Suddivide un testo in chunk deterministici a caratteri (F006, D4-D10, X1-X5, C9-C11)."""

    def __init__(
        self,
        chunk_size: int = 1000,
        overlap: int = 150,
        *,
        policy: FileAccessPolicy | None = None,
    ) -> None:
        if isinstance(chunk_size, bool) or not isinstance(chunk_size, int):
            raise TypeError("chunk_size deve essere int")
        if isinstance(overlap, bool) or not isinstance(overlap, int):
            raise TypeError("overlap deve essere int")
        if policy is not None and not isinstance(policy, FileAccessPolicy):
            raise TypeError("policy deve essere FileAccessPolicy o None")
        if chunk_size < 2:
            raise ValueError("chunk_size deve essere >= 2")
        if not 0 <= overlap < chunk_size:
            raise ValueError("overlap deve soddisfare 0 <= overlap < chunk_size")
        self._chunk_size = chunk_size
        self._overlap = overlap
        self._policy = policy

    def chunk_text(self, text: str, source_file: str) -> list[Chunk]:
        """Restituisce la lista completa dei chunk o solleva un errore; nessun risultato parziale."""
        if not isinstance(text, str):
            raise TypeError("text deve essere str")
        _validate_source_file(source_file)
        if len(text) > MAX_INPUT_CHARS:
            raise ChunkingLimitError("input_too_large")
        if _SURROGATE.search(text):
            raise ValueError("text contiene surrogati Unicode isolati")
        if not text:
            return []
        plan = _plan_boundaries(text, self._chunk_size, self._overlap)
        return [
            _build_chunk(text, source_file, ordinal, start, end)
            for ordinal, (start, end) in enumerate(plan)
        ]

    def chunk_file(self, path: Path) -> list[Chunk]:
        """Legge il file con FileAccessPolicy (F003/F004) e lo suddivide come chunk_text()."""
        policy = self._policy
        if policy is None:
            raise ConfigurationError(
                "chunk_file richiede una FileAccessPolicy esplicita"
            )
        if not isinstance(path, Path):
            raise TypeError("path deve essere un pathlib.Path")
        root = Path(os.path.abspath(policy.config.root))
        source_file = _relative_source(root, path)
        if source_file is None:
            raise ValueError(
                "path deve essere relativo alla radice autorizzata e normalizzato"
            )
        text = _read_protected(ContentReader(policy=policy), root / source_file)
        return self.chunk_text(text, source_file)
