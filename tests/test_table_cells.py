"""Tables cell by cell: where every cell of a ruled PDF table is printed is kept with the index, so a cited value is
marked in its own cell - with merged labels, headers of two levels, cells of several lines, equal values and pages
that are stored turned. Synthetic PDFs: they check the mechanics, not how a real standard is read."""

from types import SimpleNamespace

import pymupdf
import pytest

from techrag.evidence import EvidenceLocator
from techrag.geometry import PageGeom, ground_cell
from techrag.ingest.loaders import TABLE_KIND, load_pdf
from techrag.ingest.vlm import ExtractedTable, validate
from techrag.tools import Source

BINS = [["Parameter", "Symbol", "DDR4-2400", None, "DDR4-3200", None, "Unit"],
        ["", "", "min", "max", "min", "max", ""],
        ["ACT to ACT delay", "tRRD_L", "4.9", "9.5", "4.9", "9.5", "ns"],
        ["PRE command period", "tRP", "14.16", "-", "13.75", "-", "ns"]]
BINS_SPANS = {(0, 0): (2, 1), (0, 1): (2, 1), (0, 6): (2, 1), (0, 2): (1, 2), (0, 4): (1, 2)}
REFRESH = [["Parameter", "Symbol", "Density", "Value", "Unit"],
           ["Refresh cycle time", "tRFC1", "4 Gb", "260", "ns"], ["", "", "8 Gb", "350", ""], ["", "", "16 Gb", "350", ""],
           ["Fine granularity", "tRFC2", "4 Gb", "160", "ns"], ["", "", "8 Gb", "260", ""], ["", "", "16 Gb", "350", ""]]
REFRESH_SPANS = {(r, c): (3, 1) for r in (1, 4) for c in (0, 1, 4)}


def draw(page, rows, spans=None, top=90.0, x0=40.0, w=72.0, h=24.0):
    """A ruled table; spans: (row, column) -> (rows, columns) of a merged cell, its text in the middle."""
    spans = spans or {}
    hidden = {(r + i, c + j) for (r, c), (a, b) in spans.items() for i in range(a) for j in range(b)} - set(spans)
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            if (r, c) in hidden:
                continue
            a, b = spans.get((r, c), (1, 1))
            box = pymupdf.Rect(x0 + c * w, top + r * h, x0 + (c + b) * w, top + (r + a) * h)
            page.draw_rect(box, width=0.5)
            for k, line in enumerate((text or "").split("\n")):
                page.insert_text((box.x0 + 3, (box.y0 + box.y1) / 2 + 3 + (k - (text or "").count("\n") / 2) * 9), line, fontsize=7)


def pdf(tmp_path, *pages, turned=0, texts=()):
    doc = pymupdf.open()
    for rows, spans, *top in pages:
        page = doc.new_page(width=595, height=842)
        draw(page, rows, spans, *top)
        for y, line in texts:
            page.insert_text((40, y), line, fontsize=9)
    if turned:
        flat, doc = doc, pymupdf.open()
        for k in range(len(flat)):
            size = (842, 595) if turned in (90, 270) else (595, 842)
            page = doc.new_page(width=size[0], height=size[1])
            page.show_pdf_page(page.rect, flat, k, rotate=turned)
            page.set_rotation(turned)
    path = tmp_path / f"t{turned}.pdf"
    doc.save(str(path))
    return path


def table_of(doc, page=1):
    return next(b.text for b in doc.blocks if b.kind == TABLE_KIND and b.page == page)


def locate(doc, claim, page=1, text=None):
    pages = {n: PageGeom.decode(n, g.label, *g.encode()) for n, g in doc.pages.items()}      # as the index gives them back
    store = SimpleNamespace(has_geometry=True, page_geom=lambda _d, p: pages.get(p))
    catalog = SimpleNamespace(docs=lambda: {1: SimpleNamespace(id=1, sha256="x", path="a.pdf", legacy=False)})
    src = Source(1, "passage", text or table_of(doc, page), doc_id=1, page_start=page, page_end=page, doc_title="JESD79-4")
    return EvidenceLocator(store, catalog).locate(claim, src)


