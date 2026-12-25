"""Tables without ruling lines (techrag/ingest/unruled.py): read by where the words stand - and left as text where that is not clear."""

import pymupdf
import pytest

from techrag.geometry import PageGeom
from techrag.ingest import pagekind, unruled
from techrag.ingest.loaders import TABLE_KIND, load_pdf
from test_table_cells import locate

HEAD = ["Parameter", "Symbol", "Min", "Max", "Unit"]
ROWS = [["Refresh cycle time", "tRFC", "295", "-", "ns"], ["Refresh interval", "tREFI", "", "7.8", "us"], ["Write recovery time", "tWR", "15", "", "ns"],
        ["Supply voltage", "VDD", "1.06", "1.17", "V"]]
AT = (60, 200, 280, 340, 400)
CAPTION, AFTER = "Table 7 - Timing", "The controller shall observe these limits in every mode of operation and at every temperature."


def page_of(lines, font="helv", size=9, lines_at=(), path=None):
    """``lines``: (y, [texts], [x of each])."""
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    for y, texts, xs in lines:
        for text, x in zip(texts, xs):
            if text:
                page.insert_text((x, y), text, fontname=font, fontsize=size)
    for y in lines_at:
        page.draw_line((58, y), (430, y))
    if path:
        doc.save(path)
        return path
    return page


def table(rows=ROWS, head=HEAD, at=AT, step=16, top=100, caption=CAPTION, after=AFTER):
    out = [(top - 26, [caption], [60]), (top, head, at)]
    out += [(top + step * (i + 1), r, at) for i, r in enumerate(rows)]
    return [*out, (top + step * (len(rows) + 1) + 14, [after], [60])]


def read(lines, **kw):
    page = page_of(lines, **kw)         # (kept: a page is gone with its document)
    return [(f.header, f.body) for f in unruled.find(page.get_text("words"))]


def test_a_table_set_with_white_space_alone():
    assert read(table()) == [(HEAD, ROWS)], "an empty cell stays empty: 7.8 is a maximum"
    assert read(table(), font="cour", size=8) == [(HEAD, ROWS)]


def test_it_is_a_table_of_the_document_and_no_word_is_lost(tmp_path):
    doc = load_pdf(page_of(table(), path=tmp_path / "t.pdf"))
    assert [b.kind for b in doc.blocks] == ["text", TABLE_KIND, "text"]
    assert [b.text.strip() for b in doc.blocks if b.kind != TABLE_KIND] == [CAPTION, AFTER]
    text = doc.blocks[1].text
    assert text.startswith("| Parameter | Symbol | Min | Max | Unit |\n") and "| Refresh interval | tREFI |  | 7.8 | us |" in text


def test_a_value_is_tied_to_its_heading_and_shown_there(tmp_path):
    doc = load_pdf(page_of(table(), path=tmp_path / "t.pdf"))
    rec = locate(doc, "tREFI en fazla 7.8 us'dir [1].")
    assert [(r["role"], r["quote"]) for r in rec["regions"] if r["role"] in ("value", "header")] == [("value", "7.8"), ("header", "Max")]
    x0, y0, x1, y1 = next(r for r in rec["regions"] if r["role"] == "value")["rects"][0]
    assert x0 * 612 < 345 < x1 * 612 + 5 and y0 * 792 < 130 < y1 * 792


@pytest.mark.parametrize("rules", [(90, 104, 172), (104,), (88, 90, 104, 106, 172)])
def test_lines_only_above_and_below_the_rows(tmp_path, rules):
    """Four rows lay in one cell: "| 295 15 1.06 | 7.8 1.17 |" - whose 7.8 is it?"""
    doc = load_pdf(page_of(table(), lines_at=rules, path=tmp_path / "t.pdf"))
    tables = [b.text for b in doc.blocks if b.kind == TABLE_KIND]
    assert len(tables) == 1 and "| Refresh interval | tREFI |  | 7.8 | us |" in tables[0] and "| Supply voltage | VDD | 1.06 | 1.17 | V |" in tables[0]


def test_a_line_under_every_row(tmp_path):
    """The library puts the whole row into its first cell then."""
    doc = load_pdf(page_of(table(), lines_at=[90, 104, *(104 + 16 * (i + 1) for i in range(4))], path=tmp_path / "t.pdf"))
    assert "| Write recovery time | tWR | 15 |  | ns |" in next(b.text for b in doc.blocks if b.kind == TABLE_KIND)


