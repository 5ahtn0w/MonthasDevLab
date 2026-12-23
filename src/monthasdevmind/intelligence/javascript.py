"""F013/F014 — adapter JavaScript/TypeScript **euristico** (regex), dichiarato come tale.

Nessun parser JS è disponibile senza dipendenze nuove: l'adapter lavora su una copia
*mascherata* del testo (stessa lunghezza, a capo conservati) in cui commenti, stringhe,
template literal e regex literal sono spazi, così una parola chiave dentro una stringa o un
commento non diventa un simbolo o un import. Gli specificatori degli import si leggono dal
testo originale agli stessi offset.

Cosa riconosce:
- simboli di primo livello: ``function``/``async function``, ``class``, ``const/let/var x =
  (…) =>`` e ``= function``; metodi a profondità 1 del corpo di una classe;
- import: ``import … from``, ``import '…'``, ``export … from``, ``require('…')``,
  ``import('…')`` con letterale; ``import(expr)``/``require(expr)`` sono diagnostiche.

Limiti dichiarati: funzioni annidate, campi-freccia di classe, parametri di freccia su più
righe, ``interface``/``type``/``enum`` TS e le **chiamate** non sono estratti; un apostrofo in
JSX chiude la stringa a fine riga. Per questo ogni arco che nasce da JS è al massimo
``probable``, mai ``confirmed``. Graffe sbilanciate = estrazione dei simboli non completa
(``unbalanced_braces``), gli import restano.
"""

from __future__ import annotations

import posixpath
import re
from array import array
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import PurePosixPath

from monthasdevmind.intelligence.symbols import (
    ExtractionStatus,
    SymbolDiagnostic,
    SymbolExtraction,
    SymbolKind,
    SymbolRecord,
    _symbol_id,
)

__all__ = [
    "JS_SUFFIXES",
    "JS_VERSION",
    "JsSymbolExtractor",
    "collect_js_facts",
    "js_language",
    "mask",
    "resolve_js_specifier",
]

JS_VERSION = "js-regex-1"
JS_SUFFIXES = {
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
}
_RESOLVE_EXTENSIONS = (".ts", ".tsx", ".mts", ".cts", ".js", ".mjs", ".cjs", ".jsx")
_TS_FOR_JS = {
    ".js": (".ts", ".tsx"),
    ".mjs": (".mts",),
    ".cjs": (".cts",),
    ".jsx": (".tsx",),
}
_NODE_BUILTINS = frozenset(
    [
        "assert",
        "async_hooks",
        "buffer",
        "child_process",
        "cluster",
        "console",
        "constants",
        "crypto",
        "dgram",
        "diagnostics_channel",
        "dns",
        "domain",
        "events",
        "fs",
        "http",
        "http2",
        "https",
        "inspector",
        "module",
        "net",
        "os",
        "path",
        "perf_hooks",
        "process",
        "punycode",
        "querystring",
        "readline",
        "repl",
        "stream",
        "string_decoder",
        "sys",
        "test",
        "timers",
        "tls",
        "trace_events",
        "tty",
        "url",
        "util",
        "v8",
        "vm",
        "wasi",
        "worker_threads",
        "zlib",
    ]
)
_REGEX_AFTER_WORD = frozenset(
    [
        "return",
        "typeof",
        "case",
        "do",
        "else",
        "in",
        "of",
        "new",
        "delete",
        "void",
        "throw",
        "yield",
        "await",
        "instanceof",
    ]
)
_NOT_METHODS = frozenset(
    [
        "if",
        "for",
        "while",
        "switch",
        "catch",
        "function",
        "return",
        "constructor_",
        "do",
        "else",
        "with",
        "typeof",
        "new",
    ]
)


def js_language(file: str) -> str | None:
    return JS_SUFFIXES.get(PurePosixPath(file).suffix.lower())


# ── maschera ─────────────────────────────────────────────────────────────────────────


