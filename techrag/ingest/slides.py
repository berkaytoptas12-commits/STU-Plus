"""PowerPoint presentations as sources: a slide is a page, its title the section, its tables are tables.

Read from the file's own XML (a zip of parts), with the library that already reads Word files; PowerPoint is not needed. What a
slide shows and this does not read - pictures, charts, equations - is counted and told, never passed over in silence.
"""

from __future__ import annotations

import posixpath
import re
import zipfile
from pathlib import Path

from techrag.geometry import raised_text

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
MATH = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
MAX_PART = 60_000_000           # bytes of one part, unpacked
_RUNNING = {"sldNum", "dt", "ftr", "hdr"}       # slide number, date, footer: on every slide


class _File:
    def __init__(self, path: Path):
        self.zip = zipfile.ZipFile(path)

    def xml(self, name: str):
        from lxml import etree

        if self.zip.getinfo(name).file_size > MAX_PART:
            raise ValueError(f"{name} is too large")
        return etree.fromstring(self.zip.read(name), etree.XMLParser(resolve_entities=False, no_network=True))

    def rels(self, name: str) -> dict[str, tuple[str, str]]:
        """{id: (kind, part)} of what a part refers to."""
        folder, file = posixpath.split(name)
        try:
            root = self.xml(f"{folder}/_rels/{file}.rels")
        except KeyError:
            return {}
        return {r.get("Id", ""): (r.get("Type", "").rsplit("/", 1)[-1], posixpath.normpath(posixpath.join(folder, r.get("Target", ""))).lstrip("/"))
                for r in root if r.get("TargetMode") != "External"}


def _paragraph(p) -> str:
    """A paragraph's text; raised marks are set apart: "295" with a small 1 is no 2951."""
    runs: list[tuple[str, bool]] = []
    for el in p:
        if el.tag == A + "br":
            runs.append((" ", False))
        elif el.tag in (A + "r", A + "fld") and el.get("type") != "slidenum":
            props = el.find(A + "rPr")
            text = "".join(t.text or "" for t in el.findall(A + "t"))
            runs.append((text, props is not None and int(props.get("baseline") or 0) > 0))
    out = ""
    for i, (text, raised) in enumerate(runs):
        out += raised_text(out, text, runs[i + 1][0] if i + 1 < len(runs) else "") if raised else text
    return " ".join(out.split())


def _text(body) -> str:
    """The lines of a text frame; points below a point are indented."""
    lines = []
    for p in body.findall(A + "p"):
        props = p.find(A + "pPr")
        level = int(props.get("lvl") or 0) if props is not None else 0
        text = _paragraph(p)
        if text:
            lines.append(f"{'  ' * (level - 1)}- {text}" if level else text)
    return "\n".join(lines)


def _table(tbl) -> list[list[str]]:
    """The cells of a table; a merged cell counts for all it covers."""
    rows: list[list[str]] = []
    for tr in tbl.findall(A + "tr"):
        row: list[str] = []
        for tc in tr.findall(A + "tc"):
            body = tc.find(A + "txBody")
            text = " ".join(_paragraph(p) for p in body.findall(A + "p")).strip().replace("|", "¦") if body is not None else ""
            if tc.get("vMerge") in ("1", "true") and rows and len(row) < len(rows[-1]):
                text = rows[-1][len(row)]
            elif tc.get("hMerge") in ("1", "true") and row:
                text = row[-1]
            row.append(text)
        rows.append(row)
    width = max((len(r) for r in rows), default=0)
    return [r + [""] * (width - len(r)) for r in rows if any(r)]


def _shapes(tree):
    """The shapes of a slide in its reading order, those inside groups too."""
    for el in tree:
        if el.tag == MC + "AlternateContent":
            choice = el.find(MC + "Choice")
            yield from _shapes(choice if choice is not None else ())
        elif el.tag == P + "grpSp":
            yield from _shapes(el)
        elif el.tag in (P + "sp", P + "graphicFrame", P + "pic"):
            yield el


