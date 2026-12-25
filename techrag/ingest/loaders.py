"""Source loaders. Every loader returns a flat list of page-tagged blocks plus the document outline."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable, Optional, Sequence

from techrag.geometry import PageGeom, TableGrid, Word, raised_text, row_key, superscript_lines
from techrag.ingest import unruled

SUPPORTED_SUFFIXES = {".pdf", ".txt", ".md", ".markdown", ".html", ".htm", ".docx", ".xlsx", ".xlsm", ".pptx", ".pptm"}

TABLE_KIND = "table"
TEXT_KIND = "text"
# Raised when documents are read better than before: the next scan then processes them again (chunks whose text did not
# change keep their embedding). 2: table cells as printed, with their places; merged cells; turned pages.
# 3: scanned pages; a value of an unruled table must stand in its own parameter's row.
# 4: statements at the edge of a page are no longer taken for its header or footer (techrag.ingest.cleaning).
# 5: tables without lines, or with lines only above and below their rows (techrag.ingest.unruled); dotted lines of signs the font
#    has no name for no longer make a page unreadable.
READER_VERSION = 5


@dataclass
class Block:
    page: int  # 1-based
    text: str
    kind: str = TEXT_KIND
    ref: Optional[int] = None  # index into the document's extracted tables (VLM), if any
    bbox: Optional[tuple] = None  # PDF word space (see techrag.geometry), when known
    evidence: bool = True  # False: search-only content (unverified VLM table), never cited directly


@dataclass
class PageStats:
    drawings: int = 0
    images: int = 0
    pdf_tables: int = 0


@dataclass
class LoadedDocument:
    path: Path
    title: str
    blocks: list[Block]
    n_pages: int
    toc: list[tuple[int, str, int]] = field(default_factory=list)  # (level, title, page)
    metadata: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    page_stats: dict[int, PageStats] = field(default_factory=dict)
    pages: dict = field(default_factory=dict)  # page -> techrag.geometry.PageGeom (PDF text layer words)
    ocr_pages: list[int] = field(default_factory=list)      # scanned pages whose text was read by OCR
    unread_pages: list[int] = field(default_factory=list)   # scanned pages nothing could be read on
    foreign_pages: list[int] = field(default_factory=list)  # scanned pages with the text of another program's OCR
    garbled_pages: list[int] = field(default_factory=list)  # pages whose text layer is nonsense, and no OCR did better
    picture_pages: list[int] = field(default_factory=list)  # pages of text with a picture whose writing was read by OCR


@dataclass
class OcrOptions:
    """How scanned pages are read (techrag.ingest.ocr). None in its place: they stay without text."""
    sha: str = ""
    cache_dir: Optional[Path] = None
    on_page: Callable[[int, int], None] = lambda n, total: None     # after each page: how many are done
    check: Callable[[], None] = lambda: None                        # asked all the time; may raise to stop


# Written above what was read from a picture on a page of text: the model sees it, and an answer resting on it says so.
PICTURE_TEXT = "[Read from a picture on the page by OCR]"


def title_from_path(path: Path) -> str:
    return re.sub(r"[_]+", " ", path.stem).strip()


def load_document(path: Path, extract_tables: bool = True, ocr: Optional[OcrOptions] = None) -> LoadedDocument:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return load_pdf(path, extract_tables, ocr)
    if suffix in (".txt", ".md", ".markdown"):
        return load_text(path)
    if suffix in (".html", ".htm"):
        return load_html(path)
    if suffix == ".docx":
        return load_docx(path)
    if suffix in (".xlsx", ".xlsm"):
        return load_excel(path)
    if suffix in (".pptx", ".pptm"):
        return load_slides(path)
    raise ValueError(f"Unsupported file type: {path}")


# ---------------------------------------------------------------------------- PDF

def _overlap_ratio(a, b) -> float:
    """Fraction of rect a covered by rect b. Rects are (x0, y0, x1, y1)."""
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[2], b[2]), min(a[3], b[3])
    if x1 <= x0 or y1 <= y0:
        return 0.0
    area = max((a[2] - a[0]) * (a[3] - a[1]), 1e-6)
    return (x1 - x0) * (y1 - y0) / area


_VALUE = re.compile(r"[-+±<>≤≥~]?\s*\d[\d.,]*\s*[%A-Za-zµμΩ/°]{0,6}")
_FILL_CHARS = 80        # a longer merged cell (a note beside the whole table) is not repeated in every row


@dataclass
class PdfTable:
    """A ruled table of a PDF page: its Markdown and, for every cell, where it is printed."""
    markdown: str
    header: list[str]
    body: list[list[str]] = field(default_factory=list)
    grid: Optional[TableGrid] = None
    bbox: tuple = ()
    title: str = ""


def _covering_cells(table) -> list[list[Optional[tuple[int, int]]]]:
    """Which cell is printed at each place of the table: (row, column) of the cell itself or, where cells are merged,
    of the one that covers the place; None where there is none."""
    cells = [list(r.cells) for r in table.rows]
    width = max(len(r) for r in cells)
    own = [(i, j, c) for i, row in enumerate(cells) for j, c in enumerate(row) if c]
    xs = []
    for j in range(width):      # the column's middle: that of the narrowest cell that starts in it
        col = [c for _, k, c in own if k == j]
        c = min(col, key=lambda c: c[2] - c[0]) if col else None
        xs.append((c[0] + c[2]) / 2 if c else None)
    ys = []
    for row in cells:           # the row's middle: that of its lowest cell
        c = min((c for c in row if c), key=lambda c: c[3] - c[1], default=None)
        ys.append((c[1] + c[3]) / 2 if c else None)
    out = []
    for i, row in enumerate(cells):
        line: list[Optional[tuple[int, int]]] = []
        for j in range(width):
            if j < len(row) and row[j]:
                line.append((i, j))
            elif xs[j] is None or ys[i] is None:
                line.append(None)
            else:
                line.append(next(((a, b) for a, b, c in own if a <= i and b <= j and c[0] < xs[j] < c[2]
                                  and c[1] < ys[i] < c[3]), None))
        out.append(line)
    return out


def _sub_header(at: list, texts: list[list[str]], top: int) -> bool:
    """Is the row below ``top`` the second level of the header ("DDR4-3200" over "Min | Max")? It is when it divides
    the merged cells of the row above and has no label of its own."""
    if top + 2 >= len(at):      # a row of values must remain
        return False
    above, below, width = at[top], at[top + 1], len(at[top])
    span = [j for j in range(width) if above[j] and above[j][0] == top and above.count(above[j]) > 1]
    rest = [j for j in range(width) if j not in span]
    if not span:
        return False
    parts: dict = {}
    for j in span:
        if below[j] != (top + 1, j):
            return False
        parts.setdefault(above[j], []).append(texts[top + 1][j])
    if any(len({x for x in p if x}) < 2 for p in parts.values()):
        return False
    held = [j for j in rest if below[j] and below[j] == above[j]]       # one cell over both levels ("Parameter")
    if 0 in rest and 0 not in held and texts[top + 1][0]:
        return False            # a label: this is the first row of values
    if held and not any(texts[top + 1][j] for j in rest if j not in held):
        return True
    return not any(_VALUE.fullmatch(x) for x in texts[top + 1] if x)


def _turned(rect, matrix) -> Optional[tuple]:
    """A rectangle on the turned page in the space of the page's words (or back)."""
    if not rect or matrix is None:
        return tuple(rect) if rect else None
    a, b, c, d, e, f = matrix
    xs = [a * x + c * y + e for x in (rect[0], rect[2]) for y in (rect[1], rect[3])]
    ys = [b * x + d * y + f for x in (rect[0], rect[2]) for y in (rect[1], rect[3])]
    return min(xs), min(ys), max(xs), max(ys)


