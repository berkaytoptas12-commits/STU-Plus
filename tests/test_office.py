"""PowerPoint presentations and the text boxes of Word files as sources."""

import zipfile

import docx
import pytest
from docx.oxml import parse_xml
from fakeserver import sources_in

from techrag.geometry import raised_text
from techrag.ingest.loaders import SUPPORTED_SUFFIXES, load_document
from techrag.ingest.pipeline import Ingestor
from techrag.ingest.quality import PasswordProtected

NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"')
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def para(*runs, level=0):
    """Runs: a text, or (text, "raised")."""
    out = "".join(f'<a:r><a:rPr baseline="30000"/><a:t>{r[0]}</a:t></a:r>' if isinstance(r, tuple) else f"<a:r><a:t>{r}</a:t></a:r>" for r in runs)
    return f'<a:p><a:pPr lvl="{level}"/>{out}</a:p>'


def shape(*paras, role=""):
    ph = f'<p:ph type="{role}"/>' if role else ""
    return f'<p:sp><p:nvSpPr><p:cNvPr id="2" name="x"/><p:cNvSpPr/><p:nvPr>{ph}</p:nvPr></p:nvSpPr><p:txBody><a:bodyPr/>{"".join(paras)}</p:txBody></p:sp>'


def grid(*rows):
    cell = lambda c: (f'<a:tc {c[1]}><a:txBody>{para(c[0])}</a:txBody></a:tc>' if isinstance(c, tuple) else f"<a:tc><a:txBody>{c if c.startswith('<') else para(c)}</a:txBody></a:tc>")  # noqa: E731
    body = "".join("<a:tr>" + "".join(map(cell, r)) + "</a:tr>" for r in rows)
    return f'<p:graphicFrame><a:graphic><a:graphicData uri="x/table"><a:tbl>{body}</a:tbl></a:graphicData></a:graphic></p:graphicFrame>'


CHART = '<p:graphicFrame><a:graphic><a:graphicData uri="x/chart"/></a:graphic></p:graphicFrame>'


def presentation(path, *slides, notes=(), order=None):
    """``slides``: the shapes of each, as text; a slide beginning with "HIDDEN" is one."""
    order = order or range(1, len(slides) + 1)
    rel = lambda k, kind, target: f'<Relationship Id="rId{k}" Type="{REL}/{kind}" Target="{target}"/>'  # noqa: E731
    rels = lambda *x: f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{"".join(x)}</Relationships>'  # noqa: E731
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("_rels/.rels", rels(rel(1, "officeDocument", "ppt/presentation.xml")))
        ids = "".join(f'<p:sldId id="{255 + k}" r:id="rId{k}"/>' for k in order)
        z.writestr("ppt/presentation.xml", f"<p:presentation {NS}><p:sldIdLst>{ids}</p:sldIdLst></p:presentation>")
        z.writestr("ppt/_rels/presentation.xml.rels", rels(*(rel(k, "slide", f"slides/slide{k}.xml") for k in range(1, len(slides) + 1))))
        for k, shapes in enumerate(slides, 1):
            show = ' show="0"' if shapes.startswith("HIDDEN") else ""
            z.writestr(f"ppt/slides/slide{k}.xml", f'<p:sld {NS}{show}><p:cSld><p:spTree>{shapes.removeprefix("HIDDEN")}</p:spTree></p:cSld></p:sld>')
            if k in dict(notes):
                z.writestr(f"ppt/slides/_rels/slide{k}.xml.rels", rels(rel(1, "notesSlide", f"../notesSlides/notesSlide{k}.xml")))
                z.writestr(f"ppt/notesSlides/notesSlide{k}.xml", f'<p:notes {NS}><p:cSld><p:spTree>{shape(para(dict(notes)[k]), role="body")}{shape(para("7"), role="sldNum")}</p:spTree></p:cSld></p:notes>')
    return path


TIMING = shape(para("DDR5 Refresh Timing"), role="title") + shape(para("The device shall enter self refresh within 5 us."), para("Only when CKE is LOW", level=1)) + grid(
    ["Parameter", "Density", "Min", "Unit"], [("tRFC1", 'rowSpan="2"'), "8 Gb", "195", "ns"], [("", 'vMerge="1"'), "16 Gb", para("295", ("1", "raised")), "ns"]) + shape(para("7"), role="sldNum")


def test_a_presentation_is_read_slide_by_slide(tmp_path):
    path = presentation(tmp_path / "Bellek.pptx", TIMING, "HIDDEN" + shape(para("old: 160 ns")),
                        f'<p:grpSp>{shape(para("In a group"))}</p:grpSp><mc:AlternateContent><mc:Choice>{shape(para("New"))}</mc:Choice><mc:Fallback>{shape(para("New"))}</mc:Fallback></mc:AlternateContent>{CHART}',
                        notes=[(1, "tRFC2 is 160 ns.")], order=[1, 3, 2])
    doc = load_document(path)
    assert [(b.page, b.kind, b.text) for b in doc.blocks] == [
        (1, "text", "# DDR5 Refresh Timing"), (1, "text", "The device shall enter self refresh within 5 us.\n- Only when CKE is LOW"),
        (1, "table", "| Parameter | Density | Min | Unit |\n|---|---|---|---|\n| tRFC1 | 8 Gb | 195 | ns |\n| tRFC1 | 16 Gb | 295⁽1⁾ | ns |"),
        (1, "text", "Speaker notes: tRFC2 is 160 ns."), (2, "text", "# Slide 2"), (2, "text", "In a group"), (2, "text", "New")], "in the order they are shown"
    assert (doc.n_pages, doc.toc) == (3, [(1, "DDR5 Refresh Timing", 1), (1, "Slide 2", 2)])
    assert doc.warnings == ["1 hidden slide(s) are not read: 3", "1 chart(s) or drawing(s) are not read; what they say is missing here"]


