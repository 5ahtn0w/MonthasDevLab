"""Testo della sorgente che entra in un artefatto nuovo (F047-F049) e piccoli grafi.

Il testo di una specifica è un dato non fidato: prima di finire in un nome, in un titolo
o in un documento generato passa da :func:`safe_text` (segreti riconoscibili oscurati,
caratteri di controllo tolti, lunghezza limitata) oppure da :func:`slugify` (solo ASCII
minuscolo, cifre e trattini). I due aiuti sui grafi sono deterministici: stesso ingresso,
stesso ordine in uscita.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping

from monthasdevmind.observability import redact

__all__ = [
    "find_cycles",
    "safe_text",
    "slugify",
    "strip_numbering",
    "topological_levels",
]

_NUMBERING = re.compile(r"^\s*(?:\d{1,3}(?:[.-]\w{1,8}){0,3}[.)]?\s+)")
_SPACES = re.compile(r"\s+")


def strip_numbering(title: str) -> str:
    """«3. Requisiti funzionali» → «Requisiti funzionali»."""
    return _NUMBERING.sub("", title, count=1).strip()


def safe_text(text: str, limit: int = 200) -> str:
    """Testo pronto per un artefatto: redatto, su una riga, senza controlli, troncato."""
    cleaned = "".join(
        " " if unicodedata.category(char).startswith("C") else char
        for char in unicodedata.normalize("NFC", text)
    )
    cleaned = _SPACES.sub(" ", redact(cleaned, home="")).strip()
    if len(cleaned) > limit:
        cleaned = cleaned[: max(limit - 1, 0)].rstrip() + "…"
    return cleaned


def slugify(text: str, limit: int = 48) -> str:
    """Slug ASCII stabile: minuscole, cifre e trattini; mai vuoto, mai un percorso."""
    # un segreto in un titolo non deve diventare un identificativo
    text = redact(text, home="")
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", folded.lower()).strip("-")
    return slug[:limit].strip("-") or "senza-nome"


def find_cycles(edges: Mapping[str, Iterable[str]]) -> tuple[tuple[str, ...], ...]:
    """Gruppi di nodi che si raggiungono a vicenda (o un nodo che punta a sé stesso).

    Ogni gruppo è ordinato; i gruppi sono ordinati fra loro. Algoritmo di Tarjan
    iterativo: nessuna ricorsione, quindi nessun limite di profondità da un grafo ostile.
    """
    graph = {node: sorted(set(targets)) for node, targets in edges.items()}
    for targets in list(graph.values()):
        for target in targets:
            graph.setdefault(target, [])
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    groups: list[tuple[str, ...]] = []
    counter = 0
    for root in sorted(graph):
        if root in index:
            continue
        work = [(root, 0)]
        while work:
            node, position = work.pop()
            if position == 0:
                index[node] = low[node] = counter
                counter += 1
                stack.append(node)
                on_stack.add(node)
            targets = graph[node]
            descended = False
            while position < len(targets):
                target = targets[position]
                position += 1
                if target not in index:
                    work.append((node, position))
                    work.append((target, 0))
                    descended = True
                    break
                if target in on_stack:
                    low[node] = min(low[node], index[target])
            if descended:
                continue
            if low[node] == index[node]:
                group = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    group.append(member)
                    if member == node:
                        break
                if len(group) > 1 or node in graph[node]:
                    groups.append(tuple(sorted(group)))
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
    return tuple(sorted(groups))


def topological_levels(
    dependencies: Mapping[str, Iterable[str]],
) -> tuple[tuple[str, ...], ...]:
    """Livelli di un grafo aciclico: al livello 0 chi non dipende da nessuno.

    ``dependencies[a]`` sono i nodi da cui ``a`` dipende. Dentro un livello l'ordine è
    alfabetico; chi chiama può riordinarlo. Con un ciclo solleva ``ValueError``.
    """
    pending = {node: set(targets) for node, targets in dependencies.items()}
    for targets in list(pending.values()):
        for target in targets:
            pending.setdefault(target, set())
    levels: list[tuple[str, ...]] = []
    while pending:
        ready = sorted(node for node, targets in pending.items() if not targets)
        if not ready:
            raise ValueError("cyclic_dependency")
        levels.append(tuple(ready))
        for node in ready:
            del pending[node]
        for targets in pending.values():
            targets.difference_update(ready)
    return tuple(levels)