def _several_values(at: list, rects: list, words, header: int) -> dict[tuple[int, int], dict[int, str]]:
    """{cell: {row: text}} of the cells that reach over several rows and hold a value in more than one of them: the line
    between them is missing or broken. Written into each row like a label, both values would stand in both rows."""
    out: dict[tuple[int, int], dict[int, str]] = {}
    spans: dict[tuple[int, int], list[int]] = {}
    for i, row in enumerate(at):
        for j, c in enumerate(row):
            if c and c[1] == j and c[0] > header:
                spans.setdefault(c, []).append(i)
    for c, covered in spans.items():
        if len(covered) < 2:
            continue
        # a row's own height: that of its lowest cell
        bands = {}
        for i in covered:
            own = [rects[i][j] for j, x in enumerate(at[i]) if x == (i, j) and rects[i][j]]
            own = [r for r in own if r is not None and len([k for k in covered if at[k][c[1]] == c]) > 1]
            low = min(own, key=lambda r: r[3] - r[1], default=None)
            if low is not None:
                bands[i] = (low[1], low[3])
        inside = [w for w in words if _inside(((w[0] + w[2]) / 2, (w[1] + w[3]) / 2), rects[c[0]][c[1]])]
        texts = {i: " ".join(w[4] for w in inside if y0 <= (w[1] + w[3]) / 2 < y1) for i, (y0, y1) in bands.items() if i != c[0] or True}
        if sum(bool(_VALUE.fullmatch(x)) for x in texts.values() if x) >= 2:
            out[c] = {i: x for i, x in texts.items() if x}
    return out


def _as_printed(value: Optional[str], rect, words) -> Optional[str]:
    """A cell's text from the page's words. PyMuPDF sorts a cell's characters by their height, which takes symbols
    apart ("tWTR_L" becomes "tWTR L _", so nobody finds it); the words keep them whole. They are used when they are the
    same characters - a word that runs over the cell's border leaves the cell as extracted."""
    if not value or not rect:
        return value
    text = " ".join(w[4] for w in words if _inside(((w[0] + w[2]) / 2, (w[1] + w[3]) / 2), rect))
    return text if sorted("".join(text.split())) == sorted("".join(value.split())) else value


