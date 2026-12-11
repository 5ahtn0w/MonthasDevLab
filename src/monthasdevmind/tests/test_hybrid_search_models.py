import inspect
import json
import subprocess
import sys
import traceback
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from typing import get_type_hints
from unittest.mock import Mock
from uuid import UUID

import pytest

from monthasdevmind.knowledge.embeddings import EmbeddingSpace, ProviderRegistry
from monthasdevmind.knowledge.search import hybrid
from monthasdevmind.knowledge.search.errors import InvalidSearchArgumentError
from monthasdevmind.knowledge.search.hybrid import (
    HybridNotReadyError,
    HybridReadinessDescriptor,
    HybridSearch,
    HybridSearchError,
    IncompatibleHybridSpaceError,
    IncompleteHybridCoverageError,
    InvalidHybridArgumentError,
    LexicalHit,
    LexicalReadinessDescriptor,
    LexicalSearch,
    RankFusionStrategy,
    SearchHit,
    StaleHybridReadinessError,
)
from monthasdevmind.knowledge.search.semantic import (
    ReadinessDescriptor,
    SemanticHitMetadata,
)
from monthasdevmind.knowledge.store import KnowledgeStore, StoreToken

_PATH = Path("Private", "Notes.py")
_EXCERPT = "sensitive excerpt"


@pytest.fixture
def ready() -> HybridReadinessDescriptor:
    token = StoreToken(UUID(int=1), "v1:" + "a" * 64, "p1:" + "b" * 64, 7)
    lexical = LexicalReadinessDescriptor(
        store_token=token, expected_chunks=0, source_file=_PATH, file_suffix=".py"
    )
    semantic = ReadinessDescriptor(
        store_token=token,
        space=EmbeddingSpace(
            provider="local", model="fixture", version="v1", dimension=8
        ),
        expected_chunks=0,
        source_file=_PATH,
        file_suffix=".py",
    )
    return HybridReadinessDescriptor(lexical=lexical, semantic=semantic)


@pytest.fixture
def hit() -> SearchHit:
    return SearchHit(
        chunk_id="c1:" + "a" * 64,
        source_file=_PATH,
        excerpt=_EXCERPT,
        metadata=SemanticHitMetadata(
            generation=3, start_offset=2, end_offset=250, start_line=2, end_line=5
        ),
        lexical_score=2,
        semantic_score=-0.25,
        lexical_rank=1,
        semantic_rank=2,
        combined_numerator=123,
        combined_denominator=3782,
        rank=1,
    )


def test_hit_serializes_exact_allowlist_and_redacts_repr(hit: SearchHit) -> None:
    assert json.loads(json.dumps(hit.to_dict(), allow_nan=False)) == {
        "schema_version": 1,
        "chunk_id": hit.chunk_id,
        "source_file": "Private/Notes.py",
        "excerpt": _EXCERPT,
        "metadata": {
            "generation": 3,
            "start_offset": 2,
            "end_offset": 250,
            "start_line": 2,
            "end_line": 5,
        },
        "lexical_score": 2,
        "semantic_score": -0.25,
        "lexical_rank": 1,
        "semantic_rank": 2,
        "combined_numerator": 123,
        "combined_denominator": 3782,
        "combined_score": 123 / 3782,
        "reason": "both",
        "rank": 1,
    }
    for sensitive in (str(_PATH), "Private", _EXCERPT, hit.chunk_id):
        assert sensitive not in repr(hit)
    with pytest.raises(FrozenInstanceError):
        hit.rank = 2
    with pytest.raises(FrozenInstanceError):
        hit.metadata.generation = 4
    exported = hit.to_dict()
    exported["metadata"]["generation"] = 99
    assert hit.metadata.generation == 3