def mask(text: str) -> str:
    """Commenti, stringhe, template e regex literal → spazi (delimitatori di stringa tenuti)."""
    out = list(text)
    n = len(text)
    i = 0
    last = ""  # ultimo carattere significativo di codice
    last_word = ""
    modes: list[int] = []  # profondità di graffe dentro ogni ${ } aperto in un template

    def blank(a: int, b: int) -> None:
        for k in range(a, b):
            if out[k] != "\n":
                out[k] = " "

    def template(start: int) -> int:
        """Da dopo il backtick: fino al backtick di chiusura o all'inizio di un ${ (ritorna -1-pos)."""
        k = start
        while k < n:
            c = text[k]
            if c == "\\":
                k += 2
                continue
            if c == "`":
                return k
            if c == "$" and k + 1 < n and text[k + 1] == "{":
                return -1 - k
            k += 1
        return n

    while i < n:
        c = text[i]
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            end = text.find("\n", i)
            end = n if end < 0 else end
            blank(i, end)
            i = end
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "*":
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            blank(i, end)
            i = end
            continue
        if c in "'\"":
            k = i + 1
            while k < n and text[k] != c and text[k] != "\n":
                k += 2 if text[k] == "\\" else 1
            blank(i + 1, min(k, n))
            i = k + 1
            last, last_word = "a", ""
            continue
        if c == "`" or (c == "}" and modes and modes[-1] == 0):
            if c == "}":
                modes.pop()
            k = template(i + 1)
            if k < 0:  # ${ … } : il codice dentro resta visibile
                blank(i + 1, -1 - k)
                modes.append(0)
                i = -1 - k + 2
                last, last_word = "{", ""
                continue
            blank(i + 1, min(k, n))
            i = k + 1
            last, last_word = "a", ""
            continue
        if c == "/" and (
            last == ""
            or last in "(,=:[!&|?{};+-*%<>~^"
            or last_word in _REGEX_AFTER_WORD
        ):
            k = i + 1
            in_class = False
            while k < n and text[k] != "\n":
                ch = text[k]
                if ch == "\\":
                    k += 2
                    continue
                if ch == "[":
                    in_class = True
                elif ch == "]":
                    in_class = False
                elif ch == "/" and not in_class:
                    break
                k += 1
            if k < n and text[k] == "/":
                blank(i + 1, k)
                i = k + 1
                last, last_word = "a", ""
                continue
        if c == "{" and modes:
            modes[-1] += 1
        elif c == "}" and modes:
            modes[-1] -= 1
        if not c.isspace():
            if c.isalnum() or c in "_$":
                j = i
                while j < n and (text[j].isalnum() or text[j] in "_$"):
                    j += 1
                last_word, last = text[i:j], "a"
                i = j
                continue
            last, last_word = c, ""
        i += 1
    return "".join(out)


# ── struttura ────────────────────────────────────────────────────────────────────────


@dataclass(slots=True)
class _Source:
    text: str
    masked: str
    line_starts: list[int]
    depth: array  # profondità di graffe all'inizio di ogni posizione
    pairs: dict[int, int]  # posizione di { → posizione della } corrispondente
    balanced: bool
    unbalanced_at: int

    def line(self, pos: int) -> int:
        return bisect_right(self.line_starts, pos)

    def column(self, pos: int) -> int:
        return pos - self.line_starts[self.line(pos) - 1]


def _source(text: str) -> _Source:
    masked = mask(text)
    starts = [0] + [m.end() for m in re.finditer("\n", text)]
    depth = array("i", bytes(4 * (len(masked) + 1)))
    pairs: dict[int, int] = {}
    stack: list[int] = []
    level = 0
    bad = -1
    for pos, ch in enumerate(masked):
        depth[pos] = level
        if ch == "{":
            stack.append(pos)
            level += 1
        elif ch == "}":
            if stack:
                pairs[stack.pop()] = pos
                level -= 1
            elif bad < 0:
                bad = pos
    if stack and bad < 0:
        bad = stack[0]
    depth[len(masked)] = level
    return _Source(text, masked, starts, depth, pairs, bad < 0, bad)


