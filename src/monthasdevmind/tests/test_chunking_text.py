import dataclasses
import hashlib
import itertools
import json
import logging
import os
import random
import traceback
from pathlib import Path, PurePosixPath

import pytest

from monthasdevmind.knowledge import reader as reader_module
from monthasdevmind.knowledge.chunking import text as chunking_text
from monthasdevmind.knowledge.chunking.text import (
    Chunk,
    ChunkingError,
    ChunkingLimitError,
    ChunkSourceError,
    TextChunker,
)
from monthasdevmind.knowledge.policy import (
    AccessDeniedError,
    ConfigurationError,
    FileAccessPolicy,
    PolicyConfig,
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
    # Attributo non dichiarato su frozen+slots: AttributeError o TypeError secondo la patch di CPython.
    with pytest.raises((AttributeError, TypeError)):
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


def _assert_no_crlf_split(text: str, chunks: list[Chunk]) -> None:
    for chunk in chunks:
        for offset in (chunk.start_offset, chunk.end_offset):
            if 0 < offset < len(text):
                assert not (text[offset - 1] == "\r" and text[offset] == "\n")
    for index in range(len(text) - 1):
        if text[index : index + 2] == "\r\n":
            assert any(
                c.start_offset <= index and index + 2 <= c.end_offset for c in chunks
            )


def _assert_invariants(text: str, chunks: list[Chunk], chunk_size: int, overlap: int):
    if not text:
        assert chunks == []
        return
    assert chunks[0].start_offset == 0
    assert chunks[-1].end_offset == len(text)
    assert len(chunks) <= len(text)
    assert [c.ordinal for c in chunks] == list(range(len(chunks)))
    for chunk in chunks:
        assert chunk.content == text[chunk.start_offset : chunk.end_offset]
        assert 0 < len(chunk.content) <= chunk_size
        assert chunk.chunk_id == _id(
            chunk.source_file, chunk.start_offset, chunk.end_offset, chunk.content
        )
    for prev, cur in itertools.pairwise(chunks):
        assert cur.start_offset > prev.start_offset
        assert cur.end_offset > prev.end_offset
        assert cur.start_offset == prev.end_offset - overlap
        if overlap > 0:
            assert cur.start_offset < prev.end_offset
        else:
            assert cur.start_offset == prev.end_offset
    rebuilt = chunks[0].content + "".join(c.content[overlap:] for c in chunks[1:])
    assert rebuilt == text
    _assert_no_crlf_split(text, chunks)


SOURCE = "docs/a.txt"


def test_empty_text_returns_no_chunks():
    assert TextChunker().chunk_text("", SOURCE) == []


def test_short_text_is_one_chunk_with_exact_offsets():
    (chunk,) = TextChunker().chunk_text("ciao", SOURCE)

    assert (chunk.ordinal, chunk.start_offset, chunk.end_offset) == (0, 0, 4)
    assert chunk.content == "ciao"


def test_multiple_chunks_have_exact_offsets_and_sequential_ordinals():
    chunks = TextChunker(10, 3).chunk_text("a" * 25, SOURCE)

    assert [(c.start_offset, c.end_offset) for c in chunks] == [
        (0, 10),
        (7, 17),
        (14, 24),
        (21, 25),
    ]
    assert [c.ordinal for c in chunks] == [0, 1, 2, 3]


def test_whitespace_only_text_produces_one_chunk():
    text = "   \n\t  "
    (chunk,) = TextChunker().chunk_text(text, SOURCE)

    assert chunk.content == text


def test_chunk_ids_are_deterministic_and_match_formula():
    text = "uno due tre quattro cinque sei"
    first = TextChunker(10, 2).chunk_text(text, SOURCE)
    second = TextChunker(10, 2).chunk_text(text, SOURCE)

    assert first == second
    assert [c.chunk_id for c in first] == [c.chunk_id for c in second]


def test_newline_is_preferred_inside_window():
    chunks = TextChunker(8, 0).chunk_text("aaaaaa\nbbbbbbbbbb", SOURCE)

    assert chunks[0].content == "aaaaaa\n"


def test_whitespace_is_used_when_no_newline_in_window():
    chunks = TextChunker(8, 0).chunk_text("aaaaaa bbbbbbbbbbb", SOURCE)

    assert chunks[0].content == "aaaaaa "


def test_hard_cut_when_no_boundary_exists():
    chunks = TextChunker(8, 2).chunk_text("a" * 20, SOURCE)

    assert [(c.start_offset, c.end_offset) for c in chunks] == [
        (0, 8),
        (6, 14),
        (12, 20),
    ]


def test_newline_outside_window_is_ignored():
    chunks = TextChunker(8, 0).chunk_text("aaaa\nbbbbbbbbbbbb", SOURCE)

    assert chunks[0].end_offset == 8


def test_strict_forward_progress_and_exact_overlap():
    text = "x" * 40
    chunks = TextChunker(10, 4).chunk_text(text, SOURCE)

    _assert_invariants(text, chunks, 10, 4)


def test_high_overlap_advances_by_one_and_reconstructs():
    text = "abcdefghijklmnopqrstuvwxyz"
    chunks = TextChunker(10, 9).chunk_text(text, SOURCE)

    _assert_invariants(text, chunks, 10, 9)
    assert chunks[1].start_offset == chunks[0].end_offset - 9


def test_crlf_is_preserved_and_never_split():
    text = "linea1\r\nlinea2\r\nlinea3"
    for chunk_size in range(2, 12):
        for overlap in range(chunk_size):
            try:
                chunks = TextChunker(chunk_size, overlap).chunk_text(text, SOURCE)
            except ChunkingError as error:
                assert error.category == "unsplittable_boundary"
                continue
            _assert_invariants(text, chunks, chunk_size, overlap)


def test_mixed_crlf_and_lf_is_handled():
    text = "a\nb\r\nc\r\n\nd\r\n\r\ne"
    for chunk_size in range(2, 10):
        for overlap in range(chunk_size):
            try:
                chunks = TextChunker(chunk_size, overlap).chunk_text(text, SOURCE)
            except ChunkingError:
                continue
            _assert_invariants(text, chunks, chunk_size, overlap)


def test_repeated_crlf_with_chunk_size_two_and_overlap_one_is_unsplittable():
    with pytest.raises(ChunkingError) as info:
        TextChunker(2, 1).chunk_text("\r\n" * 5, SOURCE)

    assert info.value.category == "unsplittable_boundary"
    assert str(info.value) == "Chunking failed: unsplittable_boundary"


def test_unsplittable_error_is_deterministic_and_leaks_no_text():
    text = "qwzk\r\n" * 6
    outcomes = set()
    for _ in range(3):
        try:
            TextChunker(3, 2).chunk_text(text, SOURCE)
            outcomes.add("ok")
        except ChunkingError as error:
            outcomes.add(error.category)
            assert "qwzk" not in str(error)
            assert error.__cause__ is None and error.__context__ is None
    assert outcomes == {"unsplittable_boundary"}


def test_accented_text_offsets_count_code_points():
    text = "café élève"
    chunks = TextChunker(5, 1).chunk_text(text, SOURCE)

    _assert_invariants(text, chunks, 5, 1)


def test_emoji_offsets_count_code_points_not_utf16_units():
    text = "\U0001f600" * 10
    chunks = TextChunker(4, 1).chunk_text(text, SOURCE)

    assert chunks[0].end_offset == 4
    _assert_invariants(text, chunks, 4, 1)


def test_bom_is_preserved_at_its_position():
    (chunk,) = TextChunker().chunk_text("\ufeffabc", SOURCE)

    assert chunk.content == "\ufeffabc"
    assert (chunk.start_offset, chunk.end_offset) == (0, 4)


def test_nfd_text_is_not_normalized():
    text = "cafe\u0301"
    (chunk,) = TextChunker().chunk_text(text, SOURCE)

    assert chunk.content == text
    assert len(chunk.content) == 5


def test_isolated_surrogate_in_text_is_rejected_without_leaking_it():
    with pytest.raises(ValueError) as info:
        TextChunker().chunk_text("ab\ud800cd", SOURCE)

    assert "\ud800" not in str(info.value)


def test_max_input_chars_limit_is_enforced_at_boundary(monkeypatch):
    monkeypatch.setattr(chunking_text, "MAX_INPUT_CHARS", 200)
    assert TextChunker(50, 10).chunk_text("a" * 200, SOURCE)

    with pytest.raises(ChunkingLimitError) as info:
        TextChunker(50, 10).chunk_text("a" * 201, SOURCE)
    assert info.value.category == "input_too_large"


def test_input_over_real_limit_is_rejected_before_any_chunk(monkeypatch):
    calls = []
    monkeypatch.setattr(
        chunking_text,
        "_compute_chunk_id",
        lambda *args: calls.append(args) or "c1:" + "0" * 64,
    )

    with pytest.raises(ChunkingLimitError) as info:
        TextChunker().chunk_text("a" * (1_048_576 + 1), SOURCE)

    assert info.value.category == "input_too_large"
    assert calls == []


def test_max_chunks_exact_is_accepted_and_one_more_is_rejected():
    assert len(TextChunker(2, 0).chunk_text("ab" * 10_000, SOURCE)) == 10_000

    with pytest.raises(ChunkingLimitError) as info:
        TextChunker(2, 0).chunk_text("ab" * 10_001, SOURCE)
    assert info.value.category == "too_many_chunks"


def test_too_many_chunks_creates_no_chunk(monkeypatch):
    calls = []
    monkeypatch.setattr(
        chunking_text,
        "_compute_chunk_id",
        lambda *args: calls.append(args) or "c1:" + "0" * 64,
    )

    with pytest.raises(ChunkingLimitError):
        TextChunker(2, 0).chunk_text("ab" * 10_001, SOURCE)
    assert calls == []


def test_max_output_chars_exact_is_accepted_and_one_more_is_rejected(monkeypatch):
    monkeypatch.setattr(chunking_text, "MAX_OUTPUT_CHARS", 34)
    chunks = TextChunker(10, 3).chunk_text("a" * 25, SOURCE)
    assert sum(c.end_offset - c.start_offset for c in chunks) == 34

    monkeypatch.setattr(chunking_text, "MAX_OUTPUT_CHARS", 33)
    with pytest.raises(ChunkingLimitError) as info:
        TextChunker(10, 3).chunk_text("a" * 25, SOURCE)
    assert info.value.category == "output_too_large"


def test_output_amplification_is_rejected_for_large_chunks():
    text = "a" * 1_048_576
    with pytest.raises(ChunkingLimitError) as info:
        TextChunker(500_000, 499_000).chunk_text(text, SOURCE)
    assert info.value.category == "output_too_large"


@pytest.mark.parametrize("chunk_size", [0, 1, -5])
def test_chunk_size_below_two_is_rejected(chunk_size):
    with pytest.raises(ValueError):
        TextChunker(chunk_size, 0)


@pytest.mark.parametrize("overlap", [-1, 10, 11])
def test_overlap_outside_range_is_rejected(overlap):
    with pytest.raises(ValueError):
        TextChunker(10, overlap)


@pytest.mark.parametrize(
    ("chunk_size", "overlap"),
    [(True, 0), (10, False), (10.0, 1), (10, "1")],
)
def test_non_int_or_bool_parameters_are_rejected(chunk_size, overlap):
    with pytest.raises(TypeError):
        TextChunker(chunk_size, overlap)


def test_invalid_policy_type_is_rejected():
    with pytest.raises(TypeError):
        TextChunker(policy="non-una-policy")  # type: ignore[arg-type]


def test_invalid_source_is_rejected_before_text_is_processed():
    with pytest.raises(ValueError):
        TextChunker().chunk_text("a" * (1_048_576 + 1), "/assoluto/x.txt")


def test_non_str_text_is_rejected():
    with pytest.raises(TypeError):
        TextChunker().chunk_text(b"bytes", SOURCE)  # type: ignore[arg-type]


def test_unexpected_programming_error_is_not_converted(monkeypatch):
    def boom(*args):
        raise RuntimeError("bug interno")

    monkeypatch.setattr(chunking_text, "_compute_chunk_id", boom)
    with pytest.raises(RuntimeError):
        TextChunker().chunk_text("abc", SOURCE)


ALPHABET = "ab \t\r\n\u00e8\U0001f600\ufeff"


def test_random_inputs_satisfy_invariants_and_are_deterministic():
    rng = random.Random(20260609)
    successes = 0
    for _ in range(400):
        chunk_size = rng.randint(2, 12)
        overlap = rng.randint(0, chunk_size - 1)
        text = "".join(rng.choice(ALPHABET) for _ in range(rng.randint(0, 120)))
        chunker = TextChunker(chunk_size, overlap)
        try:
            chunks = chunker.chunk_text(text, SOURCE)
        except ChunkingError as error:
            assert error.category == "unsplittable_boundary"
            assert "\r\n" in text
            continue
        successes += 1
        _assert_invariants(text, chunks, chunk_size, overlap)
        assert chunker.chunk_text(text, SOURCE) == chunks
    assert successes > 300


def test_random_larger_inputs_keep_bounded_output_and_reconstruction():
    rng = random.Random(7)
    for _ in range(20):
        chunk_size = rng.randint(50, 300)
        overlap = rng.randint(0, chunk_size - 1)
        alphabet = "ab cd\n\t\u00e8"
        text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 3000)))
        chunks = TextChunker(chunk_size, overlap).chunk_text(text, SOURCE)
        _assert_invariants(text, chunks, chunk_size, overlap)
        assert sum(c.end_offset - c.start_offset for c in chunks) <= (
            chunking_text.MAX_OUTPUT_CHARS
        )


