"""F014 — analisi delle dipendenze."""

from monthasdevmind.intelligence.dependencies import (
    Confidence,
    DependencyCategory,
    DependencyKind,
    FileFacts,
    PythonDependencyAnalyzer,
    collect_python_facts,
)

SOURCES = {
    "src/app/__init__.py": "",
    "src/app/core.py": (
        "import os\n"
        "import json as j\n"
        "import requests\n"
        "from typing import TYPE_CHECKING\n"
        "from app.util import (\n"
        "    pulisci,\n"
        "    formatta as fmt,\n"
        ")\n"
        "from . import util\n"
        "from .util import manca\n"
        "from app import fantasma\n"
        "if TYPE_CHECKING:\n"
        "    from app.tipi import Tipo\n"
        "import importlib\n"
        "\n"
        "def lavora(x):\n"
        "    pulisci(x)\n"
        "    fmt(x)\n"
        "    util.pulisci(x)\n"
        "    interna()\n"
        "    importlib.import_module('app.' + x)\n"
        "    __import__('os')\n"
        "\n"
        "def oscura(pulisci):\n"
        "    pulisci()\n"
        "\n"
        "def interna():\n"
        "    return 1\n"
        "\n"
        "class Servizio:\n"
        "    def a(self):\n"
        "        return self.b()\n"
        "    def b(self):\n"
        "        return 2\n"
    ),
    "src/app/util.py": "def pulisci(x):\n    return x\n\ndef formatta(x):\n    return x\n",
    "src/app/tipi.py": "class Tipo:\n    pass\n",
    "src/app/sub/__init__.py": "from .. import util\nfrom ... import troppo\n",
}


def _edges():
    return PythonDependencyAnalyzer().analyze(SOURCES)


def _find(edges, source, target, kind=None):
    found = [
        e
        for e in edges
        if e.source == source
        and e.target == target
        and (kind is None or e.kind is kind)
    ]
    assert found, (source, target)
    return found[0]


def test_dependencies_absolute_relative_alias_and_multiline_imports():
    edges, _ = _edges()
    assert (
        _find(edges, "app.core", "app.util.pulisci").confidence is Confidence.CONFIRMED
    )
    multiline = _find(edges, "app.core", "app.util.formatta")
    assert (
        multiline.evidence_location.line == 5
        and multiline.kind is DependencyKind.FROM_IMPORT
    )
    relative = _find(edges, "app.core", "app.util", DependencyKind.RELATIVE_IMPORT)
    assert relative.confidence is Confidence.CONFIRMED
    assert _find(edges, "app.sub", "app.util").kind is DependencyKind.RELATIVE_IMPORT


def test_dependencies_src_layout_and_package_root_are_normalised():
    edges, _ = _edges()
    sources = {edge.source for edge in edges}
    assert {"app.core", "app.sub"} <= sources
    assert not any(source.startswith("src.") for source in sources)


def test_dependencies_stdlib_third_party_and_internal_are_distinguished():
    edges, _ = _edges()
    os_edge = _find(edges, "app.core", "os", DependencyKind.IMPORT)
    assert (os_edge.category, os_edge.confidence, os_edge.is_external) == (
        DependencyCategory.STDLIB,
        Confidence.CONFIRMED,
        True,
    )
    req = _find(edges, "app.core", "requests")
    assert (req.category, req.confidence, req.is_external) == (
        DependencyCategory.THIRD_PARTY,
        Confidence.PROBABLE,
        True,
    )
    assert _find(edges, "app.core", "json").category is DependencyCategory.STDLIB


def test_dependencies_ambiguities_are_unresolved_never_confirmed():
    edges, diagnostics = _edges()
    assert (
        _find(edges, "app.core", "app.util.manca").confidence is Confidence.UNRESOLVED
    )
    assert _find(edges, "app.core", "app.fantasma").confidence is Confidence.UNRESOLVED
    assert any(
        d.code == "relative_import_beyond_root" and d.file == "src/app/sub/__init__.py"
        for d in diagnostics
    )


