"""F013 — estrazione dei simboli."""

from monthasdevmind.intelligence.symbols import (
    ExtractionStatus,
    SymbolKind,
    SymbolRecord,
    extract_symbols,
    python_module_name,
)

SOURCE = '''"""Modulo."""
import functools


@functools.lru_cache(maxsize=2)
def helper(a: "NonEsiste[int]", *, b: dict[str, list[int]] = {}) -> "Mai":
    def inner():
        return a
    return inner


class Base(Exception, metaclass=type):
    attr: int = 1

    @property
    def nome(self) -> str:
        return "x"

    async def corre(self) -> None:
        class Locale:
            pass


if True:
    async def condizionale():
        pass
'''


def _by_name(extraction):
    return {record.qualified_name: record for record in extraction.symbols}


def test_symbols_python_module_classes_nested_async_and_decorators_are_extracted():
    result = extract_symbols(SOURCE, "src/pkg/mod.py")
    assert result.status is ExtractionStatus.OK and result.complete
    symbols = _by_name(result)
    assert list(symbols) == [
        "pkg.mod",
        "pkg.mod.helper",
        "pkg.mod.helper.<locals>.inner",
        "pkg.mod.Base",
        "pkg.mod.Base.nome",
        "pkg.mod.Base.corre",
        "pkg.mod.Base.corre.<locals>.Locale",
        "pkg.mod.condizionale",
    ]
    kinds = {name: record.kind for name, record in symbols.items()}
    assert kinds["pkg.mod"] is SymbolKind.MODULE
    assert kinds["pkg.mod.helper.<locals>.inner"] is SymbolKind.FUNCTION
    assert kinds["pkg.mod.Base.nome"] is SymbolKind.METHOD
    assert kinds["pkg.mod.Base.corre"] is SymbolKind.ASYNC_METHOD
    assert kinds["pkg.mod.condizionale"] is SymbolKind.ASYNC_FUNCTION
    assert symbols["pkg.mod.Base.nome"].decorators == ("property",)
    assert symbols["pkg.mod.helper"].decorators == ("functools.lru_cache(maxsize=2)",)
    assert symbols["pkg.mod.Base.corre"].parent_id == symbols["pkg.mod.Base"].id
    assert symbols["pkg.mod.Base"].parent_id == symbols["pkg.mod"].id


def test_symbols_annotations_are_rendered_not_evaluated():
    helper = _by_name(extract_symbols(SOURCE, "src/pkg/mod.py"))["pkg.mod.helper"]
    assert (
        helper.signature
        == "(a: 'NonEsiste[int]', *, b: dict[str, list[int]]={}) -> 'Mai'"
    )
    base = _by_name(extract_symbols(SOURCE, "src/pkg/mod.py"))["pkg.mod.Base"]
    assert base.signature == "(Exception, metaclass=type)"


def test_symbols_lines_are_inclusive_and_cover_decorators():
    lines = SOURCE.splitlines()
    symbols = _by_name(extract_symbols(SOURCE, "src/pkg/mod.py"))
    helper = symbols["pkg.mod.helper"]
    assert lines[helper.start_line - 1].startswith("@functools")
    assert lines[helper.end_line - 1].strip() == "return inner"
    module = symbols["pkg.mod"]
    assert (module.start_line, module.end_line) == (1, len(lines))
    for record in symbols.values():
        assert 1 <= record.start_line <= record.end_line <= len(lines)


def test_symbols_ids_and_order_are_deterministic_and_round_trip_json():
    first = extract_symbols(SOURCE, "src/pkg/mod.py").symbols
    second = extract_symbols(SOURCE, "src/pkg/mod.py").symbols
    assert first == second
    assert len({record.id for record in first}) == len(first)
    assert [SymbolRecord.from_json(record.to_json()) for record in first] == list(first)
    other = extract_symbols(SOURCE, "src/pkg/altro.py").symbols
    assert {r.id for r in first}.isdisjoint({r.id for r in other})


def test_symbols_syntax_error_gives_position_and_no_partial_records():
    result = extract_symbols("def ok():\n    pass\n\ndef rotto(:\n", "a.py")
    assert result.status is ExtractionStatus.SYNTAX_ERROR and not result.complete
    assert result.symbols == ()
    assert result.diagnostic.code == "syntax_error" and result.diagnostic.line == 4
    assert result.diagnostic.column is not None


def test_symbols_unsupported_language_is_distinct_from_an_empty_result():
    unsupported = extract_symbols("fn main() {}", "main.rs")
    empty = extract_symbols("", "vuoto.py")
    assert (
        unsupported.status is ExtractionStatus.UNSUPPORTED and unsupported.symbols == ()
    )
    assert empty.status is ExtractionStatus.OK and [r.kind for r in empty.symbols] == [
        SymbolKind.MODULE
    ]


def test_symbols_analysed_code_is_never_executed(tmp_path):
    marker = tmp_path / "eseguito"
    source = f"open({str(marker)!r}, 'w').write('x')\ndef f(): pass\n"
    assert extract_symbols(source, "m.py").complete
    assert not marker.exists()


def test_symbols_module_names_follow_src_layout_and_packages():
    assert python_module_name("src/monthasdevmind/cli.py") == "monthasdevmind.cli"
    assert python_module_name("pkg/__init__.py") == "pkg"
    assert python_module_name("tools/run.py") == "tools.run"
