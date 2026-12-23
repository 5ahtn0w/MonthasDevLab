"""F044 — importatore di specifiche: da file Markdown, testo e JSON a documenti strutturati.

L'importatore legge solo attraverso ``ContentReader`` in modalità protetta, con una
``FileAccessPolicy`` radicata nella cartella delle specifiche: nessuna lettura diretta,
nessun link seguito, nessun accesso alla rete. Ogni file non importato compare in
``SpecificationSet.rejected`` con un motivo stabile; un rifiuto non ferma gli altri file.

La cartella è percorsa dall'importatore stesso con la policy di F004 e non con
``RepositoryScanner``: lo scanner omette in silenzio le estensioni che non conosce,
mentre qui ogni file scartato deve essere dichiarato.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import unicodedata
from bisect import bisect_right
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from json.decoder import JSONDecoder, scanstring
from pathlib import Path, PurePosixPath
from typing import Any, Protocol

from monthasdevmind.knowledge.policy import (
    AccessDeniedError,
    ConfigurationError,
    FileAccessPolicy,
    PolicyConfig,
    ReasonCode,
    SymlinkPolicy,
)
from monthasdevmind.knowledge.reader import ContentReader
from monthasdevmind.observability import get_logger, log_event
from monthasdevmind.specs._markdown import FenceTracker, atx_heading
from monthasdevmind.specs.models import (
    InvalidImportOptionsError,
    NoSpecificationsFoundError,
    RejectedSource,
    SourceRef,
    SpecificationDocument,
    SpecificationError,
    SpecificationSet,
    SpecSection,
)

__all__ = [
    "SUPPORTED_FORMATS",
    "ImportOptions",
    "ImportReasonCode",
    "SpecificationImporter",
]

#: estensione → formato del documento (decisione D2: solo libreria standard)
SUPPORTED_FORMATS: dict[str, str] = {
    ".md": "markdown",
    ".markdown": "markdown",
    ".txt": "text",
    ".json": "json",
}
_FORMAT_NAMES = frozenset(SUPPORTED_FORMATS.values())
_MAX_DEPTH = 64
_WHITESPACE = " \t\n\r"


class ImportReasonCode(StrEnum):
    """Motivi stabili di rifiuto di una sorgente (parte del contratto)."""

    UNSUPPORTED_FORMAT = "unsupported_format"
    DECODE_ERROR = "decode_error"
    TOO_LARGE = "too_large"
    INVALID_JSON = "invalid_json"
    DEPTH_EXCEEDED = "depth_exceeded"
    ACCESS_DENIED = "access_denied"
    IO_ERROR = "io_error"
    LIMIT_REACHED = "limit_reached"


@dataclass(frozen=True, slots=True)
class ImportOptions:
    """Limiti dell'import. ``max_section_depth`` vale per l'annidamento dei titoli
    Markdown e per quello di oggetti e liste JSON."""

    formats: tuple[str, ...] = tuple(SUPPORTED_FORMATS)
    max_file_bytes: int = 2 * 1024 * 1024
    max_total_bytes: int = 20 * 1024 * 1024
    max_files: int = 200
    max_section_depth: int = 6
    follow_symlinks: bool = False

    def __post_init__(self) -> None:
        formats = tuple(self.formats)
        if not formats or any(item not in SUPPORTED_FORMATS for item in formats):
            raise InvalidImportOptionsError(
                "invalid_formats", "formati ammessi: .md, .markdown, .txt, .json"
            )
        object.__setattr__(self, "formats", formats)
        for name in ("max_file_bytes", "max_total_bytes", "max_files"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise InvalidImportOptionsError(
                    "invalid_limit", f"{name} deve essere un intero > 0"
                )
        depth = self.max_section_depth
        if isinstance(depth, bool) or not isinstance(depth, int):
            raise InvalidImportOptionsError("invalid_limit", "max_section_depth")
        if not 1 <= depth <= _MAX_DEPTH:
            raise InvalidImportOptionsError(
                "invalid_limit", f"max_section_depth deve stare tra 1 e {_MAX_DEPTH}"
            )
        if self.follow_symlinks is not False:
            raise InvalidImportOptionsError(
                "follow_symlinks_unsupported",
                "i link non sono seguiti in questa versione",
            )


class _Reader(Protocol):
    def read(self, file_path: Path) -> str: ...


def _default_reader(policy: FileAccessPolicy) -> _Reader:
    return ContentReader(policy=policy)


def _normalize(raw: str) -> str:
    """Senza BOM, fine riga ``\\n``, Unicode NFC."""
    text = raw.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    return unicodedata.normalize("NFC", text)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _document_id(relative_path: str) -> str:
    """Identità del documento: dipende dal percorso relativo, non dal contenuto.

    File identici in percorsi diversi hanno ID diversi e lo stesso file riletto ha lo
    stesso ID. Una modifica al file cambia ``sha256`` ma non l'ID: così gli ID dei
    requisiti, che ne derivano, non cambiano tutti a ogni ritocco del documento.
    """
    return "DOC-" + _sha256("document\n" + relative_path)[:12]


# ── Markdown e testo ─────────────────────────────────────────────────────────────────


def _trim(body: list[str]) -> list[str]:
    end = len(body)
    while end and not body[end - 1].strip():
        end -= 1
    return body[:end]


def _markdown_sections(
    lines: list[str], document_id: str, max_depth: int
) -> tuple[tuple[SpecSection, ...], str | None]:
    sections: list[SpecSection] = []
    stack: list[tuple[int, str]] = []
    fences = FenceTracker()
    first_title: str | None = None
    top_title: str | None = None
    path: tuple[str, ...] = ()
    level = 0
    start = 1
    body: list[str] = []

    def close() -> None:
        kept = _trim(body)
        if level == 0 and not kept:
            return
        end = start + len(kept) - (0 if level else 1)
        ref = SourceRef(document_id, path, start, max(end, start))
        sections.append(SpecSection(path, level, "\n".join(kept), ref))

    for number, line in enumerate(lines, start=1):
        heading = None if fences.inside(line) else atx_heading(line)
        if heading is None:
            body.append(line)
            continue
        close()
        level, title = heading
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))
        if len(stack) > max_depth:
            raise SpecificationError(ImportReasonCode.DEPTH_EXCEEDED)
        path = tuple(item[1] for item in stack)
        start, body = number, []
        first_title = title if first_title is None else first_title
        if level == 1 and top_title is None:
            top_title = title
    close()
    return tuple(sections), top_title if top_title is not None else first_title


def _text_sections(lines: list[str], document_id: str) -> tuple[SpecSection, ...]:
    kept = _trim(lines)
    if not kept:
        return ()
    ref = SourceRef(document_id, (), 1, len(kept))
    return (SpecSection((), 0, "\n".join(kept), ref),)


# ── JSON ─────────────────────────────────────────────────────────────────────────────


def _json_depth(text: str) -> int:
    """Annidamento massimo di oggetti e liste, senza interpretare il contenuto."""
    depth = deepest = 0
    in_string = escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
            deepest = max(deepest, depth)
        elif char in "]}":
            depth -= 1
    return deepest


def _reject_constant(_name: str) -> Any:
    raise ValueError("costante non ammessa")


def _skip(text: str, index: int) -> int:
    while index < len(text) and text[index] in _WHITESPACE:
        index += 1
    return index


def _top_level_spans(text: str) -> list[tuple[str, Any, int, int]]:
    """Chiavi di primo livello con valore e intervallo di caratteri (testo già valido)."""
    decoder = JSONDecoder()
    spans = []
    index = _skip(text, 0) + 1
    while True:
        index = _skip(text, index)
        if text[index] == "}":
            return spans
        key_start = index
        key, index = scanstring(text, index + 1)
        index = _skip(text, _skip(text, index) + 1)
        value, index = decoder.raw_decode(text, index)
        spans.append((key, value, key_start, index))
        index = _skip(text, index)
        if text[index] == ",":
            index += 1


def _json_sections(
    text: str, document_id: str, max_depth: int
) -> tuple[tuple[SpecSection, ...], str | None]:
    if _json_depth(text) > max_depth:
        raise SpecificationError(ImportReasonCode.DEPTH_EXCEEDED)
    try:
        value = json.loads(text, parse_constant=_reject_constant)
    except RecursionError as error:
        raise SpecificationError(ImportReasonCode.DEPTH_EXCEEDED) from error
    except ValueError as error:
        raise SpecificationError(ImportReasonCode.INVALID_JSON) from error

    total = max(len(_trim(text.split("\n"))), 1)
    if not isinstance(value, dict):
        ref = SourceRef(document_id, (), 1, total)
        return (SpecSection((), 0, _json_text(value), ref),), None

    starts = [0]
    starts.extend(index + 1 for index, char in enumerate(text) if char == "\n")
    sections = []
    for key, item, begin, end in _top_level_spans(text):
        ref = SourceRef(
            document_id,
            (key,),
            bisect_right(starts, begin),
            bisect_right(starts, max(end - 1, begin)),
        )
        sections.append(SpecSection((key,), 1, _json_text(item), ref))
    title = value.get("title")
    return tuple(sections), title if isinstance(title, str) else None


def _json_text(value: Any) -> str:
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value)
    return json.dumps(value, ensure_ascii=False, indent=2)


# ── importatore ──────────────────────────────────────────────────────────────────────


class SpecificationImporter:
    """Importa file di specifica in un ``SpecificationSet`` ordinato e riproducibile."""

    def __init__(
        self,
        options: ImportOptions | None = None,
        *,
        reader_factory: Callable[[FileAccessPolicy], _Reader] | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self._options = options or ImportOptions()
        self._reader_factory = reader_factory or _default_reader
        self._logger = logger or get_logger("specs")

    @property
    def options(self) -> ImportOptions:
        return self._options

    def import_text(
        self, text: str, *, name: str, format: str
    ) -> SpecificationDocument:
        """Costruisce un documento da testo già letto. ``name`` è il percorso relativo
        POSIX che identifica il documento; ``format`` è markdown, text o json."""
        if format not in _FORMAT_NAMES:
            raise SpecificationError(ImportReasonCode.UNSUPPORTED_FORMAT)
        relative = PurePosixPath(name)
        if not name or relative.is_absolute() or ".." in relative.parts or "\\" in name:
            raise InvalidImportOptionsError(
                "invalid_name", "il nome deve essere un percorso relativo POSIX"
            )
        normalized = _normalize(text)
        content_hash = _sha256(normalized)
        document_id = _document_id(relative.as_posix())
        depth = self._options.max_section_depth
        title: str | None = None
        if format == "json":
            sections, title = _json_sections(normalized, document_id, depth)
        elif format == "markdown":
            sections, title = _markdown_sections(
                normalized.split("\n"), document_id, depth
            )
        else:
            sections = _text_sections(normalized.split("\n"), document_id)
        return SpecificationDocument(
            document_id=document_id,
            relative_path=relative.as_posix(),
            format=format,
            sha256=content_hash,
            title=title,
            sections=sections,
        )

    def import_path(self, source: Path) -> SpecificationSet:
        """Importa un file o una cartella. Solleva ``NoSpecificationsFoundError`` se
        nessun file è importabile e ``InvalidImportOptionsError`` se la sorgente non
        esiste."""
        source = Path(source)
        try:
            resolved = source.resolve(strict=True)
        except (OSError, RuntimeError) as error:
            raise InvalidImportOptionsError(
                "source_not_found", f"sorgente non trovata: {source.name}"
            ) from error
        if resolved.is_dir():
            root, single = resolved, None
        elif resolved.is_file():
            root, single = resolved.parent, resolved
        else:
            raise InvalidImportOptionsError(
                "source_not_found", f"sorgente non valida: {source.name}"
            )
        try:
            policy = FileAccessPolicy(
                PolicyConfig(
                    root=root,
                    max_file_size_bytes=self._options.max_file_bytes,
                    symlink_policy=SymlinkPolicy.DENY_ALL,
                )
            )
        except ConfigurationError as error:
            raise InvalidImportOptionsError(
                "source_not_found", f"sorgente non valida: {source.name}"
            ) from error

        rejected: list[RejectedSource] = []
        if single is None:
            candidates = self._enumerate(root, policy, rejected)
        else:
            candidates = [(single.name, single)]
        documents = self._read_all(candidates, policy, rejected)
        rejected.sort(key=lambda item: (item.relative_path, item.reason_code))
        reasons: dict[str, int] = {}
        for item in rejected:
            reasons[item.reason_code] = reasons.get(item.reason_code, 0) + 1
        log_event(
            self._logger,
            "specs_import_completed",
            component="specs",
            status="ok" if not rejected else "partial",
            documents=len(documents),
            rejected=len(rejected),
            reasons=",".join(
                f"{code}={count}" for code, count in sorted(reasons.items())
            ),
        )
        if not documents:
            raise NoSpecificationsFoundError(tuple(rejected))
        return SpecificationSet(tuple(documents), tuple(rejected), not rejected)

    def _reject(self, rejected: list[RejectedSource], path: str, code: str) -> None:
        rejected.append(RejectedSource(path, str(ImportReasonCode(code))))

    def _enumerate(
        self, root: Path, policy: FileAccessPolicy, rejected: list[RejectedSource]
    ) -> list[tuple[str, Path]]:
        """File della cartella in ordine di percorso relativo; le cartelle negate dalla
        policy sono dichiarate e non attraversate."""
        found: list[tuple[str, Path]] = []
        cap = max(10 * self._options.max_files, 1000)

        def relative(path: Path) -> str:
            return path.relative_to(root).as_posix()

        def on_error(error: OSError) -> None:
            location = Path(error.filename) if error.filename else root
            name = relative(location) if location != root else "."
            self._reject(rejected, name, ImportReasonCode.IO_ERROR)

        for current, directories, names in os.walk(root, onerror=on_error):
            kept = []
            for directory in sorted(directories):
                path = Path(current) / directory
                if policy.evaluate_directory(path).allowed:
                    kept.append(directory)
                else:
                    self._reject(
                        rejected, relative(path) + "/", ImportReasonCode.ACCESS_DENIED
                    )
            directories[:] = kept
            for name in names:
                path = Path(current) / name
                found.append((relative(path), path))
            if len(found) > cap:
                # cartella troppo grande per essere una raccolta di specifiche
                self._reject(rejected, ".", ImportReasonCode.LIMIT_REACHED)
                break
        return sorted(found)

    def _read_all(
        self,
        candidates: list[tuple[str, Path]],
        policy: FileAccessPolicy,
        rejected: list[RejectedSource],
    ) -> list[SpecificationDocument]:
        reader = self._reader_factory(policy)
        options = self._options
        documents: list[SpecificationDocument] = []
        seen: dict[str, int] = {}
        total = 0
        limit_hit = False
        for relative, path in candidates:
            if limit_hit:
                self._reject(rejected, relative, ImportReasonCode.LIMIT_REACHED)
                continue
            if not policy.evaluate_path(path).allowed:
                self._reject(rejected, relative, ImportReasonCode.ACCESS_DENIED)
                continue
            suffix = path.suffix.lower()
            if suffix not in options.formats:
                self._reject(rejected, relative, ImportReasonCode.UNSUPPORTED_FORMAT)
                continue
            if len(documents) >= options.max_files:
                limit_hit = True
                self._reject(rejected, relative, ImportReasonCode.LIMIT_REACHED)
                continue
            try:
                raw = reader.read(path)
            except AccessDeniedError as error:
                too_large = error.decision.reason_code == ReasonCode.TOO_LARGE
                code = (
                    ImportReasonCode.TOO_LARGE
                    if too_large
                    else ImportReasonCode.ACCESS_DENIED
                )
                self._reject(rejected, relative, code)
                continue
            except UnicodeDecodeError:
                self._reject(rejected, relative, ImportReasonCode.DECODE_ERROR)
                continue
            except OSError:
                self._reject(rejected, relative, ImportReasonCode.IO_ERROR)
                continue
            size = len(raw.encode("utf-8"))
            if total + size > options.max_total_bytes:
                limit_hit = True
                self._reject(rejected, relative, ImportReasonCode.LIMIT_REACHED)
                continue
            try:
                document = self.import_text(
                    raw, name=relative, format=SUPPORTED_FORMATS[suffix]
                )
            except SpecificationError as error:
                self._reject(rejected, relative, error.reason_code)
                continue
            total += size
            count = seen.get(document.document_id, 0) + 1
            seen[document.document_id] = count
            if count > 1:
                document = _renamed(document, f"{document.document_id}-{count}")
                log_event(
                    self._logger,
                    "specs_document_id_collision",
                    level=logging.WARNING,
                    component="specs",
                    sha=document.sha256[:8],
                )
            log_event(
                self._logger,
                "specs_document_imported",
                level=logging.DEBUG,
                component="specs",
                format=document.format,
                sha=document.sha256[:8],
                sections=len(document.sections),
            )
            documents.append(document)
        return documents


def _renamed(
    document: SpecificationDocument, document_id: str
) -> SpecificationDocument:
    """Stesso documento con un altro ID (collisione), riferimenti delle sezioni inclusi."""
    sections = tuple(
        SpecSection(
            section.section_path,
            section.heading_level,
            section.text,
            SourceRef(
                document_id,
                section.ref.section_path,
                section.ref.start_line,
                section.ref.end_line,
            ),
        )
        for section in document.sections
    )
    return SpecificationDocument(
        document_id=document_id,
        relative_path=document.relative_path,
        format=document.format,
        sha256=document.sha256,
        title=document.title,
        sections=sections,
    )