_NAME = r"[A-Za-z_$][\w$]*"
_FUNC = re.compile(
    rf"(?m)^[ \t]*(export[ \t]+(?:default[ \t]+)?)?(?:declare[ \t]+)?(async[ \t]+)?function\b[ \t]*\*?[ \t]*({_NAME})"
)
_CLASS = re.compile(
    rf"(?m)^[ \t]*(export[ \t]+(?:default[ \t]+)?)?(?:declare[ \t]+)?(?:abstract[ \t]+)?class[ \t]+({_NAME})"
)
_ARROW = re.compile(
    rf"(?m)^[ \t]*(export[ \t]+)?(?:const|let|var)[ \t]+({_NAME})[ \t]*(?::[^=\n]{{1,200}})?=[ \t]*(async[ \t]+)?"
    rf"(function\b|(?:\([^()\n]{{0,400}}\)|{_NAME})[ \t]*(?::[^=\n]{{1,200}})?=>)"
)
_METHOD = re.compile(
    rf"(?m)^[ \t]*((?:(?:public|private|protected|static|readonly|override|abstract|async|get|set)[ \t]+)*)"
    rf"\*?[ \t]*(#?{_NAME})[ \t]*(?:<[^>\n]{{0,200}}>)?[ \t]*\("
)
_DEFAULT_NAME = re.compile(
    rf"(?m)^[ \t]*export[ \t]+default[ \t]+({_NAME})[ \t]*;?[ \t]*$"
)
_MODULE_EXPORTS = re.compile(
    rf"(?m)^[ \t]*module\.exports[ \t]*=[ \t]*({_NAME})[ \t]*;?[ \t]*$"
)


def _close_paren(src: _Source, open_pos: int) -> int:
    level = 0
    for k in range(open_pos, min(len(src.masked), open_pos + 4000)):
        ch = src.masked[k]
        if ch == "(":
            level += 1
        elif ch == ")":
            level -= 1
            if level == 0:
                return k
    return -1


def _body_end(src: _Source, after: int, stop_at_newline: bool) -> int:
    """Fine del corpo: la } che chiude la prima { dopo ``after`` (stessa profondità)."""
    base = src.depth[after]
    for k in range(after, min(len(src.masked), after + 4000)):
        ch = src.masked[k]
        if ch == "{" and src.depth[k] == base:
            return src.pairs.get(k, k)
        if ch == ";" and src.depth[k] == base:
            return k
        if stop_at_newline and ch == "\n" and src.depth[k] == base and k > after:
            nxt = src.masked[k : k + 200].lstrip()
            if not nxt.startswith(("{", ".", "?", ":", "=>")):
                return k
    return after


def _signature(src: _Source, after: int) -> str | None:
    open_pos = src.masked.find("(", after, after + 400)
    if open_pos < 0:
        return None
    close = _close_paren(src, open_pos)
    if close < 0:
        return None
    return " ".join(src.text[open_pos : close + 1].split())[:200]


class JsSymbolExtractor:
    """Simboli JS/TS da regex sul testo mascherato (euristico, vedi docstring del modulo)."""

    version = JS_VERSION

    def __init__(self, language: str) -> None:
        self.language = language

    def extract(self, text: str, file: str) -> SymbolExtraction:
        src = _source(text)
        lines = max(1, text.count("\n") + (0 if text.endswith("\n") else 1))
        module_id = _symbol_id(file, SymbolKind.MODULE, file, 1)
        records = [
            SymbolRecord(
                module_id, file, SymbolKind.MODULE, file, 1, lines, None, None, ()
            )
        ]
        if not src.balanced:
            pos = src.unbalanced_at
            return SymbolExtraction(
                file,
                self.language,
                self.version,
                ExtractionStatus.SYNTAX_ERROR,
                (),
                SymbolDiagnostic("unbalanced_braces", src.line(pos), src.column(pos)),
            )
        seen: set[str] = set()

        def add(kind, qualified, start_pos, end_pos, signature, parent) -> str:
            start = src.line(start_pos)
            symbol_id = _symbol_id(file, kind, qualified, start)
            if qualified not in seen:
                seen.add(qualified)
                records.append(
                    SymbolRecord(
                        symbol_id,
                        qualified,
                        kind,
                        file,
                        start,
                        max(start, src.line(end_pos)),
                        signature,
                        parent,
                        (),
                    )
                )
            return symbol_id

        for m in _FUNC.finditer(src.masked):
            if src.depth[m.start()] != 0:
                continue
            kind = SymbolKind.ASYNC_FUNCTION if m.group(2) else SymbolKind.FUNCTION
            sig_at = m.end()
            close = _close_paren(src, src.masked.find("(", sig_at, sig_at + 400))
            end = _body_end(src, close if close >= 0 else sig_at, False)
            add(
                kind,
                f"{file}.{m.group(3)}",
                m.start(3),
                end,
                _signature(src, sig_at),
                module_id,
            )
        for m in _ARROW.finditer(src.masked):
            if src.depth[m.start()] != 0:
                continue
            kind = SymbolKind.ASYNC_FUNCTION if m.group(3) else SymbolKind.FUNCTION
            end = _body_end(src, m.end(), True)
            add(
                kind,
                f"{file}.{m.group(2)}",
                m.start(2),
                end,
                _signature(src, m.start(4)),
                module_id,
            )
        for m in _CLASS.finditer(src.masked):
            if src.depth[m.start()] != 0:
                continue
            open_pos = src.masked.find("{", m.end())
            if open_pos < 0 or open_pos not in src.pairs:
                continue
            close = src.pairs[open_pos]
            qualified = f"{file}.{m.group(2)}"
            class_id = add(
                SymbolKind.CLASS, qualified, m.start(2), close, None, module_id
            )
            inner = src.depth[open_pos] + 1
            for mm in _METHOD.finditer(src.masked, open_pos + 1, close):
                name = mm.group(2)
                if src.depth[mm.start()] != inner or name in _NOT_METHODS:
                    continue
                paren = src.masked.find("(", mm.end() - 1)
                after = _close_paren(src, paren)
                if after < 0:
                    continue
                rest = src.masked[after + 1 : after + 300].lstrip()
                if not rest.startswith(("{", ":")):
                    continue  # una chiamata a livello di classe, non una definizione
                end = _body_end(src, after + 1, False)
                is_async = "async" in mm.group(1).split()
                kind = SymbolKind.ASYNC_METHOD if is_async else SymbolKind.METHOD
                add(
                    kind,
                    f"{qualified}.{name}",
                    mm.start(2),
                    end,
                    " ".join(src.text[paren : after + 1].split())[:200],
                    class_id,
                )
        records.sort(key=lambda r: (r.start_line, r.qualified_name))
        return SymbolExtraction(
            file, self.language, self.version, ExtractionStatus.OK, tuple(records)
        )


