"""Requirements, table values and the differences of two documents, read without a model (techrag/facts.py)."""

import copy
import io
import random
import shutil
from types import SimpleNamespace

import openpyxl
import pymupdf
import pytest
from fastapi.testclient import TestClient

from techrag import facts, sheets
from techrag.server import create_app


def chunk(text, kind="text", page=1, last=None, section="4 Requirements > 4.2 Timing", overlap=0, doc=1):
    return SimpleNamespace(doc_id=doc, kind=kind, page_start=page, page_end=last or page, section=section, overlap=overlap, text=text)


# ---------------------------------------------------------------------------------------------- requirements

@pytest.mark.parametrize("text,kind", [
    ("The terminal shall respond within 12.0 us.", "must"), ("The bus must not be driven during reset.", "never"), ("Operation above 125 C is not permitted.", "never"),
    ("A pull-up resistor should be used.", "should"), ("Shielding is required.", "must"), ("Denetleyici 12 us içinde yanıt vermelidir.", "must"),
    ("Bu maddenin temeli ölçümdür.", ""), ("Hat sürülmemelidir.", "never"), ("Ekranlı kablo önerilir.", "should"),
    ("The terminal may respond earlier.", ""), ("The bus has two conductors.", ""), ('The word "shall" indicates a mandatory requirement.', ""),
    ("The term shall is used for requirements.", "")])
def test_what_a_sentence_demands(text, kind):
    assert facts.kind_of(text) == kind


def test_requirements_with_their_paragraph_list_and_page():
    got = facts.requirements([
        chunk("The terminal shall respond within 12.0 us at 85 °C. This is general information. It shall not\nrepeat the word.\n\nThe unit shall provide:\n\n"
              "a) a power-on self test;\n\nb) a fault output.\n\nThe rest is information."),
        chunk("The rest is information. The cable shall be shielded and", overlap=25, page=2),
        chunk("grounded at both ends.", page=3),
        chunk("| Item | Requirement |\n|---|---|\n| Fuse | The fuse shall open within 10 ms |\n| Lamp | green |", "table", 4, section="5 Parts"),
        chunk("The terminal shall respond within 12.0 us at 85 °C.", page=9, section="Annex A Summary")])
    assert [(r.number, r.title, r.page, r.kind, r.text) for r in got] == [
        ("4.2", "Timing", 1, "must", "The terminal shall respond within 12.0 us at 85 °C."), ("4.2", "Timing", 1, "never", "It shall not repeat the word."),
        ("4.2", "Timing", 1, "must", "The unit shall provide:\na) a power-on self test;\nb) a fault output."),
        ("4.2", "Timing", 2, "must", "The cable shall be shielded and grounded at both ends."),
        ("5", "Parts", 4, "must", "Fuse | The fuse shall open within 10 ms"),
        ("Annex A", "Summary", 9, "must", "The terminal shall respond within 12.0 us at 85 °C.")]


# ---------------------------------------------------------------------------------------------------- values

BINS = "Table 7 Speed bins\n| Parameter | Symbol | DDR5-4800 | DDR5-5600 | Unit |\n|---|---|---|---|---|\n| Read latency | tAA | 16.6 | 16.4 | ns |"
DENS = "Table 9 Refresh\n| Parameter | Symbol | Density | Min (ns) | Max |\n|---|---|---|---|---|\n| Refresh cycle time | tRFC1 | 8 Gb | 195 | - |\n| Refresh cycle time | tRFC1 | 16 Gb | 295 | - |"


def test_which_columns_hold_values():
    bins, dens = facts.rows([chunk(BINS, "table")])[0], facts.rows([chunk(DENS, "table")])[1]
    assert (bins.caption, facts.value_columns(bins), facts.value_columns(dens)) == ("Table 7 Speed bins", [2, 3], [3, 4])
    assert facts._name(dens) == ("Refresh cycle time · tRFC1 · 16 Gb", "refreshcycletime\x1ftrfc1\x1f16gb", "trfc1\x1f16gb"), "a density is a condition, not a value"
    assert [c for c in ("tRFC1", "t RFC", "VDD", "tWTR_L", "REFRESH to ACT time", "8 Gb", "Read latency") if facts._symbol(c)] == ["tRFC1", "t RFC", "VDD", "tWTR_L"]