def test_dependencies_dynamic_imports_are_diagnosed_and_not_executed(tmp_path):
    marker = tmp_path / "eseguito"
    source = (
        f"import importlib\nimportlib.import_module('x')\nopen({str(marker)!r}, 'w')\n"
    )
    facts = collect_python_facts(source, "m.py")
    assert facts.dynamic == [[2, 0]]
    assert not marker.exists()
    _, diagnostics = _edges()
    lines = sorted(
        d.line for d in diagnostics if d.code == "dynamic_import_unsupported"
    )
    assert lines == [21, 22]


def test_dependencies_type_checking_imports_keep_their_kind_or_are_ignored_if_configured():
    edges, _ = _edges()
    typed = _find(edges, "app.core", "app.tipi.Tipo")
    assert typed.type_checking and typed.kind is DependencyKind.FROM_IMPORT
    ignored, _ = PythonDependencyAnalyzer(ignore_type_checking=True).analyze(SOURCES)
    assert not [e for e in ignored if e.target == "app.tipi.Tipo"]


def test_dependencies_calls_confirmed_only_when_statically_bound_and_not_shadowed():
    edges, _ = _edges()
    calls = {
        (e.source, e.target): e.confidence
        for e in edges
        if e.kind is DependencyKind.CALL
    }
    assert calls[("app.core.lavora", "app.util.pulisci")] is Confidence.CONFIRMED
    assert calls[("app.core.lavora", "app.util.formatta")] is Confidence.CONFIRMED
    assert calls[("app.core.lavora", "app.core.interna")] is Confidence.CONFIRMED
    assert calls[("app.core.Servizio.a", "app.core.Servizio.b")] is Confidence.PROBABLE
    assert (
        "app.core.oscura",
        "app.util.pulisci",
    ) not in calls  # parametro che oscura il nome


def test_dependencies_are_deduplicated_ordered_and_carry_evidence():
    first, first_diag = _edges()
    second, second_diag = PythonDependencyAnalyzer().analyze(
        dict(reversed(list(SOURCES.items())))
    )
    assert first == second and first_diag == second_diag
    assert len({edge.key for edge in first}) == len(first)
    for edge in first:
        if edge.confidence is Confidence.CONFIRMED:
            assert (
                edge.evidence_location.file in SOURCES
                and edge.evidence_location.line >= 1
            )


def test_dependencies_facts_round_trip_and_syntax_errors_are_diagnosed():
    facts = collect_python_facts(SOURCES["src/app/core.py"], "src/app/core.py")
    assert FileFacts.from_json(facts.to_json()).to_json() == facts.to_json()
    _, diagnostics = PythonDependencyAnalyzer().analyze({"rotto.py": "def f(:\n"})
    assert [d.code for d in diagnostics] == ["syntax_error"]


def test_dependencies_static_reexports_resolve_to_the_defining_symbol():
    sources = {
        "src/lib/__init__.py": "from .modelli import Record\n",
        "src/lib/modelli.py": "class Record:\n    pass\n",
        "src/usa.py": "from lib import Record\n\ndef crea():\n    return Record()\n",
    }
    edges, _ = PythonDependencyAnalyzer().analyze(sources)
    imported = _find(edges, "usa", "lib.modelli.Record", DependencyKind.FROM_IMPORT)
    assert imported.confidence is Confidence.CONFIRMED
    call = _find(edges, "usa.crea", "lib.modelli.Record", DependencyKind.CALL)
    assert call.confidence is Confidence.CONFIRMED


def test_dependencies_module_constants_and_type_aliases_are_real_targets():
    sources = {
        "src/k/conf.py": "LIMITE = 3\nMAX: int = 4\ntype Riga = tuple[int, int]\n",
        "src/k/usa.py": "from k.conf import LIMITE, MAX, Riga, NON_C_E\n",
    }
    edges, _ = PythonDependencyAnalyzer().analyze(sources)
    found = {e.target: e.confidence for e in edges if e.source == "k.usa"}
    assert found["k.conf.LIMITE"] is Confidence.CONFIRMED
    assert found["k.conf.MAX"] is Confidence.CONFIRMED
    assert found["k.conf.Riga"] is Confidence.CONFIRMED
    assert found["k.conf.NON_C_E"] is Confidence.UNRESOLVED
