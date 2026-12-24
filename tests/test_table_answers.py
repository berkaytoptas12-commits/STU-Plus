"""An answer's tables and the many ways to write a value: a row is checked with its headings, a unit is found however it is
written, and a value of another parameter's row is never verified in a table without lines either."""

import json

import pymupdf
import pytest
from fakeserver import sources_in

from techrag.ingest.loaders import load_pdf
from techrag.ingest.vlm import ExtractedTable, validate
from techrag.plain import checkable, readable
from techrag.retrieval import Passage
from techrag.tools import SourceRegistry
from techrag.verify import deterministic_check, parse_answer

PROSE = "The refresh cycle time tRFC is 350 ns. The supply VDD is 1.2 V."
TABLE = "Table 3 Timing\n| Parameter | Min | Max | Unit |\n|---|---|---|---|\n| tRFC | 295 | - | ns |\n| tREFI | - | 7.8 | us |\n| tXS | 305 | 295 | ns |"


def check(source, answer, kind="text", **extra):
    reg = SourceRegistry()
    reg.add_passage(Passage(1, "JESD79-5", "a.pdf", "ddr", "3", 6, 6, kind, source, 1.0, [1], [1], ["DDR5"], "base", "B"))
    claims = parse_answer(answer).claims
    deterministic_check(claims, reg)
    return claims


def codes(source, answer):
    return [k["code"] for c in check(source, answer) for k in c.codes]


@pytest.mark.parametrize("text,want", [
    (r"Süre $t_{RFC}$ en az \(350\,ns\) olmalıdır.", "Süre tRFC en az 350 ns olmalıdır."),
    (r"$V_{DDQ} \leq 1.2\,\text{V} \pm 5\%$", "VDDQ ≤ 1.2 V ± 5%"), (r"$350\,\mu\text{s}$ ve $5\,\mu s$", "350 µs ve 5 µs"),
    (r"$\frac{V_{DD}}{2}$, $\frac{t_{CK}+1}{2}$", "VDD/2, (tCK+1)/2"), (r"85^\circ C, $85^{\circ}\text{C}$", "85°C, 85°C"),
    ("t<sub>RFC</sub> 10<sup>-12</sup> 5&nbsp;mm<sup>2</sup>", "tRFC 10^-12 5 mm²"), (r"R = 120\,\Omega", "R = 120 Ω"),
    (r"$\text{tWTR\_L} = 7.5$ ns", "tWTR_L = 7.5 ns"),
    # nothing to read: left alone
    ("CK_t ve tWTR_L, 2*3", "CK_t ve tWTR_L, 2*3"), ("Fiyat $5 ve $6 arası", "Fiyat $5 ve $6 arası"), (r"C:\temp\log", r"C:\temp\log"),
    ("`$x_1$` ve\n```\n$a_b$\n```", "`$x_1$` ve\n```\n$a_b$\n```")])
def test_formulas_become_ordinary_text(text, want):
    assert readable(text) == want


@pytest.mark.parametrize("text,want", [
    ("**350** us", "350 us"), ("`350` us", "350 us"), ("*350* ns", "350 ns"), ("350 (us)", "350 us"), ("350 mikrosaniyedir", "350 mikrosaniye"),
    ("1,2 milivolttur", "1,2 milivolt"), ("5 saniyeden", "5 saniye"), ("1E-12 ve 10⁻¹² ve 1 x 10^-12", "10^-12 ve 10^-12 ve 10^-12"),
    ("1Fh, 0x1F, 20h", "0x1F, 0x1F, 0x20"),
    ("3 voltaj seviyesi, 20 metrekare, Tablo 3 (A), BL 16 (min)", "3 voltaj seviyesi, 20 metrekare, Tablo 3 (A), BL 16 (min)")])
def test_one_spelling_for_the_check(text, want):
    assert checkable(text) == want


@pytest.mark.parametrize("value", [
    "$350\\,\\mathrm{%s}$", "**350** %s", "`350` %s", "350&nbsp;%s", "350 (%s)", "350 %s"])
def test_a_wrong_unit_is_stopped_however_it_is_written(value):
    assert codes(PROSE, readable(f"tRFC {value % 'us'} olmalıdır [1].")) == ["value_not_found"]
    assert codes(PROSE, readable(f"tRFC {value % 'ns'} olmalıdır [1].")) == []


def test_unit_words_with_turkish_endings():
    assert codes(PROSE, "tRFC 350 nanosaniyedir [1].") == [] and codes(PROSE, "VDD 1,2 volttur [1].") == []
    assert codes(PROSE, "tRFC 350 mikrosaniyedir [1].") == ["value_not_found"] == codes(PROSE, "VDD 1,2 milivolttur [1].")


def row(head, cells):
    return f"| {' | '.join(head)} |\n|{'---|' * len(head)}\n| {' | '.join(cells)} |"


