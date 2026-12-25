"""Tables without ruling lines, read from where the words stand.

The table finder of the PDF library follows drawn lines. A table set with white space alone came out as loose text: "tRFC 350 - ns"
without the heading over the 350, or its columns one after the other. Here lines of text whose words stand in columns, under a row
of headings, are put together again: as a table with the place of every cell, like a ruled one (techrag.ingest.loaders).

Only what is clear is taken. No value moves to a neighbouring column, no empty cell is filled from the row above, and where the
columns run into each other, the headings are missing or a line could belong to two rows, the text stays as it was. A table that is
not found is text with its words in it; a table read wrongly would be a wrong value with a heading over it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from statistics import median
from typing import Optional, Sequence

VALUE = re.compile(r"(?:[-+±<>≤≥~–−]\s*)*[$€£]?\s*[(]?[$€£]?[.]?\d[\d.,]*(?:\s*(?:[-–—~]|to|\.\.\.?|…)\s*[-+−$€£]?\d[\d.,]*)?[)]?\s*[%A-Za-zµμΩ/°²³*†]{0,6}[)]?"
                   r"(?:\s*⁽[^⁾]*⁾)?")
_YEAR = re.compile(r"(?:19|20)\d\d(?:\s*[-–/]\s*(?:\d\d){1,2})?")
_BLANK = re.compile(r"\W+|n/?a|tbd", re.I)          # "-", "—", "..."
_HEAD_WORD = re.compile(r"\b(min(?:imum)?|typ(?:ical)?|max(?:imum)?|nom(?:inal)?|param\w*|symbol|units?|conditions?|description|value|signal|pin|name|bit|code|type|"
                        r"parametre|sembol|birim|koşul\w*|açıklama|değer|sinyal|ad[ıi]?)\b\.?", re.I)
_CAPTION = re.compile(r"^\s*(?:table|tablo|figure|şekil|fig\.)\s+[A-Z]?[\dIVX]", re.I)
_LEADER = re.compile(r"[.·•_…\ufffd]{3,}")            # "Response time ........ 12"
_TYPED_RULE = re.compile(r"[-–—_=*|+\s]{4,}")   # a line of dashes in a typewritten table
_NOTE = re.compile(r"^\s*(?:notes?|not|dipnot|source|kaynak)\b\s*[:.\d]", re.I)
MAX_COLUMNS, MIN_ROWS = 24, 2


@dataclass
class Cell:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    words: list[int] = field(default_factory=list)
    parts: list["Cell"] = field(default_factory=list)       # its words, from left to right

    @property
    def box(self) -> tuple:
        return self.x0, self.y0, self.x1, self.y1

    @property
    def mid(self) -> float:
        return (self.x0 + self.x1) / 2

    def join(self, other: "Cell", sep: str = " ") -> "Cell":
        return Cell(min(self.x0, other.x0), min(self.y0, other.y0), max(self.x1, other.x1), max(self.y1, other.y1),
                    f"{self.text}{sep}{other.text}".strip(), self.words + other.words, (self.parts or [self]) + (other.parts or [other]))


@dataclass
class Line:
    cells: list[Cell]
    dots: list[int] = field(default_factory=list)           # the words of a dot leader: they belong to it and say nothing

    @property
    def y0(self) -> float:
        return min(c.y0 for c in self.cells)

    @property
    def y1(self) -> float:
        return max(c.y1 for c in self.cells)

    @property
    def mid(self) -> float:
        return (self.y0 + self.y1) / 2

    @property
    def text(self) -> str:
        return " ".join(c.text for c in self.cells)


@dataclass
class Unruled:
    header: list[str]
    body: list[list[str]]
    head_boxes: list[list[tuple]]
    boxes: list[list[Optional[tuple]]]
    bbox: tuple
    words: set[int]                             # the page's words that stand in its cells


Columns = list[list[float]]


# --------------------------------------------------------------------------------------------------------- lines

def _items(words: Sequence, skip: Sequence[tuple]) -> list[tuple]:
    out = []
    for i, w in enumerate(words):
        x0, y0, x1, y1, text = w[0], w[1], w[2], w[3], str(w[4]).strip()
        if text and not any(r[0] - 1 <= (x0 + x1) / 2 <= r[2] + 1 and r[1] - 1 <= (y0 + y1) / 2 <= r[3] + 1 for r in skip):
            out.append((x0, y0, x1, y1, text, i))
    return out


def _lines(items: list[tuple], height: float) -> list[Line]:
    """The lines from top to bottom, each cut where the gap between two words is wider than any word space."""
    rows: list[list] = []
    for w in sorted(items, key=lambda w: (w[1] + w[3]) / 2):
        mid = (w[1] + w[3]) / 2
        if rows and mid - rows[-1][0] <= 0.42 * max(min(height, w[3] - w[1]), 4.0):
            rows[-1][1].append(w)
        else:
            rows.append([mid, [w]])
    spaces = []                                 # between the words of running text: wide in typewriter print, most of all on scans
    for _, ws in rows:
        ws.sort()
        gaps = [b[0] - a[2] for a, b in zip(ws, ws[1:])]
        if len(gaps) >= 7 and max(gaps) < 2.2 * max(median(gaps), 1.0) and median(gaps) < 1.7 * height and sum(_is_value(w[4]) for w in ws) <= 2:
            spaces.append(median(gaps))
    space = median(spaces) if spaces else 0.0
    out = []
    for _, ws in rows:
        h = max(median(w[3] - w[1] for w in ws), 4.0)
        cells: list[Cell] = []
        dots = []
        for n, (x0, y0, x1, y1, text, i) in enumerate(ws):
            if n and _LEADER.fullmatch(text):
                dots.append(i)
                continue
            word = Cell(x0, y0, x1, y1, text, [i])
            if cells and x0 - cells[-1].x1 <= max(0.62 * h, 1.4 * space):
                cells[-1] = cells[-1].join(word, "" if x0 - cells[-1].x1 < 0.04 * h else " ")
            else:
                cells.append(word)
        out.append(Line(cells, dots))
    return out


def _text_columns(items: list[tuple], height: float) -> list[list[tuple]]:
    """The words of a page set in two columns, each by itself: a table in one column shares its lines with the running text of the
    other. A column of running text shows by many long pieces of line that begin at one place and take a part of the width."""
    left, right = min(w[0] for w in items), max(w[2] for w in items)
    starts: dict[int, list[Cell]] = {}
    beside: set[int] = set()                    # pieces with something else in their line
    for line in _lines(items, height):
        for c in line.cells:
            if len(line.cells) > 1:
                beside.add(id(c))
            if len(c.text.split()) >= 5 and not _is_value(c.text.split()[-1]) and c.x1 - c.x0 < 0.62 * (right - left):
                starts.setdefault(round(c.x0 / 3), []).append(c)
    found = [starts.get(k, []) + starts.get(k + 1, []) for k in starts]
    found = [f for f in found if len(f) >= 7 and sum(id(c) in beside for c in f) >= 3 and median(c.x1 - c.x0 for c in f) > 0.28 * (right - left)
             # (its lines are nearly as long as each other; the names in a table's first column are not)
             and sum(c.x1 - c.x0 > 0.85 * max(x.x1 - x.x0 for x in f) for c in f) >= 0.6 * len(f)]
    if not found:
        return [items]
    prose = max(found, key=len)
    x0, x1 = min(c.x0 for c in prose), sorted(c.x1 for c in prose)[int(0.9 * (len(prose) - 1))]
    mid = (left + right) / 2
    cut = x0 - 0.3 * height if x0 > mid - 0.1 * (right - left) else x1 + 0.3 * height if x1 < mid + 0.1 * (right - left) else None
    if cut is None or sum(w[0] < cut - 2 < cut + 2 < w[2] for w in items) > 0.02 * len(items):
        return [items]                          # (words reach over it: no gap between two columns)
    parts = [w for w in items if (w[0] + w[2]) / 2 < cut], [w for w in items if (w[0] + w[2]) / 2 >= cut]
    return [x for x in parts if len(x) >= 9]


def _is_value(text: str) -> bool:
    return bool(VALUE.fullmatch(text.strip()))


def _has_values(line: Line) -> bool:
    return any(_is_value(c.text) for c in line.cells[1:])


def _ends(line: Line) -> bool:
    """Does a line stand outside a table: a caption, a note, a line of a table of contents ("Timing ...... 12")?"""
    return bool(_CAPTION.match(line.text) or _NOTE.match(line.text) or line.dots and len(line.cells) <= 2
                or re.search(r"\w[.·…_\ufffd]{4,}", line.text))


# ------------------------------------------------------------------------------------------------------- columns

def _place(columns: Sequence[Sequence[float]], cell: Cell) -> list[int]:
    """The columns a cell stands over."""
    return [k for k, c in enumerate(columns) if cell.x0 < c[1] and cell.x1 > c[0]]


def _cut(cell: Cell, columns: Columns, over: Sequence[int]) -> Optional[list[Cell]]:
    """A piece of line that reaches over several columns, cut at the gaps between its words that lie between the columns."""
    rest, out = list(cell.parts or [cell]), []
    for a, b in zip(over, over[1:]):
        mine = []
        while rest and rest[0].x1 <= columns[b][0]:
            mine.append(rest.pop(0))
        if not mine or not rest or rest[0].x0 < columns[a][1]:
            return None
        out.append(mine)
    cells = []
    for part in [*out, rest]:
        c = part[0]
        for w in part[1:]:
            c = c.join(w)
        cells.append(c)
    return cells


def _add(columns: Columns, line: Line, river: float) -> Optional[tuple[Columns, Line]]:
    """(the columns once ``line`` stands in them as well, the line with its cells cut at the columns); None when a cell reaches over
    two columns with no gap between them, or two cells stand in one."""
    cells = []
    for cell in line.cells:
        over = _place(columns, cell)
        parts = _cut(cell, columns, over) if len(over) > 1 else [cell]
        if parts is None:
            return None
        cells += parts
    out = [list(c) for c in columns]
    taken: set[int] = set()
    for cell in cells:
        hit = _place(out, cell) or [k for k, c in enumerate(out) if cell.x0 < c[1] + river and cell.x1 > c[0] - river]
        if len(hit) > 1 or hit and hit[0] in taken:
            return None
        if hit:
            k = hit[0]
            out[k] = [min(out[k][0], cell.x0), max(out[k][1], cell.x1)]
        else:
            k = next((k for k, c in enumerate(out) if c[0] > cell.x0), len(out))
            out.insert(k, [cell.x0, cell.x1])
            taken = {t + 1 if t >= k else t for t in taken}
        taken.add(k)
    if any(b[0] - a[1] < river for a, b in zip(out, out[1:])):
        return None
    return out, Line(cells, line.dots)


def _numbers_head(line: Line, below: Line) -> bool:
    """Are the numbers of a line headings - years, speeds, the numbers of bits - and not a row of values?"""
    cells = [c.text.strip() for c in line.cells]
    numbers = [c for c in cells if re.fullmatch(r"\d+", c) or _YEAR.fullmatch(c)]
    if len(numbers) < 2 or any(_is_value(c) and c not in numbers for c in cells):
        return False
    if all(_YEAR.fullmatch(c) for c in numbers):
        return not any(_YEAR.fullmatch(c.text.strip()) for c in below.cells[1:])
    if not all(c.isdigit() for c in numbers) or len(numbers) < 3:
        return False
    n = [int(c) for c in numbers]
    under = [int(c.text) for c in below.cells if c.text.strip().isdigit()]
    if {b - a for a, b in zip(n, n[1:])} in ({1}, {-1}):
        return not (len(under) >= 3 and {b - a for a, b in zip(under, under[1:])} <= {1, -1, 0})
    return all(1000 <= x <= 9999 for x in n) and n == sorted(set(n)) and not any(1000 <= x <= 9999 for x in under)


def _names_columns(line: Line, columns: Columns, values: set[int]) -> bool:
    """Is a line made of headings? Over columns of values it has words, as in "Year | PK-12 | 9-12"."""
    words = numbers = 0
    for cell in line.cells:
        if set(_place(columns, cell)) & values:
            if _is_value(cell.text) or _BLANK.fullmatch(cell.text):
                numbers += 1
            else:
                words += 1
    return words > numbers


# ---------------------------------------------------------------------------------------------------------- body

def _body(lines: list[Line], start: int, floor: int, river: float, height: float) -> tuple[list[int], Columns]:
    """(lines of the table's body around ``start``, its columns): as long as every line keeps to the columns. The fullest of the
    next lines tells the columns; the lines get their cells cut at them."""
    run = [start]
    for k in range(start + 1, min(len(lines), start + 40)):
        if lines[k].y0 - lines[k - 1].y1 > 2.2 * height or _ends(lines[k]):
            break
        run.append(k)
    seed = max(run, key=lambda k: (len(lines[k].cells) if _has_values(lines[k]) else 0, -k))
    got = _add([], lines[seed], river)
    if got is None:
        return [], []
    columns, taken = got[0], [seed]

    def values() -> set[int]:
        out = set()
        for j in range(1, len(columns)):
            texts = [c.text for k in taken for c in lines[k].cells if _place(columns, c) == [j] and not _BLANK.fullmatch(c.text)]
            if texts and sum(map(_is_value, texts)) >= 0.7 * len(texts):
                out.add(j)
        return out

    def fits(k: int, other: int) -> bool:
        nonlocal columns
        line = lines[k]
        if max(line.y0, lines[other].y0) - min(line.y1, lines[other].y1) > 2.2 * height or _ends(line) or _TYPED_RULE.fullmatch(line.text):
            return False
        if len(line.cells) == 1:
            cell, width = line.cells[0], columns[-1][1] - columns[0][0]
            if len(_place(columns, cell)) > 1:          # "Refresh parameters": the name of the rows below, over several columns
                return cell.x0 < columns[0][0] + 1.5 * height and cell.x1 - cell.x0 < 0.6 * width and not _is_value(cell.text)
            if cell.x1 - cell.x0 > 0.5 * width:
                return False                            # running text
        elif _names_columns(line, columns, values()) or _numbers_head(line, lines[taken[0]]):
            return False                                # the headings, of this table or of the next
        added = _add(columns, line, river)
        if added is None:
            return False
        columns, lines[k] = added
        return True
    for k in range(seed + 1, len(lines)):
        if not fits(k, k - 1):
            break
        taken.append(k)
    for k in range(seed - 1, floor - 1, -1):
        if not fits(k, k + 1):
            break
        taken.insert(0, k)
    # what stands around the first and the last full row: a name of rows may open the table, a lone word below it is not its own
    while taken and not _has_values(lines[taken[0]]) and not (len(lines[taken[0]].cells) == 1 and lines[taken[0]].cells[0].x0 < columns[0][1]):
        taken.pop(0)
    while len(taken) > 1 and all(len(lines[k].cells) == 1 for k in taken[:2]):
        taken.pop(0)
    if len(taken) > 1 and len(lines[taken[0]].cells) == 1 and taken[0] > floor:
        first, up, down = lines[taken[0]], lines[taken[0] - 1], lines[taken[1]]
        if first.y0 - up.y1 < down.y0 - first.y1 - 0.1 * height or first.text[:1].islower():
            taken.pop(0)                        # it goes on with the headings above it
    while taken and len(lines[taken[-1]].cells) < 2 and not _has_values(lines[taken[-1]]):
        k = taken[-1]
        if len(taken) > 2 and lines[k].y0 - lines[taken[-2]].y1 < 0.25 * height and len(_place(columns, lines[k].cells[0])) == 1:
            break                               # it goes on the last row's cell
        taken.pop()
    return taken, columns


def _rows(lines: list[Line], taken: list[int], columns: Columns, height: float) -> Optional[list[list[Optional[Cell]]]]:
    """The body's lines as rows. A line belongs to the row above when the two overlap in height ("a name of two lines beside its
    values"), when it has no value and stands closer to it than rows stand to each other, or when it goes on in small letters ("Fall
    time of both / signals"). Where nothing says it, the line stays a row of its own."""
    n = len(columns)
    placed = []
    for k in taken:
        row: list[Optional[Cell]] = [None] * n
        for cell in lines[k].cells:
            at = _place(columns, cell) if len(lines[k].cells) > 1 else _place(columns, cell)[:1]
            if len(at) != 1 or row[at[0]] is not None:
                return None
            row[at[0]] = cell
        placed.append(row)
    gaps = [lines[b].mid - lines[a].mid for a, b in zip(taken, taken[1:])]
    full = [g for g, row in zip(gaps, placed[1:]) if sum(c is not None for c in row) >= max(2, (n + 1) // 2)]
    pitch = median(full) if full else 0.0
    out: list[list[Optional[Cell]]] = []
    for i, row in enumerate(placed):
        have = [j for j in range(n) if row[j] is not None]
        value = any(_is_value(row[j].text) or _BLANK.fullmatch(row[j].text) for j in have if j)
        up = lines[taken[i - 1]] if i else None
        beside = up is not None and min(up.y1, lines[taken[i]].y1) - max(up.y0, lines[taken[i]].y0) > 0.35 * height \
            and gaps[i - 1] < 0.75 * (pitch or 2 * height)
        # (beside it: never two values for one cell)
        if out and (beside and all(out[-1][j] is None or j == 0 for j in have)
                    or not value and len(have) <= max(1, n // 2) and pitch and gaps[i - 1] < 0.86 * pitch
                    and (i >= len(gaps) or gaps[i - 1] < gaps[i] - 0.1 * height) and any(out[-1][j] is not None for j in have)
                    or len(have) == 1 and not value and out[-1][have[0]] is not None and gaps[i - 1] <= 1.1 * (pitch or height)
                    and re.match(r"(?:[a-zçğıöşü]{2,}|\()", row[have[0]].text) and re.match(r"[A-ZÇĞİÖŞÜ]", out[-1][have[0]].text)):
            for j in have:
                out[-1][j] = out[-1][j].join(row[j]) if out[-1][j] is not None else row[j]
        else:
            out.append(list(row))
    return out


# ------------------------------------------------------------------------------------------------------ headings

def _groups(left: list[Cell], columns: Columns, free: list[int], height: float) -> dict[int, Cell]:
    """Headings over groups of columns ("DDR5-4800" over Min and Max): each stands over the middle of its group. {} when one of them
    does not."""
    mids = [(a + b) / 2 for a, b in columns]
    pitch = median([mids[b] - mids[a] for a, b in zip(free, free[1:])] or [height])
    out: dict[int, Cell] = {}
    for i, cell in enumerate(left):
        lo = (left[i - 1].mid + cell.mid) / 2 if i else -1e9
        hi = (cell.mid + left[i + 1].mid) / 2 if i + 1 < len(left) else 1e9
        near = [j for j in free if lo - 0.5 * height < columns[j][0] and columns[j][1] < hi + 0.5 * height]
        spans = [(a, b) for a in range(len(near)) for b in range(a + 1, len(near)) if near[b] - near[a] == b - a
                 and abs((columns[near[a]][0] + columns[near[b]][1]) / 2 - cell.mid) <= min(0.2 * pitch, 1.5 * height)
                 and columns[near[a]][0] - height <= cell.x0 and cell.x1 <= columns[near[b]][1] + height]
        if not spans:
            return {}
        a, b = max(spans, key=lambda s: s[1] - s[0])
        out.update({near[k]: cell for k in range(a, b + 1)})
    return out


def _over(cells: list[Cell], columns: Columns, named: dict[int, Cell], values: set[int], height: float) -> Optional[dict[int, Cell]]:
    """Which columns the headings of one line stand for: {column: heading}. ``columns``: with the headings known so far; ``named``:
    the headings of the lines below."""
    n = len(columns)
    if not named and len(cells) == n and all(_place(columns, c) in ([], [j]) for j, c in enumerate(cells)):
        return dict(enumerate(cells))
    out: dict[int, Cell] = {}
    left = []
    for cell in cells:
        at = _place(columns, cell) or [min(range(n), key=lambda j: abs(sum(columns[j]) / 2 - cell.mid))] if not named else _place(columns, cell)
        if len(at) == 1 and (at[0] not in named or at[0] == 0):
            if at[0] in out:
                return None
            out[at[0]] = cell
        elif at and at[0] == 0:
            return None                         # a sentence over the first columns
        else:
            left.append(cell)
    if not left:
        return out
    free = [j for j in sorted(values) if j in named and j not in out]
    alone = {id(c): _place(columns, c)[0] for c in left if len(_place(columns, c)) == 1}
    groups = _groups(left, columns, free, height)
    if groups:
        repeated = len({named[j].text.lower() for j in free}) < len(free)
        if not alone or set(groups) == set(free) and (len(left) > 1 and (repeated or len(alone) < len(left)) or all(_is_value(named[j].text) for j in free)):
            return out | groups                 # "Min | Max | Min | Max" needs the names above it
        for cell in left:
            if id(cell) not in alone:
                continue
            # over the middle one of three headings: does it name all three, or go on with the one below it?
            mine = [j for j in groups if groups[j] is cell]
            off = abs((columns[mine[0]][0] + columns[mine[-1]][1]) / 2 - cell.mid)
            if set(groups) == set(free) and off <= 2 + min(abs(getattr(cell, a) - getattr(named[alone[id(cell)]], a)) for a in ("x0", "mid", "x1")):
                return None
    rest = [c for c in left if id(c) not in alone]
    if rest:                                    # some name groups, the others go on with the heading below them
        groups = _groups(rest, columns, [j for j in free if j not in alone.values()], height)
        if not groups:
            return None
        out |= groups
    for cell in left:
        if id(cell) in alone:                   # a heading of several lines
            if alone[id(cell)] in out:
                return None
            out[alone[id(cell)]] = cell
    return out


def _belongs_to_caption(lines: list[Line], k: int, height: float) -> bool:
    """A single piece of text above the headings: does it go on with a caption, or tell the unit of the whole table?"""
    cell = lines[k].cells[0]
    if re.fullmatch(r"[\[(].*[\])]", cell.text):
        return True
    for a in range(k - 1, max(-1, k - 6), -1):
        if lines[a + 1].y0 - lines[a].y1 > 1.7 * height:
            return False
        if _CAPTION.match(lines[a].text):
            starts = [c.x0 for c in lines[a].cells[:2]] + [w.x0 for w in (lines[a].cells[0].parts or [])[1:4]]
            whole = max(c.x1 for c in lines[a].cells) - min(c.x0 for c in lines[a].cells)
            return any(abs(cell.x0 - x) < 4 for x in starts) or abs(cell.mid - (lines[a].cells[0].x0 + lines[a].cells[-1].x1) / 2) < height and cell.x1 - cell.x0 > 0.3 * whole
    return False


def _header(lines: list[Line], first: int, floor: int, columns: Columns, values: set[int], pitch: float, height: float) \
        -> Optional[tuple[list[int], list[str], list[list[tuple]]]]:
    """(lines, texts, places) of the headings right above the line ``first``. None when there are none, or when a line of them cannot
    be told apart: half a heading would name a column wrongly."""
    n = len(columns)
    columns = [list(c) for c in columns]
    levels: list[tuple[int, dict[int, Cell]]] = []          # from the lowest up: column -> its heading
    named: dict[int, Cell] = {}
    rules: list[int] = []
    below = lines[first]
    for k in range(first - 1, max(floor - 1, first - 10), -1):
        line = lines[k]
        if _TYPED_RULE.fullmatch(line.text):
            rules.append(k)
            below = line
            continue
        if below.y0 - line.y1 > 1.7 * height or _ends(line):
            break
        if any(_is_value(c.text) for c in line.cells) and not (rules and not levels) and not _numbers_head(line, lines[first]) \
                and not _names_columns(line, columns, values):
            break
        lone = len(line.cells) == 1
        if lone and (not levels or len(line.cells[0].text) > 60 or _belongs_to_caption(lines, k, height)):
            break
        if lone and abs(line.cells[0].mid - (columns[0][0] + columns[-1][1]) / 2) < 0.8 * height and line.cells[0].x1 - line.cells[0].x0 > 4 * height:
            break                               # the title of the whole table, over its middle
        at = _over(line.cells, columns, named, values, height)
        if at is None:
            if lone and not (line.cells[0].x0 >= columns[1][0] - height and line.cells[0].x1 <= columns[-1][1] + height):
                break                           # a title
            return None
        levels.append((k, at))
        for j, c in at.items():
            named.setdefault(j, c)
            if sum(x is c for x in at.values()) == 1:
                columns[j] = [min(columns[j][0], c.x0), max(columns[j][1], c.x1)]
        if any(b[0] < a[1] for a, b in zip(columns, columns[1:])):
            return None                         # headings that run into each other
        below = line
    if not levels or len(named) < 2 or set(range(1, n)) - set(named):
        return None                             # only the names of the rows may go without a heading
    # A first row of words right below the headings looks like their second line. It is one when it stands closer to them than
    # rows to each other; otherwise nobody knows.
    for (a, at_a), (b, at_b) in zip(levels, levels[1:]):
        if len(set(map(id, at_a.values()))) >= n - 1 and len(set(map(id, at_b.values()))) >= n - 1 and lines[a].mid - lines[b].mid > 0.93 * pitch:
            return None
    texts, places = [], []
    for j in range(n):
        cells: list[Cell] = []
        for _, at in reversed(levels):
            if j in at and all(at[j] is not c for c in cells):
                cells.append(at[j])
        wide = [c for c in cells if sum(x is c for _, at in levels for x in at.values()) > 1]
        own = [c for c in cells if all(c is not w for w in wide)]
        texts.append(" / ".join(x for x in [*(c.text for c in wide), " ".join(c.text for c in own)] if x))
        places.append([c.box for c in cells])
    names = [texts[j].lower() for j in sorted(values)]
    if len(set(names)) < len(names):
        return None                             # "Min | Max | Min | Max": of what?
    return [k for k, _ in levels] + rules, texts, places


# --------------------------------------------------------------------------------------------------------- table

def _good(header: list[str], rows: list[list[Optional[Cell]]], values: set[int], captioned: bool) -> bool:
    n = len(header)
    if not 2 <= n <= MAX_COLUMNS or len(rows) < MIN_ROWS:
        return False
    if n == 2 and not (len(rows) >= 3 and all(header) and all(r[0] is not None and r[1] is not None and _is_value(r[1].text) for r in rows)):
        return False                            # two columns are a table only when each line is a name and a value
    named = [r for r in rows if sum(c is not None for c in r) > 1]
    if len(named) < MIN_ROWS or sum(c is not None for r in named for c in r) < 0.5 * n * len(named):
        return False
    known = len({m.group(1).lower()[:4] for h in header for m in _HEAD_WORD.finditer(h)})
    if len(named) < 3 and known < 2 and not captioned:
        return False
    if not values and known < 2:
        return False                            # words in columns: a list, a form, an address
    if sum(1 for r in rows for c in r if c is not None and len(c.text.split()) > 14) > 0.25 * len(rows):
        return False                            # running text beside something else
    if header[0] and header.count(header[0]) > 1:
        return False                            # two tables side by side
    last = [r[-1].text for r in rows if r[-1] is not None]
    if re.fullmatch(r"(?:page|sayfa)s?(?:\s+no\.?)?", header[-1].strip(), re.I) and all(re.fullmatch(r"[\divxlc\-]+", x) for x in last):
        return False                            # a table of contents
    return True


def _table(lines: list[Line], start: int, floor: int, river: float, height: float) -> Optional[tuple[Unruled, int]]:
    """(the table whose body holds the line ``start``, its last line)."""
    lines = list(lines)
    taken, columns = _body(lines, start, floor, river, height)
    if len(taken) < MIN_ROWS or len(columns) < 2:
        return None
    rows = _rows(lines, taken, columns, height)
    if rows is None:
        return None
    values = set()
    for j in range(1, len(columns)):
        texts = [r[j].text for r in rows if r[j] is not None and not _BLANK.fullmatch(r[j].text)]
        if texts and sum(map(_is_value, texts)) >= 0.6 * len(texts):
            values.add(j)
    full = [k for k in taken if len(lines[k].cells) > 1]
    pitch = median([lines[b].mid - lines[a].mid for a, b in zip(full, full[1:])] or [height])
    head = _header(lines, taken[0], floor, columns, values, pitch, height)
    if head is None:
        return None
    at, header, head_boxes = head
    above = [x.text for x in lines[max(0, min(at) - 3):min(at)]]
    if not _good(header, rows, values, any(_CAPTION.match(x) for x in above)):
        return None
    used = {i for k in [*at, *taken] for i in [*lines[k].dots, *(i for c in lines[k].cells for i in c.words)]}
    boxes = [[c.box if c is not None else None for c in r] for r in rows]
    every = [b for r in boxes for b in r if b] + [b for col in head_boxes for b in col]
    bbox = (min(b[0] for b in every), min(b[1] for b in every), max(b[2] for b in every), max(b[3] for b in every))
    return Unruled(header, [[c.text if c is not None else "" for c in r] for r in rows], head_boxes, boxes, bbox, used), taken[-1]


def crowded(boxes: Sequence[Sequence[Optional[tuple]]], words: Sequence) -> bool:
    """Do the cells of a ruled table hold the values of several rows or columns? So it is where a table has lines above and below its
    rows but not between them: "8.8 2.3 0.21" in one cell. ``boxes``: the cells of its body."""
    one_cell = 0
    for row in boxes:
        held: dict[int, int] = {}               # cell -> lines with a value
        side = 0
        for j, box in enumerate(row):
            if not box or box in row[:j]:
                continue
            inside = sorted((round((w[1] + w[3]) / 2), w[0], w[2], w[3] - w[1]) for w in words if _is_value(str(w[4])) or _BLANK.fullmatch(str(w[4]))
                            if box[0] <= (w[0] + w[2]) / 2 <= box[2] and box[1] <= (w[1] + w[3]) / 2 <= box[3])
            lines = {a[0] for a, b in zip(inside, [(-99,), *inside]) if a[0] - b[0] > 3}
            held[j] = len(lines)
            side = max(side, sum(a[0] == b[0] and b[1] - a[2] > 0.62 * a[3] for a, b in zip(inside, inside[1:])))
        if sum(n >= 2 for n in held.values()) >= 2:
            return True
        one_cell += side >= 1
    return bool(boxes) and one_cell >= max(2, 0.5 * len(boxes))


def find(words: Sequence, skip: Sequence[tuple] = ()) -> list[Unruled]:
    """The tables without lines among a page's words (x0, y0, x1, y1, text, ...). ``skip``: places already read (ruled tables)."""
    items = _items(words, skip)
    if len(items) < 9 or sum(1 for w in items if len(w[4]) >= 3 and w[3] - w[1] > 1.5 * (w[2] - w[0])) > len(items) / 3:
        return []                               # nothing there, or printed sideways
    height = median(w[3] - w[1] for w in items)
    out: list[Unruled] = []
    for part in _text_columns(items, height):
        lines = _lines(part, height)
        if sum(len(x.cells) >= 2 for x in lines) < MIN_ROWS + 1:
            continue
        k = floor = 0
        while k < len(lines):
            got = None
            if len(lines[k].cells) >= 2 and _has_values(lines[k]) and not _ends(lines[k]):
                got = _table(lines, k, floor, max(2.5, 0.25 * height), height)
            if got is None:
                k += 1
                continue
            out.append(got[0])
            k = floor = max(got[1], k) + 1
    return out