@pytest.mark.parametrize(
    "changes",
    [
        {"chunk_id": "c1:" + "A" * 64},
        {"rank": 0},
        {"rank": 101},
        {"rank": True},
        {"lexical_rank": 0},
        {"semantic_rank": 101},
        {"lexical_score": 33},
        {"lexical_score": True},
        {"semantic_score": 1.1},
        {"semantic_score": float("nan")},
        {"semantic_score": float("inf")},
        {"semantic_score": True},
        {"semantic_rank": None},
        {"semantic_score": None},
        {
            "lexical_rank": None,
            "lexical_score": None,
            "semantic_rank": None,
            "semantic_score": None,
        },
        {"combined_numerator": 124},
        {"combined_numerator": float("nan")},
        {"combined_denominator": float("inf")},
        {"combined_denominator": 0},
        {"combined_numerator": 246, "combined_denominator": 7564},
        {"source_file": Path("..", "secret.py")},
        {"source_file": Path("C:/secret.py")},
        {"source_file": Path("/secret.py")},
        {"source_file": Path("PRIVAT~1", "secret.py")},
        {"source_file": Path("dir", "NUL.txt")},
        {"source_file": Path("x" * 256)},
        {"source_file": "Private/Notes.py"},
        {"metadata": {"secret": "arbitrary"}},
        {"excerpt": "\ud800"},
        {"excerpt": "x" * 241},
        {
            "excerpt": "abc",
            "metadata": SemanticHitMetadata(generation=1, start_offset=2, end_offset=5),
        },
    ],
)
def test_rejects_noncanonical_hit(hit: SearchHit, changes: dict) -> None:
    with pytest.raises(InvalidHybridArgumentError):
        replace(hit, **changes)


@pytest.mark.parametrize(
    "values",
    [
        {"generation": 0},
        {"generation": 2**63},
        {"start_offset": -1},
        {"end_offset": 2},
        {"start_line": 2},
        {"start_line": 5, "end_line": 4},
    ],
)
def test_reuses_upstream_coordinate_constraints(hit: SearchHit, values: dict) -> None:
    metadata = SemanticHitMetadata(generation=1, start_offset=2, end_offset=3)
    with pytest.raises(InvalidSearchArgumentError):
        replace(metadata, **values)
    single = replace(hit, excerpt="", metadata=metadata)
    assert single.to_dict()["excerpt"] == ""


def test_one_channel_and_excerpt_code_point_boundary(hit: SearchHit) -> None:
    excerpt = "\U0001f600" * 240
    lexical = replace(
        hit,
        excerpt=excerpt,
        semantic_rank=None,
        semantic_score=None,
        combined_numerator=1,
        combined_denominator=61,
    )
    semantic = replace(
        hit,
        lexical_rank=None,
        lexical_score=None,
        semantic_score=-0.0,
        combined_numerator=1,
        combined_denominator=62,
    )
    assert lexical.reason == "lexical" and lexical.to_dict()["semantic_rank"] is None
    assert semantic.reason == "semantic" and semantic.to_dict()["lexical_score"] is None
    assert semantic.semantic_score.hex() == "0x0.0p+0"
    standalone = LexicalHit(
        chunk_id=lexical.chunk_id,
        source_file=_PATH,
        excerpt=excerpt,
        metadata=lexical.metadata,
        lexical_score=32,
        rank=100,
    )
    assert set(standalone.to_dict()) == {
        "chunk_id",
        "source_file",
        "excerpt",
        "metadata",
        "lexical_score",
        "rank",
        "schema_version",
    }
    with pytest.raises(InvalidHybridArgumentError):
        replace(standalone, lexical_score=0)


def test_strategy_is_strict_and_has_no_weights() -> None:
    store = Mock(spec=KnowledgeStore)
    providers = Mock(spec=ProviderRegistry)
    assert list(RankFusionStrategy) == [RankFusionStrategy.RRF]
    assert str(RankFusionStrategy.RRF) == "rrf-v1"
    assert repr(RankFusionStrategy.RRF) == "<RankFusionStrategy.RRF: 'rrf-v1'>"
    with pytest.raises(InvalidHybridArgumentError):
        HybridSearch(store=store, providers=providers, strategy="rrf-v1")
    with pytest.raises(TypeError):
        HybridSearch(store=store, providers=providers, weights=(1, 2))
    assert not store.mock_calls and not providers.mock_calls