def _continued(table: PdfTable, before: Optional[PdfTable]) -> Optional[PdfTable]:
    """A table that goes on from the previous page without repeating its header: its first row holds values, and would
    be read as the names of the columns. It gets the header it stands under - only when the columns are the same
    ones and the first row can be no header."""
    if before is None or table.title or not before.grid or not table.grid or len(table.header) != len(before.header):
        return None
    value = [bool(_VALUE.fullmatch(c)) for c in table.header]
    if not any(value) or not table.header[0] or value[0] or any(_VALUE.fullmatch(c) for c in before.header):
        return None
    if any(len(col) != 1 for col, text in zip(table.grid.head, table.header) if text):
        return None         # a header of two levels of its own
    mine, theirs = _columns(table.grid), _columns(before.grid)
    if not mine or len(mine) != len(theirs) or any(abs(a - b) > 3 for a, b in zip(mine, theirs)):
        return None
    grid = TableGrid([row_key(table.header), *table.grid.keys],
                     [[c[0] if c else None for c in table.grid.head], *table.grid.rows],
                     before.grid.head, before.grid.head_key, before.grid.head_page)
    body = [table.header, *table.body]
    return PdfTable(_markdown("", before.header, body), before.header, body, grid, table.bbox)


def _with_unruled(ruled: list[PdfTable], words: list, marks, page_no: int) -> tuple[list[PdfTable], list[tuple[PdfTable, set[int]]]]:
    """(the ruled tables that stay, the tables without lines with the words they take). A ruled table whose lines do not part its rows
    gives way to the same table read by its words, if that takes in all of it."""
    crowded = [t for t in ruled if t.grid and unruled.crowded(t.grid.rows, words)]
    found = unruled.find(words, [t.bbox for t in ruled if t not in crowded])
    keep = [t for t in ruled if t not in crowded]
    for t in crowded:
        x0, y0, x1, y1 = t.bbox
        own = {i for i, w in enumerate(words) if x0 <= (w[0] + w[2]) / 2 <= x1 and y0 <= (w[1] + w[3]) / 2 <= y1}
        if not any(len(own & f.words) >= 0.9 * len(own) for f in found):
            keep.append(t)
            found = [f for f in found if not own & f.words]
    out = []
    for f in found:
        header = [_marked(h, boxes, marks) for h, boxes in zip(f.header, f.head_boxes)]
        body = [[_cell(_marked(c, [box] if box else [], marks)) for c, box in zip(row, boxes)] for row, boxes in zip(f.body, f.boxes)]
        header = [_cell(h) for h in header]
        grid = TableGrid([row_key(r) for r in body], [list(r) for r in f.boxes], [list(c) for c in f.head_boxes], row_key(header), page_no)
        if any(r[0] is None and sum(b is not None for b in r) > 1 for r in f.boxes):
            grid = None         # a name printed once for several rows: no line says for which. No value is tied to a name by it
        out.append((PdfTable(_markdown("", header, body), header, body, grid, f.bbox), f.words))
    return sorted(keep, key=lambda t: t.bbox[1]), out


def _marked(text: str, boxes: Sequence, marks) -> str:
    for box in boxes:
        text = _mark_cell(text, box, marks)
    return text


def _without(text: str, block: int, words: list, taken: set[int]) -> str:
    """A text block without the words that stand in a table."""
    mine = [(w[6], i, w) for i, w in enumerate(words) if w[5] == block]
    if not any(i in taken for _, i, _ in mine):
        return text
    lines: dict[int, list[str]] = {}
    for line, i, w in mine:
        if i not in taken:
            lines.setdefault(line, []).append(str(w[4]))
    return "\n".join(" ".join(x) for x in lines.values())


_NEW_TABLE = re.compile(r"\b(?:table|tab\.|tablo)\s*[a-z]?\d", re.I)
_GOES_ON = re.compile(r"\bcont(?:inued|['’.)]|\b)|\bdevam", re.I)


def _ends_page(table: PdfTable, words, height: float) -> bool:
    """Is the table the last thing on its page, but for a footer or its notes?"""
    return table.bbox[3] > 0.65 * height and sum(1 for w in words if w[1] > table.bbox[3]) <= 40


def _starts_page(table: PdfTable, words, height: float) -> bool:
    """Is the table the first thing on its page, but for the running header - and not a table with a caption of its
    own? ("Table 7 (cont'd)" is the caption of one that goes on.)"""
    above = " ".join(w[4] for w in words if w[3] <= table.bbox[1] + 2)
    return table.bbox[1] < 0.25 * height and len(above.split()) <= 25 and \
        (not _NEW_TABLE.search(above) or bool(_GOES_ON.search(above)))


