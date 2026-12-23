"""Modelli condivisi di E09 (F044): documenti di specifica, sezioni e provenienza.

Tutti i modelli sono immutabili e serializzabili in JSON senza perdita
(``to_json`` / ``from_json``). Gli errori derivano da ``SpecificationError`` e portano un
``reason_code`` stabile, senza contenuto dei file né percorsi assoluti.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

__all__ = [
    "InvalidImportOptionsError",
    "NoSpecificationsFoundError",
    "RejectedSource",
    "SourceRef",
    "SpecSection",
    "SpecificationDocument",
    "SpecificationError",
    "SpecificationSet",
    "normalize_statement",
]

SCHEMA_VERSION = 1
_SPACES = re.compile(r"\s+")


def normalize_statement(text: str) -> str:
    """Forma normalizzata usata per gli ID: Unicode NFC, spazi collassati, senza bordi."""
    return _SPACES.sub(" ", unicodedata.normalize("NFC", text)).strip()


class SpecificationError(Exception):
    """Errore base di E09: ``reason_code`` stabile, messaggio privo di dati sensibili."""

    def __init__(self, reason_code: str, message: str | None = None) -> None:
        super().__init__(message or reason_code)
        self.reason_code = reason_code


class InvalidImportOptionsError(SpecificationError, ValueError):
    """Opzioni o sorgente di import non valide."""


class NoSpecificationsFoundError(SpecificationError):
    """Nessun file importabile; ``rejected`` elenca i rifiuti con il loro motivo."""

    def __init__(self, rejected: tuple[RejectedSource, ...] = ()) -> None:
        super().__init__("no_specifications_found", "nessuna specifica importabile")
        self.rejected = rejected


@dataclass(frozen=True, slots=True)
class SourceRef:
    """Punto di provenienza: documento, sezione e righe (1-based, testo normalizzato)."""

    document_id: str
    section_path: tuple[str, ...]
    start_line: int
    end_line: int

    def to_json(self) -> dict[str, Any]:
        return {
            "document_id": self.document_id,
            "section_path": list(self.section_path),
            "start_line": self.start_line,
            "end_line": self.end_line,
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> SourceRef:
        return cls(
            document_id=data["document_id"],
            section_path=tuple(data["section_path"]),
            start_line=data["start_line"],
            end_line=data["end_line"],
        )


@dataclass(frozen=True, slots=True)
class SpecSection:
    """Sezione di un documento.

    ``text`` è il corpo proprio della sezione (senza la riga del titolo e senza le
    sottosezioni). In Markdown e testo la riga ``k`` (da 0) del corpo si trova alla riga
    ``body_start_line + k`` del documento normalizzato.
    """

    section_path: tuple[str, ...]
    heading_level: int
    text: str
    ref: SourceRef

    @property
    def body_start_line(self) -> int:
        return self.ref.start_line + (1 if self.heading_level > 0 else 0)

    def to_json(self) -> dict[str, Any]:
        return {
            "section_path": list(self.section_path),
            "heading_level": self.heading_level,
            "text": self.text,
            "ref": self.ref.to_json(),
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> SpecSection:
        return cls(
            section_path=tuple(data["section_path"]),
            heading_level=data["heading_level"],
            text=data["text"],
            ref=SourceRef.from_json(data["ref"]),
        )


@dataclass(frozen=True, slots=True)
class SpecificationDocument:
    document_id: str
    relative_path: str  # POSIX
    format: str  # "markdown" | "text" | "json"
    sha256: str
    title: str | None
    sections: tuple[SpecSection, ...]
    schema_version: int = SCHEMA_VERSION

    def to_json(self) -> dict[str, Any]:
        return {
            "document_id": self.document_id,
            "relative_path": self.relative_path,
            "format": self.format,
            "sha256": self.sha256,
            "title": self.title,
            "sections": [section.to_json() for section in self.sections],
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> SpecificationDocument:
        return cls(
            document_id=data["document_id"],
            relative_path=data["relative_path"],
            format=data["format"],
            sha256=data["sha256"],
            title=data["title"],
            sections=tuple(SpecSection.from_json(item) for item in data["sections"]),
            schema_version=data["schema_version"],
        )


@dataclass(frozen=True, slots=True)
class RejectedSource:
    """File o cartella non importati, con il motivo (valore di ``ImportReasonCode``)."""

    relative_path: str
    reason_code: str

    def to_json(self) -> dict[str, Any]:
        return {"relative_path": self.relative_path, "reason_code": self.reason_code}

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> RejectedSource:
        return cls(data["relative_path"], data["reason_code"])


@dataclass(frozen=True, slots=True)
class SpecificationSet:
    """Insieme ordinato di documenti; ``complete`` è falso se c'è almeno un rifiuto."""

    documents: tuple[SpecificationDocument, ...]
    rejected: tuple[RejectedSource, ...]
    complete: bool
    schema_version: int = SCHEMA_VERSION

    def to_json(self) -> dict[str, Any]:
        return {
            "documents": [document.to_json() for document in self.documents],
            "rejected": [item.to_json() for item in self.rejected],
            "complete": self.complete,
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> SpecificationSet:
        return cls(
            documents=tuple(
                SpecificationDocument.from_json(item) for item in data["documents"]
            ),
            rejected=tuple(RejectedSource.from_json(item) for item in data["rejected"]),
            complete=data["complete"],
            schema_version=data["schema_version"],
        )
