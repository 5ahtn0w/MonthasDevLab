import json
import math
import subprocess
import sys
import traceback
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import get_protocol_members, is_protocol
from uuid import UUID

import pytest

from monthasdevmind.knowledge.chunking.text import TextChunker
from monthasdevmind.knowledge.embedding_contract import EmbeddingSpace
from monthasdevmind.knowledge.search import semantic
from monthasdevmind.knowledge.search.errors import _raise_search_error
from monthasdevmind.knowledge.search.semantic import (
    InvalidSearchArgumentError,
    ReadinessDescriptor,
    SemanticHit,
    SemanticHitMetadata,
    VectorIndex,
)
from monthasdevmind.knowledge.store import (
    ChunkRecord,
    Cursor,
    MutationAuthorization,
    Page,
    StoreToken,
)

_PATH = Path("SecretDirectory") / "source.py"
_EXCERPT = "SENSITIVE_EXCERPT"
_SECRET = "SENSITIVE_CALLER_FAILURE"
_TOKEN = StoreToken(UUID(int=1), "v1:" + "a" * 64, "p1:" + "b" * 64, 7)
_SPACE = EmbeddingSpace(
    provider="local", model="sha256-expand", version="v1", dimension=8
)


@pytest.fixture
def hit():
    chunk = TextChunker(chunk_size=512).chunk_text(
        _EXCERPT + "x" * 300, _PATH.as_posix()
    )[0]
    return SemanticHit(
        chunk_id=chunk.chunk_id,
        score=-0.25,
        rank=1,
        source_file=_PATH,
        excerpt=_EXCERPT,
        metadata=SemanticHitMetadata(
            generation=3,
            start_offset=chunk.start_offset,
            end_offset=chunk.end_offset,
            start_line=2,
            end_line=2,
        ),
    )


@pytest.fixture
def readiness():
    return ReadinessDescriptor(
        store_token=_TOKEN,
        space=_SPACE,
        expected_chunks=0,
        source_file=_PATH,
        file_suffix=".py",
    )


def test_hit_serializes_only_the_versioned_allowlist(hit):
    expected = {
        "schema_version": 1,
        "chunk_id": hit.chunk_id,
        "score": -0.25,
        "rank": 1,
        "source_file": "SecretDirectory/source.py",
        "excerpt": _EXCERPT,
        "metadata": {
            "generation": 3,
            "start_offset": 0,
            "end_offset": len(_EXCERPT) + 300,
            "start_line": 2,
            "end_line": 2,
        },
    }
    data = hit.to_dict()
    assert data == expected
    assert json.dumps(data, allow_nan=False) == json.dumps(
        hit.to_dict(), allow_nan=False
    )
    data["metadata"]["generation"] = 99
    assert hit.to_dict() == expected


@pytest.mark.parametrize(
    "changes",
    [
        {"chunk_id": "c1:" + "A" * 64},
        {"chunk_id": "c2:" + "a" * 64},
        {"chunk_id": "c1:" + "a" * 63},
        {"chunk_id": "c1:" + "a" * 64 + "\n"},
        {"score": -1.01},
        {"score": 1.01},
        {"score": float("nan")},
        {"score": float("inf")},
        {"score": float("-inf")},
        {"score": True},
        {"score": "0"},
        {"rank": 0},
        {"rank": True},
        {"rank": 1.0},
        {"metadata": {"secret": _SECRET}},
        {"excerpt": "\ud800"},
    ],
)
def test_hit_rejects_malformed_fields(hit, changes):
    with pytest.raises(InvalidSearchArgumentError, match="^invalid_search_argument$"):
        replace(hit, **changes)


@pytest.mark.parametrize("score", [-1.0, -0.0, 0, 1.0])
def test_hit_accepts_cosine_edges_and_serializes_positive_zero(hit, score):
    normalized = replace(hit, score=score).score
    assert normalized == score
    assert type(normalized) is float
    if normalized == 0.0:
        assert math.copysign(1.0, normalized) == 1.0


@pytest.mark.parametrize(
    "path",
    [
        Path(),
        Path("/private.py"),
        Path("folder/../private.py"),
        Path("C:private.py"),
        Path("nested/AUX.txt"),
        Path("nested/SHORT~1.py"),
        Path("nested/file. "),
        Path("nested/name:stream"),
        Path("a" * 256),
        "nested/source.py",
    ],
)
def test_domain_records_reject_noncanonical_paths(hit, readiness, path):
    for record in (hit, readiness):
        with pytest.raises(InvalidSearchArgumentError) as caught:
            replace(record, source_file=path)
        assert str(caught.value) == "invalid_search_argument"
        assert caught.value.__cause__ is caught.value.__context__ is None


