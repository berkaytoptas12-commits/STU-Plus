"""An answer (or a whole conversation) as a Word or PDF file, for a design report: question, answer with its citations, how it
was checked, what was said beside it, and the sources - document, revision, section, page, the sentence it rests on and the
marked piece of the page.

Made on this computer from what the page shows; nothing is asked of a model again and nothing is added. A statement that is
not verified (read from a figure, flagged, from a scanned page) carries the same mark in the file as on the screen.
"""

from __future__ import annotations

import html
import io
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Iterable, Optional

from techrag import __version__

log = logging.getLogger("techrag.export")

MAX_IMAGES, MAX_QUOTES, QUOTE_CHARS = 10, 2, 320

TEXT = {
    "tr": {"question": "Soru", "answer": "Cevap", "check": "Doğrulama", "notes": "Notlar", "sources": "Kaynaklar", "page": "s.",
           "quote": "Dayanak", "made": "{app} {version} ile oluşturuldu · {date}", "model": "model: {model}", "rev": "rev.",
           "calc": "Hesap", "user": "Kullanıcı girdisi", "ocr": "taranmış sayfa: metin resimden okundu, değerleri sayfadan kontrol edin",
           "stopped": "Cevap durduruldu.", "error": "Cevap verilemedi.", "image": "{title}, s. {page}",
           "supported": "Cevaptaki {kept} ifadenin tamamı kaynaklarla doğrulandı.",
           "corrected": "Kalan {kept} ifade doğrulandı; doğrulanamayan {removed} ifade çıkarıldı.",
           "warning": "{flagged} ifade doğrulanamadı (⚠ ile işaretli): kesin bilgi değildir.",
           "figure": "{figure} ifade yalnızca şekilden okundu; metinle doğrulanmadı.",
           "not_found": "Bilgi yüklenen belgelerde bulunamadı.", "unverified": "Doğrulama tamamlanamadı.",
           "not_checked": "Doğrulama kapalıydı; ifadeler denetlenmedi.", "clarify": "Netleştirme soruldu.", "library": "Programın kendi kaydından (model kullanılmadı).",
           "remark": "Bu belge standardın yerini tutmaz; değerleri kullanmadan önce belirtilen sayfadan kontrol edin."},
    "en": {"question": "Question", "answer": "Answer", "check": "Verification", "notes": "Notes", "sources": "Sources", "page": "p.",
           "quote": "Rests on", "made": "Made with {app} {version} · {date}", "model": "model: {model}", "rev": "rev.",
           "calc": "Calculation", "user": "User input", "ocr": "scanned page: text read from the picture, check the values on the page",
           "stopped": "The answer was stopped.", "error": "No answer could be given.", "image": "{title}, p. {page}",
           "supported": "All {kept} statements of the answer were verified against the sources.",
           "corrected": "The remaining {kept} statements were verified; {removed} that could not be were removed.",
           "warning": "{flagged} statement(s) could not be verified (marked ⚠): not established facts.",
           "figure": "{figure} statement(s) were only read from a figure, not verified against text.",
           "not_found": "The information was not found in the loaded documents.", "unverified": "Verification could not be completed.",
           "not_checked": "Verification was off; the statements were not checked.", "clarify": "A clarifying question was asked.", "library": "From the program's own records (no model asked).",
           "remark": "This document does not replace the standard; check values on the page named before using them."}}


# ------------------------------------------------------------------------------------------- what is written

@dataclass
class Block:
    kind: str                       # heading | text | item | table | code | rule
    runs: list[tuple[str, str]] = field(default_factory=list)       # (style, text); style: "" b i code cite
    level: int = 0                  # heading level; depth of a list item
    number: int = 0                 # of an item of a numbered list; 0 = bullet
    rows: list[list[list[tuple[str, str]]]] = field(default_factory=list)


