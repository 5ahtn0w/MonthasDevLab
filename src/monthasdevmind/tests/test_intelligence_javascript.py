"""Adapter JS/TS euristico per F013/F014/F015."""

import json
import time

from monthasdevmind.intelligence.dependencies import collect_facts, resolve_dependencies
from monthasdevmind.intelligence.graph import GraphStore, build_graph
from monthasdevmind.intelligence.impact import ImpactAnalyzer
from monthasdevmind.intelligence.javascript import mask, resolve_js_specifier
from monthasdevmind.intelligence.symbols import extract_symbols

APP = """\
// import { finto } from './commento.js'
import Base, { helper as aiuto, type Tipo } from './lib/base.js';
import * as util from "./util";
import './side.css';
export { riesportato } from './lib/index.ts';
const fs = require('node:fs');
const { readFile: leggi } = require('fs');
import React from 'react';
import socket from 'socket.io-client';
import cfg from '@/config';
const testo = "import nascosto from './stringa.js'";
const tpl = `import nel_template from './template.js' ${util.x({ a: 1 })} fine`;
const re = /import x from '.\\/regex.js'/g;
const pigro = await import('./pigro.mjs');
const varia = await import(nome);

export default class App extends Base {
  static create() { return new App(); }
  async carica(id) {
    if (id) { return aiuto(id); }
    return null;
  }
  get nome() { return "app"; }
}

export async function avvia(opts = {}) {
  const interna = () => 1;
  return interna();
}

export const somma = (a, b) => a + b;
const lenta = async (x) => {
  return x;
};
"""

FILES = {
    "web/app.js": APP,
    "web/lib/base.ts": "export default class Base {}\nexport function helper(x: number): number { return x; }\n",
    "web/lib/index.ts": "export const riesportato = () => 1;\n",
    "web/util/index.js": "export function x(o) { return o; }\n",
    "web/app.test.js": "import App from './app.js';\n",
    "src/p/__init__.py": "",
    "src/p/a.py": "import os\n\ndef f():\n    return os.getcwd()\n",
}


def _graph(files=FILES):
    facts = [collect_facts(text, path) for path, text in files.items()]
    symbols = {
        path: extract_symbols(text, path).symbols for path, text in files.items()
    }
    return build_graph(facts, symbols, "snap")


def test_js_symbols_are_extracted_from_masked_text():
    extraction = extract_symbols(APP, "web/app.js")
    assert extraction.complete and extraction.language == "javascript"
    found = {
        (s.qualified_name.removeprefix("web/app.js."), str(s.kind), s.start_line)
        for s in extraction.symbols
    }
    assert found == {
        ("web/app.js", "module", 1),
        ("App", "class", 17),
        ("App.create", "method", 18),
        ("App.carica", "async_method", 19),
        ("App.nome", "method", 23),
        ("avvia", "async_function", 26),
        ("somma", "function", 31),
        ("lenta", "async_function", 32),
    }
    by_name = {s.qualified_name: s for s in extraction.symbols}
    assert by_name["web/app.js.App"].end_line == 24
    assert by_name["web/app.js.lenta"].end_line == 34
    assert by_name["web/app.js.avvia"].signature == "(opts = {})"
    assert "if" not in {s.qualified_name.rsplit(".", 1)[-1] for s in extraction.symbols}


def test_js_mask_keeps_length_and_lines_and_hides_strings_comments_regex():
    masked = mask(APP)
    assert len(masked) == len(APP) and masked.count("\n") == APP.count("\n")
    for hidden in ("commento.js", "stringa.js", "template.js", "regex.js"):
        assert hidden not in masked
    assert "util.x({ a: 1 })" in masked  # il codice dentro ${ } resta visibile


def test_js_imports_all_forms_and_nothing_from_strings_or_comments():
    facts = collect_facts(APP, "web/app.js")
    got = [(f["form"], f["spec"]) for f in facts.imports]
    assert got == [
        ("import", "./lib/base.js"),
        ("import", "./util"),
        ("side_effect", "./side.css"),
        ("export_from", "./lib/index.ts"),
        ("require", "node:fs"),
        ("require", "fs"),
        ("import", "react"),
        ("import", "socket.io-client"),
        ("import", "@/config"),
        ("dynamic", "./pigro.mjs"),
    ]
    first = facts.imports[0]
    assert first["names"] == [
        ["default", "Base"],
        ["helper", "aiuto"],
        ["Tipo", "Tipo"],
    ]
    assert facts.imports[6 - 1]["names"] == [["readFile", "leggi"]]
    assert facts.dynamic == [[15, 20]]
    assert facts.default_export == "App"


