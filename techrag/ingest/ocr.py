"""Text of scanned pages: a page that is only a picture gets a text layer of its own (offline OCR).

Many older standards (MIL-STD, ARINC) exist only as scans. Without text such a document was indexed with nothing in it, and
every question about it ended in "not found". PyMuPDF carries the Tesseract engine; the language data is shipped with the
application (techrag/resources/tessdata).

A ruled table is read badly as a picture: the lines run through the letters. So the lines are found first, wiped from the
picture before it is read, and drawn back as real lines on the result. The page that comes out has words at their places and
ruling lines like any PDF page, and goes through the same reading as every other one: tables with cells, evidence marked on
the page, values checked in their row and column. The original file is never changed, and its own picture is what is shown.

What was read this way can be wrong in a digit (8 for 3, 1 for l), so pages are marked as OCR and everything that rests on
them says so. Results are cached by the document's content: reading a page takes seconds, and is done once.
"""

from __future__ import annotations

import base64
import json
import logging
import re
import time
import zlib
from pathlib import Path
from typing import Optional

import numpy as np

from techrag.config import resource_path, write_text_atomic

log = logging.getLogger("techrag.ocr")

OCR_VERSION = 2         # raised when pages are read differently: cached pages are read again
DPI = 300
LANGUAGE = "eng"
UNREADABLE = "[?]"      # in place of a number that was read differently every time
SHEET_SCALE = 1.5       # cells are read enlarged: a decimal point is a few pixels wide
MIN_WORDS = 3           # fewer: the picture is no page of text
_LINE_H, _LINE_V = 0.45, 0.32       # inches: longer dark strokes are ruling lines, not letters


def tessdata() -> Optional[Path]:
    """The folder with the language data, or None when it is not installed (OCR is then not available)."""
    d = resource_path("resources", "tessdata")
    return d if (d / f"{LANGUAGE}.traineddata").is_file() else None


def available() -> bool:
    return tessdata() is not None


def is_scanned(page) -> bool:
    """A page without text whose content is a picture (not an empty page, not a small logo)."""
    if len(page.get_text("words")) >= MIN_WORDS:
        return False
    area = abs(page.rect.width * page.rect.height) or 1.0
    covered = 0.0
    for info in page.get_image_info():
        x0, y0, x1, y1 = info["bbox"]
        covered = max(covered, max(0.0, x1 - x0) * max(0.0, y1 - y0))
    return covered >= 0.3 * area


# ---------------------------------------------------------------------------------------------- ruling lines

def _threshold(a: np.ndarray) -> float:
    """Otsu's threshold: the grey that divides ink from paper best."""
    hist = np.bincount(a.ravel(), minlength=256).astype(float)
    total, levels = hist.sum(), np.arange(256)
    w0 = np.cumsum(hist)
    w1 = total - w0
    m0 = np.cumsum(hist * levels)
    with np.errstate(divide="ignore", invalid="ignore"):
        between = w0 * w1 * (m0 / w0 - (m0[-1] - m0) / w1) ** 2
    return float(np.nanargmax(between)) if np.isfinite(between).any() else 127.0


_FREE = 6           # pixels: how close to a line the paper must show on both sides (the letters of small print are taller)
_CLIP = 12          # grey levels: a pixel is no "darker" than this, so that a few black letters do not weigh like a line