def _columns(grid: TableGrid) -> list[float]:
    """The left edges of a table's columns."""
    return sorted({round(c[0]) for row in grid.rows or [[c for col in grid.head for c in col]] for c in row if c})


def _read_table(table, marks=(), page: int = 0, matrix=None, words=(), lone_header: bool = False) -> Optional[PdfTable]:
    """A table as Markdown: a label merged over several rows stands in each of them, a header of two levels is joined
    ("DDR4-3200 / Min", as the vision model writes it) and a title printed as the first row goes above the table.
    ``matrix``: from the turned page, on which tables are measured, to the space of its words. ``lone_header``: a single row
    counts, too - the header of a table whose rows are all overleaf."""
    try:
        raw = table.extract()
    except Exception:
        return None
    try:
        rects = [[_turned(c, matrix) for c in r.cells] for r in table.rows]
        raw = [[_as_printed(c, cb, words) for c, cb in zip(row, rects[i])] for i, row in enumerate(raw)]
        if marks:
            raw = [[_mark_cell(c, cb, marks) for c, cb in zip(row, rects[i])] for i, row in enumerate(raw)]
        at = _covering_cells(table)
    except Exception:
        rects, at = None, None      # cell boxes unavailable: the text stays as extracted, without places
    if at is not None and (len(at) != len(raw) or any(len(a) != len(r) for a, r in zip(at, raw))):
        rects, at = None, None
    keep = [i for i, row in enumerate(raw) if any(c not in (None, "") for c in row)]
    texts = [[_cell(c) for c in raw[i]] for i in keep]
    if len(texts) < (1 if lone_header else 2) or max(len(r) for r in texts) < 2:
        return None
    width = max(len(r) for r in texts)
    if at is None:
        texts = [r + [""] * (width - len(r)) for r in texts]
        return PdfTable(_markdown("", texts[0], texts[1:]), texts[0], texts[1:], bbox=_turned(table.bbox, matrix))

    place = {i: k for k, i in enumerate(keep)}      # rows without any text are left out
    at = [[(place[c[0]], c[1]) if c and c[0] in place else None for c in at[i]] for i in keep]
    rects = [rects[i] for i in keep]
    title, top = "", 0
    if len(texts) > 2 and at[0][0] and all(c == at[0][0] for c in at[0]) and texts[0][0]:
        title, top = texts[0][0], 1
    levels = [top]
    while len(levels) < 3 and _sub_header(at, texts, levels[-1]):
        levels.append(levels[-1] + 1)
    header, head = [], []
    for j in range(width):
        cells = list(dict.fromkeys(at[k][j] for k in levels if at[k][j]))
        cells = [c for c in cells if c[0] >= top]
        header.append(" / ".join(dict.fromkeys(texts[a][b] for a, b in cells if texts[a][b])))
        head.append([tuple(rects[a][b]) for a, b in cells if texts[a][b]])
    split = _several_values(at, rects, words, levels[-1])
    body, boxes = [], []
    for i in range(levels[-1] + 1, len(texts)):
        row, box = [], []
        for j, c in enumerate(at[i]):
            text = texts[i][j]
            if c and c[1] == j and c[0] > levels[-1] and (own := split.get(c)) is not None:
                text = own.get(i, "")       # a line is missing between the rows: each has its own value
            elif not text and c and c[0] < i and c[1] == j and c[0] > levels[-1] and len(texts[c[0]][j]) <= _FILL_CHARS:
                text = texts[c[0]][j]       # merged over several rows: it belongs to this one, too
            row.append(text)
            box.append(tuple(rects[c[0]][c[1]]) if text and c else None)
        body.append(row)
        boxes.append(box)
    grid = TableGrid([row_key(r) for r in body], boxes, head, row_key(header), page)
    return PdfTable(_markdown(title, header, body), header, body, grid, _turned(table.bbox, matrix), title)


def _markdown(title: str, header: list[str], body: list[list[str]]) -> str:
    lines = [title] if title else []
    lines += ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return "\n".join(lines + ["| " + " | ".join(r) + " |" for r in body])


def _in_reading_order(blocks: list, turn) -> list:
    """Text blocks from top to bottom as the page is shown (PyMuPDF sorts them as the page is stored)."""
    if turn is None:
        return blocks
    shown = [(_turned(b[:4], turn), b) for b in blocks]
    return [b for r, b in sorted(shown, key=lambda x: (round(x[0][3], 1), x[0][0]))]


def _placed(grid: TableGrid, geom: PageGeom) -> bool:
    """Do the cells lie where the page's words are? (Not so on a page whose tables and words are measured in
    different directions.)"""
    cells = [c for row in grid.rows for c in row if c]
    return bool(cells) and sum(1 for c in cells if geom.cell_words(c)) >= 0.8 * len(cells)


def _inside(point, rect) -> bool:
    return rect is not None and rect[0] - 0.5 <= point[0] <= rect[2] + 0.5 and rect[1] - 0.5 <= point[1] <= rect[3] + 0.5