def test_js_specifier_resolution():
    files = frozenset(FILES)
    assert resolve_js_specifier("web/app.js", "./lib/base.js", files) == (
        "internal",
        "web/lib/base.ts",
    )
    assert resolve_js_specifier("web/app.js", "./util", files) == (
        "internal",
        "web/util/index.js",
    )
    assert resolve_js_specifier("web/app.js", "./manca", files) == (
        "unresolved",
        "web/manca",
    )
    assert (
        resolve_js_specifier("web/app.js", "../../fuori.js", files)[0] == "beyond_root"
    )
    assert resolve_js_specifier("web/app.js", "fs", files) == ("stdlib", "node:fs")
    assert resolve_js_specifier("web/app.js", "@scope/pkg/sub", files) == (
        "third_party",
        "npm:@scope/pkg",
    )
    assert resolve_js_specifier("web/app.js", "@/config", files) == (
        "unknown",
        "alias:@/config",
    )


def test_js_edges_are_never_confirmed_and_named_imports_reach_symbols():
    graph = _graph()
    js = [
        e for e in graph.edges() if e.source.startswith(("module:web/", "symbol:web/"))
    ]
    assert js and all(e.confidence != "confirmed" for e in js if e.kind != "contains")
    targets = {e.target for e in js if e.kind == "imports"}
    assert {
        "symbol:web/lib/base.ts.Base",
        "symbol:web/lib/base.ts.helper",
        "module:web/util/index.js",
        "symbol:web/lib/index.ts.riesportato",
        "external:npm:socket.io-client",
        "external:node:fs",
    } <= targets


def test_js_files_do_not_change_the_python_subgraph():
    python_only = {k: v for k, v in FILES.items() if k.endswith(".py")}
    os_js = dict(
        FILES,
        **{"os.js": "export const x = 1;\n", "src/p/a.js": "import os from 'os';\n"},
    )

    def py_part(graph):
        return [e.to_json() for e in graph.edges() if e.evidence_file.endswith(".py")]

    assert py_part(_graph(python_only)) == py_part(_graph(os_js))
    edges, _ = resolve_dependencies([collect_facts(t, p) for p, t in os_js.items()], {})
    py_os = [
        e
        for e in edges
        if e.evidence_location.file == "src/p/a.py" and e.target == "os"
    ]
    assert py_os and str(py_os[0].category) == "stdlib"


def test_js_incremental_equals_rebuild_after_adding_a_ts_file(tmp_path):
    def updates(files):
        return {
            p: (str(hash(t)), extract_symbols(t, p).symbols, collect_facts(t, p))
            for p, t in files.items()
        }

    start = {k: v for k, v in FILES.items() if k != "web/lib/base.ts"}
    store = GraphStore(tmp_path / "g.sqlite3")
    store.apply(updates(start), start)
    assert store.load().node("unresolved:web/lib/base.js") is not None
    store.apply({"web/lib/base.ts": updates(FILES)["web/lib/base.ts"]}, FILES)
    rebuilt = GraphStore(tmp_path / "zero.sqlite3")
    rebuilt.apply(updates(FILES), FILES)
    assert json.dumps(store.load().to_json(), sort_keys=True) == json.dumps(
        rebuilt.load().to_json(), sort_keys=True
    )


def test_js_unbalanced_braces_is_a_declared_symbol_failure_not_a_crash():
    extraction = extract_symbols("function a() {\n  if (x) {\n}\n", "x.js")
    assert not extraction.complete and extraction.diagnostic.code == "unbalanced_braces"
    assert collect_facts("import a from './a.js';\nfunction b() {\n", "x.js").imports


def test_js_one_megabyte_single_line_is_bounded():
    text = "const a = [" + ",".join(["'x{'"] * 200_000) + "];\n"
    started = time.monotonic()
    extract_symbols(text, "big.js")
    collect_facts(text, "big.js")
    assert time.monotonic() - started < 10


def test_js_impact_is_potential_and_declares_missing_calls():
    report = ImpactAnalyzer(_graph()).analyze(["helper"])
    assert not report.confirmed_impacts
    assert {i.node_id for i in report.potential_impacts} == {"module:web/app.js"}
    assert "javascript_calls" in report.unavailable
    app = ImpactAnalyzer(_graph()).analyze(["app"])
    assert app.targets == ("module:web/app.js",)
    assert [t.file for t in app.related_tests] == ["web/app.test.js"]
    assert app.related_tests[0].confidence == "potential"