def test_headings_over_groups_of_columns():
    at = (60, 180, 240, 330, 390, 470)
    head = ["Parameter", "Min", "Max", "Min", "Max", "Unit"]
    rows = [["CAS latency", "13.7", "16.0", "13.3", "15.6", "ns"], ["Clock period", "0.41", "0.62", "0.35", "0.41", "ns"], ["Skew", "", "25", "", "20", "ps"]]
    lines = [(100, ["DDR5-4800", "DDR5-5600"], [195, 345]), *[(y + 12, t, x) for y, t, x in table(rows, head, at)[1:]]]
    assert read(lines) == [(["Parameter", "DDR5-4800 / Min", "DDR5-4800 / Max", "DDR5-5600 / Min", "DDR5-5600 / Max", "Unit"], rows)]
    assert read(lines[1:]) == [], "Min, Max, Min, Max - of what? Without the names above them it stays text"
    askew = [(100, ["DDR5-4800", "DDR5-5600"], [120, 420]), *lines[1:]]
    assert read(askew) == [], "names that stand over the middle of no group"


def test_headings_of_several_lines_and_rows_of_two():
    lines = [(80, ["Refresh", "Write"], [200, 300]), (91, ["Parameter", "interval", "recovery"], [60, 200, 300]),
             (112, ["Normal temperature", "7.8", "15"], [60, 200, 300]), (130, ["Extended temperature", "3.9", "15"], [60, 200, 300]), (141, ["range of the case"], [60]),
             (159, ["Self refresh", "1.95", "30"], [60, 200, 300])]
    assert read(lines) == [(["Parameter", "Refresh interval", "Write recovery"],
                            [["Normal temperature", "7.8", "15"], ["Extended temperature range of the case", "3.9", "15"], ["Self refresh", "1.95", "30"]])]


def test_long_names_are_no_column_of_running_text():
    names = ["Response time of the remote terminal", "Gap between two messages on the bus", "Stub length with transformer coupling only", "Fault isolation resistance of each leg",
             "Cable shield coverage of the stub", "Common mode rejection of the terminal input", "Rise time", "Noise rejection of the bus receiver"]
    rows = [[n, str(4 + i), f"{12 + i}.0", "us"] for i, n in enumerate(names)]
    assert read(table(rows, ["Characteristic", "Min", "Max", "Unit"], (60, 260, 320, 380))) == [(["Characteristic", "Min", "Max", "Unit"], rows)]


def test_the_name_of_a_group_of_rows_stays_in_its_place():
    rows = [["Refresh parameters", "", "", "", ""], *ROWS[:2], ["Electrical levels", "", "", "", ""], ROWS[3], ROWS[2]]
    assert read(table(rows)) == [(HEAD, rows)]


@pytest.mark.parametrize("numbers", [["2400", "2666", "3200"], ["7", "6", "5"], ["2007", "2008", "2009"]])
def test_numbers_as_headings(numbers):
    rows = [["CAS latency", "13.7", "13.5", "13.2"], ["Clock period", "0.83", "0.75", "0.62"], ["Skew", "40", "35", "30"]]
    assert read(table(rows, ["Speed", *numbers], AT[:4])) == [(["Speed", *numbers], rows)]


def test_a_typewritten_table_with_dots_and_dashes():
    lines = [(100, ["Proportion", "1.0", "1.5", "2.0"], [60, 260, 320, 380]), (112, ["-" * 60], [60])]
    lines += [(124 + 12 * i, [f"0.{95 - i} ..................", str(80 - i), str(120 - i), str(160 - i)], [60, 260, 320, 380]) for i in range(5)]
    assert read(lines, font="cour", size=9) == [(["Proportion", "1.0", "1.5", "2.0"], [[f"0.{95 - i}", str(80 - i), str(120 - i), str(160 - i)] for i in range(5)])]


def test_a_table_beside_running_text_of_another_column(tmp_path):
    prose = [(80 + 12 * i, ["the device shall respond to every valid command"], [330]) for i in range(20)]
    at = (40, 150, 200, 250)
    rows = [["Refresh", "295", "350", "ns"], ["Write", "15", "18", "ns"], ["Skew", "2", "4", "ns"]]
    page = [(100, ["Name", "Min", "Max", "Unit"], at), *[(116 + 16 * i, r, at) for i, r in enumerate(rows)]]
    assert read([*prose, *page]) == [(["Name", "Min", "Max", "Unit"], rows)]
    doc = load_pdf(page_of([*prose, *page], path=tmp_path / "t.pdf"))
    assert sum(b.text.count("valid command") for b in doc.blocks) == 20