def _mark_cell(value, rect, marks):
    """A footnote mark / power of ten inside this table cell is set apart as in the text ('295⁽1⁾', '10^-12')."""
    if not value:
        return value
    for m in marks:
        centre = ((m.bbox[0] + m.bbox[2]) / 2, (m.bbox[1] + m.bbox[3]) / 2)
        if _inside(centre, rect) and m.raw and m.raw in value:
            value = value.replace(m.raw, m.rendered, 1)
    return value


def _mark_text(text: str, bbox, lines) -> str:
    """The lines of a text block with raised marks set apart: '2951' -> '295⁽1⁾' (295 with footnote 1),
    '10-12' -> '10^-12'. A line that cannot be found as extracted is left unchanged."""
    for ln in lines:
        centre = ((ln.bbox[0] + ln.bbox[2]) / 2, (ln.bbox[1] + ln.bbox[3]) / 2)
        if _inside(centre, bbox) and ln.raw in text:
            text = text.replace(ln.raw, ln.rendered, 1)
    return text


def _cell(value) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).replace("|", "/").strip()


def _drawing_count(page) -> int:
    try:
        getter = getattr(page, "get_cdrawings", None) or page.get_drawings
        return len(getter())
    except Exception:
        return 0


def _picture_blocks(got: dict, page, page_no: int, geom: Optional[PageGeom]) -> list[Block]:
    """The writing of a picture on a page of text (techrag.ingest.ocr) as blocks of that page; its words and table cells join the
    page's own, so that a value is found and marked where the picture shows it."""
    import pymupdf

    from techrag.ingest import ocr as reader

    back = pymupdf.Matrix(*got["back"])
    own = [pymupdf.Rect(w[:4]) for w in page.get_text("words")]

    def at(rect) -> tuple:
        return tuple(pymupdf.Rect(rect) * back)
    kept = [w for w in got["words"] if not any(_overlap_ratio(at(w[:4]), tuple(o)) > 0.5 for o in own)]
    if len(kept) < 0.5 * len(got["words"]):
        return []               # the page's own text stands over the picture
    got = {**got, "words": kept}
    if not reader.legible(got):
        return []
    doc, sheet = reader.text_page(got)
    try:
        words = sheet.get_text("words")
        tables = [t for t in (_read_table(t, (), page_no, None, words) for t in sheet.find_tables().tables) if t] if len(got["lines"]) >= 4 else []
        items = [(t.bbox[1], Block(page_no, f"{PICTURE_TEXT}\n{t.markdown}", TABLE_KIND, bbox=at(t.bbox))) for t in tables]
        for b in sheet.get_text("blocks", sort=True):
            if b[6] == 0 and b[4].strip() and not any(_overlap_ratio(b[:4], t.bbox) > 0.5 for t in tables):
                items.append((b[1], Block(page_no, f"{PICTURE_TEXT} {b[4].strip()}", bbox=at(b[:4]))))
        if geom is not None:
            geom.words += [Word(*at(w[:4]), w[4]) for w in words if str(w[4]).strip()]
            for t in tables:
                if t.grid:
                    t.grid.rows = [[at(c) if c else None for c in row] for row in t.grid.rows]
                    t.grid.head = [[at(c) for c in col] for col in t.grid.head]
                    geom.tables.append(t.grid)
        return [b for _, b in sorted(items, key=lambda x: x[0])]
    finally:
        doc.close()


