"""Excel workbooks as sources: read as they are looked at, and cited by sheet and rows."""

import datetime as dt
import shutil

import openpyxl
import pytest
from fakeserver import sources_in
from openpyxl.comments import Comment

from techrag.ingest.excel import _areas, _shown
from techrag.ingest.loaders import SUPPORTED_SUFFIXES, load_document
from techrag.ingest.quality import PasswordProtected


@pytest.fixture()
def book(tmp_path):
    b = openpyxl.Workbook()
    s = b.active
    s.title = "Pinler"
    s["A1"] = "J3 konnektörü pin listesi"
    s.append([])
    s.append(["Pin", "Sinyal", "Yön", "Gerilim", "Tolerans"])
    for i in range(1, 61):
        s.append([i, f"SIG_{i:02d}", "IN" if i % 2 else "OUT", 3.3 if i % 3 else 1.8, 0.05])
    for r in range(4, 64):
        s[f"D{r}"].number_format, s[f"E{r}"].number_format = '0.0" V"', "0%"
    s["B17"].comment = Comment("Rev B'de RESET_n oldu", "x")
    t = b.create_sheet("Zamanlama")
    for row in (["Grup", "Parametre", "Min", "Max", "Birim"], ["Okuma", "tAA", 13.75, 18, "ns"], [None, "tRCD", 0.1 + 0.2, None, "ns"],
                ["Yazma", "tWR", 15, "=C4*2", "ns"]):
        t.append(row)
    t.merge_cells("A2:A3")
    t["H2"], t["I2"], t["H3"], t["I3"] = "Ayrı", "Tablo", "a", 7
    h = b.create_sheet("Gizli")
    h["A1"] = "eski değerler"
    h.sheet_state = "hidden"
    path = tmp_path / "Kart_Arayuz.xlsx"
    b.save(path)
    return path


def test_a_workbook_is_read_as_it_is_looked_at(book):
    doc = load_document(book)
    tables = [b for b in doc.blocks if b.kind == "table"]
    assert [b.text.split("\n")[0] for b in tables] == [
        "J3 konnektörü pin listesi - Pinler!A4:E28", "J3 konnektörü pin listesi - Pinler!A29:E53", "J3 konnektörü pin listesi - Pinler!A54:E63",
        "Zamanlama!A2:E4", "Zamanlama!H3:I3"], "each part says where it stands, in Excel's own counting"
    assert "| 14 | SIG_14 | OUT | 3.3 V | 5 % |" in tables[0].text and "| 60 | SIG_60 | OUT | 1.8 V | 5 % |" in tables[2].text
    assert "| Okuma | tRCD | 0.3 |  | ns |" in tables[3].text, "a merged cell counts for its rows; no binary noise"
    assert (doc.n_pages, doc.toc, {b.page for b in doc.blocks}) == (3, [(1, "Pinler", 1), (1, "Zamanlama", 2)], {1, 2})
    text = " ".join(b.text for b in doc.blocks)
    assert "Note at Pinler!B17: Rev B'de RESET_n oldu" in text and "eski değerler" not in text
    assert len(doc.warnings) == 2 and "Gizli" in doc.warnings[0] and "1 formula(s) have no stored result" in doc.warnings[1]


@pytest.mark.parametrize("value,fmt,want", [
    (0.05, "0%", "5 %"), (0.125, "0.0%", "12.5 %"), (13.75, '0.00" ns"', "13.75 ns"), (3.3, '#,##0.0\\ \\V', "3.3 V"), (1e-12, "0.00E+00", "1e-12"),
    (0.1 + 0.2, "General", "0.3"), (350, "General", "350"), (True, "General", "TRUE"), (None, "General", ""), ("a | b\nc", "@", "a ¦ b c"),
    (dt.datetime(2026, 3, 2), "yyyy", "2026-03-02"), (dt.datetime(2026, 3, 2, 9, 5), "yyyy", "2026-03-02 09:05")])
def test_values_as_excel_shows_them(value, fmt, want):
    assert _shown(value, fmt) == want


def test_tables_side_by_side_and_below_each_other():
    x = "x"
    assert _areas([[x, x, "", x], [x, x, "", x], ["", "", "", ""], ["", x, x, ""]]) == [(0, 1, 0, 1), (0, 1, 3, 3), (3, 3, 1, 2)]
    assert _areas([["", ""]]) == []


def test_what_cannot_be_read_says_so(tmp_path):
    (tmp_path / "locked.xlsx").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(500))
    with pytest.raises(PasswordProtected):
        load_document(tmp_path / "locked.xlsx")
    (tmp_path / "cut.xlsx").write_bytes(b"PK\x03\x04 nothing")
    with pytest.raises(ValueError, match="not a readable workbook"):
        load_document(tmp_path / "cut.xlsx")
    assert {".xlsx", ".xlsm"} <= SUPPORTED_SUFFIXES


def test_a_question_about_a_pin(book, cfg, engine, fake):
    from techrag.ingest.pipeline import Ingestor

    (cfg.sources_dir / "gen").mkdir(exist_ok=True)
    shutil.copy(book, cfg.sources_dir / "gen" / book.name)
    rep = Ingestor(cfg, engine.shared, engine.embedder, engine.domains).run()
    assert not rep.failed
    fake.answer = lambda msgs, tools: {"content": "J3 konnektörünün 14. pini SIG_14 sinyalidir, gerilimi 3.3 V'tur [%d]." % next(
        k for k, s in sources_in(msgs).items() if "| 14 | SIG_14" in s)}
    out = engine.ask("Kart arayüzünde J3 konnektörü pin 14 SIG_14 gerilimi nedir?")
    src = next(s for s in out["sources"] if s["cited"])
    assert out["verification"]["status"] == "supported" and src["section"] == "Pinler" and src["page_start"] == 1
    assert "Pinler!A4:E28" in src["text"], "the rows it stands in"
