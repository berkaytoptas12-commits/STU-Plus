"""The figures of the loaded documents, by their captions ("Figure 27 - Read burst operation").

A drawing has no text to search for except its caption and a few loose labels, so a passage search rarely brings it:
the prose about the same subject always ranks higher. Here the captions are kept as a list of their own (read from the
indexed text, no new indexing) and used in three ways:

* a passage that says "see Figure 27" leads to the page the figure is on, also when that is another page;
* a question is matched against the captions, so "read burst timing diagram" finds the figure itself;
* the figures that belong to an answer are offered with it, to be opened and looked at.

What a figure shows is never taken from here: only where it is.
"""

from __future__ import annotations

import logging
import math
import re
import threading
import time
from dataclasses import dataclass
from typing import Iterable, Optional, Sequence

from techrag.gaps import _terms
from techrag.geometry import norm_tokens

log = logging.getLogger("techrag.figures")

_LABEL = r"(?:[A-Z]?\d+|[A-Z](?=[.\-–]\d))(?:[.\-–]\d+)*[a-z]?"
_CAPTION = re.compile(rf"^[ \t]*(?:figure|fig\.|şekil)[ \t]+(?P<label>{_LABEL})(?![\w])[ \t]*(?P<sep>[—–:.\-|]*)[ \t]*(?P<title>\S[^\n]*)?$",
                      re.I | re.M)
FIGURE_REF = re.compile(rf"\b(?:figures?|figs?\.|şekil)\s+(?P<label>{_LABEL})(?!\w)", re.I)
WANTED = re.compile(r"\b(?:figures?|fig\.|şekil\w*|şema\w*|diyagram\w*|diagrams?|waveforms?|dalga (?:şekli|form)\w*|eye (?:diagram|mask)|"
                    r"göz diyagram\w*|pin ?outs?|schematics?|state machine|durum makine\w*)\b", re.I)
# "Figure 27 shows the ..." at the start of a line is a sentence about the figure, not its caption
_SENTENCE = re.compile(r"(?:and|or|to|through|shows?|illustrates?|depicts?|gives?|is|are|was|has|have|provides?|describes?|presents?|"
                       r"defines?|contains?|below|above|for|in|of|on|with|ve|ile|gösterir|de|da|te|ta)\b|[,;)]", re.I)
MAX_TITLE = 160


@dataclass(frozen=True)
class Figure:
    doc_id: int
    label: str
    title: str
    page_start: int
    page_end: int

    @property
    def name(self) -> str:
        return f"Figure {self.label}"


def _key(label: str) -> str:
    return label.lower().replace("–", "-")


def captions(text: str) -> list[tuple[str, str]]:
    """(label, title) of every figure caption in a text: a line of its own that begins with the figure's number."""
    out = []
    for m in _CAPTION.finditer(text):
        title = " ".join((m.group("title") or "").split())
        if not title:       # the number on a line of its own, the title below it
            below = text[m.end():m.end() + 2 * MAX_TITLE].lstrip("\n").split("\n", 1)[0].strip()
            title = "" if _CAPTION.match(below) or not below[:1].isupper() else below
        if "...." in title or ". . ." in title or len(title) > MAX_TITLE:
            continue        # a line of the list of figures; a paragraph
        if not m.group("sep") and title and (_SENTENCE.match(title) or title[0].islower()):
            continue
        out.append((m.group("label").rstrip("."), title.strip(" -—–|")))
    return out


def _same(a: str, b: str) -> bool:
    x, y = norm_tokens(a), norm_tokens(b)
    n = min(len(x), len(y), 6)
    return bool(n) and x[:n] == y[:n]


