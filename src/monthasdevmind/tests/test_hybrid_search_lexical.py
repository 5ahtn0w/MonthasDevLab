import os
import random
import subprocess
import sys
import traceback
from pathlib import Path

import pytest

from monthasdevmind.knowledge.search import _lexical
from monthasdevmind.knowledge.search._lexical import (
    _prepare_query,
    _score,
    _select_lexical_candidates,
    _tokens,
)
from monthasdevmind.knowledge.search.hybrid import (
    HybridDependencyError,
    HybridIndexCorruptionError,
    HybridLimitError,
    InvalidHybridArgumentError,
    InvalidHybridQueryError,
)


def _id(number: int) -> str:
    return f"c1:{number:064x}"


def _rank(query: str, chunks, *, top_k: int = 100) -> list[tuple[str, int]]:
    return [
        (hit.chunk_id, hit.score)
        for hit in _select_lexical_candidates(
            _prepare_query(query), chunks, top_k=top_k
        )
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Account,ACCT_1;42", ["account", "acct_1", "42"]),
        ("café cafe\u0301 STRAẞE Straße", ["café", "café", "strasse", "strasse"]),
        ("İ ı I", ["i\u0307", "ı", "i"]),
        ("Καλημέρα 中文 हिन्दी Ⅻ ٢", ["καλημέρα", "中文", "हिन्दी", "ⅻ", "٢"]),
        ("\u0301a q\u0301 _\u0301 \u0301", ["a", "q\u0301", "_\u0301"]),
        ("\u0345 x.\u0345", ["ι", "x", "ι"]),
        ("left👩\u200d💻right🎉end", ["left", "right", "end"]),
        ("_a \u203fb a__b c-d O'Neil", ["_a", "b", "a__b", "c", "d", "o", "neil"]),
        ("\ufefffirst\r\nsecond\nthird\rlast", ["first", "second", "third", "last"]),
        (" \r\n\t", []),
        ("", []),
    ],
)
def test_token_boundaries_follow_projected_unicode(
    text: str, expected: list[str]
) -> None:
    assert list(_tokens(text)) == expected


@pytest.mark.parametrize(
    "query", [None, 42, False, b"account", ["account"], "", " \r\n\t", "x\ud800"]
)
def test_rejects_invalid_query(query: object) -> None:
    with pytest.raises(InvalidHybridQueryError):
        _prepare_query(query)


def test_rejects_str_subclasses() -> None:
    class CustomText(str):
        pass

    with pytest.raises(InvalidHybridQueryError):
        _prepare_query(CustomText("account"))


def test_query_byte_limit_uses_verbatim_utf8() -> None:
    query = "🚀" * 2047 + "É\r\n"
    assert len(query.encode("utf-8")) == 8192
    prepared = _prepare_query(query)
    assert prepared.original is query and prepared.terms == {"é"}
    with pytest.raises(HybridLimitError):
        _prepare_query(query + "!")


def test_occurrence_limit_applies_before_deduplication() -> None:
    query = " ".join(["Straße", "STRASSE"] * 16)
    assert _prepare_query(query).terms == {"strasse"}
    with pytest.raises(HybridLimitError):
        _prepare_query(query + " straße")


def test_token_length_limit_is_after_normalization_and_casefold() -> None:
    assert _prepare_query("e\u0301" * 128).terms == {"é" * 128}
    assert _prepare_query("ß" * 64).terms == {"s" * 128}
    with pytest.raises(HybridLimitError):
        _prepare_query("ß" * 64 + "s")


@pytest.mark.parametrize(
    ("query", "text", "score"),
    [
        ("account", "Account", 1),
        ("account", "accounting subaccount account_id", 0),
        ("account", "account-id", 1),
        ("café STRASSE", "cafe\u0301 Straße", 2),
        ("account ACCOUNT accounting", "account account ACCOUNT", 1),
        ("value total", "total total VALUE total", 2),
        ("foo_bar", "foo bar foo-bar", 0),
        ("a", "a\u0301 a\u0327", 0),
        ("a", "a\r\nb", 1),
        ("字", "", 0),
        ("🚀!", "rocket", 0),
    ],
)
def test_score_counts_distinct_whole_terms(query: str, text: str, score: int) -> None:
    actual = _score(text, _prepare_query(query).terms)
    assert type(actual) is int and actual == score


def test_ranking_ties_and_top_k_are_permutation_independent() -> None:
    randomizer = random.Random(9714)
    corpus = [
        (_id(i), text)
        for i, text in enumerate(
            randomizer.choices(["aa bb", "aa", "bb", "none"], k=400)
        )
    ]
    expected = sorted(
        (
            (chunk_id, score)
            for chunk_id, text in corpus
            if (score := {"aa bb": 2, "aa": 1, "bb": 1, "none": 0}[text])
        ),
        key=lambda hit: (-hit[1], hit[0]),
    )
    assert len(expected) > 100
    for _ in range(5):
        randomizer.shuffle(corpus)
        assert _rank("aa bb", iter(corpus)) == expected[:100]
        assert _rank("aa bb", iter(corpus), top_k=1) == expected[:1]
    assert _rank("aa bb", iter(reversed(corpus))) == expected[:100]