SENTINEL = "SEGRETO-DA-NON-ESPORRE-42"


def _policy(root: Path, **overrides) -> FileAccessPolicy:
    return FileAccessPolicy(PolicyConfig(root=root, **overrides))


def _write(root: Path, name: str, data: bytes) -> Path:
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return target


def _symlink_or_skip(link: Path, target: Path) -> None:
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(
            f"symlink non disponibile su questa piattaforma: {type(exc).__name__}"
        )


def test_chunk_file_requires_explicit_policy(tmp_path, monkeypatch):
    _write(tmp_path, "a.txt", b"ciao")

    def forbidden(*args, **kwargs):
        raise AssertionError("ContentReader non deve essere creato senza policy")

    monkeypatch.setattr(chunking_text, "ContentReader", forbidden)
    with pytest.raises(ConfigurationError):
        TextChunker().chunk_file(tmp_path / "a.txt")


def test_chunk_file_authorized_utf8_matches_chunk_text(tmp_path):
    content = "primo\nsecondo\nterzo èè 😀\n"
    _write(tmp_path, "docs/a.txt", content.encode("utf-8"))
    chunker = TextChunker(8, 2, policy=_policy(tmp_path))

    from_file = chunker.chunk_file(Path("docs/a.txt"))
    from_text = chunker.chunk_text(content, "docs/a.txt")

    assert from_file == from_text
    assert [c.ordinal for c in from_file] == list(range(len(from_file)))