_INLINE = re.compile(r"`([^`]+)`|\*\*(.+?)\*\*|(?<![\w*])\*([^*\s][^*]*?)\*(?!\w)|(\[\d+(?:\s*[,–-]\s*\d+)*\])")
_ITEM = re.compile(r"^(\s*)(?:[-*•]|(\d+)[.)])\s+(.*)$")
_RULE = re.compile(r"^\s*([-*_])(?:\s*\1){2,}\s*$")
_SEP = re.compile(r"^\s*\|?\s*:?-{2,}")


def _runs(text: str) -> list[tuple[str, str]]:
    out, pos = [], 0
    for m in _INLINE.finditer(text):
        if m.start() > pos:
            out.append(("", text[pos:m.start()]))
        style = "code" if m.group(1) is not None else "b" if m.group(2) is not None else "i" if m.group(3) is not None else "cite"
        inner = next(g for g in m.groups() if g is not None)
        if style == "b":            # **350 ns [1]**: the citation inside stays one
            out += [("cite" if s == "cite" else "b", t) for s, t in _runs(inner)]
        else:
            out.append((style, inner))
        pos = m.end()
    if pos < len(text):
        out.append(("", text[pos:]))
    return out


def _table_cells(line: str) -> list[list[tuple[str, str]]]:
    line = re.sub(r"`[^`]*`", lambda m: m.group(0).replace("|", "\x01"), line.strip().strip("|"))
    return [_runs(c.strip().replace("\x01", "|")) for c in line.split("|")]