class FigureIndex:
    """All captions of the documents, read once per index version (techrag.retrieval.DocCatalog holds it)."""

    def __init__(self, rows: Iterable[tuple[int, int, int, str]]):
        t = time.time()
        self.figures: list[Figure] = []
        self._by: dict[tuple[int, str], Figure] = {}
        for doc_id, first, last, text in rows:
            for label, title in captions(text):
                key = (doc_id, _key(label))
                old = self._by.get(key)
                # a list of figures at the front repeats the captions: the place in the text is the later one
                if old is None or title and (not old.title or first > old.page_start and _same(title, old.title)):
                    self._by[key] = Figure(doc_id, label, title, first, last)
        self.figures = list(self._by.values())
        self._words = [_terms([f.title]) for f in self.figures]
        n = max(1, len(self.figures))
        count: dict[str, int] = {}
        for ws in self._words:
            for w in ws:
                count[w] = count.get(w, 0) + 1
        self._idf = {w: math.log(1 + n / c) for w, c in count.items()}
        log.info("%d figure captions read in %.2f s", len(self.figures), time.time() - t)

    def get(self, doc_id: int, label: str) -> Optional[Figure]:
        return self._by.get((doc_id, _key(label)))

    def on_page(self, doc_id: int, page: int, store) -> list[Figure]:
        return [f for f in self.figures if f.doc_id == doc_id and f.page_start <= page <= f.page_end and page_of(f, store) == page]

    def referred(self, doc_id: int, text: str) -> list[Figure]:
        """The figures of its own document a text refers to, in the order it names them."""
        found = (self.get(doc_id, m.group("label")) for m in FIGURE_REF.finditer(text))
        return list(dict.fromkeys(f for f in found if f is not None))

    def search(self, asked: Sequence[str], allowed: Optional[set[int]] = None, limit: int = 4) -> list[Figure]:
        """The figures whose captions the question is about, best first: at least two of its terms, and these make up
        half of the caption or nearly all the question has in common with any caption (or the figure's own number, when
        the question names it)."""
        said = _terms(asked)
        known = sum(self._idf.get(w, 0.0) for w in said)
        numbers = {_key(m.group("label")) for t in asked for m in FIGURE_REF.finditer(t or "")}
        scored = []
        for f, words in zip(self.figures, self._words):
            if allowed is not None and f.doc_id not in allowed:
                continue
            if _key(f.label) in numbers:
                scored.append((1000.0 + sum(self._idf[w] for w in words & said), 1.0, f))
                continue
            shared = words & said
            weight = sum(self._idf[w] for w in shared)
            part = weight / (sum(self._idf[w] for w in words) or 1.0)
            if len(shared) >= 2 and (part >= 0.5 or weight >= 0.8 * known):
                scored.append((round(weight, 6), round(part, 6), f))
        scored.sort(key=lambda x: (-x[0], -x[1], x[2].doc_id, x[2].page_start))
        return [f for _, _, f in scored[:limit]]


def caption_box(geom, fig: Figure):
    """Where the figure's number is printed as a caption on this page (not in a sentence about it); None if it is not."""
    if geom is None or not geom.has_text:
        return None
    title = norm_tokens(fig.title)[:3]
    for word in ("Figure", "Fig.", "Şekil"):
        for box in geom.find_phrase(f"{word} {fig.label}"):
            row = geom.visual_row(box)
            before = [w for w in row if geom.words[w].x1 <= box.x0 + 1]
            after = [t for w in sorted(row, key=lambda w: geom.words[w].x0) if geom.words[w].x0 >= box.x1 - 1
                     for t in norm_tokens(geom.words[w].text)]
            if not before and (after[:len(title)] == title or not after):
                return box
    return None


def page_of(fig: Figure, store) -> int:
    """The page the caption is printed on (a piece of text may reach over several pages)."""
    if fig.page_end > fig.page_start:
        for page in range(fig.page_start, min(fig.page_end, fig.page_start + 12) + 1):
            if caption_box(store.page_geom(fig.doc_id, page), fig) is not None:
                return page
    return fig.page_start


class Lazy:
    """The index of one store version, built by the first question that needs it."""

    def __init__(self):
        self._lock = threading.Lock()
        self._version: object = None
        self._index: Optional[FigureIndex] = None

    def get(self, store) -> FigureIndex:
        version = store.get_meta("index_version")
        with self._lock:
            if self._index is None or version != self._version:
                self._index, self._version = FigureIndex(store.figure_texts()), version
            return self._index