@pytest.mark.parametrize("head,cells,want", [
    (["Parametre", "Min", "Birim"], ["tRFC", "295", "ns [1]"], []),
    (["Parametre", "Min (ns)"], ["tRFC", "295 [1]"], []), (["Parametre", "En az [us]"], ["tRFC", "0,295 [1]"], []),
    (["Parametre", "Min ns"], ["tRFC", "295 [1]"], []), (["Parametre", "Değer"], ["tRFC", "295 ns [1]"], []),
    (["Parametre", "Min", "Max"], ["tREFI", "-", "7,8 us [1]"], []),
    # the unit of the heading or of its own cell belongs to the value
    (["Parametre", "Min (us)"], ["tRFC", "295 [1]"], ["value_not_found"]),
    (["Parametre", "Min", "Birim"], ["tRFC", "295", "us [1]"], ["value_not_found"]),
    # and so does the column
    (["Parametre", "Min", "Max"], ["tRFC", "-", "295 ns [1]"], ["value_other_column"]),
    (["Parametre", "En fazla (ns)"], ["tRFC", "295 [1]"], ["value_other_column"]),
    (["Parametre", "Tipik"], ["tREFI", "7.8 us [1]"], ["value_other_column"]),
    # tXS lists 295 as its maximum: the row's own label decides
    (["Parametre", "Max"], ["tXS", "295 ns [1]"], []), (["Parametre", "Min"], ["tXS", "295 ns [1]"], ["value_other_column"])])
def test_a_row_is_checked_with_its_headings(head, cells, want):
    assert codes(TABLE, row(head, cells)) == want


def test_a_column_is_only_contradicted_by_what_the_source_shows():
    assert codes(TABLE + "\nThe maximum refresh time of 295 ns applies.", row(["Parametre", "Max"], ["tRFC", "295 ns [1]"])) == [], \
        "running text gives the number too: its column cannot be told, the judge decides"
    assert codes(PROSE, row(["Parametre", "Max"], ["tRFC", "350 ns [1]"])) == []


def test_what_the_judge_reads_of_a_row():
    c = check(TABLE, row(["Parametre", "Min", "Max (us)"], ["tREFI", "-", "7.8 [1]"]))[0]
    assert c.as_read() == "(table row, heading: cell) Parametre: tREFI | Max (us): 7.8 [1]"
    assert check(PROSE, "tRFC 350 ns [1].")[0].as_read() == "tRFC 350 ns [1]."
    other = check(TABLE, row(["Parametre", "Max", "Min (us)"], ["tREFI", "-", "7.8 [1]"]))[0]
    assert c.text == other.text and c.key != other.key, "the same row under other headings is another statement"
    after = parse_answer(row(["A", "Min"], ["x", "1 ns [1]"]) + "\n\nVDD 1.2 V [1].").claims
    assert after[-1].header == [], "the headings end with the table"


def test_a_value_under_the_wrong_heading_never_reaches_the_answer(engine, fake):
    """The statement passed as verified: the judge was shown the row without its headings."""
    seen = []

    def answer(msgs, tools):
        src = sources_in(msgs)
        n = next((k for k, s in src.items() if "| tRFC | 295" in s), next(k for k, s in src.items() if "295 ns" in s))
        return {"content": f"DDR5 değerleri aşağıdadır:\n\n| Parametre | Min (ns) | Max (us) |\n|---|---|---|\n| tRFC | - | 295 [{n}] |\n"
                           f"| tRFC | 295 [{n}] | - |"}

    def judge(msgs):
        import re
        seen.append(msgs[-1]["content"])
        return json.dumps({"verdicts": [{"id": int(i), "verdict": "supported", "reason": ""} for i in re.findall(r"^CLAIM (\d+)", msgs[-1]["content"], re.M)]})
    fake.answer, fake.judge = answer, judge
    out = engine.ask("DDR5 tRFC değeri nedir?")
    assert "| tRFC | - | 295" not in out["answer"] and "| tRFC | 295 [" in out["answer"]
    assert any("Min (ns): 295" in s for s in seen)


@pytest.mark.parametrize("centred", [False, True])
def test_another_parameters_value_in_a_table_without_lines(tmp_path, centred):
    names = [("Refresh cycle", "tRFC1"), ("Fine granularity", "tRFC2")]
    values = {("tRFC1", "4 Gb"): "260", ("tRFC1", "8 Gb"): "350", ("tRFC1", "16 Gb"): "550",
              ("tRFC2", "4 Gb"): "160", ("tRFC2", "8 Gb"): "261", ("tRFC2", "16 Gb"): "351"}
    d = pymupdf.open()
    page = d.new_page()

    def put(r, c, text):
        page.insert_text((60 + 95 * c, 120 + 18 * r), text, fontsize=9)
    for c, x in enumerate(("Parameter", "Symbol", "Density", "Value", "Unit")):
        put(0, c, x)
    for k, (name, sym) in enumerate(names):
        for i, dens in enumerate(("4 Gb", "8 Gb", "16 Gb")):
            r = 1 + 3 * k + i
            if i == (1 if centred else 0):
                put(r, 0, name)
                put(r, 1, sym)
            for c, x in ((2, dens), (3, values[sym, dens]), (4, "ns")):
                put(r, c, x)
    path = tmp_path / "u.pdf"
    d.save(str(path))
    geom = load_pdf(path).pages[1]
    assert not geom.tables
    right = 0
    for name, sym in names:
        for dens in ("4 Gb", "8 Gb", "16 Gb"):
            for v in values.values():
                p = dict(parameter=name, symbol=sym, min="", typ=v, max="", unit="ns", conditions=dens, notes="")
                ok = validate(ExtractedTable(1, "", [], [], parameters=[p]), geom).parameters[0]["verified"]
                assert not ok or v == values[sym, dens], (sym, dens, v)
                right += ok
    assert right == (2 if centred else 6), "names centred over their rows leave the rows beside them unsure"
