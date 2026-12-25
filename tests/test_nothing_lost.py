"""Text, feedback and published libraries that used to get lost without a word: parts of a Word file, value lines at the
top or bottom of a page, the feedback history after a damaged file, the published index when a copy stops half-way."""

import shutil
import sqlite3
from types import SimpleNamespace

import docx
import pytest
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

from techrag.feedback import FeedbackStore
from techrag.ingest.cleaning import remove_headers_footers
from techrag.ingest.loaders import Block, load_docx

W = nsdecls("w")


def word(tmp_path, *parts, style=None):
    """A Word file with a heading and these body elements (raw WordprocessingML)."""
    d = docx.Document()
    d.add_heading("Limits", 1)
    for i, xml in enumerate(parts, 1):
        d.element.body.insert(i, parse_xml(xml))
    path = tmp_path / "note.docx"
    d.save(path)
    return load_docx(path)


def run(text):
    return f'<w:r><w:t xml:space="preserve">{text}</w:t></w:r>'


def test_word_text_in_content_controls_is_read(tmp_path):
    doc = word(tmp_path, f'<w:sdt {W}><w:sdtContent><w:p>{run("Junction temperature: max 85 C")}</w:p></w:sdtContent></w:sdt>',
               f'<w:p {W}>{run("Drawing ")}<w:sdt><w:sdtContent>{run("DOC-123")}</w:sdtContent></w:sdt></w:p>')
    text = "\n".join(b.text for b in doc.blocks)
    assert "Junction temperature: max 85 C" in text and "Drawing DOC-123" in text


def test_word_tracked_changes_are_read_as_accepted(tmp_path):
    cell = "<w:tc><w:p>{}</w:p></w:tc>"
    doc = word(tmp_path,
               f'<w:p {W}>{run("The limit is ")}<w:del w:id="1" w:author="x"><w:r><w:delText>5 V</w:delText></w:r></w:del>'
               f'<w:ins w:id="2" w:author="x">{run("3.3 V")}</w:ins></w:p>',
               f'<w:tbl {W}><w:tblPr/><w:tblGrid><w:gridCol/><w:gridCol/></w:tblGrid>'
               f'<w:tr>{cell.format(run("Parameter"))}{cell.format(run("Max"))}</w:tr>'
               f'<w:tr>{cell.format(run("tRFC"))}{cell.format("<w:ins w:id=" + chr(34) + "3" + chr(34) + " w:author=" + chr(34) + "x" + chr(34) + ">" + run("295 ns") + "</w:ins>")}</w:tr></w:tbl>')
    text = "\n".join(b.text for b in doc.blocks)
    assert "The limit is 3.3 V" in text and "5 V" not in text.replace("3.3 V", "") and "295 ns" in text


def test_word_table_of_contents_is_not_text(tmp_path):
    d = docx.Document()
    d.styles.add_style("toc 1", docx.enum.style.WD_STYLE_TYPE.PARAGRAPH)
    d.add_paragraph("1 Limits ........ 4", style="toc 1")
    d.add_heading("Limits", 1)
    d.add_paragraph("VDD is 1.1 V.")
    d.save(tmp_path / "toc.docx")
    text = "\n".join(b.text for b in load_docx(tmp_path / "toc.docx").blocks)
    assert "VDD is 1.1 V." in text and "........" not in text


def test_word_parts_that_are_not_read_are_reported(tmp_path):
    math = 'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"'
    doc = word(tmp_path, f'<w:p {W} {math}>{run("t = ")}<m:oMath><m:r><m:t>4 tCK</m:t></m:r></m:oMath></w:p>',
               f'<w:p {W}><w:r><w:pict><v:shape xmlns:v="urn:schemas-microsoft-com:vml"><v:textbox><w:txbxContent>'
               f'<w:p>{run("Note in a box")}</w:p></w:txbxContent></v:textbox></v:shape></w:pict></w:r></w:p>')
    notes = " ".join(doc.warnings).lower()
    assert "equation" in notes and "text box" not in notes, doc.warnings
    assert [b.text for b in doc.blocks][1:] == ["t =", "Note in a box"]
    assert word(tmp_path, f"<w:p {W}>{run('Plain text.')}</w:p>").warnings == []