def test_chunk_file_accepts_absolute_path_under_root_and_gives_relative_source(
    tmp_path,
):
    file_path = _write(tmp_path, "docs/a.txt", b"contenuto")
    (chunk,) = TextChunker(policy=_policy(tmp_path)).chunk_file(file_path)

    assert chunk.source_file == "docs/a.txt"
    assert str(tmp_path) not in chunk.source_file


def test_empty_file_returns_no_chunks(tmp_path):
    _write(tmp_path, "vuoto.txt", b"")

    assert TextChunker(policy=_policy(tmp_path)).chunk_file(Path("vuoto.txt")) == []


def test_crlf_file_preserves_sequences_exactly(tmp_path):
    data = b"riga1\r\nriga2\r\nriga3\n\r\nultima"
    _write(tmp_path, "crlf.txt", data)
    chunker = TextChunker(7, 2, policy=_policy(tmp_path))

    chunks = chunker.chunk_file(Path("crlf.txt"))

    assert chunks == chunker.chunk_text(data.decode("utf-8"), "crlf.txt")
    decoded = data.decode("utf-8")
    for chunk in chunks:
        assert chunk.content == decoded[chunk.start_offset : chunk.end_offset]


def test_bom_is_preserved_in_first_chunk(tmp_path):
    _write(tmp_path, "bom.txt", b"\xef\xbb\xbfabc")

    (chunk,) = TextChunker(policy=_policy(tmp_path)).chunk_file(Path("bom.txt"))

    assert chunk.content == "\ufeffabc"
    assert chunk.start_offset == 0