def test_a_name_in_several_tables_and_rows_of_one_symbol():
    """Every value that differs is told, not the first of a name only; rows that share a symbol and differ in their words stay apart."""
    def table(*vals):
        return [chunk(f"Table {i}\n| Parameter | Symbol | Min | Unit |\n|---|---|---|---|\n| {n} | {s} | {v} | ns |", "table", i) for i, (n, s, v) in enumerate(vals, 1)]
    a = table(("Read latency", "tAA", 16.6), ("Read latency", "tAA", 14.1), ("READ setup", "READ", 3), ("READ hold", "READ", 4), ("Gone", "tX", 9))
    b = table(("Read latency", "tAA", 16.0), ("Read latency", "tAA", 14.0), ("READ setup", "READ", 3), ("READ hold", "READ", 5), ("Came", "tY", 9))
    d = facts.compare(a, b)["values"]
    assert [(x["old"]["value"], x["new"]["value"], x["new"]["page"]) for x in d["changed"]] == [("16.6 ns", "16.0 ns", 1), ("14.1 ns", "14.0 ns", 2), ("4 ns", "5 ns", 4)]
    assert d["same"] == 1 and [x["label"] for x in d["removed"]] == ["Gone · tX"] and [x["label"] for x in d["added"]] == ["Came · tY"]


def test_the_same_value_written_otherwise_is_no_change():
    a = [chunk(DENS, "table"), chunk(BINS, "table")]
    b = [chunk(DENS.replace("Refresh cycle time", "REFRESH to ACT time").replace("Min (ns)", "Minimum").replace("Max |", "Max | Unit |").replace("|---|---|---|---|---|", "|---|---|---|---|---|---|")
               .replace("195 | - |", "0.195 | - | us |").replace("295 | - |", "350 | - | ns |"), "table", 3), chunk(BINS.replace("16.4", "16,4"), "table", 4)]
    d = facts.compare(a, b)["values"]
    assert [(x["old"]["value"], x["new"]["value"], x["new"]["label"], x["new"]["page"]) for x in d["changed"]] == [("295 ns", "350 ns", "REFRESH to ACT time · tRFC1 · 16 Gb", 3)]
    assert d["same"] == 3 and not d["added"] and not d["removed"]


def test_reworded_added_and_removed_requirements():
    a = [chunk("The terminal shall respond within 12.0 us. The shield shall be grounded at one end. A spare pin shall be reserved for test.")]
    b = [chunk("The terminal shall respond within 14.0 us. The shield shall be grounded at one end. Firmware images shall be signed before installation.", page=2)]
    r = facts.compare(a, b)["requirements"]
    assert [x["diff"] for x in r["changed"]] == [[("=", "The terminal shall respond within"), ("-", "12.0"), ("+", "14.0"), ("=", "us.")]]
    assert [x["text"] for x in r["added"]] == ["Firmware images shall be signed before installation."]
    assert [x["text"] for x in r["removed"]] == ["A spare pin shall be reserved for test."] and r["same"] == 1


# ----------------------------------------------------------------------------- two revisions as real documents