def load_pdf(path: Path, extract_tables: bool = True, ocr: Optional[OcrOptions] = None) -> LoadedDocument:
    import pymupdf

    from techrag.ingest import ocr as reader
    from techrag.ingest import ocrpool, pagekind

    getattr(pymupdf, "no_recommend_layout", lambda: None)()  # silence a stdout advert in newer versions
    doc = pymupdf.open(str(path))
    if doc.needs_pass:
        from techrag.ingest.quality import PasswordProtected

        raise PasswordProtected("the PDF is protected by a password")
    blocks: list[Block] = []
    warnings: list[str] = []
    empty_pages = 0
    page_stats: dict[int, PageStats] = {}
    geoms: dict[int, PageGeom] = {}
    before: Optional[PdfTable] = None       # the table the previous page ends with
    needs = pagekind.look_all(doc)
    scanned = [n for n, x in needs.items() if x.kind == "scan"]
    read_by_ocr: list[int] = []
    garbled, foreign, pictured = [], [n for n, x in needs.items() if x.kind == "foreign"], []
    read: dict = {}
    if ocr is not None and reader.available():
        jobs = [(n, None) for n, x in needs.items() if x.kind in ("scan", "garbled")] + [(n, r) for n, x in needs.items() for r in x.pictures]
        if jobs:
            read = ocrpool.read_pages(path, jobs, ocr.sha, ocr.cache_dir, ocr.on_page, ocr.check)
    for index, original in enumerate(doc):
        page_no = index + 1
        page, by_ocr = original, None
        kind, got = needs[page_no].kind if page_no in needs else "", read.get((page_no, None))
        if isinstance(got, Exception):
            warnings.append(f"p.{page_no}: OCR failed ({got.__class__.__name__})")
        elif got is not None and reader.is_text(got["words"]) and (kind == "scan" or reader.better(got["words"], original.get_text("words"))):
            by_ocr, page = reader.text_page(got)        # the page as read: an ordinary page, upright and level
            read_by_ocr.append(page_no)
        lost = kind == "garbled" and by_ocr is None and pagekind.nonsense(original.get_text("words"))
        if lost:
            garbled.append(page_no)
        try:
            sup_lines = superscript_lines(page)
        except Exception:
            sup_lines = []
        marks = [m for ln in sup_lines for m in ln.marks]
        try:
            geoms[page_no] = PageGeom.from_page(page, page_no, sup_lines)
            if by_ocr is not None:
                g = geoms[page_no]
                g.ocr, g.label, g.matrix = True, original.get_label() or "", tuple(got["back"])
                g.width, g.height = float(original.rect.width), float(original.rect.height)
            elif kind == "foreign":
                geoms[page_no].ocr = True
        except Exception as exc:  # geometry is for highlighting/grounding only; never fail the document
            warnings.append(f"p.{page_no}: word positions unavailable ({exc.__class__.__name__})")
        # A turned page (/Rotate, common for wide tables): words and text blocks are measured on the page as stored,
        # tables on the page as shown. Blocks and tables are compared where the words are, and ordered as shown.
        turn = page.rotation_matrix if page.rotation else None
        back = page.derotation_matrix if page.rotation else None
        tables = []
        carried, before = before, None
        stats = page_stats[page_no] = PageStats(drawings=_drawing_count(page))
        try:
            stats.images = len(original.get_images())
        except Exception:
            pass
        # Table detection looks for ruling lines; pages without vector drawings cannot have such tables,
        # and skipping them makes ingestion of long text-only chapters much faster.
        ruled, words, loose = [], page.get_text("words") if extract_tables else [], []
        if extract_tables and stats.drawings >= 4:
            try:
                found = page.find_tables()
                ruled = [t for t in (_read_table(t, marks, page_no, back, words) for t in found.tables) if t]
                lowest = max(found.tables, key=lambda t: t.bbox[3], default=None)
                if ruled and not page.rotation:
                    ruled.sort(key=lambda t: t.bbox[1])
                    height = page.rect.height
                    if carried and _starts_page(ruled[0], words, height):
                        ruled[0] = _continued(ruled[0], carried) or ruled[0]
                    before = ruled[-1] if _ends_page(ruled[-1], words, height) else None
                if lowest is not None and len(lowest.rows) == 1 and not page.rotation:      # the header alone at the foot of a page
                    alone = _read_table(lowest, marks, page_no, back, words, lone_header=True)
                    before = alone if alone and _ends_page(alone, words, page.rect.height) else before
            except Exception as exc:  # table detection is best-effort
                warnings.append(f"p.{page_no}: table extraction failed ({exc.__class__.__name__})")
        stats.pdf_tables = len(ruled)
        if extract_tables and not page.rotation and not lost:
            try:
                ruled, loose = _with_unruled(ruled, words, marks, page_no)
            except Exception as exc:
                warnings.append(f"p.{page_no}: tables without lines not read ({exc.__class__.__name__})")
        tables = [(t.bbox, t.markdown) for t in [*ruled, *(t for t, _ in loose)]]
        in_loose = {i for _, used in loose for i in used}
        if page_no in geoms:
            geoms[page_no].tables = [t.grid for t in [*ruled, *(t for t, _ in loose)] if t.grid and _placed(t.grid, geoms[page_no])]

        items: list[tuple[float, Block]] = []
        for b in _in_reading_order(page.get_text("blocks", sort=True), turn):
            x0, y0, x1, y1, text, _no, btype = b[:7]
            if btype != 0 or not text.strip() or lost:
                continue
            if any(_overlap_ratio((x0, y0, x1, y1), t.bbox) > 0.5 for t in ruled):
                continue
            if in_loose:                        # what is in a table without lines leaves the text word by word: nothing else goes with it
                text = _without(text, _no, words, in_loose)
                if not text.strip():
                    continue
            if sup_lines:
                text = _mark_text(text, (x0, y0, x1, y1), sup_lines)
            items.append((_turned((x0, y0, x1, y1), turn)[1], Block(page_no, text, bbox=(x0, y0, x1, y1))))
        # Insert each table before the first text block that starts below it (reading order).
        for bbox, md in tables:
            top = _turned(bbox, turn)[1]
            pos = next((i for i, (y, _) in enumerate(items) if y > top), len(items))
            items.insert(pos, (top, Block(page_no, md, TABLE_KIND, bbox=tuple(bbox))))

        for clip in needs[page_no].pictures if page_no in needs else ():
            got = read.get((page_no, clip))
            try:
                found_text = _picture_blocks(got, original, page_no, geoms.get(page_no)) if isinstance(got, dict) else []
            except Exception as exc:
                warnings.append(f"p.{page_no}: a picture on the page could not be read ({exc.__class__.__name__})")
                found_text = []
            if found_text:
                pictured.append(page_no)
                pos = next((i for i, (y, _) in enumerate(items) if y > clip[1]), len(items))
                items[pos:pos] = [(clip[1], b) for b in found_text]

        if not items or sum(len(b.text) for _, b in items) < 20:
            if stats.images:
                empty_pages += 1
        blocks.extend(b for _, b in items)
        if by_ocr is not None:
            by_ocr.close()

    unread = [n for n in scanned if n not in read_by_ocr]
    if read_by_ocr:
        warnings.append(f"{len(read_by_ocr)} scanned page(s) read by OCR: a digit may be misread, check values on the page")
    if unread and ocr is not None and reader.available():
        warnings.append(f"{len(unread)} page(s) are pictures on which OCR found no text")
    if garbled:
        warnings.append(f"{len(garbled)} page(s) have a text layer of unreadable characters (p. {', '.join(map(str, garbled[:20]))}); export the PDF again, or allow OCR")
    if _cut_off(path):
        warnings.append("the file ends in the middle (an unfinished download or copy?): pages may be missing")
    elif empty_pages and not (unread and ocr is not None and reader.available()):
        warnings.append(
            f"{empty_pages} page(s) contain images but no extractable text - the PDF may be scanned; "
            f"run OCR first (e.g. 'ocrmypdf in.pdf out.pdf')."
        )

    toc = []
    try:
        for entry in doc.get_toc(simple=True):
            level, title, page = int(entry[0]), str(entry[1]).strip(), int(entry[2])
            if title and page >= 1:
                toc.append((level, title, page))
    except Exception:
        pass

    meta = {k: v for k, v in (doc.metadata or {}).items() if v}
    n_pages = doc.page_count
    doc.close()
    return LoadedDocument(path, title_from_path(path), blocks, n_pages, toc, meta, warnings, page_stats, geoms,
                          ocr_pages=read_by_ocr, unread_pages=unread, foreign_pages=foreign, garbled_pages=garbled,
                          picture_pages=sorted(set(pictured)))


