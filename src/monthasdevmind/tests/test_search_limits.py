"""Tetti della ricerca coerenti fra loro (22/12: la repo stessa, 10_561 frammenti, cadeva in HybridLimitError)."""

from monthasdevmind.knowledge.search import _hybrid_io, _lexical, semantic


def test_lexical_pages_cover_chunk_cap():
    assert _hybrid_io._MAX_PAGES * _hybrid_io._PAGE_SIZE >= _lexical._MAX_CHUNKS


def test_semantic_pages_cover_record_cap():
    assert semantic._MAX_PAGES * semantic._PAGE_SIZE >= semantic._MAX_RECORDS


def test_caps_fit_a_normal_repository():
    assert _lexical._MAX_CHUNKS >= 100_000
    assert semantic._MAX_RECORDS >= 100_000
    assert semantic._MAX_COORDINATES >= semantic._MAX_RECORDS * 768