@pytest.mark.parametrize(
    ("search_cls", "readiness_type", "hit_type"),
    [
        (LexicalSearch, LexicalReadinessDescriptor, LexicalHit),
        (HybridSearch, HybridReadinessDescriptor, SearchHit),
    ],
)
def test_exact_public_search_signatures(
    search_cls: type, readiness_type: type, hit_type: type
) -> None:
    hybrid_search = search_cls is HybridSearch
    constructor = inspect.signature(search_cls)
    assert list(constructor.parameters) == (
        ["store", "providers", "readiness", "strategy"]
        if hybrid_search
        else ["store", "readiness"]
    )
    assert all(p.kind is p.KEYWORD_ONLY for p in constructor.parameters.values())
    assert constructor.parameters["store"].annotation is KnowledgeStore
    assert constructor.parameters["store"].default is inspect.Parameter.empty
    assert constructor.parameters["readiness"].annotation == readiness_type | None
    assert constructor.parameters["readiness"].default is None
    if hybrid_search:
        assert constructor.parameters["providers"].annotation is ProviderRegistry
        assert constructor.parameters["providers"].default is inspect.Parameter.empty
        assert constructor.parameters["strategy"].annotation is RankFusionStrategy
        assert constructor.parameters["strategy"].default is RankFusionStrategy.RRF

    signature = inspect.signature(search_cls.search)
    assert list(signature.parameters) == [
        "self",
        "query",
        *(["space"] if hybrid_search else []),
        "top_k",
        "source_file",
        "file_suffix",
    ]
    assert signature.parameters["query"].kind is inspect.Parameter.POSITIONAL_ONLY
    assert all(
        p.kind is p.KEYWORD_ONLY for p in list(signature.parameters.values())[2:]
    )
    hints = get_type_hints(search_cls.search)
    assert hints == {
        "query": str,
        **({"space": EmbeddingSpace} if hybrid_search else {}),
        "top_k": int,
        "source_file": Path | None,
        "file_suffix": str | None,
        "return": list[hit_type],
    }
    assert signature.parameters["top_k"].default == 10
    assert signature.parameters["source_file"].default is None
    assert signature.parameters["file_suffix"].default is None
    if hybrid_search:
        assert signature.parameters["space"].default is inspect.Parameter.empty


def test_ready_empty_is_explicit_but_does_not_run_search(
    ready: HybridReadinessDescriptor,
) -> None:
    store = Mock(spec=KnowledgeStore)
    providers = Mock(spec=ProviderRegistry)
    assert ready.lexical.store_token == ready.semantic.store_token
    assert ready.lexical.expected_chunks == ready.semantic.expected_chunks == 0
    with pytest.raises(FrozenInstanceError):
        ready.lexical.expected_chunks = 1
    with pytest.raises(FrozenInstanceError):
        ready.semantic.expected_chunks = 1
    with pytest.raises(FrozenInstanceError):
        ready.lexical = None
    with pytest.raises(HybridNotReadyError):
        LexicalSearch(store=store).search("note")
    with pytest.raises(HybridNotReadyError):
        HybridSearch(store=store, providers=providers).search(
            "note", space=ready.semantic.space
        )
    with pytest.raises(NotImplementedError, match="^lexical_search_not_implemented$"):
        LexicalSearch(store=store, readiness=ready.lexical).search(
            "note", source_file=_PATH, file_suffix=".py"
        )
    with pytest.raises(NotImplementedError, match="^hybrid_search_not_implemented$"):
        HybridSearch(store=store, providers=providers, readiness=ready).search(
            "note", source_file=_PATH, file_suffix=".py", space=ready.semantic.space
        )
    assert not store.mock_calls and not providers.mock_calls


@pytest.mark.parametrize(
    "changes",
    [
        {"expected_chunks": -1},
        {"expected_chunks": True},
        {"tokenizer_version": "v2"},
        {"file_suffix": ".tar.gz"},
    ],
)
def test_lexical_readiness_rejects_invalid_claim(
    ready: HybridReadinessDescriptor, changes: dict
) -> None:
    with pytest.raises(InvalidHybridArgumentError):
        replace(ready.lexical, **changes)


@pytest.mark.parametrize(
    "token_changes",
    [
        {"store_id": UUID(int=2)},
        {"repository_id": "v1:" + "c" * 64},
        {"policy_fingerprint": "p1:" + "d" * 64},
        {"store_revision": 8},
    ],
)
def test_all_token_fields_must_agree(
    ready: HybridReadinessDescriptor, token_changes: dict
) -> None:
    other_token = replace(ready.semantic.store_token, **token_changes)
    with pytest.raises(StaleHybridReadinessError):
        replace(ready, semantic=replace(ready.semantic, store_token=other_token))