@pytest.mark.parametrize(
    "changes",
    [
        {"generation": 0},
        {"generation": True},
        {"generation": 2**63},
        {"start_offset": -1},
        {"start_offset": True},
        {"end_offset": 0},
        {"end_offset": 12.5},
        {"start_offset": 20, "end_offset": 19},
        {"start_line": None},
        {"end_line": None},
        {"start_line": 0},
        {"start_line": 3},
        {"end_line": True},
    ],
)
def test_hit_metadata_rejects_invalid_generation_offsets_and_lines(hit, changes):
    with pytest.raises(InvalidSearchArgumentError):
        replace(hit.metadata, **changes)


def test_hit_excerpt_limits_use_code_points_and_half_open_chunk_length(hit):
    assert replace(hit, excerpt="\U0001f600" * 240).excerpt == "\U0001f600" * 240
    with pytest.raises(InvalidSearchArgumentError):
        replace(hit, excerpt="\U0001f600" * 241)
    single = SemanticHitMetadata(generation=1, start_offset=22, end_offset=23)
    assert replace(hit, excerpt="", metadata=single).to_dict()["metadata"] == {
        "generation": 1,
        "start_offset": 22,
        "end_offset": 23,
        "start_line": None,
        "end_line": None,
    }
    with pytest.raises(InvalidSearchArgumentError):
        replace(hit, excerpt="x", metadata=single)


def test_hit_and_metadata_are_immutable_and_repr_redacts_payload(hit):
    with pytest.raises(FrozenInstanceError):
        hit.excerpt = ""
    with pytest.raises(FrozenInstanceError):
        hit.metadata.generation = 4
    assert not hasattr(hit, "__dict__")
    assert not hasattr(hit.metadata, "__dict__")
    for sensitive in (_EXCERPT, _PATH.as_posix(), hit.chunk_id):
        assert sensitive not in repr(hit)


def test_readiness_binds_exact_typed_store_space_and_scope(readiness):
    assert readiness.store_token is _TOKEN
    assert readiness.space is _SPACE
    assert readiness.expected_chunks == 0
    assert readiness == replace(readiness)
    assert hash(readiness) == hash(replace(readiness))
    for fields in (
        {"store_id": UUID(int=2)},
        {"repository_id": "v1:" + "c" * 64},
        {"policy_fingerprint": "p1:" + "d" * 64},
        {"store_revision": 8},
    ):
        assert readiness != replace(readiness, store_token=replace(_TOKEN, **fields))
    for fields in (
        {"provider": "other"},
        {"model": "other"},
        {"version": "v2"},
        {"dimension": 9},
    ):
        assert readiness != replace(readiness, space=replace(_SPACE, **fields))
    assert readiness != replace(
        readiness, source_file=Path("secretdirectory/source.py")
    )
    assert readiness != replace(readiness, file_suffix=".PY")
    assert readiness != replace(readiness, expected_chunks=1)


@pytest.mark.parametrize(
    "changes",
    [
        {"store_token": None},
        {"store_token": {"store_revision": 7}},
        {"space": _SPACE.to_dict()},
        {"expected_chunks": -1},
        {"expected_chunks": True},
        {"expected_chunks": 1.0},
        {"file_suffix": ""},
        {"file_suffix": "."},
        {"file_suffix": "py"},
        {"file_suffix": ".tar.gz"},
        {"file_suffix": ".py/"},
        {"file_suffix": ".py\\"},
        {"file_suffix": ".p y"},
        {"file_suffix": ".py\x7f"},
        {"file_suffix": ".py\ud800"},
    ],
)
def test_readiness_rejects_lookalikes_and_invalid_filters(readiness, changes):
    with pytest.raises(InvalidSearchArgumentError):
        replace(readiness, **changes)


def test_readiness_is_immutable_metadata_not_authorization_or_wire_data(readiness):
    with pytest.raises(FrozenInstanceError):
        readiness.expected_chunks = 7
    with pytest.raises(FrozenInstanceError):
        readiness.store_token.store_revision = 8
    with pytest.raises(FrozenInstanceError):
        readiness.space.version = "v2"
    assert not isinstance(readiness, MutationAuthorization)
    assert not hasattr(readiness, "to_dict")
    assert not hasattr(ReadinessDescriptor, "from_dict")
    assert not hasattr(readiness, "__dict__")
    assert _PATH.as_posix() not in repr(readiness)
    assert _TOKEN.policy_fingerprint not in repr(readiness)


