import os
import random
import subprocess
import sys
import traceback
from dataclasses import fields, replace
from fractions import Fraction
from pathlib import Path

import pytest

from monthasdevmind.knowledge.search._fusion import _fuse_candidates
from monthasdevmind.knowledge.search.hybrid import (
    HybridIndexCorruptionError,
    HybridLimitError,
    HybridNotReadyError,
    InvalidHybridArgumentError,
    LexicalHit,
)
from monthasdevmind.knowledge.search.semantic import SemanticHit, SemanticHitMetadata

_PATH = Path("private", "source.py")
_EXCERPT = "sensitive excerpt"
_METADATA = SemanticHitMetadata(generation=7, start_offset=2, end_offset=250)


def _id(number: int) -> str:
    return f"c1:{number:064x}"


def _lex(number: int, rank: int) -> LexicalHit:
    return LexicalHit(
        chunk_id=_id(number),
        lexical_score=1,
        rank=rank,
        source_file=_PATH,
        excerpt=_EXCERPT,
        metadata=_METADATA,
    )


def _sem(number: int, rank: int, score: float = -0.5) -> SemanticHit:
    return SemanticHit(
        chunk_id=_id(number),
        score=score,
        rank=rank,
        source_file=_PATH,
        excerpt=_EXCERPT,
        metadata=_METADATA,
    )


def test_golden_fractions_for_both_and_one_channel() -> None:
    lexical = [_lex(1, 1), _lex(2, 2), _lex(3, 3)]
    semantic = [_sem(4, 1), _sem(1, 2, 0.0), _sem(2, 3)]
    hits = _fuse_candidates(lexical, semantic)
    assert [
        (hit.chunk_id, hit.score, hit.lexical_rank, hit.semantic_rank, hit.rank)
        for hit in hits
    ] == [
        (_id(1), Fraction(123, 3782), 1, 2, 1),
        (_id(2), Fraction(125, 3906), 2, 3, 2),
        (_id(4), Fraction(1, 61), None, 1, 3),
        (_id(3), Fraction(1, 63), 3, None, 4),
    ]
    assert (
        _fuse_candidates(
            [replace(hit, lexical_score=32) for hit in lexical],
            [replace(hit, score=1.0) for hit in semantic],
        )
        == hits
    )


def test_ties_use_ascending_id_even_when_channel_positions_swap() -> None:
    for left, right in (([42, 3], [3, 42]), ([3, 42], [42, 3])):
        results = _fuse_candidates(
            [_lex(chunk, rank) for rank, chunk in enumerate(left, 1)],
            [_sem(chunk, rank) for rank, chunk in enumerate(right, 1)],
        )
        assert [(hit.chunk_id, hit.score) for hit in results] == [
            (_id(3), Fraction(123, 3782)),
            (_id(42), Fraction(123, 3782)),
        ]


def test_nearly_equal_fractions_are_not_grouped() -> None:
    left = {71: 1, 74: 2}
    right = {95: 1, 91: 2}
    hits = _fuse_candidates(
        [_lex(left.get(rank, 100 + rank), rank) for rank in range(1, 75)],
        [_sem(right.get(rank, 200 + rank), rank) for rank in range(1, 96)],
        top_k=100,
    )
    higher, lower = [hit for hit in hits if hit.chunk_id in {_id(1), _id(2)}]
    assert higher.chunk_id == _id(2) and lower.chunk_id == _id(1)
    assert higher.score == Fraction(285, 20234)
    assert lower.score == Fraction(286, 20305)
    assert higher.score - lower.score == Fraction(1, 410851370)