def blocks(markdown: str) -> list[Block]:
    """The answer's Markdown as the page renders it, as blocks a document can be written from."""
    out: list[Block] = []
    lines = (markdown or "").split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.lstrip().startswith("```"):
            j = next((k for k in range(i + 1, len(lines)) if lines[k].lstrip().startswith("```")), len(lines))
            out.append(Block("code", [("code", "\n".join(lines[i + 1:j]))]))
            i = j + 1
        elif not line.strip():
            i += 1
        elif line.lstrip().startswith("|"):
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                if not _SEP.match(lines[i]):
                    rows.append(_table_cells(lines[i]))
                i += 1
            width = max((len(r) for r in rows), default=0)
            out.append(Block("table", rows=[r + [[]] * (width - len(r)) for r in rows]))
        elif m := re.match(r"^(#{1,6})\s+(.*)$", line):
            out.append(Block("heading", _runs(m.group(2)), level=len(m.group(1))))
            i += 1
        elif _RULE.match(line):
            out.append(Block("rule"))
            i += 1
        elif m := _ITEM.match(line):
            depth = min(3, len(m.group(1).replace("\t", "    ")) // 2)
            text = m.group(3)
            i += 1
            while i < len(lines) and re.match(r"^\s{2,}\S", lines[i]) and not _ITEM.match(lines[i]):
                text += " " + lines[i].strip()
                i += 1
            out.append(Block("item", _runs(text), level=depth, number=int(m.group(2) or 0)))
        else:
            text = [line.strip()]
            i += 1
            while i < len(lines) and lines[i].strip() and not re.match(r"^\s*(```|\||#{1,6}\s)", lines[i]) and not _ITEM.match(lines[i]):
                text.append(lines[i].strip())
                i += 1
            out.append(Block("text", _runs(" ".join(text))))
    return out


@dataclass
class SourceNote:
    n: int
    title: str
    detail: str = ""
    quotes: list[str] = field(default_factory=list)
    images: list[tuple[bytes, str]] = field(default_factory=list)       # (PNG, caption)


@dataclass
class Turn:
    question: str
    answer: list[Block]
    check: str = ""
    notes: list[str] = field(default_factory=list)
    sources: list[SourceNote] = field(default_factory=list)


def _evidence(final: dict, n: int) -> list[dict]:
    return [rec for c in (final.get("verification") or {}).get("details") or [] if c.get("outcome") in ("kept", "flagged")
            for rec in c.get("evidence") or [] if rec.get("n") == n]


def _source(s: dict, final: dict, words: dict, picture: Optional[Callable], budget: list[int]) -> SourceNote:
    if s.get("kind") in ("calc", "user"):
        return SourceNote(s["n"], words[s["kind"]], " ".join(str(s.get("text") or "").split("\n")[:2])[:400])
    first, last = s.get("page_start") or 0, s.get("page_end") or 0
    printed = f" ({s['page_label']})" if s.get("page_label") and str(s["page_label"]) != str(first) else ""
    detail = [f"{words['rev']} {s['revision']}" if s.get("revision") else "", str(s.get("section") or ""),
              f"{words['page']} {first}{printed}" + (f"–{last}" if last and last != first else "") if first else "",
              words["ocr"] if (s.get("extra") or {}).get("ocr") else ""]
    note = SourceNote(s["n"], str(s.get("doc_title") or ""), " · ".join(x for x in detail if x))
    recs = _evidence(final, s["n"])
    for q in dict.fromkeys(" ".join(q.split()) for r in recs for q in r.get("quotes") or []):
        if len(note.quotes) < MAX_QUOTES and q:
            note.quotes.append(q if len(q) <= QUOTE_CHARS else q[:QUOTE_CHARS].rsplit(" ", 1)[0] + " …")
    if picture is not None:
        pages: dict[int, list] = {}
        for g in (g for r in recs for g in r.get("regions") or []):
            pages.setdefault(int(g.get("page") or 0), []).extend(g.get("rects") or [])
        for page, rects in pages.items():
            if budget[0] <= 0 or not rects:
                break
            png = picture(s, page, rects)
            if png:
                budget[0] -= 1
                note.images.append((png, words["image"].format(title=note.title, page=page)))
    return note


def turn_of(raw: dict, lang: str, picture: Optional[Callable] = None, budget: Optional[list[int]] = None) -> Turn:
    """One question and its answer as the page holds them ({q, final, cancelled, error})."""
    words = TEXT.get(lang, TEXT["en"])
    question = str(raw.get("asked") or raw.get("q") or "").strip()
    final = raw.get("final") if isinstance(raw.get("final"), dict) else None
    if final is None:
        return Turn(question, [Block("text", [("i", words["stopped" if raw.get("cancelled") else "error"])])])
    v = final.get("verification") or {}
    counts = {"kept": v.get("kept") or 0, "removed": len(v.get("removed") or []), "flagged": len(v.get("flagged") or []),
              "figure": v.get("figure") or 0}
    status = str(v.get("status") or "")
    cited = [s for s in final.get("sources") or [] if isinstance(s, dict) and s.get("cited") and s.get("n")]
    budget = budget if budget is not None else [MAX_IMAGES]
    return Turn(question, blocks(str(final.get("answer") or "")), words[status].format(**counts) if status in words else "",
                [x for x in str(final.get("notice") or "").split("\n") if x.strip()],
                [_source(s, final, words, picture, budget) for s in cited])


def piece(png: bytes, rects: Iterable[Iterable[float]]) -> bytes:
    """The part of a page picture around the marked places (fractions of the page), marked."""
    import numpy as np
    import pymupdf

    pix = pymupdf.Pixmap(png)
    if pix.alpha or pix.n != 3:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix if not pix.alpha else pymupdf.Pixmap(pix, 0))
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.stride)[:, :pix.w * 3].reshape(pix.h, pix.w, 3).copy()
    boxes = [(int(r[0] * pix.w) - 3, int(r[1] * pix.h) - 3, int(r[2] * pix.w) + 3, int(r[3] * pix.h) + 3) for r in map(list, rects)]
    boxes = [(max(0, x0), max(0, y0), min(pix.w - 1, x1), min(pix.h - 1, y1)) for x0, y0, x1, y1 in boxes]
    for x0, y0, x1, y1 in boxes:
        part = a[y0:y1, x0:x1].astype(np.uint16)
        a[y0:y1, x0:x1] = (part * np.array([255, 232, 150], np.uint16) // 255).astype(np.uint8)
        for yy in (y0, y0 + 1, y1 - 1, y1):
            a[min(max(yy, 0), pix.h - 1), x0:x1 + 1] = (214, 69, 28)
        for xx in (x0, x0 + 1, x1 - 1, x1):
            a[y0:y1 + 1, min(max(xx, 0), pix.w - 1)] = (214, 69, 28)
    margin = int(0.045 * pix.h)
    top, bottom = max(0, min(b[1] for b in boxes) - margin), min(pix.h, max(b[3] for b in boxes) + margin)
    crop = np.ascontiguousarray(a[top:bottom])
    return pymupdf.Pixmap(pymupdf.csRGB, crop.shape[1], crop.shape[0], crop.tobytes(), False).tobytes("png")


# ------------------------------------------------------------------------------------------------------ Word

def to_docx(title: str, turns: list[Turn], lang: str, made: str) -> bytes:
    import docx
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    words = TEXT.get(lang, TEXT["en"])
    d = docx.Document()
    for s in d.sections:
        s.left_margin = s.right_margin = Cm(2.2)
        s.top_margin = s.bottom_margin = Cm(2.0)
    base = d.styles["Normal"]
    base.font.name, base.font.size = "Calibri", Pt(10.5)
    base.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    grey, blue = RGBColor(0x5F, 0x63, 0x68), RGBColor(0x1A, 0x5F, 0xB4)

    def write(p, runs, bold=False, size=None):
        for style, text in runs:
            r = p.add_run(_clean(text))
            r.bold = bold or style == "b"
            r.italic = style == "i"
            if style == "code":
                r.font.name = "Consolas"
            if style == "cite":
                r.font.color.rgb, r.bold = blue, False
            if size:
                r.font.size = Pt(size)

    def small(text, italic=False, after=2):
        p = d.add_paragraph()
        r = p.add_run(_clean(text))
        r.font.size, r.font.color.rgb, r.italic = Pt(9), grey, italic
        p.paragraph_format.space_after = Pt(after)
        return p

    d.core_properties.title, d.core_properties.author, d.core_properties.comments = _clean(title)[:250], "", made
    d.add_heading(_clean(title), 0)
    small(made)
    small(words["remark"], italic=True, after=8)
    for k, t in enumerate(turns):
        if len(turns) > 1:
            d.add_heading(f"{k + 1}. {_clean(t.question)}", 1)
        else:
            d.add_heading(words["question"], 2)
            d.add_paragraph(_clean(t.question))
            d.add_heading(words["answer"], 2)
        for b in t.answer:
            if b.kind == "heading":
                write(d.add_heading("", min(4, max(3, b.level))), b.runs, bold=True)
            elif b.kind == "text":
                write(d.add_paragraph(), b.runs)
            elif b.kind == "item":
                p = d.add_paragraph()
                p.paragraph_format.left_indent, p.paragraph_format.first_line_indent = Cm(0.7 * (b.level + 1)), Cm(-0.5)
                p.paragraph_format.space_after = Pt(2)
                write(p, [("", f"{b.number}. " if b.number else "•  "), *b.runs])
            elif b.kind == "table" and b.rows:
                table = d.add_table(rows=0, cols=len(b.rows[0]))
                table.style = "Table Grid"
                for i, row in enumerate(b.rows):
                    for cell, runs in zip(table.add_row().cells, row):
                        write(cell.paragraphs[0], runs, bold=i == 0, size=9.5)
                        cell.paragraphs[0].paragraph_format.space_after = Pt(1)
                d.add_paragraph().paragraph_format.space_after = Pt(4)
            elif b.kind == "code":
                write(d.add_paragraph(), b.runs)
        if t.check:
            small(f"{words['check']}: {t.check}", after=2)
        for n in t.notes:
            small(f"{words['notes']}: {n}", after=2)
        if t.sources:
            d.add_heading(words["sources"], 3)
        for s in t.sources:
            p = d.add_paragraph()
            write(p, [("cite", f"[{s.n}] "), ("b", s.title), ("", f" — {s.detail}" if s.detail else "")])
            p.paragraph_format.space_after = Pt(1)
            for q in s.quotes:
                small(f"{words['quote']}: “{q}”", after=1).paragraph_format.left_indent = Cm(0.7)
            for png, caption in s.images:
                d.add_picture(io.BytesIO(png), width=Cm(15.5))
                small(caption, italic=True, after=6)
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


def _clean(text: str) -> str:
    """Characters XML cannot hold (a control character of a PDF's text layer) would make the file unreadable."""
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", str(text))


# ------------------------------------------------------------------------------------------------------- PDF

_CSS = """
body { font-family: sans-serif; font-size: 10pt; color: #202124; }
h1 { font-size: 17pt; margin: 0 0 4pt 0; } h2 { font-size: 13pt; margin: 12pt 0 3pt 0; } h3 { font-size: 11pt; margin: 9pt 0 3pt 0; }
p { margin: 0 0 5pt 0; } .small { font-size: 8.5pt; color: #5f6368; margin: 0 0 3pt 0; } .in { margin-left: 14pt; }
.cite { color: #1a5fb4; } .code { font-family: monospace; font-size: 9pt; }
table { border-collapse: collapse; margin: 4pt 0 8pt 0; } td, th { border: 0.6pt solid #9aa0a6; padding: 2.5pt 5pt; font-size: 9pt; }
th { font-weight: bold; }
"""


# A word longer than the line would be cut off at the margin: it may break (a zero-width space) after 48 characters.
_BREAK, _MAY_BREAK = re.compile(r"(\S{48})(?=\S)"), "\\1\u200b"


def _html_runs(runs) -> str:
    tag = {"b": ("<b>", "</b>"), "i": ("<i>", "</i>"), "code": ('<span class="code">', "</span>"), "cite": ('<span class="cite">', "</span>"),
           "": ("", "")}
    return "".join(f"{tag[s][0]}{html.escape(_BREAK.sub(_MAY_BREAK, _clean(t)))}{tag[s][1]}" for s, t in runs)


def _as_lines(b: Block) -> str:
    """A table with more columns than any page holds: each row as "column: value; ..."."""
    head = [_html_runs(c) for c in b.rows[0]]
    return "".join("<p>" + "; ".join(f"<b>{h or '-'}:</b> {_html_runs(c)}" for h, c in zip(head, row) if c) + "</p>" for row in b.rows[1:])


def _body(title: str, turns: list[Turn], lang: str, made: str, images: dict[str, bytes], lines: bool = False) -> str:
    words, e = TEXT.get(lang, TEXT["en"]), lambda x: html.escape(_clean(x))
    out = [f"<h1>{e(title)}</h1><p class=\"small\">{e(made)}</p><p class=\"small\"><i>{e(words['remark'])}</i></p>"]
    for k, t in enumerate(turns):
        out.append(f"<h2>{k + 1}. {e(t.question)}</h2>" if len(turns) > 1 else
                   f"<h2>{e(words['question'])}</h2><p>{e(t.question)}</p><h2>{e(words['answer'])}</h2>")
        for b in t.answer:
            if b.kind == "heading":
                out.append(f"<h3>{_html_runs(b.runs)}</h3>")
            elif b.kind == "item":
                mark = f"{b.number}." if b.number else "•"
                out.append(f"<p style=\"margin-left:{14 * (b.level + 1)}pt; text-indent:-11pt; margin-bottom:2pt\">{mark}&#160; {_html_runs(b.runs)}</p>")
            elif b.kind == "table" and b.rows and lines:
                out.append(_as_lines(b))
            elif b.kind == "table" and b.rows:
                rows = "".join("<tr>" + "".join(f"<{'th' if i == 0 else 'td'}>{_html_runs(c) or '&#160;'}</{'th' if i == 0 else 'td'}>" for c in r) + "</tr>"
                               for i, r in enumerate(b.rows))
                out.append(f"<table>{rows}</table>")
            elif b.kind == "code":
                out.append(f"<p class=\"code\">{_html_runs(b.runs).replace(chr(10), '<br/>')}</p>")
            elif b.kind == "text":
                out.append(f"<p>{_html_runs(b.runs)}</p>")
        out += [f"<p class=\"small\"><b>{e(words['check'])}:</b> {e(t.check)}</p>"] if t.check else []
        out += [f"<p class=\"small\"><b>{e(words['notes'])}:</b> {e(n)}</p>" for n in t.notes]
        if t.sources:
            out.append(f"<h3>{e(words['sources'])}</h3>")
        for s in t.sources:
            out.append(f"<p><span class=\"cite\">[{s.n}]</span> <b>{e(s.title)}</b>{' — ' + e(s.detail) if s.detail else ''}</p>")
            out += [f"<p class=\"small in\">{e(words['quote'])}: “{e(q)}”</p>" for q in s.quotes]
            for png, caption in s.images:
                name = f"i{len(images)}.png"
                images[name] = png
                out.append(f"<p><img src=\"{name}\" width=\"440\"/></p><p class=\"small\"><i>{e(caption)}</i></p>")
    return "".join(out)


def _laid_out(body: str, images: dict[str, bytes], paper: str, scale: float) -> tuple[bytes, bool]:
    """The document on this paper, and whether everything was as wide as the page: what is wider is cut off, unsaid."""
    import pymupdf

    archive = pymupdf.Archive()
    for name, png in images.items():
        archive.add(png, name)
    css = re.sub(r"([\d.]+)pt", lambda m: f"{float(m.group(1)) * scale:.2f}pt", _CSS)
    story = pymupdf.Story(f"<html><body>{body}</body></html>", user_css=css, archive=archive)
    buf = io.BytesIO()
    writer = pymupdf.DocumentWriter(buf)
    page = pymupdf.paper_rect(paper)
    where, more, fits = page + (56, 50, -56, -56), 1, True
    for _ in range(400):            # (a picture taller than the page would never be placed)
        if not more:
            break
        dev = writer.begin_page(page)
        more, filled = story.place(where)
        fits = fits and filled[2] <= where.x1 + 1
        story.draw(dev)
        writer.end_page()
    writer.close()
    return buf.getvalue(), fits


def to_pdf(title: str, turns: list[Turn], lang: str, made: str) -> bytes:
    import pymupdf

    images: dict[str, bytes] = {}
    body = _body(title, turns, lang, made, images)
    for paper, scale in (("a4", 1.0), ("a4-l", 1.0), ("a4-l", 0.75)):      # a table of many columns: sideways, then smaller
        data, fits = _laid_out(body, images, paper, scale)
        if fits:
            break
    else:
        images = {}
        data, _ = _laid_out(_body(title, turns, lang, made, images, lines=True), images, "a4", 1.0)
    with pymupdf.open("pdf", data) as d:
        for i, p in enumerate(d):
            p.insert_text((p.rect.width - 90, p.rect.height - 30), f"{i + 1} / {len(d)}", fontsize=8, color=(0.4, 0.4, 0.4))
        d.set_metadata({"title": _clean(title)[:250], "creator": made, "producer": "STU Plus"})
        d.subset_fonts()
        return d.tobytes(garbage=3, deflate=True)


# ------------------------------------------------------------------------------------------------------ both

def make(fmt: str, title: str, raw_turns: list[dict], lang: str, app: str, picture: Optional[Callable] = None) -> bytes:
    """fmt: docx | pdf. picture(source, page, rects) -> PNG of the marked piece of the page, or None."""
    words = TEXT.get(lang, TEXT["en"])
    budget = [MAX_IMAGES]
    turns = [turn_of(t, lang, picture, budget) for t in raw_turns]
    models = {((t.get("final") or {}).get("model") or {}).get("name") for t in raw_turns} - {None, ""}
    made = words["made"].format(app=app, version=__version__, date=datetime.now().strftime("%d.%m.%Y %H:%M"))
    if models:
        made += " · " + words["model"].format(model=", ".join(sorted(models)))
    title = " ".join((title or (turns[0].question if turns else "")).split())[:200] or app
    return (to_docx if fmt == "docx" else to_pdf)(title, turns, lang, made)


def file_name(title: str, fmt: str) -> str:
    """A name every system takes: the title's words, no path characters."""
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", title or "")
    name = " ".join(name.split()).strip(". ")[:80].rstrip(". ") or "STU Plus"
    return f"{name}.{fmt}"
