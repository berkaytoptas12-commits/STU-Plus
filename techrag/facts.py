"""What the indexed documents say, read without a model: requirements, table values, and what changed between two documents.

* ``requirements``: every sentence that demands, forbids or recommends something ("shall", "shall not", "should"), with its
  paragraph and page - the raw material of a compliance matrix. A lead sentence keeps its list ("The terminal shall: a) ...").
* ``lookup``: a parameter by its symbol or name, in all tables and in sentences that give it a value - at once, no model asked.
* ``compare``: two documents (as a rule two revisions of one standard): table values that differ, requirements that came, went
  or were reworded, headings that came or went.

Everything here is a copy of the document's own words with the page it stands on. Nothing is concluded: a table without lines, a
picture or a value in an unusual place can be missed, and the page is where to look before relying on it.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import asdict, dataclass, field
from typing import Iterable, Optional, Sequence

from techrag.geometry import ground_cell
from techrag.ingest.loaders import PICTURE_TEXT, TABLE_KIND
from techrag.units import find_quantities
from techrag.verify import _heading_unit, _qualifier, split_sentences

MUST, NEVER, SHOULD = "must", "never", "should"
_NEVER = re.compile(r"\b(?:shall|must|may|can)\s*not\b|\b(?:is|are)\s+(?:not\s+(?:permitted|allowed)|prohibited|forbidden)\b|"
                    r"\b\w{2,}(?:mamalı|memeli)(?:d[ıi]r)?\b|\byasak(?:tır)?\b", re.I)
_MUST = re.compile(r"\bshall\b|\bmust\b|\b(?:is|are)\s+(?:required|mandatory)\b|\b(?!temeli|ameli|emeli)\w{2,}(?:malı|meli)(?:d[ıi]r)?\b|\bzorunlu(?:dur)?\b|"
                   r"\bgerek(?:ir|mektedir|lidir)\b", re.I)
_SHOULD = re.compile(r"\bshould\b|\b(?:is|are)\s+recommended\b|\bönerilir\b|\btavsiye\s+edilir\b", re.I)
# Sentences about the words themselves: 'The word "shall" indicates a mandatory requirement.'
_ABOUT = re.compile(r"[\"'“‘]\s*(?:shall|must|should)(?:\s+not)?\s*[\"'”’]|\bthe\s+(?:words?|terms?|verbs?)\s+(?:shall|must|should)\b", re.I)
_ITEM = re.compile(r"^\s*(?:[-–•*]|\(?(?:[a-z]|[ivx]{1,4}|\d{1,2})[.)])\s+\S", re.I)
_NUMBERED = re.compile(r"^((?:Annex\s+)?[A-Z]?\.?\d+(?:\.\d+)*|[A-Z](?:\.\d+)+|Annex\s+[A-Z])[.)]?\s+(.*)$", re.I)
_SEP_ROW = re.compile(r"^\s*\|(?:\s*:?-{2,}:?\s*\|)+\s*$")
_LABEL_HEAD = re.compile(r"\b(?:param\w*|symbol|sembol|name|ad[ıi]?|description|açıklama|item|signal|sinyal|pin|condition\w*|koşul\w*|density|yoğunluk|"
                         r"speed|hız|grade|bin|mode|mod|organi[sz]ation|temperature|sıcaklık|notes?|not|no|#|unit\w*|birim\w*|group|grup|type|tür|"
                         r"characteristic\w*|test|command|komut|state|durum)\b", re.I)
_VALUE_HEAD = re.compile(r"\b(?:min\w*|max\w*|maks\w*|typ\w*|tipik|nom\w*|value|değer\w*|limit\w*|rating)\b", re.I)
_TABLE_NO = re.compile(r"^\s*(?:table|tablo)\s+[A-Z]?[\d.\-–]+[a-z]?\b|\(?\bcont(?:inued|['’.]d?)?\)?|\bdevam[ıi]?\b", re.I)
_ASIDE_HEAD = re.compile(r"\b(?:units?|birim\w*|notes?|not)\b", re.I)
_SYMBOL_CELL = re.compile(r"(?:t[A-Z]\w*|[VIRCZTf][A-Z][\w()]*|[A-Z]{2,8}\d*)(?:_\w+)*(?:\([^)]*\))?")


# ------------------------------------------------------------------------------------------------- the document's text

@dataclass
class Piece:
    section: str
    page: int
    last_page: int
    text: str


@dataclass
class Row:
    """A row of a table with its headings."""
    doc_id: int
    page: int
    section: str
    caption: str
    header: list[str]
    cells: list[str]


def _is_table(chunk) -> bool:
    return chunk.kind == TABLE_KIND


def pieces(chunks: Iterable) -> list[Piece]:
    """The paragraphs of a document in reading order: what neighbouring passages share is taken once, a sentence that goes on
    overleaf is put together again."""
    out: list[Piece] = []
    for c in chunks:
        if _is_table(c):
            continue
        for para in re.split(r"\n\s*\n", c.text[c.overlap:] if c.overlap else c.text):
            text = para.strip()
            if not text:
                continue
            last = out[-1] if out else None
            if last is not None and last.section == (c.section or "") and re.match(r"[a-zçğıöşü(]", text) and not _ITEM.match(text) \
                    and not re.search(r"[.:;!?]\s*$", last.text):
                last.text, last.last_page = f"{last.text} {text}", c.page_end
            else:
                out.append(Piece(c.section or "", c.page_start or 1, c.page_end or c.page_start or 1, text))
    return out


def rows(chunks: Iterable) -> list[Row]:
    """All table rows. The parts a long table was cut into carry its heading each."""
    out = []
    for c in chunks:
        if not _is_table(c):
            continue
        lines = c.text.split("\n")
        caption = [x.strip() for x in lines if x.strip() and not x.lstrip().startswith("|") and x.strip() != PICTURE_TEXT]
        table, header = [x for x in lines if x.lstrip().startswith("|")], []
        for i, line in enumerate(table):
            if _SEP_ROW.match(line):
                continue
            cells = [x.strip() for x in line.strip().strip("|").split("|")]
            if i + 1 < len(table) and _SEP_ROW.match(table[i + 1]):
                header = cells
            elif any(cells):
                out.append(Row(c.doc_id, c.page_start or 1, c.section or "", " ".join(caption)[:300], header, cells))
    return out


def _page_of(sentence: str, first: int, last: int, geom) -> int:
    """On which page of a passage a sentence stands (``geom(page)``: the words of a page)."""
    if last > first and geom is not None:
        for n in range(first, last + 1):
            g = geom(n)
            if g is not None and g.locate_text(" ".join(sentence.split()[:12])).status in ("exact", "approximate", "ambiguous"):
                return n
    return first


def paragraph(section: str) -> tuple[str, str]:
    """("4.4.1.1", "Response time") of the section path a passage stands in."""
    last = section.split(" > ")[-1].strip() if section else ""
    m = _NUMBERED.match(last)
    return (m.group(1), m.group(2).strip()) if m else ("", last)


# ---------------------------------------------------------------------------------------------------- requirements

@dataclass
class Requirement:
    number: str             # of the paragraph
    title: str
    page: int
    kind: str               # must | never | should
    text: str
    section: str = ""


def kind_of(sentence: str) -> str:
    if _ABOUT.search(sentence):
        return ""
    return NEVER if _NEVER.search(sentence) and not re.search(r"\bmay\s*not\s+be\s+(?:the\s+)?(?:same|equal)\b", sentence, re.I) else \
        MUST if _MUST.search(sentence) else SHOULD if _SHOULD.search(sentence) else ""


def requirements(chunks: Sequence, geom=None) -> list[Requirement]:
    """``geom(page)``: the words of a page, to tell on which of two pages a sentence stands."""
    out: list[Requirement] = []
    seen: set[tuple[str, str]] = set()

    def add(section: str, page: int, text: str) -> None:
        text = " ".join(text.split())
        kind = kind_of(text)
        key = (section, re.sub(r"\W+", "", text).lower())
        if kind and len(text) > 12 and key not in seen:
            seen.add(key)
            number, title = paragraph(section)
            out.append(Requirement(number, title, page, kind, text, section))
    lead: Optional[Requirement] = None              # "The terminal shall:" waits for its list
    for p in pieces(chunks):
        lines = [x for x in p.text.split("\n") if x.strip()]
        block: list[str] = []
        for line in lines:                          # list items are lines of their own; other lines belong together
            if _ITEM.match(line) or not block or _ITEM.match(block[-1]) and not re.match(r"\s*[a-zçğıöşü]", line):
                block.append(line.strip())
            else:
                block[-1] += " " + line.strip()
        for part in block:
            if lead is not None and _ITEM.match(part) and lead.section == p.section:
                lead.text += "\n" + " ".join(part.split())
                continue
            lead = None
            for s in split_sentences(part):
                before = len(out)
                add(p.section, _page_of(s, p.page, p.last_page, geom), s)
                if len(out) > before and s.rstrip().endswith(":"):
                    lead = out[-1]
    for r in rows(chunks):
        text = " | ".join(x for x in r.cells if x)
        if len(text) > 25:
            add(r.section, r.page, text)
    return sorted(out, key=lambda r: r.page) if any(_is_table(c) for c in chunks) else out


# ---------------------------------------------------------------------------------------------------------- values

def _plain(text: str) -> str:
    """One spelling for names: "tWTR_L", "tWTRL", "TWTR L" are one."""
    return re.sub(r"[\s_⁽⁾]+", "", re.sub(r"⁽[^⁾]*⁾", "", text)).lower()


def value_columns(r: Row) -> list[int]:
    """The columns of a row that hold values, not names or conditions."""
    named = [i for i, h in enumerate(r.header) if _VALUE_HEAD.search(h) and i < len(r.cells)]
    if named:
        return named
    rest = [i for i in range(1, min(len(r.header), len(r.cells))) if not _ASIDE_HEAD.search(r.header[i])]
    return [i for i in rest if not _LABEL_HEAD.search(r.header[i])] or rest      # ("Pin | Signal": the signal is what the pin has)


def _labels(r: Row) -> list[str]:
    values = set(value_columns(r))
    return [c for i, c in enumerate(r.cells) if i not in values and c and not re.fullmatch(r"[-–—]+", c)
            and not (i < len(r.header) and _ASIDE_HEAD.search(r.header[i]))]


def lookup(store, query: str, doc_ids: Optional[Sequence[int]] = None, limit: int = 200, english: Sequence[str] = ()) -> dict:
    """The rows and the sentences a parameter is given a value in: {rows, sentences, more}. ``english``: the terms a Turkish query
    stands for ("yenileme süresi" -> "refresh", "duration time period"), used when its own words find nothing."""
    out = _find(store, [[w] for w in re.findall(r"[\w./+-]+", query) if _plain(w)], doc_ids, limit)
    if not out["rows"] and not out["sentences"] and english:
        out = _find(store, [t.split() for t in english if t.split()], doc_ids, limit) | {"asked": ", ".join(english)}
    return out


def _find(store, words: list[list[str]], doc_ids: Optional[Sequence[int]], limit: int) -> dict:
    """``words``: of each group one word must be there."""
    if not words:
        return {"rows": [], "sentences": [], "more": False}
    found = store.chunks_with_words(words, doc_ids, 600)
    want = [[_plain(w) for w in group] for group in words]

    def has(text: str) -> bool:
        return all(any(w in text for w in group) for group in want)
    table, prose = [], []
    for r in rows(found):
        cells = [_plain(c) for c in r.cells]
        around = "".join(cells) + _plain(r.caption + " ".join(r.header))
        named = [any(w in c for w in want[0]) for c in cells]
        if not has(around) or not (any(named) or any(w in _plain(h) for h in r.header for w in want[0])):
            continue
        if not any(re.search(r"\d", c) for c, n in zip(r.cells, named) if not n):       # it says nothing about it
            continue
        rank = 0 if any(w in cells for w in want[0]) else 1 if any(c.startswith(w) for c in cells for w in want[0]) else 2
        table.append((rank, r))
    seen = set()
    for c in found:
        if _is_table(c):
            continue
        for s in split_sentences(" ".join(c.text.split())):
            flat = _plain(s)
            if len(s) < 600 and has(flat) and (c.doc_id, flat) not in seen and find_quantities(s):
                seen.add((c.doc_id, flat))
                prose.append({"doc_id": c.doc_id, "page": _page_of(s, c.page_start or 1, c.page_end or 1, lambda n, d=c.doc_id: store.page_geom(d, n)),
                              "section": c.section, "text": s})
    table.sort(key=lambda x: x[0])          # (stable: within a rank in the order of the documents)
    return {"rows": [asdict(r) for _, r in table[:limit]], "sentences": prose[:limit], "more": len(table) > limit or len(prose) > limit}


# ------------------------------------------------------------------------------------------------------- comparison

@dataclass
class Value:
    """One value of a table: what it is of, the column it stands in, and where."""
    label: str
    column: str
    value: str
    page: int
    caption: str
    header: list[str] = field(default_factory=list, repr=False)
    cells: list[str] = field(default_factory=list, repr=False)


def _symbol(cell: str) -> bool:
    """Is a cell a parameter's symbol ("tRFC1", "t RFC", "VDD")? Words written in capitals inside a text are not."""
    return bool(_SYMBOL_CELL.fullmatch(re.sub(r"^([A-Za-z])\s+(?=[A-Z0-9_]+$)", r"\1", re.sub(r"\s*⁽[^⁾]*⁾", "", cell).strip())))