def _cut_off(path: Path) -> bool:
    """A PDF ends with "%%EOF"; one that does not was not copied or downloaded to its end."""
    try:
        with open(path, "rb") as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - 4096))
            return b"%%EOF" not in fh.read()
    except OSError:
        return False


# --------------------------------------------------------------------- text / md

_MD_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


def _paragraph_blocks(text: str, page: int = 1) -> list[Block]:
    out = []
    for para in re.split(r"\n\s*\n", text):
        if para.strip():
            out.append(Block(page, para.strip("\n")))
    return out


def read_text_file(path: Path) -> str:
    """UTF-8 (a byte-order mark is dropped - it would hide the first Markdown heading), else Windows-1254 (Turkish
    ANSI files saved by older editors), else UTF-8 with replacement characters."""
    data = path.read_bytes()
    for enc in ("utf-8-sig", "cp1254"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def load_text(path: Path) -> LoadedDocument:
    return _text_document(path, read_text_file(path))


def _text_document(path: Path, raw: str) -> LoadedDocument:
    # Form feeds mark page breaks in text exports of standards.
    pages = raw.split("\f")
    blocks: list[Block] = []
    for i, page_text in enumerate(pages):
        for b in _paragraph_blocks(page_text, i + 1):
            # Markdown headings must stand alone so the structure pass can see them.
            buf: list[str] = []
            for line in b.text.split("\n"):
                if _MD_HEADING.match(line):
                    if buf:
                        blocks.append(Block(b.page, "\n".join(buf)))
                        buf = []
                    blocks.append(Block(b.page, line.strip()))
                else:
                    buf.append(line)
            if buf:
                blocks.append(Block(b.page, "\n".join(buf)))
    return LoadedDocument(path, title_from_path(path), blocks, len(pages))


# -------------------------------------------------------------------------- HTML

class _HTMLText(HTMLParser):
    BLOCK_TAGS = {"p", "div", "br", "li", "tr", "table", "section", "article", "pre",
                  "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.parts.append("\n\n" + "#" * int(tag[1]) + " ")
        elif tag in self.BLOCK_TAGS:
            self.parts.append("\n\n" if tag != "br" else "\n")
        elif tag in ("td", "th"):
            self.parts.append(" | ")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip = max(0, self._skip - 1)
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.parts.append("\n\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def load_html(path: Path) -> LoadedDocument:
    parser = _HTMLText()
    parser.feed(read_text_file(path))
    text = html.unescape("".join(parser.parts))
    text = re.sub(r"[ \t]+", " ", text)
    return _text_document(path, text)


# -------------------------------------------------------------------------- DOCX

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _as_shown(body) -> None:
    """The document as Word shows it with every change accepted, in memory only: python-docx passes over text that
    stands in a content control or was inserted with "Track changes" - "the limit is 3.3 V" lost its 3.3 V."""
    for el in list(body.iter(_W + "del", _W + "moveFrom")):
        if el.getparent() is not None:
            el.getparent().remove(el)
    for el in list(body.iter(_W + "sdt", _W + "ins", _W + "moveTo", _W + "customXml", _W + "smartTag")):
        content = el.find(_W + "sdtContent") if el.tag == _W + "sdt" else el
        parent = el.getparent()
        at = parent.index(el)
        for k, child in enumerate(list(content) if content is not None else []):
            parent.insert(at + k, child)
        parent.remove(el)


def _word_text(para) -> str:
    """A paragraph's text with its raised marks set apart."""
    from docx.text.hyperlink import Hyperlink

    runs = [r for x in para.iter_inner_content() for r in (x.runs if isinstance(x, Hyperlink) else [x])]
    if not any(r.font.superscript for r in runs):
        return para.text.strip()
    out = ""
    for k, r in enumerate(runs):
        out += raised_text(out, r.text, runs[k + 1].text if k + 1 < len(runs) else "") if r.font.superscript else r.text
    return out.strip()


def _text_boxes(element) -> list:
    """The text boxes that hang on a paragraph or a table, each once: Word writes a box twice, the second time for older versions
    (mc:Fallback). A box within a box comes with the outer one."""
    out = []
    for box in element.iter(_W + "txbxContent"):
        above = []
        for a in box.iterancestors():
            if a is element:
                break
            above.append(a.tag)
        if _W + "txbxContent" not in above and not any(x.endswith("}Fallback") for x in above):
            out.append(box)
    return out


def load_docx(path: Path) -> LoadedDocument:
    try:
        import docx  # python-docx
        from docx.table import Table
        from docx.text.paragraph import Paragraph
    except ImportError as exc:
        raise RuntimeError("python-docx is required for .docx sources (pip install python-docx)") from exc
    d = docx.Document(str(path))
    blocks: list[Block] = []
    toc: list[tuple[int, str, int]] = []
    warnings: list[str] = []
    _as_shown(d.element.body)
    equations = sum(1 for _ in d.element.body.iter("{http://schemas.openxmlformats.org/officeDocument/2006/math}oMath"))
    if equations:
        warnings.append(f"{equations} equation(s) are not read; the text around them is")

    def read(parent, in_box: bool) -> None:
        for child in parent.iterchildren():
            tag = child.tag.rsplit("}", 1)[-1]
            if tag == "p":
                para = Paragraph(child, d)
                text = _word_text(para)
                style = (para.style.name or "").lower() if para.style is not None else ""
                m = re.match(r"heading\s*(\d)", style)
                if text and not re.match(r"toc\s*\d|table of figures", style):         # (not Word's own table of contents)
                    if m and not in_box:
                        toc.append((int(m.group(1)), text, 1))
                        # The style says it is a heading: mark it like Markdown, so sections are assigned from the real
                        # headings and never from a body line that merely starts with a heading's words.
                        text = "#" * max(1, min(int(m.group(1)), 6)) + " " + text
                    blocks.append(Block(1, text))
            elif tag == "tbl":
                rows = [[_cell(" ".join(_word_text(p) for p in c.paragraphs)) for c in row.cells] for row in Table(child, d).rows]
                rows = [r for r in rows if any(r)]
                if len(rows) >= 2:
                    width = max(len(r) for r in rows)
                    rows = [r + [""] * (width - len(r)) for r in rows]
                    blocks.append(Block(1, _markdown("", rows[0], rows[1:]), TABLE_KIND))
                elif in_box and rows:
                    blocks.append(Block(1, " ".join(x for x in rows[0] if x)))
            else:
                continue
            for box in _text_boxes(child):          # after what it hangs on
                read(box, True)
    read(d.element.body, False)
    return LoadedDocument(path, title_from_path(path), blocks, 1, toc, warnings=warnings)


def load_excel(path: Path) -> LoadedDocument:
    """A workbook (techrag.ingest.excel): a sheet is a page and a section."""
    from techrag.ingest import excel

    blocks, outline, sheets, warnings = excel.read(path)
    return LoadedDocument(path, title_from_path(path), [Block(n, text, TABLE_KIND if kind == "table" else TEXT_KIND) for n, kind, text in blocks],
                          sheets, outline, warnings=warnings)


def load_slides(path: Path) -> LoadedDocument:
    """A presentation (techrag.ingest.slides): a slide is a page and a section."""
    from techrag.ingest import slides

    blocks, outline, n, warnings = slides.read(path)
    return LoadedDocument(path, title_from_path(path), [Block(k, text, TABLE_KIND if kind == "table" else TEXT_KIND) for k, kind, text in blocks],
                          n, outline, warnings=warnings)