def test_bounded_full_union_and_top_k() -> None:
    lexical = [_lex(100 + rank, rank) for rank in range(1, 101)]
    semantic = [_sem(rank, rank) for rank in range(1, 101)]
    hits = _fuse_candidates(lexical, semantic, top_k=100)
    assert [hit.rank for hit in hits] == list(range(1, 101))
    assert [hit.chunk_id for hit in hits] == [
        _id(number) for rank in range(1, 51) for number in (rank, 100 + rank)
    ]
    assert _fuse_candidates(lexical, semantic) == hits[:10]
    assert _fuse_candidates(lexical, semantic, top_k=1) == hits[:1]


def test_exact_order_matches_independent_seeded_oracle() -> None:
    generator = random.Random(4809)
    for _ in range(12):
        lexical_ids = generator.sample(range(95), 60)
        semantic_ids = generator.sample(range(95), 65)
        positions = [
            {chunk: rank for rank, chunk in enumerate(channel, 1)}
            for channel in (lexical_ids, semantic_ids)
        ]
        scores = {
            chunk: sum(
                Fraction(1, 60 + pos[chunk]) for pos in positions if chunk in pos
            )
            for chunk in set(lexical_ids + semantic_ids)
        }
        expected = sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:47]
        hits = _fuse_candidates(
            [_lex(chunk, rank) for rank, chunk in enumerate(lexical_ids, 1)],
            [_sem(chunk, rank) for rank, chunk in enumerate(semantic_ids, 1)],
            top_k=47,
        )
        assert [(hit.chunk_id, hit.score) for hit in hits] == [
            (_id(chunk), score) for chunk, score in expected
        ]


def test_valid_empty_channels_are_distinct_from_missing_channels() -> None:
    assert _fuse_candidates((), []) == ()
    (left,) = _fuse_candidates((_lex(7, 1),), [])
    (right,) = _fuse_candidates([], (_sem(7, 1),))
    assert (left.score, left.lexical_rank, left.semantic_rank) == (
        Fraction(1, 61),
        1,
        None,
    )
    assert (right.score, right.lexical_rank, right.semantic_rank) == (
        Fraction(1, 61),
        None,
        1,
    )
    with pytest.raises(HybridNotReadyError):
        _fuse_candidates(None, [])
    with pytest.raises(HybridNotReadyError):
        _fuse_candidates([_lex(7, 1)], None)


@pytest.mark.parametrize("top_k", [0, -1, 101, True, 1.0])
def test_invalid_top_k(top_k: int) -> None:
    with pytest.raises(InvalidHybridArgumentError):
        _fuse_candidates([], [], top_k=top_k)


@pytest.mark.parametrize("semantic", [False, True])
def test_channel_depth_overflow_is_rejected(semantic: bool) -> None:
    if semantic:
        oversized = [_sem(rank, rank) for rank in range(1, 102)]
        with pytest.raises(HybridLimitError):
            _fuse_candidates([], oversized, top_k=1)
    else:
        oversized = [_lex(rank, min(rank, 100)) for rank in range(1, 102)]
        with pytest.raises(HybridLimitError):
            _fuse_candidates(oversized, [], top_k=1)


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ([_lex(1, 2)], []),
        ([_lex(1, 1), _lex(2, 3)], []),
        ([_lex(2, 2), _lex(1, 1)], []),
        ([_lex(1, 1), _lex(1, 2)], []),
        ([], [_sem(1, 1), _sem(1, 2)]),
        ([], [_sem(1, 1), _sem(2, 1)]),
        ([_sem(1, 1)], []),
        ([], [_lex(1, 1)]),
        ({"unranked"}, []),
        ([], {}),
    ],
)
def test_rejects_unordered_incomplete_duplicate_or_wrong_channels(left, right) -> None:
    with pytest.raises(HybridIndexCorruptionError):
        _fuse_candidates(left, right, top_k=1)


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("chunk_id", "private-id"),
        ("rank", 0),
        ("rank", False),
        ("rank", 101),
        ("score", float("nan")),
        ("metadata", {"arbitrary": 1}),
        ("source_file", Path("/sensitive/path")),
        ("excerpt", "a" * 241),
    ],
)
def test_late_malformed_hit_is_not_hidden_by_top_k(field: str, bad: object) -> None:
    forged = _sem(2, 2)
    object.__setattr__(forged, field, bad)
    with pytest.raises(HybridIndexCorruptionError):
        _fuse_candidates([_lex(1, 1)], [_sem(1, 1), forged], top_k=1)