def test_seeded_unicode_surface_variants_match_distinct_term_oracle() -> None:
    generator = random.Random(22651)
    variants = [
        ("café", "CAFE\u0301"),
        ("Straße", "STRASSE"),
        ("Γάτα", "ΓΆΤΑ"),
        ("中文",),
        ("acct_id", "ACCT_ID"),
        ("account", "ACCOUNT"),
    ]
    separators = (" ", "👩\u200d💻", "\r\n", "—", "!")
    chosen = {0, 1, 2, 4, 5}
    query = " ".join(generator.choice(variants[i]) for i in [0, 1, 2, 4, 5, 0])
    corpus = []
    expected = []
    for i in range(250):
        labels = generator.choices(range(len(variants)), k=generator.randrange(1, 16))
        parts = [generator.choice(variants[label]) for label in labels]
        parts.extend(("accounting", "subaccount", "acct_ids"))
        text = generator.choice(separators).join(parts)
        corpus.append((_id(i), text))
        if score := len(chosen.intersection(labels)):
            expected.append((_id(i), score))
    expected.sort(key=lambda hit: (-hit[1], hit[0]))
    for top_k in (1, 10, 100):
        generator.shuffle(corpus)
        assert _rank(query, iter(corpus), top_k=top_k) == expected[:top_k]


@pytest.mark.parametrize("top_k", [0, 101, True, 1.0])
def test_invalid_top_k_does_not_consume_chunks(top_k: int) -> None:
    def chunks():
        pytest.fail("invalid K consumed a chunk")
        yield

    with pytest.raises(InvalidHybridArgumentError):
        _rank("account", chunks(), top_k=top_k)


def test_record_limit_counts_nonmatches_and_tokenless_query(monkeypatch) -> None:
    # Tetto di prima (22/12 alzato a 100_000, sorvegliato da test_search_limits.py).
    monkeypatch.setattr(_lexical, "_MAX_CHUNKS", 10_000)

    def chunks(count: int):
        for i in range(count):
            yield _id(i), "no match"

    assert _rank("🎉", chunks(10_000)) == []
    with pytest.raises(HybridLimitError):
        _rank("🎉", chunks(10_001))


def test_aggregate_byte_budget_uses_original_text_even_without_matches(
    monkeypatch,
) -> None:
    monkeypatch.setattr(_lexical, "_MAX_TEXT_BYTES", 8)
    assert _rank("!',", [(_id(0), "🚀"), (_id(1), "e\u0301!")]) == []
    with pytest.raises(HybridLimitError):
        _rank("!',", [(_id(0), "🚀"), (_id(1), "e\u0301!!")])


@pytest.mark.parametrize("query", ["a", "🎉"])
def test_duplicate_of_evicted_or_nonmatching_chunk_fails_after_heap_fills(
    query: str,
) -> None:
    def chunks():
        yield _id(1000), "a"
        for i in range(101):
            yield _id(i), "a"
        yield _id(1000), "other"

    with pytest.raises(HybridIndexCorruptionError):
        _rank(query, chunks())


@pytest.mark.parametrize(
    "projection",
    [
        ("invalid", "x"),
        (_id(1), "\ud800"),
        (_id(1), ""),
        (_id(1), b"x"),
        [_id(1), "x"],
        (_id(1),),
    ],
)
def test_late_malformed_projection_does_not_return_prefix(projection: object) -> None:
    with pytest.raises(HybridIndexCorruptionError):
        _rank("account", [(_id(0), "account"), projection], top_k=1)


def test_errors_clear_sensitive_context_and_iterator_cause() -> None:
    sentinel = "secret-" + "diagnostic"

    def broken_chunks():
        yield _id(0), "account"
        raise RuntimeError(sentinel) from OSError(sentinel)

    try:
        raise RuntimeError(sentinel)
    except RuntimeError:
        with pytest.raises(InvalidHybridQueryError) as query_error:
            _prepare_query(sentinel + "\ud800")
        with pytest.raises(HybridIndexCorruptionError) as chunk_error:
            _rank("account", [(_id(0), sentinel + "\ud800")])
        with pytest.raises(HybridDependencyError) as dependency_error:
            _rank("account", broken_chunks(), top_k=1)
    for info in (query_error, chunk_error, dependency_error):
        error = info.value
        assert str(error) == error.category
        assert error.__context__ is None and error.__cause__ is None
        assert sentinel not in "".join(traceback.format_exception(error))


def test_source_and_query_remain_unchanged_and_reprs_are_redacted() -> None:
    query = "\ufeffCAFÉ\r\n"
    content = "CAFE\u0301\r\n" + "private-source"
    original_bytes = content.encode()
    prepared = _prepare_query(query)
    (hit,) = _select_lexical_candidates(prepared, [(_id(1), content)])
    assert hit.score == 1
    assert query is prepared.original and content.encode() == original_bytes
    assert "café" not in repr(prepared).lower()
    assert content not in repr(hit) and hit.chunk_id not in repr(hit)


def test_import_and_matching_are_io_free_and_hash_seed_independent(
    tmp_path: Path,
) -> None:
    code = """
import os
import sys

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
from monthasdevmind.knowledge.search._lexical import _prepare_query, _select_lexical_candidates
chunks = [(f'c1:{i:064x}', 'a b' if i % 2 else 'b') for i in range(150, -1, -1)]
result = _select_lexical_candidates(_prepare_query('b a'), chunks, top_k=2)
print([(int(hit.chunk_id[3:], 16), hit.score) for hit in result])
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
        assert result.stdout.strip() == "[(1, 2), (3, 2)]"
    assert list(tmp_path.iterdir()) == []
