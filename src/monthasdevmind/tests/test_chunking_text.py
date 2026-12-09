import dataclasses
import hashlib
import json
from pathlib import PurePosixPath

import pytest

from monthasdevmind.knowledge.chunking.text import (
    Chunk,
    ChunkingError,
    ChunkingLimitError,
    ChunkSourceError,
)


def _sha(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _id(source: str, start: int, end: int, content: str) -> str:
    payload = {
        "content_hash": _sha(content),
        "end_offset": end,
        "source_file": source,
        "start_offset": start,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return "c1:" + hashlib.sha256(canonical.encode("ascii")).hexdigest()


def _make(content: str = "abc", source: str = "docs/a.md", start: int = 0, **over):
    end = start + len(content)
    fields = {
        "chunk_id": _id(source, start, end, content),
        "source_file": source,
        "ordinal": 0,
        "start_offset": start,
        "end_offset": end,
        "content": content,
        "content_hash": _sha(content),
    }
    fields.update(over)
    return Chunk(**fields)


def test_valid_chunk_exposes_all_fields_and_serializes():
    chunk = _make("ciao", start=10)

    assert chunk.source_file == "docs/a.md"
    assert (chunk.start_offset, chunk.end_offset) == (10, 14)
    assert chunk.content == "ciao"
    assert chunk.content_hash == _sha("ciao")
    assert chunk.to_dict() == {
        "schema_version": 1,
        "chunk_id": chunk.chunk_id,
        "source_file": "docs/a.md",
        "ordinal": 0,
        "start_offset": 10,
        "end_offset": 14,
        "content": "ciao",
        "content_hash": _sha("ciao"),
    }


def test_fields_are_immutable_and_instances_use_slots():
    chunk = _make()

    with pytest.raises(dataclasses.FrozenInstanceError):
        chunk.content = "altro"  # type: ignore[misc]
    with pytest.raises(AttributeError):
        chunk.extra = 1  # type: ignore[attr-defined]
    assert not hasattr(chunk, "__dict__")


def test_repr_and_str_exclude_content():
    secret = "SEGRETO-XYZ-123"
    chunk = _make(secret)

    assert secret not in repr(chunk)
    assert secret not in str(chunk)


@pytest.mark.parametrize(
    "source",
    ["a.txt", "dir/sub/file.md", "cartella con spazi/x.txt", "e\u0301.txt"],
)
def test_valid_source_paths_are_kept_unchanged(source):
    assert _make(source=source).source_file == source


@pytest.mark.parametrize(
    "source",
    [
        "",
        "/abs/file.txt",
        "../fuori.txt",
        "a/../b.txt",
        "a\\b.txt",
        "C:file.txt",
        "a//b.txt",
        "./a.txt",
        "a/",
        "a\x00b.txt",
    ],
)
def test_invalid_source_paths_are_rejected(source):
    with pytest.raises(ValueError):
        _make(source=source)


def test_source_path_must_be_str_not_pure_path():
    with pytest.raises(TypeError):
        _make(source=PurePosixPath("docs/a.md"))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "over",
    [
        {"start_offset": -1},
        {"end_offset": 0},
        {"start_offset": True},
        {"end_offset": 3.0},
    ],
)
def test_invalid_offsets_are_rejected(over):
    with pytest.raises((TypeError, ValueError)):
        _make("abc", **over)


@pytest.mark.parametrize("ordinal", [-1, True, "0"])
def test_invalid_ordinal_is_rejected(ordinal):
    with pytest.raises((TypeError, ValueError)):
        _make(ordinal=ordinal)


def test_content_hash_mismatch_is_rejected():
    with pytest.raises(ValueError):
        _make("abc", content_hash=_sha("altro"))


def test_content_length_must_match_offsets():
    with pytest.raises(ValueError):
        _make("abc", end_offset=5)


def test_empty_content_is_rejected():
    with pytest.raises(ValueError):
        Chunk(
            chunk_id=_id("docs/a.md", 0, 0, ""),
            source_file="docs/a.md",
            ordinal=0,
            start_offset=0,
            end_offset=0,
            content="",
            content_hash=_sha(""),
        )


def test_chunk_id_is_deterministic_and_independent_of_ordinal():
    first = _make("abc", ordinal=0)
    second = _make("abc", ordinal=7)

    assert first.chunk_id == second.chunk_id
    assert first.chunk_id == _make("abc").chunk_id


def test_chunk_id_matches_known_vector():
    expected = _id("docs/a.md", 0, 3, "abc")
    assert _make("abc").chunk_id == expected
    assert expected.startswith("c1:") and len(expected) == 3 + 64


def test_wrong_chunk_id_is_rejected():
    with pytest.raises(ValueError):
        _make("abc", chunk_id="c1:" + "0" * 64)


def test_utf8_hashing_uses_utf8_bytes_not_code_units():
    content = "è€😀"
    chunk = _make(content)

    assert chunk.content_hash == hashlib.sha256(content.encode("utf-8")).hexdigest()
    assert chunk.end_offset - chunk.start_offset == 3


def test_isolated_surrogate_in_content_is_rejected_without_content():
    with pytest.raises(ValueError) as info:
        _make("ab\ud800cd")

    assert "\ud800" not in str(info.value)


def test_isolated_surrogate_in_source_is_rejected():
    with pytest.raises(ValueError):
        _make(source="docs/\ud800.md")


def test_crlf_content_is_preserved_exactly():
    chunk = _make("riga1\r\nriga2\r\n")

    assert chunk.content == "riga1\r\nriga2\r\n"
    assert chunk.end_offset == len("riga1\r\nriga2\r\n")
    assert chunk.content_hash == hashlib.sha256(b"riga1\r\nriga2\r\n").hexdigest()


def test_serialization_has_schema_version_one_and_round_trips_values():
    chunk = _make("ciao")
    data = chunk.to_dict()
    rebuilt = Chunk(**{k: v for k, v in data.items() if k != "schema_version"})

    assert data["schema_version"] == 1
    assert rebuilt == chunk


def test_exception_categories_are_stable_per_class():
    assert ChunkingError("unsplittable_boundary").category == "unsplittable_boundary"
    assert ChunkingLimitError("too_many_chunks").category == "too_many_chunks"
    assert ChunkSourceError("permission_denied").category == "permission_denied"


@pytest.mark.parametrize(
    ("cls", "category"),
    [
        (ChunkingError, "too_many_chunks"),
        (ChunkingLimitError, "permission_denied"),
        (ChunkSourceError, "unsplittable_boundary"),
        (ChunkingError, "conteudo sensibile"),
    ],
)
def test_category_not_allowed_for_class_is_rejected(cls, category):
    with pytest.raises(ValueError):
        cls(category)


def test_limit_error_is_value_error_and_chunking_error_but_source_error_is_not():
    assert isinstance(ChunkingLimitError("input_too_large"), ValueError)
    assert isinstance(ChunkingLimitError("input_too_large"), ChunkingError)
    assert not isinstance(ChunkSourceError("io_error"), ValueError)


def test_error_message_is_fixed_and_category_is_read_only():
    error = ChunkSourceError("io_error")

    assert str(error) == "Chunking failed: io_error"
    with pytest.raises(AttributeError):
        error.category = "altro"  # type: ignore[misc]


def test_errors_carry_no_chain_and_no_sensitive_path():
    with pytest.raises(ValueError) as info:
        _make(source="/home/utente/segreto/.env")

    message = str(info.value)
    assert "segreto" not in message and ".env" not in message
    assert info.value.__cause__ is None
    assert info.value.__context__ is None