# ── import ───────────────────────────────────────────────────────────────────────────

_NOT_AFTER = r"(?<![\w$.])"
_IMPORT_FROM = re.compile(
    _NOT_AFTER + r"import[ \t]+(type[ \t]+)?([\w$*{}\s,]{1,2000}?)\s*\bfrom\s*(['\"])"
)
_IMPORT_SIDE = re.compile(_NOT_AFTER + r"import[ \t]*(['\"])")
_EXPORT_FROM = re.compile(
    _NOT_AFTER
    + r"export[ \t]+(type[ \t]+)?(\*(?:[ \t]+as[ \t]+[\w$]+)?|\{[^}]{0,2000}\})\s*from\s*(['\"])"
)
_REQUIRE = re.compile(_NOT_AFTER + r"require[ \t]*\(")
_DYNAMIC = re.compile(_NOT_AFTER + r"import[ \t]*\(")
_REQUIRE_BINDING = re.compile(
    rf"(?:const|let|var)[ \t]+(\{{[^}}]*\}}|{_NAME})[ \t]*=[ \t]*(?:await[ \t]+)?$"
)


def _spec_at(src: _Source, quote_pos: int) -> str | None:
    quote = src.masked[quote_pos]
    end = src.masked.find(quote, quote_pos + 1)
    newline = src.masked.find("\n", quote_pos + 1)
    if end < 0 or (0 <= newline < end):
        return None
    return src.text[quote_pos + 1 : end]


def _names(clause: str) -> list[list[str]]:
    """[importato, locale] da una clausola: ``X``, ``* as ns``, ``{ a as b, type c }``."""
    out: list[list[str]] = []
    clause = clause.strip()
    braces = re.search(r"\{([^}]*)\}", clause)
    head = clause[: braces.start()] if braces else clause
    for part in head.split(","):
        part = part.strip()
        star = re.fullmatch(rf"\*\s+as\s+({_NAME})", part)
        if star:
            out.append(["*", star.group(1)])
        elif re.fullmatch(_NAME, part):
            out.append(["default", part])
    if braces:
        for part in braces.group(1).split(","):
            part = re.sub(r"^\s*type\s+", "", part).strip()
            m = re.fullmatch(rf"({_NAME}|default)(?:\s+as\s+({_NAME}))?", part)
            if m:
                out.append([m.group(1), m.group(2) or m.group(1)])
    return out


def _require_names(binding: str) -> list[list[str]]:
    if binding.startswith("{"):
        out = []
        for part in binding.strip("{} \t").split(","):
            m = re.fullmatch(rf"\s*({_NAME})(?:\s*:\s*({_NAME}))?\s*", part)
            if m:
                out.append([m.group(1), m.group(2) or m.group(1)])
        return out
    return [["*", binding]]