def marked(rec, role="value"):
    """(row, column) by the position on the page as shown, for the tables draw() makes."""
    out = []
    for r in rec["regions"]:
        if r["role"] == role:
            x = (r["rects"][0][0] + r["rects"][0][2]) / 2 * 595
            y = (r["rects"][0][1] + r["rects"][-1][3]) / 2 * 842
            out.append((int((y - 90) // 24), int((x - 40) // 72)))
    return out


@pytest.mark.parametrize("symbol", ["tWTR_L", "CK_t", "RESET_n", "VDDQ_max"])
def test_a_symbol_with_an_underscore_stays_whole_in_a_table(tmp_path, symbol):
    """PyMuPDF gives 'tWTR L\n_' for the cell: the symbol could not be found by its name in any table."""
    doc = load_pdf(pdf(tmp_path, ([["Name", "Symbol", "Min"], ["Some delay", symbol, "7.5"]], None)))
    assert f"| Some delay | {symbol} | 7.5 |" in table_of(doc)


def test_a_header_of_two_levels_is_joined_and_names_every_column(tmp_path):
    text = table_of(load_pdf(pdf(tmp_path, (BINS, BINS_SPANS))))
    assert text.split("\n")[0] == ("| Parameter | Symbol | DDR4-2400 / min | DDR4-2400 / max | DDR4-3200 / min | "
                                   "DDR4-3200 / max | Unit |")
    assert "| ACT to ACT delay | tRRD_L | 4.9 | 9.5 | 4.9 | 9.5 | ns |" in text


def test_a_label_merged_over_rows_stands_in_each_of_them(tmp_path):
    text = table_of(load_pdf(pdf(tmp_path, (REFRESH, REFRESH_SPANS))))
    assert "| Refresh cycle time | tRFC1 | 16 Gb | 350 | ns |" in text and "| Fine granularity | tRFC2 | 8 Gb | 260 | ns |" in text


def test_a_long_merged_note_is_not_repeated_in_every_row(tmp_path):
    note = "\n".join(["This note is", "printed once", "beside the rows", "and far too long", "to be repeated", "in each of them", "over and over"])
    rows = [["Name", "Min", "Notes"], ["A1", "10", note], ["A2", "20", ""], ["A3", "30", ""]]
    assert table_of(load_pdf(pdf(tmp_path, (rows, {(1, 2): (3, 1)})))).count("printed once") == 1


def test_the_first_row_of_values_is_no_second_header(tmp_path):
    rows = [["Parameter", "Limits", None], ["Delay", "10", "20"], ["Skew", "30", "40"]]
    text = table_of(load_pdf(pdf(tmp_path, (rows, {(0, 1): (1, 2)}))))
    assert text.split("\n")[0] == "| Parameter | Limits | Limits |" and "| Delay | 10 | 20 |" in text


def test_a_title_inside_the_table_does_not_become_its_header(tmp_path):
    rows = [["Table 7 Refresh parameters", None, None], ["Parameter", "Min", "Max"], ["tRFC", "350", "-"]]
    text = table_of(load_pdf(pdf(tmp_path, (rows, {(0, 0): (1, 3)}))))
    assert text.split("\n")[:2] == ["Table 7 Refresh parameters", "| Parameter | Min | Max |"]


@pytest.mark.parametrize("turned", [0, 90, 180, 270])
def test_equal_values_are_marked_in_the_column_the_claim_names(tmp_path, turned):
    doc = load_pdf(pdf(tmp_path, (BINS, BINS_SPANS), turned=turned))
    assert marked(locate(doc, "DDR4-3200 için tRRD_L en az 4.9 ns'dir [1].")) == [(2, 4)]
    assert marked(locate(doc, "DDR4-2400 için tRRD_L en fazla 9.5 ns'dir [1].")) == [(2, 3)]
    rec = locate(doc, "tRRD_L en az 4.9 ns'dir [1].")
    assert marked(rec) == [(2, 2), (2, 4)], "no speed named: both hold it"
    assert {r["quote"] for r in rec["regions"] if r["role"] == "header"} == {"DDR4-2400", "DDR4-3200", "min"}


@pytest.mark.parametrize("turned", [0, 90])
def test_a_value_beside_a_merged_label(tmp_path, turned):
    doc = load_pdf(pdf(tmp_path, (REFRESH, REFRESH_SPANS), turned=turned))
    rec = locate(doc, "8 Gb için tRFC1 en az 350 ns'dir [1].")
    assert (2, 3) in marked(rec) and all(r == 2 for r, _ in marked(rec)), "not the 350 of 16 Gb or of tRFC2"
    assert any(r["role"] == "label" and r["quote"] == "tRFC1" for r in rec["regions"])


def test_the_row_of_a_transcription_is_tied_to_the_same_cells(tmp_path):
    """The vision model writes a cell differently: the row is no copy of the PDF's row, its cells still are."""
    doc = load_pdf(pdf(tmp_path, (REFRESH, REFRESH_SPANS)))
    text = table_of(doc).replace("| ns |", "| nsec |")
    assert (2, 3) in marked(locate(doc, "8 Gb için tRFC1 en az 350 ns'dir [1].", text=text))
    rows = [ln.strip("| ").split(" | ") for ln in table_of(doc).split("\n")]
    typed = [dict(parameter=r[0], symbol=r[1], min="", typ=r[3], max="", unit="ns", conditions=r[2], notes="") for r in rows[2:]]
    t = validate(ExtractedTable(1, "", rows[0], rows[2:], parameters=typed), doc.pages[1])
    assert t.status == "grounded" and all(p["verified"] for p in t.parameters), [p["evidence"]["reasons"] for p in t.parameters]


@pytest.mark.parametrize("blank", [False, True])
def test_a_value_of_another_parameter_is_never_verified(tmp_path, blank):
    """"8 Gb" stands in the rows of both parameters: 260 is printed beside it, for tRFC2. The wrong row was verified.
    blank: the table has no merged labels, the cells below a label are empty."""
    doc = load_pdf(pdf(tmp_path, (REFRESH, None if blank else REFRESH_SPANS)))
    printed = {("tRFC1", "4 Gb"): "260", ("tRFC1", "8 Gb"): "350", ("tRFC1", "16 Gb"): "350",
               ("tRFC2", "4 Gb"): "160", ("tRFC2", "8 Gb"): "260", ("tRFC2", "16 Gb"): "350"}
    for (symbol, density), right in printed.items():
        for value in ("160", "260", "350"):
            p = dict(parameter="Refresh cycle time" if symbol == "tRFC1" else "Fine granularity", symbol=symbol, min="",
                     typ=value, max="", unit="" if blank else "ns", conditions=density, notes="")
            got = validate(ExtractedTable(1, "", [], [], parameters=[p]), doc.pages[1]).parameters[0]
            assert got["verified"] == (value == right), (symbol, density, value, got["evidence"]["reasons"])


def test_swapped_columns_are_still_refused(tmp_path):
    g = load_pdf(pdf(tmp_path, (BINS, BINS_SPANS))).pages[1]
    assert ground_cell(g, "9.5", ["tRRD_L"], ["max"], ["DDR4-3200"]).status == "grounded"
    assert ground_cell(g, "9.5", ["tRRD_L"], ["min"], ["DDR4-3200"]).status == "conflict"
    assert ground_cell(g, "13.75", ["tRP"], ["min"], ["DDR4-2400"]).status == "conflict"


def test_rows_nothing_tells_apart_are_not_guessed(tmp_path):
    rows = [["Name", "Symbol", "Min"], ["First delay", "tAA", "13.75"], ["Second delay", "tBB", "13.75"]]
    doc = load_pdf(pdf(tmp_path, (rows, None)))
    rec = locate(doc, "Bu değer 13.75 ns'dir [1].")
    assert (rec["regions"], rec["reason"]) == ([], "tie"), "the first of them used to be marked"
    assert marked(locate(doc, "tBB 13.75 ns'dir [1].")) == [(2, 2)]


def test_a_one_letter_label_and_a_lone_digit(tmp_path):
    rows = [["Grade", "Latency", "Banks"], ["H", "5", "16"], ["L", "6", "16"]]
    doc = load_pdf(pdf(tmp_path, (rows, None)))
    assert marked(locate(doc, "L sınıfında 16 banka vardır [1].")) == [(2, 2)]
    assert (2, 1) in marked(locate(doc, "Grade L: Latency 6, Banks 16 [1]."))


FIRST = [["Parameter", "Symbol", "Min", "Max", "Unit"], ["Exit time", "tXS", "350", "-", "ns"]]
MORE = [["Refresh interval", "tREFI", "-", "7.8", "us"], ["Exit clock", "tXP", "6", "-", "ns"]]


@pytest.mark.parametrize("above", ["", "JEDEC Standard No. 79-4", "Table 7 (cont'd)"])
def test_a_table_that_goes_on_overleaf_keeps_its_header(tmp_path, above):
    path = pdf(tmp_path, (FIRST, None, 740), (MORE, None))
    if above:
        with pymupdf.open(str(path)) as d:
            d[1].insert_text((40, 70), above, fontsize=9)
            d.saveIncr()
    doc = load_pdf(path)
    text = table_of(doc, 2)
    assert text.startswith("| Parameter | Symbol | Min | Max | Unit |") and "| Refresh interval | tREFI | - | 7.8 | us |" in text
    rec = locate(doc, "tREFI en fazla 7.8 us'dir [1].", page=2)
    assert marked(rec) == [(0, 3)]
    assert [(r["page"], r["quote"]) for r in rec["regions"] if r["role"] == "header"] == [(1, "Max")]


def test_a_header_alone_at_the_foot_of_a_page_goes_with_the_rows_overleaf(tmp_path):
    """The first row of values was read as the names of the columns: "tREFI 7.8" lost its "Max"."""
    doc = load_pdf(pdf(tmp_path, (FIRST[:1], None, 780), (MORE, None)))
    text = table_of(doc, 2)
    assert text.startswith("| Parameter | Symbol | Min | Max | Unit |") and "| Refresh interval | tREFI | - | 7.8 | us |" in text
    rec = locate(doc, "tREFI en fazla 7.8 us'dir [1].", page=2)
    assert [(r["page"], r["quote"]) for r in rec["regions"] if r["role"] == "header"] == [(1, "Max")]


@pytest.mark.parametrize("other", [
    [["Signal", "Type", "Function", "Bank", "Note"], ["CK_t", "Input", "Clock", "-", "-"]],      # words
    [["7", "6", "5", "4", "3"], ["RFU", "MR", "OP", "BL", "CL"]]])                              # a register's bits
def test_another_table_overleaf_keeps_its_own_header(tmp_path, other):
    text = table_of(load_pdf(pdf(tmp_path, (FIRST, None, 740), (other, None))), 2)
    assert text.split("\n")[0] == "| " + " | ".join(other[0]) + " |"


@pytest.mark.parametrize("why", ["caption", "far from the end", "text after it", "further down"])
def test_a_header_of_numbers_is_not_taken_for_a_row_of_the_table_before(tmp_path, why):
    """"Speed | 2400 | 3200" under the "Min | Max" of the previous table would give every value a wrong meaning."""
    speeds = [["Speed", "Symbol", "2400", "3200", "Unit"], ["Delay", "tRRD", "4.9", "2.5", "ns"]]
    path = pdf(tmp_path, (FIRST, None, 90 if why == "far from the end" else 700 if why == "text after it" else 740),
               (speeds, None, 400 if why == "further down" else 90))
    with pymupdf.open(str(path)) as d:
        if why == "caption":
            d[1].insert_text((40, 70), "Table 8 - Delays by speed", fontsize=9)
        if why == "text after it":
            for k in range(6):
                d[0].insert_text((40, 765 + 11 * k), "The device leaves self refresh as described in this clause.", fontsize=8)
        d.saveIncr()
    assert table_of(load_pdf(path), 2).split("\n")[0] == "| Speed | Symbol | 2400 | 3200 | Unit |"


@pytest.mark.parametrize("turned", [0, 90, 180, 270])
def test_a_turned_page_loses_no_text_and_does_not_repeat_its_table(tmp_path, turned):
    """Tables were compared with text measured in another direction: paragraphs elsewhere on the page were dropped as
    if they stood in the table, and the table's words came a second time as loose text."""
    lines = [(60, "Table 3 Refresh")] + [(300 + 30 * k, f"Paragraph {k} of the text below the table.") for k in range(17)]
    doc = load_pdf(pdf(tmp_path, (REFRESH, REFRESH_SPANS), turned=turned, texts=lines))
    text = "\n".join(b.text for b in doc.blocks if b.kind != TABLE_KIND)
    at = [text.find(f"Paragraph {k} of") for k in range(17)]
    assert -1 not in at and at == sorted(at) and "tRFC1" not in text
    kinds = [b.kind for b in doc.blocks]
    assert kinds.index(TABLE_KIND) == 1, "after its caption, before the paragraphs"


def test_a_page_without_known_cells_is_searched_as_before(tmp_path):
    """An index written before the cells were kept, until its documents are read again."""
    rows = [["Parameter", "Symbol", "Min", "Max", "Unit"], ["Exit time", "tXS", "350", "-", "ns"]]
    doc = load_pdf(pdf(tmp_path, (rows, None)))
    for g in doc.pages.values():
        g.tables = []
    assert marked(locate(doc, "tXS en az 350 ns'dir [1].")) == [(1, 2)]


def test_an_older_program_reads_the_new_index(tmp_path):
    """The cells are an extra entry beside what older versions read: a shared library stays usable for them."""
    import json

    g = load_pdf(pdf(tmp_path, (REFRESH, REFRESH_SPANS))).pages[1]
    meta, blob = g.encode()
    assert set(json.loads(meta)) == {"w", "h", "m", "cb", "mbh", "rot", "tables"}
    back = PageGeom.decode(1, "", meta, blob)
    assert [t.keys for t in back.tables] == [t.keys for t in g.tables] and len(back.words) == len(g.words)


def test_an_ordinary_scan_reads_documents_of_an_older_version_again(tmp_path, cfg, sources, registry, clients, fake, monkeypatch):
    """Without a full rebuild, and without asking the vision model or embedding unchanged text a second time."""
    from techrag.ingest import pipeline
    from techrag.store import Store

    def cells(store):
        return {d.path: sum(len(g.tables) for n in range(1, d.n_pages + 1) if (g := store.page_geom(d.id, n)))
                for d in store.documents() if d.path.endswith(".pdf")}

    def scan():
        store = Store(cfg.db_path)
        report = pipeline.Ingestor(cfg, store, clients["embedder"], registry, llm=clients["llm"], vision=clients["vision"]).run()
        assert not report.failed, report.failed
        return cells(store)

    pdf(tmp_path, (REFRESH, REFRESH_SPANS)).rename(sources / "ddr" / "Refresh.pdf")
    encode = PageGeom.encode
    with monkeypatch.context() as old:
        old.setattr(pipeline, "READER_VERSION", 1)
        old.setattr(PageGeom, "encode", lambda g: (setattr(g, "tables", []), encode(g))[1])
        assert not any(scan().values())
    calls = len(fake.calls)
    assert scan()["ddr/Refresh.pdf"] == 1
    again = len(fake.calls)
    assert scan()["ddr/Refresh.pdf"] == 1 and len(fake.calls) == again, "and only once"
    assert again - calls <= 3, "answers of the models and unchanged embeddings are reused"