@pytest.mark.parametrize(
    "changes",
    [
        {"source_file": Path("Private", "source.py")},
        {"metadata": replace(_METADATA, generation=8)},
        {"metadata": replace(_METADATA, end_offset=249)},
        {"metadata": replace(_METADATA, start_line=2, end_line=3)},
    ],
)
def test_rejects_cross_channel_reference_conflicts(changes: dict) -> None:
    with pytest.raises(HybridIndexCorruptionError):
        _fuse_candidates([_lex(1, 1)], [replace(_sem(1, 1), **changes)])


def test_output_and_formatted_errors_do_not_expose_sensitive_data() -> None:
    (hit,) = _fuse_candidates([_lex(1, 1)], [_sem(1, 1)])
    assert {field.name for field in fields(hit)} == {
        "chunk_id",
        "score",
        "lexical_rank",
        "semantic_rank",
        "rank",
    }
    sentinel = "sensitive-" + "caller-diagnostic"
    corrupted = _sem(2, 2)
    object.__setattr__(corrupted, "source_file", Path("/" + sentinel))
    try:
        raise RuntimeError(sentinel) from OSError(sentinel)
    except RuntimeError:
        with pytest.raises(HybridIndexCorruptionError) as captured:
            _fuse_candidates([_lex(1, 1)], [_sem(1, 1), corrupted], top_k=1)
    error = captured.value
    assert str(error) == "hybrid_index_corruption"
    assert error.__cause__ is error.__context__ is None
    for diagnostic in (repr(hit), "".join(traceback.format_exception(error))):
        assert all(
            value not in diagnostic
            for value in (sentinel, _EXCERPT, _id(1), "source.py")
        )


def test_hash_seed_independence_and_no_application_io(tmp_path: Path) -> None:
    code = """
import os
import sys
from pathlib import Path

def audit(event, args):
    if event == 'open':
        path, _, flags = args
        if not isinstance(path, str) or not path.endswith(('.py', '.pyc', '.pyd', '.so')):
            raise AssertionError('unexpected non-code read')
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT):
            raise AssertionError('unexpected write')
    if event.startswith(('socket.', 'sqlite3.', 'subprocess.')):
        raise AssertionError('unexpected external operation')

sys.addaudithook(audit)
from monthasdevmind.knowledge.search._fusion import _fuse_candidates
from monthasdevmind.knowledge.search.hybrid import LexicalHit
from monthasdevmind.knowledge.search.semantic import SemanticHit, SemanticHitMetadata

def args(chunk, rank):
    return dict(chunk_id=f'c1:{chunk:064x}', rank=rank, source_file=Path('fixture.py'),
                excerpt='', metadata=SemanticHitMetadata(generation=1, start_offset=0, end_offset=1))

result = _fuse_candidates(
    [LexicalHit(lexical_score=1, **args(chunk, rank)) for rank, chunk in enumerate([8, 3, 7], 1)],
    [SemanticHit(score=0.0, **args(chunk, rank)) for rank, chunk in enumerate([3, 8, 9], 1)],
)
print([(int(hit.chunk_id[3:], 16), str(hit.score)) for hit in result])
"""
    for seed in ("1", "701"):
        result = subprocess.run(
            [sys.executable, "-B", "-c", code],
            cwd=tmp_path,
            env=os.environ | {"PYTHONHASHSEED": seed},
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert (
            result.stdout.strip()
            == "[(3, '123/3782'), (8, '123/3782'), (7, '1/63'), (9, '1/63')]"
        )
    assert list(tmp_path.iterdir()) == []