def test_vector_index_accepts_a_structural_f008_read_projection():
    chunk = TextChunker().chunk_text("sample", _PATH.as_posix())[0]
    record = ChunkRecord(
        1,
        _TOKEN.repository_id,
        _PATH,
        3,
        chunk,
        datetime(2026, 12, 10, tzinfo=UTC),
        None,
        None,
    )

    class ReadProjection:
        def observe_store(self) -> StoreToken:
            return _TOKEN

        def iterate_chunks(
            self,
            *,
            space: EmbeddingSpace,
            path: Path | None = None,
            limit: int = 32,
            cursor: Cursor | None = None,
        ) -> Page[ChunkRecord]:
            assert (space, path, limit, cursor) == (_SPACE, _PATH, 32, None)
            return Page((record,), None)

        def get_chunk(self, chunk_id: str, /) -> ChunkRecord | None:
            return record if chunk_id == chunk.chunk_id else None

    index: VectorIndex = ReadProjection()
    assert index.observe_store() == _TOKEN
    assert index.iterate_chunks(space=_SPACE, path=_PATH).items == (record,)
    assert index.get_chunk(chunk.chunk_id) is record
    assert is_protocol(VectorIndex)
    assert get_protocol_members(VectorIndex) == {
        "observe_store",
        "iterate_chunks",
        "get_chunk",
    }


def test_semantic_import_does_not_load_sqlite_or_provider_runtime():
    subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys; import monthasdevmind.knowledge.search.semantic; "
                "assert not {'sqlite3', 'monthasdevmind.knowledge.store._sqlite', "
                "'monthasdevmind.knowledge.embeddings'} & sys.modules.keys()"
            ),
        ],
        check=True,
        capture_output=True,
    )


@pytest.mark.parametrize(
    ("name", "category", "parent"),
    [
        ("SemanticSearchError", "semantic_search", Exception),
        ("InvalidQueryError", "invalid_query", ValueError),
        ("InvalidSearchArgumentError", "invalid_search_argument", ValueError),
        ("SearchLimitError", "search_limit", semantic.SemanticSearchError),
        ("IndexNotReadyError", "index_not_ready", semantic.SemanticSearchError),
        ("StaleReadinessError", "stale_readiness", semantic.IndexNotReadyError),
        ("IncompleteCoverageError", "incomplete_coverage", semantic.IndexNotReadyError),
        (
            "IncompatibleEmbeddingSpaceError",
            "incompatible_embedding_space",
            semantic.SemanticSearchError,
        ),
        (
            "InvalidQueryVectorError",
            "invalid_query_vector",
            semantic.SemanticSearchError,
        ),
        ("IndexCorruptionError", "index_corruption", semantic.SemanticSearchError),
        (
            "SearchAccessDeniedError",
            "search_access_denied",
            semantic.SemanticSearchError,
        ),
        (
            "SearchPolicyChangedError",
            "search_policy_changed",
            semantic.SemanticSearchError,
        ),
        (
            "SearchSourceChangedError",
            "search_source_changed",
            semantic.SemanticSearchError,
        ),
        ("StaleSearchError", "stale_search", semantic.SemanticSearchError),
        ("SearchDependencyError", "search_dependency", semantic.SemanticSearchError),
        (
            "SearchConfigurationError",
            "search_configuration",
            semantic.SearchDependencyError,
        ),
        ("SearchTimeoutError", "search_timeout", semantic.SearchDependencyError),
        ("SearchCancelledError", "search_cancelled", semantic.SearchDependencyError),
        (
            "SearchUnavailableError",
            "search_unavailable",
            semantic.SearchDependencyError,
        ),
    ],
)
def test_public_errors_have_fixed_categories_and_sanitized_messages(
    name, category, parent
):
    error_type = getattr(semantic, name)
    error = error_type()
    assert isinstance(error, semantic.SemanticSearchError)
    assert isinstance(error, parent)
    assert error.category == category
    suffix = (
        ": obtain an authorized, prepared index"
        if isinstance(error, semantic.IndexNotReadyError)
        else ""
    )
    assert str(error) == category + suffix
    assert error.__cause__ is error.__context__ is None
    with pytest.raises(TypeError):
        error_type(_SECRET)


def test_invalid_hit_does_not_retain_active_caller_or_raw_encoding_failure(hit):
    for changes in ({"excerpt": "\ud800"}, {"source_file": Path("C:/") / _SECRET}):
        try:
            raise RuntimeError(_SECRET)
        except RuntimeError:
            with pytest.raises(InvalidSearchArgumentError) as caught:
                replace(hit, **changes)
        assert caught.value.__context__ is caught.value.__cause__ is None
        formatted = "".join(traceback.format_exception(caught.value))
        assert _SECRET not in formatted
        assert "UnicodeEncodeError" not in formatted


def test_error_boundary_preserves_only_an_explicit_fresh_safe_cause():
    try:
        raise RuntimeError(_SECRET)
    except RuntimeError:
        with pytest.raises(semantic.SearchDependencyError) as caught:
            _raise_search_error(
                semantic.SearchDependencyError,
                safe_cause=semantic.SearchUnavailableError,
            )
    cause = caught.value.__cause__
    assert caught.value.__context__ is None
    assert type(cause) is semantic.SearchUnavailableError
    assert cause.__context__ is cause.__cause__ is None
    assert _SECRET not in "".join(traceback.format_exception(caught.value))
