"""F041 — testi dell'interfaccia: le lingue hanno le stesse chiavi e coprono i codici del motore.

I file dei testi sono JavaScript (un oggetto letterale per lingua). Qui si leggono senza un
motore JavaScript: uno scanner piccolo estrae i percorsi delle chiavi, saltando stringhe,
commenti e il contenuto delle parentesi (dove vivono le funzioni dei testi con un numero).
"""

import re

import pytest

from monthasdevmind.dashboard.server import STATIC_DIR
from monthasdevmind.monitoring.history import FINAL_STATUSES
from monthasdevmind.recommendations.generator import RecommendationStatus
from monthasdevmind.recommendations.history import RecordSummary

LANGUAGES = ("it", "en")
_KEY = re.compile(r"""\s*(?:([A-Za-z_$][\w$]*)|"([^"\\]*)"|'([^'\\]*)')\s*:""")


def key_paths(source: str) -> set[str]:
    """Percorsi puntati di tutte le chiavi del primo oggetto letterale dopo ``Object.freeze(``."""
    i = source.index("Object.freeze(") + len("Object.freeze(")
    paths: set[str] = set()
    stack: list[str | None] = []  # nome della chiave che ha aperto ogni graffa
    pending: str | None = None  # ultima chiave letta, in attesa del suo valore
    round_or_square = 0
    expect_key = False
    while i < len(source):
        c = source[i]
        if source.startswith("/*", i):
            i = source.index("*/", i) + 2
            continue
        if source.startswith("//", i):
            i = source.index("\n", i)
            continue
        if expect_key and round_or_square == 0 and c in "\"'":
            quoted = _KEY.match(source, i)  # chiave tra virgolette, non una stringa
            if quoted:
                pending = next(g for g in quoted.groups() if g is not None)
                paths.add(".".join([*(s for s in stack if s is not None), pending]))
                expect_key = False
                i = quoted.end()
                continue
        if c in "\"'`":
            i += 1
            while source[i] != c:
                i += 2 if source[i] == "\\" else 1
            i += 1
            continue
        if c in "([":
            round_or_square += 1
        elif c in ")]":
            round_or_square -= 1
            if round_or_square < 0:
                break  # la parentesi che chiude Object.freeze(
        elif round_or_square == 0:
            if c == "{":
                stack.append(pending)
                pending, expect_key = None, True
            elif c == "}":
                stack.pop()
                expect_key = False
            elif c == ",":
                expect_key = True
            elif expect_key and not c.isspace():
                match = _KEY.match(source, i)
                assert match, (
                    f"chiave non riconosciuta vicino a: {source[i : i + 40]!r}"
                )
                pending = next(g for g in match.groups() if g is not None)
                paths.add(".".join([*(s for s in stack if s is not None), pending]))
                expect_key = False
                i = match.end()
                continue
        i += 1
    assert not stack, "graffe non bilanciate"
    return paths


@pytest.fixture(scope="module")
def texts() -> dict[str, set[str]]:
    return {
        lang: key_paths((STATIC_DIR / f"text.{lang}.js").read_text(encoding="utf-8"))
        for lang in LANGUAGES
    }


def test_key_scanner_reads_nested_keys_and_skips_strings_and_functions():
    source = """window.X = Object.freeze({
      a: "testo, con: virgola {e graffa}", /* b: commento */
      c: { d: (n) => (n === 1 ? `uno: ${n}` : "molti"), "": "vuota", 'e-f': 1 },
      g: [{ h: 1 }], // i: commento
      j: 2
    });"""
    assert key_paths(source) == {"a", "c", "c.d", "c.", "c.e-f", "g", "j"}


def test_every_language_file_is_listed_in_the_page_and_has_a_name(texts):
    page = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    on_disk = sorted(p.name for p in STATIC_DIR.glob("text.*.js"))
    assert on_disk == sorted(f"text.{lang}.js" for lang in LANGUAGES)
    for name in on_disk:
        assert f'src="{name}"' in page
    for lang in LANGUAGES:
        assert {"name", "locale"} <= texts[lang]


def test_languages_have_exactly_the_same_keys(texts):
    reference = texts[LANGUAGES[0]]
    assert len(reference) > 150  # lo scanner ha letto davvero il file, non un guscio
    for lang in LANGUAGES[1:]:
        assert sorted(reference - texts[lang]) == [], f"mancano in {lang}"
        assert sorted(texts[lang] - reference) == [], f"in più in {lang}"


def test_texts_cover_the_codes_the_engine_emits(texts):
    counts = set(RecordSummary("s").to_json()["counts"])
    counts |= {"indexed", "unchanged", "removed", "chunks", "failed"}  # giro d'indice
    counts |= {"findings"}  # qualità; le chiavi ``severity_*`` restano codici
    counts |= {  # diff fra commit
        "files",
        "additions",
        "deletions",
        "binary_files",
        "findings_in_diff",
        "impacted_components",
    }
    expected = (
        {f"analyses.counts.{k}" for k in counts}
        | {f"analyses.status.{s}" for s in FINAL_STATUSES}
        | {
            f"analyses.kinds.{k}"
            for k in ("index", "quality", "pull_request", "recommendations")
        }
        | {
            f"analyses.triggers.{t}"
            for t in ("startup", "change", "schedule", "manual")
        }
        | {f"recStatus.{s}" for s in RecommendationStatus}
    )
    for lang in LANGUAGES:
        assert sorted(expected - texts[lang]) == [], f"codici senza testo in {lang}"


def test_page_and_script_use_only_keys_that_exist(texts):
    page = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    script = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    used = {f"ui.{k}" for k in re.findall(r'data-t="([^"]+)"', page)}
    assert len(used) > 10
    # accessi diretti ``T.a.b``; gli alias locali (``const A = T.analyses``) contano come ``T.analyses``
    direct = set(re.findall(r"\bT\.([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?)", script))
    assert len(direct) > 60
    methods = {"indexOf", "length", "map", "join", "filter", "forEach"}
    for path in direct:
        head, _, tail = path.partition(".")
        used.add(head if tail in methods or not tail else path)
    for lang in LANGUAGES:
        assert sorted(used - texts[lang]) == [], f"chiavi usate e assenti in {lang}"