def _name(r: Row) -> tuple[str, str, str]:
    """(shown, compared, compared by symbol) name of a row. The last one is the symbol with the conditions: the words of a name
    change between revisions more often than its symbol."""
    labels = _labels(r)
    if labels and not any(re.search(r"[^\W\d_]{2}", x) for x in labels):         # "14": of which table? A pin, a bit, a step
        labels.insert(0, _TABLE_NO.sub("", r.caption).strip(" -–—:.") or paragraph(r.section)[1])
    symbol = next((x for x in labels if _symbol(x)), "")
    short = [x for x in labels if x == symbol or re.search(r"\d", x) and len(x) < 40] if symbol else []
    return " · ".join(labels), "\x1f".join(_plain(x) for x in labels), "\x1f".join(_plain(x) for x in short)


def _amount(value: str, unit: str) -> str:
    """A value as it is compared: "7,8 us", "7.8 µs" and "7800 ns" are one."""
    q = find_quantities(value) or (find_quantities(f"{value} {unit}") if unit and re.search(r"\d\s*$", value) else [])
    if q and re.fullmatch(r"\W*" + re.escape(q[-1].text.strip()) + r"\W*", value if find_quantities(value) else f"{value} {unit}"):
        return "; ".join(f"{x.values[0]:.9g} {x.base}" for x in q)
    return re.sub(r"[\s⁽⁾]+", "", value.replace(",", ".")).lower()