def test_unicode_file_counts_code_points(tmp_path):
    text = "café 😀 élève"
    _write(tmp_path, "u.txt", text.encode("utf-8"))

    chunks = TextChunker(5, 1, policy=_policy(tmp_path)).chunk_file(Path("u.txt"))

    assert chunks == TextChunker(5, 1).chunk_text(text, "u.txt")


@pytest.mark.parametrize("name", [".env", ".env.local", "chiave.pem"])
def test_sensitive_files_are_denied(tmp_path, name):
    _write(tmp_path, name, f"{SENTINEL}".encode())

    with pytest.raises(AccessDeniedError) as info:
        TextChunker(policy=_policy(tmp_path)).chunk_file(Path(name))

    assert SENTINEL not in str(info.value)


def test_outside_root_absolute_path_is_rejected_without_reading(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    root.mkdir()
    outside = _write(tmp_path, "fuori.txt", SENTINEL.encode())

    def forbidden(*args, **kwargs):
        raise AssertionError("nessuna lettura fuori root")

    monkeypatch.setattr(chunking_text, "ContentReader", forbidden)
    with pytest.raises(ValueError) as info:
        TextChunker(policy=_policy(root)).chunk_file(outside)

    assert str(tmp_path) not in str(info.value)
    assert SENTINEL not in str(info.value)


@pytest.mark.parametrize("relative", ["../x.txt", "docs/../../x.txt"])
def test_relative_traversal_is_rejected(tmp_path, relative):
    with pytest.raises(ValueError):
        TextChunker(policy=_policy(tmp_path)).chunk_file(Path(relative))


def test_external_symlink_is_denied(tmp_path):
    root = tmp_path / "repo"
    outside = _write(tmp_path, "esterno.txt", SENTINEL.encode())
    root.mkdir()
    link = root / "link.txt"
    _symlink_or_skip(link, outside)

    with pytest.raises(AccessDeniedError) as info:
        TextChunker(policy=_policy(root)).chunk_file(Path("link.txt"))

    assert SENTINEL not in str(info.value)


def test_broken_symlink_is_denied_by_policy(tmp_path):
    link = tmp_path / "rotto.txt"
    _symlink_or_skip(link, tmp_path / "inesistente.txt")

    with pytest.raises(AccessDeniedError):
        TextChunker(policy=_policy(tmp_path)).chunk_file(Path("rotto.txt"))


def test_oversized_file_is_denied(tmp_path):
    _write(tmp_path, "grande.txt", b"x" * 50)

    with pytest.raises(AccessDeniedError):
        TextChunker(policy=_policy(tmp_path, max_file_size_bytes=10)).chunk_file(
            Path("grande.txt")
        )


def test_binary_extension_is_denied(tmp_path):
    _write(tmp_path, "immagine.png", b"testo")

    with pytest.raises(AccessDeniedError):
        TextChunker(policy=_policy(tmp_path)).chunk_file(Path("immagine.png"))


def test_nul_byte_content_is_denied_as_binary(tmp_path):
    _write(tmp_path, "binario.txt", b"ab\x00cd")

    with pytest.raises(AccessDeniedError):
        TextChunker(policy=_policy(tmp_path)).chunk_file(Path("binario.txt"))


def test_directory_instead_of_file_is_denied_by_policy(tmp_path):
    (tmp_path / "cartella").mkdir()

    with pytest.raises(AccessDeniedError):
        TextChunker(policy=_policy(tmp_path)).chunk_file(Path("cartella"))


def test_missing_file_is_denied_by_policy(tmp_path):
    with pytest.raises(AccessDeniedError):
        TextChunker(policy=_policy(tmp_path)).chunk_file(Path("assente.txt"))


@pytest.mark.parametrize(
    ("raised", "category"),
    [
        (FileNotFoundError(2, "x"), "file_not_found"),
        (IsADirectoryError(21, "x"), "not_a_file"),
        (NotADirectoryError(20, "x"), "not_a_file"),
    ],
)
def test_race_errors_from_reader_map_to_stable_categories(
    tmp_path, monkeypatch, raised, category
):
    _write(tmp_path, "gara.txt", b"ciao")

    def race(self, path):
        raise raised

    monkeypatch.setattr(reader_module.ContentReader, "read", race)
    with pytest.raises(ChunkSourceError) as info:
        TextChunker(policy=_policy(tmp_path)).chunk_file(Path("gara.txt"))

    assert info.value.category == category


def test_permission_denied_maps_to_stable_category(tmp_path, monkeypatch):
    target = _write(tmp_path, "negato.txt", SENTINEL.encode())
    real_open = os.open

    def deny(path, *args, **kwargs):
        if Path(path) == target:
            raise PermissionError(13, "Permesso negato", str(path))
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(reader_module.os, "open", deny)
    with pytest.raises(ChunkSourceError) as info:
        TextChunker(policy=_policy(tmp_path)).chunk_file(Path("negato.txt"))

    assert info.value.category == "permission_denied"
    assert str(info.value) == "Chunking failed: permission_denied"


def test_generic_os_error_maps_to_io_error(tmp_path, monkeypatch):
    target = _write(tmp_path, "guasto.txt", b"dati")
    real_open = os.open

    def fail(path, *args, **kwargs):
        if Path(path) == target:
            raise OSError(5, "I/O error", str(path))
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(reader_module.os, "open", fail)
    with pytest.raises(ChunkSourceError) as info:
        TextChunker(policy=_policy(tmp_path)).chunk_file(Path("guasto.txt"))

    assert info.value.category == "io_error"


def test_invalid_utf8_is_reported_as_decode_error_without_bytes(tmp_path):
    _write(tmp_path, "latin.txt", b"ab\xe8" + SENTINEL.encode())

    with pytest.raises(ChunkSourceError) as info:
        TextChunker(policy=_policy(tmp_path)).chunk_file(Path("latin.txt"))

    assert info.value.category == "decode_error"
    assert SENTINEL not in str(info.value)


def test_chunk_source_errors_carry_no_chain_and_no_paths(tmp_path, monkeypatch):
    target = _write(tmp_path, "negato.txt", SENTINEL.encode())
    real_open = os.open

    def deny(path, *args, **kwargs):
        if Path(path) == target:
            raise PermissionError(13, SENTINEL, str(path))
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(reader_module.os, "open", deny)
    with pytest.raises(ChunkSourceError) as info:
        TextChunker(policy=_policy(tmp_path)).chunk_file(Path("negato.txt"))

    rendered = "".join(traceback.format_exception(info.value))
    assert info.value.__cause__ is None
    assert info.value.__context__ is None
    assert SENTINEL not in rendered
    assert str(tmp_path) not in rendered


def test_unexpected_programming_errors_propagate(tmp_path, monkeypatch):
    _write(tmp_path, "a.txt", b"ciao")

    def boom(self, path):
        raise RuntimeError("bug interno")

    monkeypatch.setattr(reader_module.ContentReader, "read", boom)
    with pytest.raises(RuntimeError):
        TextChunker(policy=_policy(tmp_path)).chunk_file(Path("a.txt"))


def test_chunk_file_limits_are_applied_like_chunk_text(tmp_path, monkeypatch):
    _write(tmp_path, "lungo.txt", b"a" * 30)
    monkeypatch.setattr(chunking_text, "MAX_OUTPUT_CHARS", 10)

    with pytest.raises(ChunkingLimitError) as info:
        TextChunker(10, 0, policy=_policy(tmp_path)).chunk_file(Path("lungo.txt"))

    assert info.value.category == "output_too_large"


def _valid_boundary(text: str, position: int) -> bool:
    if position <= 0 or position >= len(text):
        return True
    return not (text[position - 1] == "\r" and text[position] == "\n")


def _solution_exists(text: str, chunk_size: int, overlap: int) -> bool:
    """Oracolo esaustivo: esiste una sequenza di chunk che rispetta C10 e X5?"""
    length = len(text)
    memo: dict[int, bool] = {}

    def finishable(start: int) -> bool:
        if start in memo:
            return memo[start]
        hi = min(start + chunk_size, length)
        if hi == length:
            result = True
        else:
            result = any(
                _valid_boundary(text, end)
                and _valid_boundary(text, end - overlap)
                and finishable(end - overlap)
                for end in range(start + overlap + 1, hi + 1)
            )
        memo[start] = result
        return result

    return finishable(0)


@pytest.mark.parametrize("seed", [11, 12])
def test_unsplittable_errors_match_exhaustive_oracle(seed):
    rng = random.Random(seed)
    unsatisfiable = 0
    for _ in range(600):
        chunk_size = rng.randint(2, 6)
        overlap = rng.randint(0, chunk_size - 1)
        text = "".join(rng.choice("\r\na ") for _ in range(rng.randint(1, 30)))
        exists = _solution_exists(text, chunk_size, overlap)
        try:
            chunks = TextChunker(chunk_size, overlap).chunk_text(text, SOURCE)
        except ChunkingError as error:
            assert error.category == "unsplittable_boundary"
            assert not exists, "errore C11 anche se esiste una soluzione"
            unsatisfiable += 1
            continue
        assert exists
        _assert_invariants(text, chunks, chunk_size, overlap)
    assert unsatisfiable > 0


BOUNDARY_TEXTS = {
    "exactly_chunk_size": lambda c: "a" * c,
    "chunk_size_plus_one": lambda c: "a" * (c + 1),
    "slightly_below": lambda c: "a" * (c - 1),
    "much_larger": lambda c: "abc " * 40,
    "repeated_newlines": lambda c: "\n" * 25,
    "repeated_whitespace": lambda c: " \t" * 20,
    "no_whitespace": lambda c: "x" * 50,
    "long_line": lambda c: "y" * 200 + "\n" + "z" * 50,
    "mixed_newlines": lambda c: "a\nb\r\nc\rd\n\r\ne",
    "repeated_crlf": lambda c: "\r\n" * 20,
    "crlf_near_boundary": lambda c: "ab" * (c - 1) + "\r\n" + "cd" * c,
}


@pytest.mark.parametrize("chunk_size", [2, 3, 4, 7])
@pytest.mark.parametrize("name", sorted(BOUNDARY_TEXTS))
def test_boundary_matrix_matches_oracle(chunk_size, name):
    text = BOUNDARY_TEXTS[name](chunk_size)
    for overlap in sorted({0, 1, chunk_size - 1}):
        exists = _solution_exists(text, chunk_size, overlap)
        try:
            chunks = TextChunker(chunk_size, overlap).chunk_text(text, SOURCE)
        except ChunkingError as error:
            assert error.category == "unsplittable_boundary"
            assert not exists
            continue
        assert exists
        _assert_invariants(text, chunks, chunk_size, overlap)
        if overlap == 0:
            assert all(
                b.start_offset == a.end_offset for a, b in itertools.pairwise(chunks)
            )


def test_nfc_and_nfd_are_kept_distinct_without_normalization():
    nfc = TextChunker().chunk_text("\u00e9", SOURCE)[0]
    nfd = TextChunker().chunk_text("e\u0301", SOURCE)[0]

    assert nfc.content == "\u00e9"
    assert nfd.content == "e\u0301"
    assert len(nfd.content) == 2
    assert nfc.content_hash != nfd.content_hash
    assert nfc.chunk_id != nfd.chunk_id


def test_combining_sequences_are_chunked_by_code_points():
    text = "e\u0301" * 5
    chunks = TextChunker(3, 1).chunk_text(text, SOURCE)

    _assert_invariants(text, chunks, 3, 1)


def test_isolated_cr_is_kept_as_plain_character():
    text = "a\rb\rc"
    chunks = TextChunker(2, 0).chunk_text(text, SOURCE)

    _assert_invariants(text, chunks, 2, 0)
    assert "\r" in "".join(c.content for c in chunks)


def test_output_limit_failure_creates_no_chunk(monkeypatch):
    calls = []
    monkeypatch.setattr(chunking_text, "MAX_OUTPUT_CHARS", 5)
    monkeypatch.setattr(
        chunking_text,
        "_compute_chunk_id",
        lambda *args: calls.append(args) or "c1:" + "0" * 64,
    )

    with pytest.raises(ChunkingLimitError) as info:
        TextChunker(10, 0).chunk_text("a" * 30, SOURCE)

    assert info.value.category == "output_too_large"
    assert calls == []


def test_maximum_overlap_respects_exact_chunk_count(monkeypatch):
    monkeypatch.setattr(chunking_text, "MAX_CHUNKS", 16)
    assert len(TextChunker(5, 4).chunk_text("a" * 20, SOURCE)) == 16

    monkeypatch.setattr(chunking_text, "MAX_CHUNKS", 15)
    with pytest.raises(ChunkingLimitError) as info:
        TextChunker(5, 4).chunk_text("a" * 20, SOURCE)
    assert info.value.category == "too_many_chunks"


def test_limit_error_category_and_message_are_deterministic(monkeypatch):
    monkeypatch.setattr(chunking_text, "MAX_OUTPUT_CHARS", 5)
    observed = set()
    for _ in range(3):
        try:
            TextChunker(10, 0).chunk_text("a" * 30, SOURCE)
        except ChunkingLimitError as error:
            observed.add((error.category, str(error)))

    assert observed == {("output_too_large", "Chunking failed: output_too_large")}


def test_chunk_file_leaves_source_unchanged_and_creates_no_files(tmp_path):
    target = _write(tmp_path, "docs/a.txt", b"testo\r\nche resta\r\n")
    before_bytes = target.read_bytes()
    before_entries = sorted(p.as_posix() for p in tmp_path.rglob("*"))

    TextChunker(6, 2, policy=_policy(tmp_path)).chunk_file(Path("docs/a.txt"))

    assert target.read_bytes() == before_bytes
    assert sorted(p.as_posix() for p in tmp_path.rglob("*")) == before_entries


def test_chunk_metadata_is_relative_and_contains_no_absolute_path(tmp_path):
    target = _write(tmp_path, "src/modulo.txt", b"contenuto utile")

    chunks = TextChunker(policy=_policy(tmp_path)).chunk_file(target)
    rendered = json.dumps([c.to_dict() for c in chunks], ensure_ascii=False)

    assert chunks[0].source_file == "src/modulo.txt"
    assert not Path(chunks[0].source_file).is_absolute()
    assert str(tmp_path) not in rendered


def test_chunk_file_emits_no_log_records_and_leaks_no_content(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    _write(tmp_path, "ok.txt", SENTINEL.encode())
    _write(tmp_path, ".env", SENTINEL.encode())

    TextChunker(policy=_policy(tmp_path)).chunk_file(Path("ok.txt"))
    with pytest.raises(AccessDeniedError):
        TextChunker(policy=_policy(tmp_path)).chunk_file(Path(".env"))

    assert caplog.records == []
    assert SENTINEL not in caplog.text


@pytest.mark.parametrize(
    ("file_name", "content", "policy_options", "expected"),
    [
        (".env", SENTINEL.encode(), {}, AccessDeniedError),
        (
            "grande.txt",
            SENTINEL.encode(),
            {"max_file_size_bytes": 4},
            AccessDeniedError,
        ),
        ("immagine.png", SENTINEL.encode(), {}, AccessDeniedError),
        ("latin.txt", b"\xe8" + SENTINEL.encode(), {}, ChunkSourceError),
    ],
)
def test_errors_never_expose_paths_content_or_chains(
    tmp_path, file_name, content, policy_options, expected
):
    _write(tmp_path, file_name, content)
    chunker = TextChunker(policy=_policy(tmp_path, **policy_options))

    with pytest.raises(expected) as info:
        chunker.chunk_file(Path(file_name))

    error = info.value
    rendered = "".join(
        [str(error), repr(error), "".join(traceback.format_exception(error))]
    )
    assert SENTINEL not in rendered
    assert str(tmp_path) not in rendered
    assert file_name not in str(error)
    assert error.__cause__ is None
    assert error.__context__ is None


def test_unicode_file_name_is_kept_as_given(tmp_path):
    name = "relatório.txt"
    try:
        _write(tmp_path, name, b"contenuto")
    except OSError as exc:
        pytest.skip(f"nome Unicode non supportato dal filesystem: {type(exc).__name__}")

    (chunk,) = TextChunker(policy=_policy(tmp_path)).chunk_file(Path(name))

    assert chunk.source_file == name


def test_decomposed_unicode_file_name_is_not_normalized(tmp_path):
    name = "relato\u0301rio.txt"
    try:
        _write(tmp_path, name, b"contenuto")
    except OSError as exc:
        pytest.skip(f"nome Unicode non supportato dal filesystem: {type(exc).__name__}")

    (chunk,) = TextChunker(policy=_policy(tmp_path)).chunk_file(Path(name))

    assert chunk.source_file == name


def test_case_variant_absolute_path_fails_closed_or_stays_relative(tmp_path):
    target = _write(tmp_path, "a.txt", b"ciao")
    variant = Path(str(tmp_path).upper()) / target.name
    chunker = TextChunker(policy=_policy(tmp_path))

    try:
        chunks = chunker.chunk_file(variant)
    except ValueError as error:
        assert str(tmp_path) not in str(error)
        return
    assert chunks[0].source_file == "a.txt"