def test_a_damaged_or_locked_presentation_says_so(tmp_path):
    (tmp_path / "a.pptx").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 600)
    with pytest.raises(PasswordProtected):
        load_document(tmp_path / "a.pptx")
    for data in (b"PK no zip", b""):
        (tmp_path / "b.pptx").write_bytes(data)
        with pytest.raises(ValueError, match="not a readable presentation"):
            load_document(tmp_path / "b.pptx")
    entity = '<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/hostname">]>'
    with zipfile.ZipFile(presentation(tmp_path / "c.pptx", shape(para("x"))), "a") as z:
        z.writestr("ppt/slides/slide9.xml", entity)
    assert load_document(tmp_path / "c.pptx").blocks[-1].text == "x"


def test_an_answer_cites_the_slide(engine, cfg, fake):
    presentation(cfg.sources_dir / "ddr" / "JESD79-5_Egitim.pptx", TIMING, shape(para("Other"), role="title"))
    report = Ingestor(cfg, engine.shared, engine.embedder, engine.domains).run()
    assert not report.failed
    d = next(d for d in engine.store.documents() if d.path.endswith(".pptx"))
    assert d.n_pages == 2 and {".pptx", ".pptm"} <= SUPPORTED_SUFFIXES

    def answer(msgs, tools):
        n = next(k for k, s in sources_in(msgs).items() if "| tRFC1 | 16 Gb | 295" in s)
        return {"content": f"16 Gb için tRFC1 en az 295 ns'dir [{n}]."}
    fake.answer = answer
    out = engine.ask("DDR5 16 Gb için tRFC1 en az kaç ns?", doc_ids=[d.id])
    assert "295 ns" in out["answer"] and out["verification"]["status"] == "supported"
    src = next(s for s in out["sources"] if s["n"] in {int(x) for x in out["answer"] if x.isdigit()} and s["doc_id"] == d.id)
    assert (src["page_start"], src["section"]) == (1, "DDR5 Refresh Timing")


@pytest.mark.parametrize("before,mark,after,want", [
    ("tRFC is 295", "1", " ns", "⁽1⁾"), ("295", "1", "", "⁽1⁾"), ("a rate of 10", "-12", ".", "^-12"), ("5 mm", "2", " of", "2"), ("I", "2", "C bus", "2"), ("the 1", "st", " bit", "st"),
    ("", "1", " The limit", "1"), ("see ", "1", "", "1")])
def test_a_raised_mark(before, mark, after, want):
    assert raised_text(before, mark, after) == want


W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def box(inner):
    """A drawing with a text box as Word writes it: once for itself, once for older versions."""
    content = f"<w:txbxContent>{inner}</w:txbxContent>"
    return (f'<w:r {W} xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape" '
            f'xmlns:v="urn:schemas-microsoft-com:vml"><mc:AlternateContent><mc:Choice Requires="wps"><w:drawing><wps:wsp><wps:txbx>{content}</wps:txbx></wps:wsp></w:drawing></mc:Choice>'
            f"<mc:Fallback><w:pict><v:shape><v:textbox>{content}</v:textbox></v:shape></w:pict></mc:Fallback></mc:AlternateContent></w:r>")


def test_the_text_boxes_of_a_word_file_are_read_once_and_in_place(tmp_path):
    d = docx.Document()
    d.add_heading("Limits", 1)
    p = d.add_paragraph("The supply is VDD.")
    p._p.append(parse_xml(box("<w:p><w:r><w:t>CAUTION: VDD shall not exceed 1.4 V.</w:t></w:r></w:p><w:tbl><w:tr><w:tc><w:p><w:r><w:t>Pin</w:t></w:r></w:p></w:tc>"
                              "<w:tc><w:p><w:r><w:t>Signal</w:t></w:r></w:p></w:tc></w:tr><w:tr><w:tc><w:p><w:r><w:t>14</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>RESET_n</w:t>"
                              f"</w:r></w:p></w:tc></w:tr></w:tbl><w:p>{box('<w:p><w:r><w:t>A box in a box</w:t></w:r></w:p>')}</w:p>")))
    d.add_paragraph("After it.")
    d.save(tmp_path / "a.docx")
    doc = load_document(tmp_path / "a.docx")
    assert [b.text for b in doc.blocks] == ["# Limits", "The supply is VDD.", "CAUTION: VDD shall not exceed 1.4 V.", "| Pin | Signal |\n|---|---|\n| 14 | RESET_n |", "A box in a box", "After it."]
    assert not doc.warnings


def test_a_footnote_mark_in_a_word_file_does_not_change_the_value(tmp_path):
    """"295" with a small 1 was read as 2951, in the text and in tables."""
    d = docx.Document()
    p = d.add_paragraph("tRFC is 295")
    p.add_run("1").font.superscript = True
    p.add_run(" ns at 10")
    p.add_run("-12").font.superscript = True
    p.add_run(" BER.")
    t = d.add_table(2, 2)
    for r, row in enumerate([["Parameter", "Min"], ["tRFC", "350"]]):
        for c, x in enumerate(row):
            t.cell(r, c).text = x
    t.cell(1, 1).paragraphs[0].add_run("2").font.superscript = True
    d.save(tmp_path / "a.docx")
    assert [b.text for b in load_document(tmp_path / "a.docx").blocks] == ["tRFC is 295⁽1⁾ ns at 10^-12 BER.", "| Parameter | Min |\n|---|---|\n| tRFC | 350⁽2⁾ |"]