def _role(shape) -> str:
    ph = next(shape.iter(P + "ph"), None)
    return (ph.get("type") or "body") if ph is not None else ""


def read(path: Path) -> tuple[list[tuple[int, str, str]], list[tuple[int, str, int]], int, list[str]]:
    """(blocks as (slide number, kind, text), outline, number of slides, warnings)."""
    from techrag.ingest.excel import _markdown
    from techrag.ingest.quality import PasswordProtected

    with open(path, "rb") as fh:
        if fh.read(8) == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":        # an encrypted presentation is wrapped into the old file format
            raise PasswordProtected("the presentation is protected by a password (or an old .ppt file under another name)")
    try:
        file = _File(path)
        main = next((part for kind, part in file.rels("/").values() if kind == "officeDocument"), "ppt/presentation.xml")
        order, parts = file.xml(main), file.rels(main)
    except (zipfile.BadZipFile, KeyError) as exc:
        raise ValueError(f"not a readable presentation: {exc}") from exc
    blocks: list[tuple[int, str, str]] = []
    outline: list[tuple[int, str, int]] = []
    hidden, charts, equations, bad = [], 0, 0, []
    slides = [parts[s.get(R + "id")][1] for s in order.iter(P + "sldId") if s.get(R + "id") in parts]
    with file.zip:
        for n, part in enumerate(slides, 1):
            try:
                slide = file.xml(part)
            except Exception:
                bad.append(str(n))
                continue
            if slide.get("show") in ("0", "false"):
                hidden.append(str(n))
                continue
            title, found = "", []
            for shape in _shapes(slide.find(f"{P}cSld/{P}spTree")):
                role = _role(shape)
                if role in _RUNNING or shape.tag == P + "pic":
                    continue
                equations += sum(1 for _ in shape.iter(MATH + "oMath"))
                if shape.tag == P + "graphicFrame":
                    tbl = next(shape.iter(A + "tbl"), None)
                    rows = _table(tbl) if tbl is not None else []
                    if len(rows) >= 2 and len(rows[0]) >= 2:
                        found.append(("table", _markdown(rows)))
                    elif rows:
                        found.append(("text", "\n".join(" ".join(c for c in r if c) for r in rows)))
                    elif tbl is None:
                        charts += 1             # a chart, a SmartArt drawing, an embedded file
                    continue
                body = shape.find(P + "txBody")
                text = _text(body) if body is not None else ""
                if text and role in ("title", "ctrTitle") and not title:
                    title = " ".join(text.split())
                elif text:
                    found.append(("text", text))
            for kind, notes in file.rels(part).values():
                if kind == "notesSlide":
                    try:
                        said = [_text(s.find(P + "txBody")) for s in _shapes(file.xml(notes).find(f"{P}cSld/{P}spTree")) if _role(s) == "body" and s.find(P + "txBody") is not None]
                    except Exception:
                        said = []
                    found += [("text", f"Speaker notes: {x}") for x in said if x]
            if title or found:
                title = title or f"Slide {n}"
                outline.append((1, title, n))
                blocks += [(n, "text", f"# {title}"), *((n, kind, text) for kind, text in found)]
    warnings = []
    if bad:
        warnings.append(f"slide(s) {', '.join(bad[:20])} could not be read")
    if hidden:
        warnings.append(f"{len(hidden)} hidden slide(s) are not read: {', '.join(hidden[:20])}")
    if charts:
        warnings.append(f"{charts} chart(s) or drawing(s) are not read; what they say is missing here")
    if equations:
        warnings.append(f"{equations} equation(s) are not read; the text around them is")
    pictures = sum(re.fullmatch(r"ppt/slides/slide\d+\.xml", x) is not None for x in slides) and not blocks
    if pictures:
        warnings.append("no text was found on the slides: they may be pictures")
    return blocks, outline, len(slides), warnings