def collect_js_facts(text: str, file: str):
    """Fatti grezzi JS/TS: specificatori così come scritti (la risoluzione è globale)."""
    from monthasdevmind.intelligence.dependencies import FileFacts

    language = js_language(file) or "javascript"
    facts = FileFacts(file, file, False, "ok", language=language)
    src = _source(text)
    taken: set[int] = set()

    def record(
        form: str, quote_pos: int, start: int, names: list[list[str]], type_only=False
    ):
        spec = _spec_at(src, quote_pos)
        if spec is None or start in taken:
            return
        taken.add(start)
        facts.imports.append(
            {
                "kind": "js",
                "form": form,
                "spec": spec,
                "names": names,
                "type_only": bool(type_only),
                "line": src.line(start),
                "column": src.column(start),
                "scope": "module",
                "type_checking": bool(type_only),
            }
        )

    for m in _IMPORT_FROM.finditer(src.masked):
        record("import", m.start(3), m.start(), _names(m.group(2)), m.group(1))
    for m in _EXPORT_FROM.finditer(src.masked):
        clause = m.group(2)
        names = [["*", "*"]] if clause.startswith("*") else _names(clause)
        record("export_from", m.start(3), m.start(), names, m.group(1))
    for m in _IMPORT_SIDE.finditer(src.masked):
        record("side_effect", m.start(1), m.start(), [])
    for pattern, form in ((_REQUIRE, "require"), (_DYNAMIC, "dynamic")):
        for m in pattern.finditer(src.masked):
            rest = m.end()
            while rest < len(src.masked) and src.masked[rest] in " \t":
                rest += 1
            literal = rest < len(src.masked) and src.masked[rest] in "'\""
            close = src.masked.find(")", rest)
            if (
                literal
                and _spec_at(src, rest) is not None
                and close > 0
                and not src.masked[
                    src.masked.find(src.masked[rest], rest + 1) + 1 : close
                ].strip()
            ):
                names: list[list[str]] = []
                if form == "require":
                    line_start = src.line_starts[src.line(m.start()) - 1]
                    bound = _REQUIRE_BINDING.search(src.masked[line_start : m.start()])
                    names = _require_names(bound.group(1)) if bound else []
                record(form, rest, m.start(), names)
            else:
                facts.dynamic.append([src.line(m.start()), src.column(m.start())])
    default = _DEFAULT_NAME.search(src.masked) or _MODULE_EXPORTS.search(src.masked)
    named_default = re.search(
        rf"(?m)^[ \t]*export[ \t]+default[ \t]+(?:async[ \t]+)?(?:function\b[ \t]*\*?|class)[ \t]*({_NAME})",
        src.masked,
    )
    chosen = named_default or default
    facts.default_export = chosen.group(1) if chosen else ""
    facts.imports.sort(key=lambda fact: (fact["line"], fact["column"]))
    return facts


# ── risoluzione ──────────────────────────────────────────────────────────────────────


def resolve_js_specifier(importer: str, spec: str, files: frozenset[str] | set[str]):
    """(categoria, bersaglio). categoria: internal | unresolved | beyond_root | stdlib |
    third_party | unknown. Il bersaglio interno è un percorso di file del repository."""
    if spec.startswith(("./", "../")) or spec in (".", ".."):
        joined = posixpath.normpath(posixpath.join(posixpath.dirname(importer), spec))
        if joined == ".." or joined.startswith("../"):
            return "beyond_root", spec
        stem, ext = posixpath.splitext(joined)
        candidates = []
        if ext.lower() in JS_SUFFIXES:
            candidates.append(joined)
            candidates += [stem + alt for alt in _TS_FOR_JS.get(ext.lower(), ())]
        candidates += [joined + e for e in _RESOLVE_EXTENSIONS]
        candidates += [posixpath.join(joined, "index" + e) for e in _RESOLVE_EXTENSIONS]
        for candidate in candidates:
            if candidate in files:
                return "internal", candidate
        return "unresolved", joined
    if spec.startswith(("/", "@/", "~/", "#")):
        return "unknown", f"alias:{spec}"
    if spec.startswith("node:"):
        return "stdlib", spec
    parts = spec.split("/")
    package = (
        "/".join(parts[:2]) if spec.startswith("@") and len(parts) > 1 else parts[0]
    )
    if package in _NODE_BUILTINS:
        return "stdlib", f"node:{package}"
    return "third_party", f"npm:{package}"