def values(chunks: Iterable) -> dict[tuple[str, str], list[tuple[Value, str, str]]]:
    """{(name, column): [(value, as compared, name by symbol)]} of all tables; one name can stand in several tables."""
    out: dict[tuple[str, str], list[tuple[Value, str, str]]] = {}
    for r in rows(chunks):
        shown, name, short = _name(r)
        if not name:
            continue
        unit = next((c for i, c in enumerate(r.cells) if i < len(r.header) and re.search(r"\b(?:units?|birim\w*)\b", r.header[i], re.I)), "")
        for i in value_columns(r):
            v = r.cells[i]
            if not v or re.fullmatch(r"[-–—]+|n/?a", v, re.I):
                continue
            head = r.header[i] if i < len(r.header) else ""
            column = _qualifier(head) or _plain(re.sub(r"[(\[].*?[)\]]", "", head))
            own = _heading_unit(head) or unit
            shown_value = v if find_quantities(v) or not own or not re.search(r"\d", v) else f"{v} {own}"
            out.setdefault((name, column), []).append((Value(shown, head, shown_value, r.page, r.caption, r.header, r.cells), _amount(v, own), short))
    return out


def _same_rows(va: dict, vb: dict) -> list[tuple[list, list]]:
    """The values of two documents that belong together: by the whole name; where only one document has it, by symbol and
    conditions - if they name one row on each side."""
    pairs = [(va[k], vb[k]) for k in va if k in vb]
    left, right = {k: v for k, v in va.items() if k not in vb}, {k: v for k, v in vb.items() if k not in va}

    def by_symbol(values_: dict) -> dict:
        out: dict[tuple[str, str], list] = {}
        for (_, column), found in values_.items():
            if found[0][2]:
                out.setdefault((found[0][2], column), []).append(found)
        return {k: v[0] for k, v in out.items() if len(v) == 1}
    a, b = by_symbol(left), by_symbol(right)
    pairs += [(a[k], b[k]) for k in a if k in b]
    used = {id(x) for pair in pairs for x in pair}
    return pairs + [(v, []) for v in left.values() if id(v) not in used] + [([], v) for v in right.values() if id(v) not in used]