@pytest.mark.parametrize("why,lines", [
    ("no headings", table()[2:]),
    ("a table of contents", [(100, ["Section", "Title", "Page"], [60, 120, 400]), *[(116 + 14 * i, [f"4.{i}", f"Timing of part {i}", str(20 + i)], [60, 120, 400]) for i in range(6)]]),
    ("dots to the page", [(100 + 14 * i, [f"4.{i} Timing of part ....................", str(20 + i)], [60, 400]) for i in range(8)]),
    ("running text", [(100 + 12 * i, ["The value of 12 us applies to the terminal and 5 V to the bus in all modes of operation"], [60]) for i in range(12)]),
    ("words in columns", [(100 + 14 * i, w, [60, 200, 340]) for i, w in enumerate([["Name", "Street", "Town"], ["ACME", "Main road", "Ankara"], ["Beta", "First road", "Izmir"], ["Gama", "Hill", "Bursa"]])]),
    ("a first row of words that may be a heading", table([["Command", "CMD", "see text", "see text", "clocks"], *ROWS])),
    ("two tables side by side", [(100, [*HEAD[:3], *HEAD[:3]], [40, 130, 190, 300, 390, 450]),
                                 *[(116 + 16 * i, [*r[:2], "1", *r[:2], "2"], [40, 130, 190, 300, 390, 450]) for i, r in enumerate(ROWS)]]),
    ("a column without a heading", table(head=["Parameter", "", "Min", "Max", "Unit"]))])
def test_what_is_not_clear_stays_text(why, lines):
    assert read(lines) == [], why


def test_the_words_of_a_page_are_all_kept_where_nothing_is_found(tmp_path):
    doc = load_pdf(page_of(table(head=["", "", "", "", ""]), path=tmp_path / "t.pdf"))
    assert all(b.kind != TABLE_KIND for b in doc.blocks) and "7.8" in " ".join(b.text for b in doc.blocks)


def test_a_real_ruled_table_is_left_to_its_lines():
    boxes = [[(60, 100, 200, 116), (200, 100, 280, 116)], [(60, 116, 200, 132), (200, 116, 280, 132)]]
    words = [(62, 102, 90, 112, "tRFC"), (202, 102, 220, 112, "295"), (62, 118, 90, 128, "tWR"), (202, 118, 220, 128, "15")]
    assert not unruled.crowded(boxes, words)
    assert unruled.crowded([[(60, 100, 200, 132), (200, 100, 280, 132), (280, 100, 360, 132)]],
                           [*words, (282, 102, 300, 112, "350"), (282, 118, 300, 128, "18")]), "two columns with two values each"


def test_dotted_lines_without_a_name_make_no_page_unreadable():
    """A page of budget tables was dropped as a whole: its dots came as replacement characters, more than all letters."""
    words = [[0, 0, 0, 0, w] for w in ("Total outlays by category and year " * 4).split()] + [[0, 0, 0, 0, "\ufffd" * 60] for _ in range(20)]
    assert not pagekind.nonsense(words) and not pagekind.garbled(words)
    assert pagekind.nonsense([[0, 0, 0, 0, "\ufffd\ue012\ufffd\ue0a1x"] for _ in range(30)])


def test_a_name_that_stands_for_several_rows_ties_no_value_to_it(tmp_path):
    rows = [["", "", "4 Gb", "260", "ns"], ["Refresh cycle", "tRFC1", "8 Gb", "350", "ns"], ["", "", "16 Gb", "550", "ns"], ["Write recovery", "tWR", "-", "15", "ns"]]
    doc = load_pdf(page_of(table(rows, ["Parameter", "Symbol", "Density", "Value", "Unit"]), path=tmp_path / "t.pdf"))
    assert "|  |  | 16 Gb | 550 | ns |" in doc.blocks[1].text, "the rows are read as printed, no name is filled in"
    assert not doc.pages[1].tables


def test_the_places_survive_the_index(tmp_path):
    doc = load_pdf(page_of(table(), path=tmp_path / "t.pdf"))
    geom = doc.pages[1]
    again = PageGeom.decode(1, geom.label, *geom.encode())
    assert len(again.tables) == 1 and [c is None for c in again.tables[0].rows[1]] == [False, False, True, False, False]
