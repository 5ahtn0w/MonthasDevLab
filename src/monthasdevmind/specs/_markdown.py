"""Riconoscimento lineare degli elementi Markdown usati da E09 (titoli ATX, recinti).

Nessuna espressione regolare con ripetizioni annidate: ogni riga è scandita una volta.
"""

from __future__ import annotations

__all__ = ["FenceTracker", "atx_heading", "fence_open"]


def _indent(line: str) -> int | None:
    """Spazi iniziali (0-3) di una riga che può aprire un blocco, altrimenti ``None``."""
    count = 0
    for char in line:
        if char != " ":
            break
        count += 1
        if count > 3:
            return None
    return count


def fence_open(line: str) -> tuple[str, int] | None:
    """Carattere e lunghezza del recinto aperto dalla riga (``` o ~~~), se c'è."""
    indent = _indent(line)
    if indent is None:
        return None
    body = line[indent:]
    if not body or body[0] not in "`~":
        return None
    char = body[0]
    length = len(body) - len(body.lstrip(char))
    if length < 3:
        return None
    if char == "`" and "`" in body[length:]:
        return None
    return char, length


def _fence_closes(line: str, char: str, length: int) -> bool:
    indent = _indent(line)
    if indent is None:
        return False
    body = line[indent:].rstrip()
    return len(body) >= length and body == char * len(body)


class FenceTracker:
    """Dice, riga per riga, se la riga appartiene a un blocco di codice recintato."""

    def __init__(self) -> None:
        self._open: tuple[str, int] | None = None

    def inside(self, line: str) -> bool:
        """``True`` per le righe di apertura, di contenuto e di chiusura di un recinto."""
        if self._open is not None:
            if _fence_closes(line, *self._open):
                self._open = None
            return True
        opened = fence_open(line)
        if opened is not None:
            self._open = opened
            return True
        return False


def atx_heading(line: str) -> tuple[int, str] | None:
    """Livello (1-6) e titolo di un'intestazione ATX, oppure ``None``."""
    indent = _indent(line)
    if indent is None:
        return None
    body = line[indent:]
    level = len(body) - len(body.lstrip("#"))
    if not 1 <= level <= 6:
        return None
    rest = body[level:]
    if rest and rest[0] not in " \t":
        return None
    title = rest.strip()
    closing = title.rstrip("#")
    if closing != title and (not closing or closing[-1] in " \t"):
        title = closing.rstrip()
    return level, title