def test_value_lines_at_the_page_edge_are_not_page_numbers():
    """They differ only by their numbers from page to page - like "Page 3 of 6", but they carry values."""
    blocks = [Block(p, (f"VREF level {p} 0.{p} V" if p % 2 else "JESD79-5B") + f"\nSection text {'x' * p}\nmore {'y' * p}\n"
                       f"other {'z' * p}\nbody {'w' * p}\nmore body {'v' * p}\nPage {p} of 12") for p in range(1, 13)]
    out = {b.page: b.text for b in remove_headers_footers(blocks, 12)}
    assert all(f"VREF level {p} 0.{p} V" in out[p] for p in range(1, 13, 2))
    assert not any("JESD79-5B" in t or "Page " in t for t in out.values()), "the running header and footer still go"


def test_table_captions_at_the_page_edge_are_not_headers():
    blocks = [Block(p, f"JESD79-5B\nTable {p}-1 Timing parameters\nParameter Min Max Unit\ntext {'x' * p}\nmore {'y' * p}\n"
                       f"other {'z' * p}\nbody {'w' * p}\nPage {p} of 6") for p in range(1, 7)]
    out = {b.page: b.text for b in remove_headers_footers(blocks, 6)}
    assert all(f"Table {p}-1 Timing parameters\nParameter Min Max Unit" in out[p] for p in range(1, 7))
    assert not any("JESD79-5B" in t for t in out.values())


# ------------------------------------------------------------------------------------------------- feedback
def test_a_damaged_feedback_file_is_kept_aside(tmp_path):
    store = FeedbackStore(tmp_path)
    for i in range(3):
        store.add({"rating": "up", "question": f"q{i}"})
    damaged = store.path.read_text(encoding="utf-8")[:-5]
    store.path.write_text(damaged, encoding="utf-8")
    assert store.items() == [] and store.path.read_text(encoding="utf-8") == damaged, "reading changes nothing"
    store.add({"rating": "down", "question": "new"})
    assert [d["question"] for d in store.items()] == ["new"]
    aside = [p for p in tmp_path.iterdir() if p.name.startswith("feedback.damaged-")]
    assert len(aside) == 1 and aside[0].read_text(encoding="utf-8") == damaged


def test_a_feedback_file_that_cannot_be_read_now_is_not_written(tmp_path, monkeypatch):
    from pathlib import Path

    store = FeedbackStore(tmp_path)
    store.add({"rating": "up", "question": "q"})
    before, real = store.path.read_bytes(), Path.read_text

    def locked(self, *a, **kw):
        if self == store.path:
            raise PermissionError("in use")
        return real(self, *a, **kw)
    monkeypatch.setattr(Path, "read_text", locked)
    with pytest.raises(OSError):
        store.add({"rating": "up", "question": "second"})
    monkeypatch.undo()
    assert store.path.read_bytes() == before


# ----------------------------------------------------------------------------------------------- publishing
@pytest.fixture
def published(engine, cfg, tmp_path):
    dest = tmp_path / "share"
    engine.store.publish(dest, cfg.sources_dir, cfg.vlm_cache_dir)
    return dest


def _fail_copies(monkeypatch):
    def fail(*a, **kw):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(shutil, "copytree", fail)


def _documents(index):
    con = sqlite3.connect(f"file:{index}?mode=ro", uri=True)
    try:
        return con.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    finally:
        con.close()


def test_a_failed_publish_leaves_the_published_library(engine, cfg, published, monkeypatch):
    before = (published / "index.sqlite").read_bytes()
    _fail_copies(monkeypatch)
    with pytest.raises(OSError):
        engine.store.publish(published, cfg.sources_dir, cfg.vlm_cache_dir)
    assert (published / "index.sqlite").read_bytes() == before and _documents(published / "index.sqlite") == 3
    assert not (published / "index.sqlite.new").exists()
    monkeypatch.undo()
    engine.store.publish(published, cfg.sources_dir, cfg.vlm_cache_dir)
    assert _documents(published / "index.sqlite") == 3 and not (published / "index.sqlite.new").exists()