def _long_runs(depth: np.ndarray, length: int, share: float = 0.75) -> np.ndarray:
    """Pixels of horizontal strokes at least ``length`` long. ``depth``: how much darker than the paper each pixel is, cut at
    +-_CLIP. Over a long window noise adds up to nothing, a line of text (at most half ink) to half - and a ruling line, a
    faint one too, to nearly all of it."""
    h, w = depth.shape
    if w <= length:
        return np.zeros((h, w), bool)
    cs = np.zeros((h, w + 1), np.int32)
    np.cumsum(depth, axis=1, out=cs[:, 1:])
    full = (cs[:, length:] - cs[:, :-length]) >= share * length * _CLIP
    marks = np.zeros((h, w + 1), np.int32)
    marks[:, :full.shape[1]] += full
    marks[:, length:length + full.shape[1]] -= full
    out = np.cumsum(marks, axis=1)[:, :w] > 0
    # the window reaches past the ends of a stroke: keep only where its near surroundings are dark, too
    near = max(9, length // 8)
    pad = np.zeros((h, w + 2 * near + 1), np.int32)
    pad[:, near + 1:near + 1 + w] = cs[:, 1:]
    pad[:, near + 1 + w:] = cs[:, -1:]
    local = pad[:, 2 * near:2 * near + w] - pad[:, :w]
    return out & (local >= 0.5 * 2 * near * _CLIP)


def _solid(part: np.ndarray) -> bool:
    """A ruling line has no gaps. The feet of a row of small numbers ("122.1   129.4") weigh like one over their whole width,
    but between them there is paper."""
    k = 21                          # pixels: the space between two numbers is wider, a worn spot of a line is not
    if part.shape[1] <= 2 * k:
        return True
    cs = np.cumsum(np.pad(part, ((0, 0), (1, 0))), axis=1)
    return bool(((cs[:, k:] - cs[:, :-k]).max(axis=0) < 0.4 * k * _CLIP).mean() <= 0.015)


def _under_letters(depth: np.ndarray, y0: int, y1: int, x0: int, x1: int) -> bool:
    """Whether a thin stroke is a slice through letters: over a part of it there is ink right above or below. Over a ruling
    line there is next to none - or, where only one of its rows was found, over all of it: the line itself."""
    if y1 - y0 > 3:
        return False
    for a, b in ((y0 - 4, y0 - 1), (y1 + 2, y1 + 5)):
        rows = depth[max(0, a):max(0, b), x0:x1]
        if len(rows) and 0.24 < (np.convolve(rows.mean(axis=0), np.ones(5) / 5, "same") > 0.5 * _CLIP).mean() < 0.8:
            return True
    return False


def _strokes(mask: np.ndarray, depth: np.ndarray, length: float) -> list[tuple[int, int, int, int]]:
    """(first row, last row, x0, x1) of the ruling lines in a mask of horizontal strokes. The runs of neighbouring rows are
    one stroke. A line stands free: there is paper close above it and close below it - next to a row of pixels through a
    dense line of text there are the letters."""
    open_: list[list[int]] = []
    done: list[list[int]] = []
    for y in np.flatnonzero(mask.any(axis=1)).tolist():
        row = np.flatnonzero(np.diff(np.concatenate(([0], mask[y].astype(np.int8), [0])))).tolist()
        for x0, x1 in zip(row[::2], row[1::2]):
            hit = next((s for s in open_ if s[1] >= y - 3 and s[2] - 6 <= x1 and x0 <= s[3] + 6), None)
            if hit is not None:
                hit[1], hit[2], hit[3] = y, min(hit[2], x0), max(hit[3], x1)
            elif x1 - x0 > 8:
                open_.append([y, y, x0, x1])
        done += [s for s in open_ if s[1] < y - 3]
        open_ = [s for s in open_ if s[1] >= y - 3]
    out = []
    for y0, y1, x0, x1 in done + open_:
        if x1 - x0 < length:
            continue
        above = depth[max(0, y0 - _FREE):y0, x0:x1].mean(axis=1)
        below = depth[y1 + 1:y1 + 1 + _FREE, x0:x1].mean(axis=1)
        if (not len(above) or above.min() < 0.2 * _CLIP) and (not len(below) or below.min() < 0.2 * _CLIP) \
                and _solid(depth[y0:y1 + 1, x0:x1]) and not _under_letters(depth, y0, y1, x0, x1):
            out.append((y0, y1, x0, x1))
    return out


def _lines(gray: np.ndarray, dpi: int) -> tuple[list[tuple[float, float, float, float]], np.ndarray]:
    """The ruling lines of a page picture as (x0, y0, x1, y1), and the picture without them."""
    ink = gray <= min(200.0, _threshold(gray))
    if ink.mean() > 0.4:            # a dark photograph
        return [], gray
    paper = float(np.median(gray[~ink][::97])) if (~ink).any() else 255.0
    depth = np.clip(paper - gray.astype(np.int16), -_CLIP, _CLIP).astype(np.int32)
    out: list[tuple[float, float, float, float]] = []
    clean = gray.copy()
    for turned, inches in ((False, _LINE_H), (True, _LINE_V)):
        d, picture = (depth.T, clean.T) if turned else (depth, clean)       # (a view: what is wiped in it is wiped in clean)
        mask = _long_runs(d, int(inches * dpi))
        for y0, y1, x0, x1 in _strokes(mask, d, 0.9 * inches * dpi):
            y = (y0 + y1) / 2
            out.append((y, x0, y, x1) if turned else (x0, y, x1, y))
            top = max(0, y0 - 2)
            part = mask[top:y1 + 3, x0:x1]
            wide = part.copy()
            for k in (1, 2):
                wide[k:] |= part[:-k]
                wide[:-k] |= part[k:]
            picture[top:y1 + 3, x0:x1][wide] = int(paper)
    return out, clean


# ------------------------------------------------------------------------------------------------- reading

def _words(gray: np.ndarray, dpi: int) -> list[list]:
    """[x0, y0, x1, y1, text] in pixels of what the engine reads in a picture."""
    import pymupdf

    h, w = gray.shape
    # (the engine reads nothing from a grey picture handed over as one channel)
    pix = pymupdf.Pixmap(pymupdf.csRGB, w, h, np.repeat(gray[:, :, None], 3, axis=2).tobytes(), False)
    pix.set_dpi(dpi, dpi)
    with pymupdf.open("pdf", pix.pdfocr_tobytes(language=LANGUAGE, tessdata=str(tessdata()))) as doc:
        page = doc[0]
        k, m = w / page.rect.width, h / page.rect.height
        return [[x[0] * k, x[1] * m, x[2] * k, x[3] * m, _letters(x[4])] for x in page.get_text("words")
                if x[4].strip(" |_~`'\u2014-") or x[4] in ("-", "\u2014")]


_GAP = 46           # pixels between two pieces on the sheet they are read from
_SHEET = 9000       # enlarged pixels: the engine takes no picture taller than 32767


def _read_pieces(gray: np.ndarray, boxes: list[tuple[int, int, int, int]], paper: int, scale: float) -> list[list[list]]:
    """The words of each piece of the picture, each read on its own: laid out one below the other on a sheet, larger than
    printed; the words are put back where they came from."""
    import pymupdf

    out: list[list[list]] = [[] for _ in boxes]
    parts = []
    for i, (x0, y0, x1, y1) in enumerate(boxes):
        x0, y0 = max(0, x0), max(0, y0)
        part = gray[y0:y1, x0:x1]
        if part.size and (part < paper - 60).sum() >= 6:
            parts.append((i, x0, y0, part))
    while parts:
        sheet_parts, height = [], _GAP
        while parts and (not sheet_parts or (height + parts[0][3].shape[0] + _GAP) * scale <= _SHEET):
            sheet_parts.append(parts.pop(0))
            height += sheet_parts[-1][3].shape[0] + _GAP
        width = max(p.shape[1] for *_, p in sheet_parts) + 2 * _GAP
        sheet = np.full((height, width), paper, np.uint8)
        places, y = [], _GAP
        for i, x0, y0, part in sheet_parts:
            sheet[y:y + part.shape[0], _GAP:_GAP + part.shape[1]] = part
            places.append((y - _GAP / 2, y + part.shape[0] + _GAP / 2, x0 - _GAP, y0 - y, i))
            y += part.shape[0] + _GAP
        big = pymupdf.Pixmap(pymupdf.Pixmap(pymupdf.csGRAY, width, height, sheet.tobytes(), False), int(width * scale), int(height * scale), None)
        arr = np.ascontiguousarray(np.frombuffer(big.samples, np.uint8).reshape(big.h, big.stride)[:, :big.w])
        for x0, y0, x1, y1, text in _words(arr, int(DPI * scale)):
            x0, y0, x1, y1 = x0 / scale, y0 / scale, x1 / scale, y1 / scale
            hit = next((p for p in places if p[0] <= (y0 + y1) / 2 < p[1]), None)
            if hit is not None:
                out[hit[4]].append([x0 + hit[2], y0 + hit[3], x1 + hit[2], y1 + hit[3], text])
    return out


def _digits(text: str) -> str:
    """What of a word must be read alike: its characters without the marks around it."""
    return text.strip(" .,;:()[]'\"|_").replace("\u2014", "-").replace("\u2013", "-")


def _letters(text: str) -> str:
    """The slim t of a timing symbol is often read as a brace: "{RCD" is tRCD (standards print no braces)."""
    return "t" + text[1:] if len(text) > 1 and text[0] == "{" and text[1].isupper() and "}" not in text else text


def _blobs(mask: np.ndarray) -> list[tuple[int, int, int, int, int]]:
    """(x0, y0, x1, y1, pixels) of the connected dark spots of a small picture."""
    h, w = mask.shape
    left = mask.copy()
    out = []
    for y, x in zip(*np.nonzero(mask)):
        if not left[y, x]:
            continue
        left[y, x] = False
        todo, ys, xs = [(y, x)], [y], [x]
        while todo:
            a, b = todo.pop()
            for c in range(max(0, a - 1), min(h, a + 2)):
                for d in range(max(0, b - 1), min(w, b + 2)):
                    if left[c, d]:
                        left[c, d] = False
                        todo.append((c, d))
                        ys.append(c)
                        xs.append(d)
        out.append((min(xs), min(ys), max(xs), max(ys), len(xs)))
    return out


def _has_point(gray: np.ndarray, word: list, paper: int) -> bool:
    """Whether a small dot stands at the foot of a word, between its letters: the decimal point the reading must have."""
    y, x = max(0, int(word[1]) - 3), max(0, int(word[0]) - 3)
    ink = paper - gray[y:int(word[3]) + 8, x:int(word[2]) + 4].astype(float)
    if ink.size == 0 or ink.shape[1] > 900:
        return False
    spots = _blobs(ink > 0.35 * np.percentile(ink, 97))
    big = [b for b in spots if b[3] - b[1] > 0.45 * ink.shape[0]]
    if len(big) < 2:
        return False
    foot = float(np.median([b[3] for b in big]))
    size = foot - float(np.median([b[1] for b in big])) + 1
    first, last = min(b[0] for b in big), max(b[2] for b in big)
    return any(b[2] - b[0] < 0.32 * size and b[3] - b[1] < 0.32 * size and b[4] >= max(2.0, 0.006 * size * size)
               and b[1] > foot - 0.33 * size and b[3] <= foot + 0.12 * size and first < b[0] and b[2] < last for b in spots)


def _confirm(gray: np.ndarray, words: list[list], paper: int, before: np.ndarray) -> int:
    """Every word with a digit is read a second time on its own, larger; where the two readings differ a third one
    decides, and a number no two readings agree on is not guessed: it becomes UNREADABLE. So does one whose decimal point is
    seen but not read, and one that reads differently in the picture ``before`` the ruling lines were taken out of it (a
    line went through it, or something was taken for a line). Returns how many did."""
    numbers = [w for w in words if any(ch.isdigit() for ch in w[4])]
    todo = numbers
    for scale in (2.0, 1.3):
        if not todo:
            break
        boxes = [(int(w[0]) - 7, int(w[1]) - 5, int(w[2]) + 8, int(w[3]) + 6) for w in todo]
        left = []
        for w, got in zip(todo, _read_pieces(gray, boxes, paper, scale)):
            seen = w[5] if len(w) > 5 else [_digits(w[4])]
            now = _digits(" ".join(x[4] for x in sorted(got, key=lambda x: x[0])))
            if now in seen:
                if now != _digits(w[4]):
                    w[4] = now
                del w[5:]
            else:
                w[5:] = [seen + [now]]
                left.append(w)
        todo = left
    lost = list(todo)
    good = [w for w in numbers if not any(w is x for x in lost)]
    lost += [w for w in good if sum(ch.isdigit() for ch in w[4]) > 1 and not re.search(r"\d\D+\d", w[4])
             and (_has_point(gray, w, paper) or _has_point(before, w, paper))]
    lost += [w for w in good if re.search(r"\d\d:\d", w[4])]          # "332:1": a speck over the point; 332 alone would be a value
    cut = [w for w in good if (gray[int(w[1]) + 1:int(w[3]) - 1, int(w[0]):int(w[2])] != before[int(w[1]) + 1:int(w[3]) - 1, int(w[0]):int(w[2])]).any()]
    if cut:
        boxes = [(int(w[0]) - 7, int(w[1]) - 5, int(w[2]) + 8, int(w[3]) + 6) for w in cut]
        for w, got in zip(cut, _read_pieces(before, boxes, paper, 2.0)):
            if _digits(" ".join(x[4] for x in sorted(got, key=lambda x: x[0]))) != _digits(w[4]):
                lost.append(w)
    for w in lost:
        w[4] = UNREADABLE
        del w[5:]
    return len(lost)


def _read(page) -> dict:
    """{words: [[x0, y0, x1, y1, text]], lines: [[x0, y0, x1, y1]]} in points of the page as it is shown."""
    import pymupdf

    pm = page.get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY, alpha=False)
    gray = np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.stride)[:, :pm.w]
    lines, clean = _lines(gray, DPI)
    words = _words(np.ascontiguousarray(clean), DPI)
    k = 72.0 / DPI
    if len(lines) >= 4 and words:       # tables: found with the words read so far, then read again cell by cell
        scale = [[v * k for v in w[:4]] + [w[4]] for w in words]
        doc, draft = text_page({"words": scale, "lines": [[v * k for v in ln] for ln in lines]}, page.rect.width, page.rect.height)
        paper = int(np.median(gray[::7, ::7]))
        for table in draft.find_tables().tables:
            boxes = [c for r in table.rows for c in r.cells if c]
            if len(boxes) < 4:
                continue
            pieces = [(int(round(c[0] / k)) + 3, int(round(c[1] / k)) + 3, int(round(c[2] / k)) - 3, int(round(c[3] / k)) - 3) for c in boxes]
            size = [(b[2] - b[0]) * (b[3] - b[1]) for b in pieces]
            again = []
            for i, part in enumerate(_read_pieces(clean, pieces, paper, SHEET_SCALE)):
                # on a crooked scan cells can lie over each other: a word belongs to the smallest one it is in
                inner = [b for j, b in enumerate(pieces) if (size[j], j) < (size[i], i)]
                again += [w for w in part if not any(b[0] <= (w[0] + w[2]) / 2 <= b[2] and b[1] <= (w[1] + w[3]) / 2 <= b[3] for b in inner)]
            x0, y0, x1, y1 = (v / k for v in table.bbox)
            outside = [w for w in words if not (x0 <= (w[0] + w[2]) / 2 <= x1 and y0 <= (w[1] + w[3]) / 2 <= y1)]
            if len(again) >= 0.7 * (len(words) - len(outside)):
                words = outside + again
        doc.close()
    if words:
        _confirm(clean, words, int(np.median(gray[::7, ::7])), gray)
    return {"words": [[round(v * k, 1) for v in w[:4]] + [w[4]] for w in words], "lines": [[round(v * k, 1) for v in ln] for ln in lines]}