def standard(secs, path):
    html = "<h1>MIL-STD-9999 Data Bus</h1>"
    for s in secs:
        html += f"<h2>{s['no']} {s['title']}</h2>" + "".join(f"<p>{q}</p>" for q in s["reqs"])
        html += f"<p>Table {s['no']} Limits</p><table><tr><th>Parameter</th><th>Symbol</th><th>Min</th><th>Max</th><th>Unit</th></tr>" + "".join(
            "<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in s["rows"]) + "</table>"
    story = pymupdf.Story(f"<html><body>{html}</body></html>", user_css="body{font-family:sans-serif;font-size:10pt} table{border-collapse:collapse} td,th{border:0.7pt solid #000;padding:2pt 5pt}")
    buf, more = io.BytesIO(), 1
    w = pymupdf.DocumentWriter(buf)
    page = pymupdf.paper_rect("a4")
    while more:
        dev = w.begin_page(page)
        more, _ = story.place(page + (60, 60, -60, -60))
        story.draw(dev)
        w.end_page()
    w.close()
    path.write_bytes(buf.getvalue())


@pytest.fixture()
def revisions(cfg, engine, tmp_path):
    from techrag.ingest.pipeline import Ingestor

    r = random.Random(3)
    who, what = ["remote terminal", "bus controller", "stub coupler", "receiver"], ["respond to a valid command", "reject common mode signals", "indicate an error"]
    a = [{"no": f"{i}.{j}", "title": f"{r.choice(who).title()} Limits {i}{j}",
          "reqs": [f"The {r.choice(who)} {r.choice(['shall', 'shall not'])} {r.choice(what)} within {i * 100 + j * 10 + k} us after the last bit." for k in range(4)],
          "rows": [[f"{r.choice(who).capitalize()} delay {i}.{j}.{q}", f"t{r.choice('ABCD')}{r.choice('KLMN')}{i}{j}{q}", f"{r.uniform(1, 90):.2f}", f"{r.uniform(100, 400):.1f}", "ns"]
                   for q in range(5)]} for i in range(1, 6) for j in range(1, 4)]
    b = copy.deepcopy(a)
    b[2]["rows"][1][2], b[7]["rows"][3][3], b[14]["rows"][0][2] = "99.99", "777.7", "0.5"
    gone = b[9]["rows"].pop()
    b[4]["reqs"][2] = b[4]["reqs"][2].replace(" us ", " ms ")
    lost = b[11]["reqs"].pop(0)
    b.append({"no": "6.1", "title": "Cybersecurity", "reqs": ["Firmware images shall be signed before installation."], "rows": [["New limit", "tNEW", "7.5", "9.5", "ns"]]})
    (cfg.sources_dir / "mil").mkdir()
    for name, secs in (("MIL-STD-9999A_Bus.pdf", a), ("MIL-STD-9999B_Bus.pdf", b)):
        standard(secs, tmp_path / name)
        shutil.copy(tmp_path / name, cfg.sources_dir / "mil" / name)
    rep = Ingestor(cfg, engine.shared, engine.embedder, engine.domains).run()
    assert not rep.failed
    docs = sorted((d for d in engine.store.documents() if "9999" in d.path), key=lambda d: d.path)
    return SimpleNamespace(a=a, b=b, docs=docs, gone=gone, lost=lost, store=engine.store)


def test_two_revisions_differ_where_they_were_changed_and_nowhere_else(revisions):
    st, (old, new) = revisions.store, revisions.docs
    all_reqs = {q for s in revisions.a for q in s["reqs"]}
    got = facts.requirements(st.doc_chunks(old.id), lambda p: st.page_geom(old.id, p))
    assert {r.text for r in got} == all_reqs and all(r.number == next(s["no"] for s in revisions.a if r.text in s["reqs"]) for r in got)
    assert all(st.page_geom(old.id, r.page).locate_text(r.text).status != "not_found" for r in got), "each with its page"
    d = facts.compare(st.doc_chunks(old.id), st.doc_chunks(new.id))
    v = d["values"]
    assert sorted((x["new"]["cells"][1], x["new"]["column"], x["new"]["value"]) for x in v["changed"]) == sorted(
        [(revisions.b[2]["rows"][1][1], "Min", "99.99 ns"), (revisions.b[7]["rows"][3][1], "Max", "777.7 ns"), (revisions.b[14]["rows"][0][1], "Min", "0.5 ns")])
    assert {x["cells"][1] for x in v["removed"]} == {revisions.gone[1]} and {x["cells"][1] for x in v["added"]} == {"tNEW"} and v["same"] == 2 * 75 - 3 - 2
    q = d["requirements"]
    assert [x["new"]["text"] for x in q["changed"]] == [revisions.b[4]["reqs"][2]] and [x["text"] for x in q["removed"]] == [revisions.lost]
    assert [x["text"] for x in q["added"]] == ["Firmware images shall be signed before installation."] and d["sections"] == {"removed": [], "added": ["6.1 Cybersecurity"]}


def test_a_place_on_the_page(revisions):
    st, doc = revisions.store, revisions.docs[0]
    row = next(r for r in facts.rows(st.doc_chunks(doc.id)) if r.cells[1] == revisions.a[7]["rows"][3][1])
    geom = st.page_geom(doc.id, row.page)
    rects = facts.places(geom, value=row.cells[3], header="Max", cells=row.cells)
    assert len(rects) == 1
    word = next(w for w in geom.words if w.text == row.cells[3])
    x0, y0, x1, y1 = geom.to_display((word.x0, word.y0, word.x1, word.y1))
    assert rects[0][0] <= x0 + 0.01 and rects[0][2] >= x1 - 0.01 and abs(rects[0][1] - y0) < 0.02
    text = revisions.a[3]["reqs"][1]
    page = next(r.page for r in facts.requirements(st.doc_chunks(doc.id), lambda p: st.page_geom(doc.id, p)) if r.text == text)
    assert facts.places(st.page_geom(doc.id, page), text=text) and facts.places(st.page_geom(doc.id, page), text="Nothing like this stands there at all.") == []
    assert facts.places(None, text="x") == []


# ----------------------------------------------------------------------------------------- lookup, server, Excel

def test_a_parameter_is_found_in_tables_and_sentences(engine):
    r = facts.lookup(engine.store, "trfc")
    assert [(x["cells"], x["page"]) for x in r["rows"]] == [(["tRFC", "350", "-", "ns"], 6), (["tRFC", "295", "-", "ns"], 6)]
    assert [(s["text"], s["page"]) for s in r["sentences"]] == [("The refresh cycle time tRFC for an 8Gb device is 350 ns.", 6), ("The refresh cycle time tRFC for an 8Gb device is 295 ns.", 6)]
    one = next(d.id for d in engine.store.documents() if "79-5" in d.path)
    assert [x["cells"][1] for x in facts.lookup(engine.store, "tRFC", [one])["rows"]] == ["295"]
    assert [x["cells"][0] for x in facts.lookup(engine.store, "tRE")["rows"]] == ["tREFI", "tREFI"], "by its beginning"
    for nothing in ("tXYZ", "", "  ", '"', "*) OR (", "refresh banana"):
        assert facts.lookup(engine.store, nothing) == {"rows": [], "sentences": [], "more": False}


def test_a_symbol_with_and_without_its_underscore():
    table = "| Parameter | Symbol | Min | Unit |\n|---|---|---|---|\n| Write to read | tWTR_L | 7.5 | ns |\n| Other | tRTP | 5 | ns |"
    store = SimpleNamespace(chunks_with_words=lambda *a: [chunk(table, "table")], page_geom=lambda *a: None)
    for q in ("tWTR_L", "twtr", "tWTR_L write"):
        assert [r["cells"][1] for r in facts.lookup(store, q)["rows"]] == ["tWTR_L"], q


@pytest.fixture()
def client(cfg, engine):
    with TestClient(create_app(cfg, engine, warmup=False), base_url="http://127.0.0.1") as c:
        yield c


def test_the_tools_of_the_page(client, engine):
    ids = {("5" if "79-5" in d.path else "4" if "79-4" in d.path else "i"): d.id for d in engine.store.documents()}
    assert len(client.get("/api/tools/lookup", params={"q": "tRFC", "doc": [ids["4"], ids["i"]]}).json()["rows"]) == 1
    r = client.get(f"/api/tools/requirements/{ids['4']}").json()
    assert len(r["items"]) == 3 and "79-4" in r["document"] and client.get(f"/api/tools/requirements/{ids['4']}?kinds=should").json()["items"] == []
    d = client.get("/api/tools/compare", params={"a": ids["4"], "b": ids["5"]}).json()
    assert [(x["old"]["value"], x["new"]["value"]) for x in d["values"]["changed"]] == [("350 ns", "295 ns")]
    assert client.get("/api/tools/compare", params={"a": ids["4"], "b": ids["4"]}).status_code == 400
    assert client.get("/api/tools/compare", params={"a": ids["4"], "b": 999}).status_code == 404 == client.get("/api/tools/requirements/999").status_code
    p = client.post(f"/api/documents/{ids['4']}/place", json={"page": 6, "value": "350", "header": "Min", "cells": ["tRFC", "350", "-", "ns"]}).json()
    assert p["regions"][0]["page"] == 6 and len(p["regions"][0]["rects"]) == 1 and p["n_pages"] == 7
    assert client.post(f"/api/documents/{ids['4']}/place", json={"page": 99, "text": "x"}).json()["regions"] == []


def test_the_excel_files(client, engine):
    ids = sorted(d.id for d in engine.store.documents() if d.path.endswith(".pdf"))
    r = client.get(f"/api/tools/requirements/{ids[0]}?format=xlsx")
    assert r.status_code == 200 and "uygunluk%20matrisi.xlsx" in r.headers["content-disposition"]
    book = openpyxl.load_workbook(io.BytesIO(r.content))
    ws = book["Gereksinimler"]
    assert [c.value for c in ws[1]][:7] == ["No", "Madde", "Başlık", "Sayfa", "Tür", "Gereksinim", "Uygunluk"] and ws.max_row == 4 and ws.freeze_panes == "A2"
    assert ws["F2"].value == "The supply voltage VDD shall be 1.2 V +/- 0.06 V for DDR4 devices." and (ws["B2"].value, ws["D2"].value) == ("2", 4)
    assert "Uygun değil" in ws.data_validations.dataValidation[0].formula1 and "model kullanılmadan" in book["Bilgi"]["B4"].value
    r = client.get("/api/tools/compare", params={"a": ids[0], "b": ids[1], "format": "xlsx", "lang": "en"})
    book = openpyxl.load_workbook(io.BytesIO(r.content))
    assert book.sheetnames == ["Values", "Requirements", "Headings", "About"]
    assert [c.value for c in book["Values"][2]][:7] == ["Changed", "tRFC", "Min", "350 ns", "295 ns", 6, 6]


def test_text_of_a_document_is_no_formula():
    evil = facts.Requirement("1", "=cmd()", 1, "must", "=HYPERLINK(\"http://x\") shall be", "")
    ws = openpyxl.load_workbook(io.BytesIO(sheets.matrix("=1+1", [evil], "tr")))["Gereksinimler"]
    assert (ws["C2"].data_type, ws["F2"].data_type, ws["F2"].value[:10]) == ("s", "s", "=HYPERLINK")


def test_personal_documents_are_read_too(engine, cfg, tmp_path):
    from techrag.library import PERSONAL_OFFSET, LibraryView

    view = LibraryView(engine.shared, engine.shared)
    own = [d.id for d in view.documents() if d.id >= PERSONAL_OFFSET]
    assert view.doc_chunks(own[0]) and all(c.doc_id == own[0] for c in view.doc_chunks(own[0]))
    assert len(facts.lookup(view, "tRFC")["rows"]) == 4 and {r["doc_id"] for r in facts.lookup(view, "tRFC", own)["rows"]} <= set(own)


def test_a_turkish_name_is_searched_by_its_english_terms(client):
    r = client.get("/api/tools/lookup", params={"q": "yenileme süresi"}).json()
    assert "refresh" in r["asked"] and [s["text"][:31] for s in r["sentences"]] == ["The refresh cycle time tRFC for"] * 2
    assert "asked" not in client.get("/api/tools/lookup", params={"q": "tRFC"}).json()
    assert client.get("/api/tools/lookup", params={"q": "tazeleme gerilimi"}).json()["rows"] == []


def test_a_document_whose_file_is_gone_is_not_searched(client, engine):
    old = next(d for d in engine.store.documents() if "79-4" in d.path)
    with engine.shared.connect() as con:
        con.execute("UPDATE documents SET missing=1 WHERE id=?", (old.id,))
    engine.catalog.invalidate() if hasattr(engine.catalog, "invalidate") else None
    assert [r["cells"][1] for r in client.get("/api/tools/lookup", params={"q": "tRFC"}).json()["rows"]] == ["295"]
    assert client.get("/api/tools/lookup", params={"q": "tRFC", "doc": [old.id]}).json()["rows"] == []


def test_rows_named_by_a_number_belong_to_their_table():
    """Pin 14 and bit 14 are not one thing; the number of a table changes between revisions, its title rarely."""
    def table(caption, head, *rows_):
        return chunk("\n".join([caption, f"| {head} |", "|---|---|", *(f"| {a} | {b} |" for a, b in rows_)]), "table")
    a = [table("Table 3 Connector pins", "Pin | Signal", (14, "RESET_n"), (15, "CK_t")), table("Table 4 Mode register 1", "Bit | Signal", (14, "RFU"), (15, "ODT"))]
    b = [table("Table 5 Connector pins (cont'd)", "Pin | Signal", (14, "ALERT_n"), (15, "CK_t")), table("Table 6 Mode register 1", "Bit | Signal", (14, "RFU"), (15, "ODT"))]
    d = facts.compare(a, b)["values"]
    assert [(x["new"]["label"], x["old"]["value"], x["new"]["value"]) for x in d["changed"]] == [("Connector pins · 14", "RESET_n", "ALERT_n")]
    assert d["same"] == 3 and not d["added"] and not d["removed"]


def test_a_signal_is_found_by_its_pin():
    text = "Table 3 Connector pins\n| Pin | Signal | Note |\n|---|---|---|\n| 14 | RESET_n | 1 |\n| 15 | CK_t | - |\n| - | RESET_n | - |"
    store = SimpleNamespace(chunks_with_words=lambda *a: [chunk(text, "table")], page_geom=lambda *a: None)
    assert [r["cells"][0] for r in facts.lookup(store, "RESET_n")["rows"]] == ["14"]