def test_a_failed_publish_is_told(engine, cfg, published, monkeypatch):
    from fastapi.testclient import TestClient

    from techrag import cli
    from techrag.server import create_app

    client = TestClient(create_app(cfg, engine, warmup=False), base_url="http://127.0.0.1")
    _fail_copies(monkeypatch)
    r = client.post("/api/library/publish", json={"dest": str(published)})
    assert r.status_code == 500 and "No space left" in r.json()["detail"] and "unchanged" in r.json()["detail"]
    said = []
    monkeypatch.setattr(cli, "_print", said.append)
    assert cli.cmd_publish(cfg, SimpleNamespace(dest=str(published))) == 1
    assert "not published" in said[-1] and "No space left" in said[-1]


# ----------------------------------------------------------------------------------------------- index upgrade
def test_an_upgrade_does_not_retire_a_revision_for_a_missing_file(cfg, engine, sources, registry, clients):
    """The newer revision's file is gone: the older one is the current document, before and after an index upgrade."""
    from conftest import make_standard_pdf
    from techrag.ingest.pipeline import Ingestor, migrate_index

    newer = sources / "ddr" / "JESD79-4D_DDR4_Mini.pdf"
    make_standard_pdf(newer, "DDR4", "360", "1.2", "D")

    def ingest():
        Ingestor(cfg, engine.store, clients["embedder"], registry, llm=clients["llm"], vision=clients["vision"]).run()

    def old():
        return next(d for d in engine.store.documents() if "JESD79-4C" in d.path)
    ingest()
    assert old().superseded_by, "with both files there the older one is superseded"
    newer.rename(sources.parent / "away.pdf")
    engine.store.set_missing([d.id for d in engine.store.documents() if "JESD79-4D" in d.path])
    migrate_index(cfg, engine.store)
    assert not old().superseded_by


def test_a_statement_at_the_edge_of_a_page_is_no_header_or_footer():
    """"Interface 22 shall provide:" as the last line of a page differs from others only by its number, and the first item of a
    list that comes back in every chapter stands at the top of some pages: both were taken for running lines and lost."""
    from techrag.ingest.cleaning import remove_headers_footers
    from techrag.ingest.loaders import Block

    blocks = []
    for n in range(1, 13):
        middle = [f"Paragraph {n}{i} of this page is ordinary text." for i in range(8)]
        if n % 3 == 0:
            lines = ["a) a power-on self test;", *middle, f"Interface {n} shall provide:"]
        else:
            lines = [*middle[:4], f"Interface {n} shall provide:", "a) a power-on self test;", *middle[4:]]
        blocks.append(Block(n, "\n".join(["ACME BUS STANDARD", *lines, f"ACME Page {n}"])))
    text = "\n".join(b.text for b in remove_headers_footers(blocks, 12))
    assert "ACME" not in text and text.count("a) a power-on self test;") == 12
    assert all(f"Interface {n} shall provide:" in text for n in range(1, 13))


@pytest.mark.parametrize("text,n", [("The limit is 85 °C. The fan starts at 70 °C.", 2), ("At 85° C. The fan starts.", 2), ("See Table A. The value is 5 V.", 1)])
def test_a_temperature_ends_a_sentence(text, n):
    from techrag.verify import split_sentences

    assert len(split_sentences(text)) == n


def test_a_footer_in_words_that_differs_by_its_page_number_is_dropped():
    from techrag.ingest.cleaning import remove_headers_footers
    from techrag.ingest.loaders import Block

    blocks = [Block(n, "\n".join([*(f"Text {n}{i} of the page." for i in range(9)), f"This copy is licensed. Page {n}"])) for n in range(1, 9)]
    assert "licensed" not in " ".join(b.text for b in remove_headers_footers(blocks, 8))