def _value_changes(va: dict, vb: dict) -> dict:
    changed, gone, came, same = [], [], [], 0
    for a, b in _same_rows(va, vb):
        in_a, in_b = {x[1]: x[0] for x in reversed(a)}, {x[1]: x[0] for x in reversed(b)}
        same += len(in_a.keys() & in_b.keys())
        old, new = [v for x, v in in_a.items() if x not in in_b], [v for x, v in in_b.items() if x not in in_a]
        old, new = sorted(old, key=lambda v: v.page), sorted(new, key=lambda v: v.page)
        n = min(len(old), len(new))
        changed += [{"old": asdict(x), "new": asdict(y)} for x, y in zip(old[:n], new[:n])]
        gone, came = gone + [asdict(v) for v in old[n:]], came + [asdict(v) for v in new[n:]]
    return {"changed": sorted(changed, key=lambda x: x["new"]["page"]), "removed": sorted(gone, key=lambda x: x["page"]),
            "added": sorted(came, key=lambda x: x["page"]), "same": same}


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w{2,}", text.lower()))


def _pair(a: list[Requirement], b: list[Requirement]) -> tuple[list[tuple[Requirement, Requirement]], list[Requirement], list[Requirement]]:
    """Reworded requirements of two documents side by side: (changed pairs, only in a, only in b). Equal ones are left out."""
    def key(r: Requirement) -> str:
        return re.sub(r"\W+", " ", r.text.lower()).strip()
    in_b, in_a = {key(r) for r in b}, {key(r) for r in a}
    left, right = [r for r in a if key(r) not in in_b], [r for r in b if key(r) not in in_a]
    index: dict[str, list[int]] = {}
    word_sets = [_words(r.text) for r in right]
    for j, ws in enumerate(word_sets):
        for w in ws:
            index.setdefault(w, []).append(j)
    pairs = []
    for i, r in enumerate(left):
        mine, hits = _words(r.text), {}
        for w in mine:
            for j in index.get(w, ()) if len(index.get(w, ())) <= max(20, len(right) // 4) else ():
                hits[j] = hits.get(j, 0) + 1
        near = sorted(hits, key=lambda j: -hits[j] / max(1, len(mine | word_sets[j])))[:4]
        for j in near:
            ratio = difflib.SequenceMatcher(None, r.text.lower().split(), right[j].text.lower().split(), autojunk=False).ratio()
            same = r.number and r.number == right[j].number
            if ratio >= (0.5 if same else 0.68):
                pairs.append((ratio + (0.1 if same else 0), i, j))
    pairs.sort(reverse=True)
    used_a, used_b, out = set(), set(), []
    for _, i, j in pairs:
        if i not in used_a and j not in used_b:
            used_a.add(i)
            used_b.add(j)
            out.append((left[i], right[j]))
    out.sort(key=lambda p: p[1].page)
    return out, [r for i, r in enumerate(left) if i not in used_a], [r for j, r in enumerate(right) if j not in used_b]


def _heads(sections: Iterable[str]) -> dict[str, str]:
    out = {}
    for s in sections:
        for part in (s or "").split(" > "):
            m = _NUMBERED.match(part.strip())
            title = (m.group(2) if m else part).strip()
            if title:
                out.setdefault(_plain(title), part.strip())
    return out


def compare(a: Sequence, b: Sequence, geom_a=None, geom_b=None) -> dict:
    """What differs between the passages of two documents (``a`` the older one)."""
    ra, rb = requirements(a, geom_a), requirements(b, geom_b)
    pairs, only_a, only_b = _pair(ra, rb)
    ha, hb = _heads(c.section for c in a), _heads(c.section for c in b)
    return {"values": _value_changes(values(a), values(b)),
            "requirements": {"changed": [{"old": asdict(x), "new": asdict(y), "diff": word_diff(x.text, y.text)} for x, y in pairs],
                             "removed": [asdict(x) for x in only_a], "added": [asdict(x) for x in only_b], "same": len(ra) - len(pairs) - len(only_a)},
            "sections": {"removed": [ha[k] for k in ha if k not in hb], "added": [hb[k] for k in hb if k not in ha]}}


def word_diff(old: str, new: str) -> list[tuple[str, str]]:
    """[("=" | "-" | "+", words)]: how a sentence was reworded."""
    a, b = old.split(), new.split()
    out: list[tuple[str, str]] = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            out.append(("=", " ".join(a[i1:i2])))
        else:
            out += [("-", " ".join(a[i1:i2]))] if i2 > i1 else []
            out += [("+", " ".join(b[j1:j2]))] if j2 > j1 else []
    return out


# ------------------------------------------------------------------------------------------------- on the page

def places(geom, text: str = "", value: str = "", header: str = "", cells: Sequence[str] = ()) -> list[list[float]]:
    """Where a sentence or a table value stands on a page: rectangles as fractions of the page as shown ([] = not certain)."""
    if geom is None:
        return []
    if cells:
        label = next((c for c in cells if re.search(r"[^\W\d]", c)), "")
        number = re.sub(r"^\W+|\W+$", "", value) or value
        hit = ground_cell(geom, number, [label] if label else [], [header] if header else [], row_cells=list(cells))
        if hit.status == "grounded" and hit.value is not None:
            return [geom.to_display(hit.value.rect())]
        text = " ".join(c for c in cells if c)
    found = geom.locate_text(text, 0.7)
    return [geom.to_display(b.rect()) for b in geom.line_boxes(found.words)] if found.words and found.status in ("exact", "approximate") else []