def test_exact_scope_count_and_space(ready: HybridReadinessDescriptor) -> None:
    other_path = Path("private", "notes.py")
    assert replace(ready.lexical, source_file=other_path) != ready.lexical
    for different in (
        replace(ready.semantic, source_file=other_path),
        replace(ready.semantic, file_suffix=None),
        replace(ready.semantic, expected_chunks=1),
    ):
        with pytest.raises(IncompleteHybridCoverageError):
            replace(ready, semantic=different)
    with pytest.raises(HybridNotReadyError):
        replace(ready, semantic=None)
    engine = HybridSearch(
        store=Mock(spec=KnowledgeStore), providers=ProviderRegistry(), readiness=ready
    )
    other_space = replace(ready.semantic.space, version="v2")
    with pytest.raises(IncompleteHybridCoverageError):
        engine.search(
            "note", source_file=other_path, file_suffix=".py", space=other_space
        )
    with pytest.raises(IncompatibleHybridSpaceError):
        engine.search("note", source_file=_PATH, file_suffix=".py", space=other_space)


@pytest.mark.parametrize(
    ("name", "category", "parent"),
    [
        ("HybridSearchError", "hybrid_search", Exception),
        ("InvalidHybridQueryError", "invalid_hybrid_query", ValueError),
        ("InvalidHybridArgumentError", "invalid_hybrid_argument", ValueError),
        ("HybridLimitError", "hybrid_limit", HybridSearchError),
        ("HybridNotReadyError", "hybrid_not_ready", HybridSearchError),
        ("StaleHybridReadinessError", "stale_hybrid_readiness", HybridNotReadyError),
        (
            "IncompleteHybridCoverageError",
            "incomplete_hybrid_coverage",
            HybridNotReadyError,
        ),
        (
            "IncompatibleHybridSpaceError",
            "incompatible_hybrid_space",
            HybridSearchError,
        ),
        (
            "InvalidHybridQueryVectorError",
            "invalid_hybrid_query_vector",
            HybridSearchError,
        ),
        ("HybridIndexCorruptionError", "hybrid_index_corruption", HybridSearchError),
        ("HybridAccessDeniedError", "hybrid_access_denied", HybridSearchError),
        ("HybridPolicyChangedError", "hybrid_policy_changed", HybridSearchError),
        ("HybridSourceChangedError", "hybrid_source_changed", HybridSearchError),
        ("StaleHybridSearchError", "stale_hybrid_search", HybridSearchError),
        ("HybridDependencyError", "hybrid_dependency", HybridSearchError),
        (
            "HybridConfigurationError",
            "hybrid_configuration",
            hybrid.HybridDependencyError,
        ),
        ("HybridTimeoutError", "hybrid_timeout", hybrid.HybridDependencyError),
        ("HybridCancelledError", "hybrid_cancelled", hybrid.HybridDependencyError),
        ("HybridUnavailableError", "hybrid_unavailable", hybrid.HybridDependencyError),
    ],
)
def test_public_error_categories_and_types(
    name: str, category: str, parent: type
) -> None:
    kind = getattr(hybrid, name)
    assert issubclass(kind, parent) and issubclass(kind, HybridSearchError)
    assert kind().category == str(kind()) == category


def test_public_boundaries_clear_active_context(
    hit: SearchHit, ready: HybridReadinessDescriptor
) -> None:
    sentinel = "secret-" + "caller-input"
    lexical = LexicalSearch(store=Mock(spec=KnowledgeStore), readiness=ready.lexical)
    try:
        raise RuntimeError(sentinel) from OSError(sentinel)
    except RuntimeError:
        with pytest.raises(InvalidHybridArgumentError) as invalid:
            replace(hit, source_file=Path("..", sentinel))
        with pytest.raises(NotImplementedError) as deferred:
            lexical.search(sentinel, source_file=_PATH, file_suffix=".py")
    for exc in (invalid.value, deferred.value):
        assert exc.__context__ is None and exc.__cause__ is None
        assert sentinel not in "".join(traceback.format_exception(exc))


def test_import_has_no_application_io(tmp_path: Path) -> None:
    code = """
import os
import sys

def audit(event, args):
    if event == 'open':
        name, _, flags = args
        if not isinstance(name, str) or not name.endswith(('.py', '.pyc', '.pyd', '.so')):
            raise AssertionError('unexpected non-code file read')
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT):
            raise AssertionError('unexpected file write')
    if event.startswith(('socket.', 'sqlite3.', 'subprocess.')):
        raise AssertionError('unexpected external operation')

sys.addaudithook(audit)
from monthasdevmind.knowledge.search.hybrid import HybridSearch, LexicalSearch
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", code],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert list(tmp_path.iterdir()) == []