_WRITING = re.compile(r"[A-Za-z][A-Za-z/_-]{2,}\d*|\d[\d.,/-]*[A-Za-z%]{0,3}|[A-Z]{2,}[\w-]*")


def is_text(words: list[list]) -> bool:
    """Whether what was read is writing, not the grain of a photograph: words of several letters or numbers, and mostly."""
    good = sum(bool(_WRITING.fullmatch(_digits(w[4]))) for w in words)
    return good >= MIN_WORDS and good >= 0.4 * len(words)


def _cache_file(cache_dir: Optional[Path], sha: str, page: int) -> Optional[Path]:
    return Path(cache_dir) / sha[:24] / f"p{page:05d}_ocr{OCR_VERSION}_{LANGUAGE}{DPI}.json" if cache_dir and sha else None


def read_page(page, page_no: int, sha: str = "", cache_dir: Optional[Path] = None) -> dict:
    cache = _cache_file(cache_dir, sha, page_no)
    if cache is not None:
        try:
            return json.loads(zlib.decompress(base64.b64decode(cache.read_text(encoding="ascii"))))
        except (OSError, ValueError, zlib.error):
            pass
    t = time.time()
    got = _read(page)
    log.info("page %d read by OCR in %.1f s: %d words, %d lines", page_no, time.time() - t, len(got["words"]), len(got["lines"]))
    if cache is not None:
        try:
            write_text_atomic(cache, base64.b64encode(zlib.compress(json.dumps(got).encode(), 6)).decode())
        except OSError:
            pass
    return got


def text_page(got: dict, width: float, height: float):
    """A PDF page with these words and lines (document, page): what the reader reads in place of the picture."""
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page(width=width, height=height)
    shape = page.new_shape()
    for x0, y0, x1, y1 in got["lines"]:
        shape.draw_line((x0, y0), (x1, y1))
        shape.finish(width=0.6)     # each a drawing of its own, as in any PDF (the reader counts them)
    if got["lines"]:
        shape.commit()
    font = pymupdf.Font("helv")
    writer = pymupdf.TextWriter(page.rect)
    for x0, y0, x1, y1, text in got["words"]:
        # as large as the word was printed; the box decides, so that columns and cells stay where they are
        size = max(3.0, min((y1 - y0) / 1.1, (x1 - x0) / max(font.text_length(text, 1.0), 0.1)))
        try:
            writer.append((x0, y1 - 0.22 * (y1 - y0)), text, font=font, fontsize=size)
        except Exception:       # a character the font does not have
            writer.append((x0, y1 - 0.22 * (y1 - y0)), text.encode("latin-1", "replace").decode("latin-1"), font=font, fontsize=size)
    writer.write_text(page)
    return doc, page
