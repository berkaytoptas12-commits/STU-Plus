"""Scanned pages: read by the built-in OCR with words, lines and cells at their places, marked as such everywhere, and never
with a number two readings do not agree on. The scans are made here from drawn pages, with noise and a slight turn: they
check the mechanics, not how a real forty-year-old copy is read."""

import json

import numpy as np
import pymupdf
import pytest
from fakeserver import sources_in
from test_table_cells import REFRESH, REFRESH_SPANS, draw, locate, marked, table_of

from techrag.ingest import ocr
from techrag.ingest.loaders import OcrOptions, load_pdf
from techrag.verify import parse_answer

LINE = "MIL-STD-1553 terminals: the refresh cycle time is given in this standard for all densities."


EMPTY = {"words": [], "lines": [], "size": [595, 842], "back": [1, 0, 0, 1, 0, 0]}


def scan(path, pages, dpi=200, noise=8.0, turn=0.0, extra=()):
    """The drawn pages as pictures: grey paper, noise, slightly turned."""
    rng = np.random.default_rng(2)
    src, out = pymupdf.open(), pymupdf.open()
    for rows, spans in pages:
        page = src.new_page(width=595, height=842)
        page.insert_text((40, 60), LINE, fontsize=11)
        if rows:
            draw(page, rows, spans)
        for y, text in extra:
            page.insert_text((40, y), text, fontsize=11)
    for page in src:
        pm = page.get_pixmap(matrix=pymupdf.Matrix(dpi / 72, dpi / 72).prerotate(turn), colorspace=pymupdf.csGRAY)
        a = np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.stride)[:, :pm.w].astype(float)
        a = np.clip(a * 0.9 + 12 + rng.normal(0, noise, a.shape), 0, 255).astype(np.uint8)
        new = out.new_page(width=pm.w * 72 / dpi, height=pm.h * 72 / dpi)
        new.insert_image(new.rect, stream=pymupdf.Pixmap(pymupdf.csGRAY, pm.w, pm.h, a.tobytes(), False).tobytes("png"))
    path.parent.mkdir(parents=True, exist_ok=True)
    out.save(str(path))
    return path


@pytest.fixture(scope="module")
def refresh(tmp_path_factory):
    path = scan(tmp_path_factory.mktemp("scan") / "MIL-STD-1553_Refresh.pdf", [(REFRESH, REFRESH_SPANS)], turn=0.3)
    return path, load_pdf(path, ocr=OcrOptions())


def test_the_language_data_is_shipped():
    assert ocr.available() and (ocr.tessdata() / "README.txt").is_file()


def test_without_ocr_a_scan_stays_empty_and_says_so(refresh):
    doc = load_pdf(refresh[0])
    assert not doc.blocks and doc.unread_pages == [1] and "no extractable text" in doc.warnings[0]


def test_a_scanned_table_is_read_with_its_cells(refresh):
    doc = refresh[1]
    text = table_of(doc)
    assert "| Refresh cycle time | tRFC1 | 8 Gb | 350 | ns |" in text and "| Fine granularity | tRFC2 | 8 Gb | 260 | ns |" in text
    assert doc.ocr_pages == [1] and not doc.unread_pages and doc.pages[1].ocr and len(doc.pages[1].tables) == 1
    assert "refresh cycle time is given" in "\n".join(b.text for b in doc.blocks) and "a digit may be misread" in doc.warnings[0]
    rec = locate(doc, "8 Gb için tRFC1 en az 350 ns'dir [1].")
    assert (2, 3) in marked(rec) and all(r == 2 for r, _ in marked(rec)), "marked where the picture shows it"


def test_an_ordinary_page_is_not_read_by_ocr(tmp_path, monkeypatch):
    monkeypatch.setattr(ocr, "read_page", lambda *a: pytest.fail("this page has text"))
    d = pymupdf.open()
    page = d.new_page()
    draw(page, REFRESH, REFRESH_SPANS)
    page.insert_image(pymupdf.Rect(400, 600, 500, 700), stream=pymupdf.Pixmap(pymupdf.csGRAY, 9, 9, bytes(81), False).tobytes("png"))
    d.new_page()        # an empty page is not a scan either
    d.save(str(tmp_path / "a.pdf"))
    doc = load_pdf(tmp_path / "a.pdf", ocr=OcrOptions())
    assert doc.ocr_pages == doc.unread_pages == []


def test_a_picture_without_text_is_named_not_invented(tmp_path):
    rng = np.random.default_rng(3)
    a = np.clip(200 + 30 * np.sin(np.arange(900) / 40)[None, :] + rng.normal(0, 6, (420, 900)), 0, 255).astype(np.uint8)
    d = pymupdf.open()
    page = d.new_page(width=420, height=196)
    page.insert_image(page.rect, stream=pymupdf.Pixmap(pymupdf.csGRAY, 900, 420, a.tobytes(), False).tobytes("png"))
    d.save(str(tmp_path / "p.pdf"))
    doc = load_pdf(tmp_path / "p.pdf", ocr=OcrOptions())
    assert not doc.ocr_pages and doc.unread_pages == [1] and "OCR found no text" in doc.warnings[0]


def test_a_number_read_differently_every_time_is_not_guessed(monkeypatch):
    blank, readings = np.zeros((50, 300), np.uint8), {2.0: "851.4", 1.3: "357.4"}
    monkeypatch.setattr(ocr, "_read_pieces", lambda g, boxes, p, scale: [[[0, 0, 9, 9, readings[scale]]] if b[0] < 50 else [[0, 0, 9, 9, "350"]]
                                                                         for b in boxes])
    words = [[10, 10, 40, 20, "351.4"], [100, 10, 130, 20, "350"], [200, 10, 230, 20, "ns"]]
    assert ocr._confirm(blank, words, [], 255, blank) == 1
    assert [w[4] for w in words] == [ocr.UNREADABLE, "350", "ns"]
    readings[1.3] = "851.4"         # two of three agree
    words = [[10, 10, 40, 20, "351.4"]]
    assert ocr._confirm(blank, words, [], 255, blank) == 0 and words[0][4] == "851.4"


def test_an_unreadable_number_supports_no_statement():
    from test_table_answers import codes

    table = "| Parameter | Min | Unit |\n|---|---|---|\n| tRFC | [?] | ns |"
    assert codes(table, "tRFC en az 350 ns olmalıdır [1].") == ["value_not_found"]
    assert parse_answer("tRFC [?] ns [1].").claims[0].citations == [1]


def test_a_missing_line_between_two_rows_does_not_put_both_values_into_each(tmp_path):
    """Any PDF, not only a scan: 350 and 550 stood in both rows, and either passed for either density."""
    rows = [["Symbol", "Density", "Value"], ["tRFC1", "8 Gb", ""], ["", "16 Gb", ""]]
    d = pymupdf.open()
    page = d.new_page()
    draw(page, rows, {(1, 0): (2, 1), (1, 2): (2, 1)})
    page.insert_text((187, 129), "350", fontsize=7)
    page.insert_text((187, 153), "550", fontsize=7)
    d.save(str(tmp_path / "m.pdf"))
    text = table_of(load_pdf(tmp_path / "m.pdf"))
    assert "| tRFC1 | 8 Gb | 350 |" in text and "| tRFC1 | 16 Gb | 550 |" in text


# --------------------------------------------------------------------------------------------- in the library
@pytest.fixture
def lib(cfg, refresh, registry, clients, fake):
    """The scanned standard beside an ordinary one; pages read once are kept in the cache."""
    import shutil

    from conftest import make_standard_pdf

    from techrag.engine import RAGEngine
    from techrag.ingest.pipeline import Ingestor
    from techrag.store import Store

    (cfg.sources_dir / "gen").mkdir(parents=True)
    shutil.copy(refresh[0], cfg.sources_dir / "gen" / refresh[0].name)
    make_standard_pdf(cfg.sources_dir / "gen" / "JESD79-4C_DDR4.pdf")
    fake.vlm = lambda text: {"tables": []}

    def build(**kw):
        store = Store(cfg.db_path)
        rep = Ingestor(cfg, store, clients["embedder"], registry, llm=clients["llm"], vision=clients["vision"], **kw).run()
        assert not rep.failed, rep.failed
        engine = RAGEngine(cfg, store=store, embedder=clients["embedder"], reranker=clients["reranker"], llm=clients["llm"],
                           vision=clients["vision"], domains=registry)
        return engine, rep
    return build


def _scan_of(engine):
    return next(d for d in engine.store.documents() if "1553" in d.path)


def test_an_answer_from_a_scan_says_so(lib, fake):
    engine, _ = lib()
    fake.answer = lambda msgs, tools: {"content": "MIL-STD-1553 için 8 Gb'de tRFC1 350 ns'dir [%d]." % next(
        k for k, s in sources_in(msgs).items() if "| 8 Gb | 350 | ns |" in s)}
    out = engine.ask("MIL-STD-1553 8 Gb tRFC1 değeri nedir?")
    assert out["verification"]["status"] == "supported", out["answer"]
    assert "taranmış sayfalara dayanıyor" in out["notice"] and "sayfanın görüntüsünden" in out["notice"]
    src = next(s for s in out["sources"] if s["cited"])
    assert src["extra"]["ocr"] is True
    prompt = next(c for c in fake.calls if "ANSWER CONTRACT" in json.dumps(c["body"].get("messages", [{}])[:1]))["body"]["messages"][-1]["content"]
    text = prompt if isinstance(prompt, str) else prompt[0]["text"]
    assert "SCANNED PAGE read by OCR" in text
    q = engine.store.quality()[_scan_of(engine).path]
    assert q["status"] == "ok" and [i["code"] for i in q["data"]["issues"] if i["code"] != "vlm_disabled"] == ["ocr_pages"]
    fake.answer = lambda msgs, tools: {"content": "DDR4 tRFC 350 ns'dir [%d]." % next(k for k, s in sources_in(msgs).items() if "350 ns" in s)}
    assert "notice" not in engine.ask("DDR4 tRFC değeri nedir?"), "nothing is said about ordinary pages"


def test_a_document_indexed_before_is_taken_up_by_the_next_scan_and_read_once(lib, cfg, monkeypatch):
    cfg.chunking.ocr = False
    engine, _ = lib()
    old = _scan_of(engine)
    assert not old.n_chunks and engine.store.quality()[old.path]["status"] == "partial", "an empty document must not look fine"
    cfg.chunking.ocr = True
    engine, rep = lib()
    assert rep.updated == [old.path] and _scan_of(engine).n_chunks
    monkeypatch.setattr(ocr, "_read", lambda page: pytest.fail("the page is in the cache"))
    _, rep = lib()
    assert not rep.updated and rep.to_dict()["unchanged"] == 2, "and only once"
    # a later version reads scanned pages better: they, and only they, are read again
    monkeypatch.undo()
    monkeypatch.setattr(ocr, "OCR_VERSION", ocr.OCR_VERSION + 1)
    monkeypatch.setattr(ocr, "_read", lambda page: {**ocr.json.loads(ocr.json.dumps(EMPTY)), "words": [[50, 50, 90, 60, "refresh"], [95, 50, 120, 60, "cycle"],
                                                                                                  [125, 50, 150, 60, "time"], [155, 50, 170, 60, "[?]"]]})
    engine, rep = lib()
    assert rep.updated == [old.path]
    issues = {i["code"]: i for i in engine.store.quality()[old.path]["data"]["issues"]}
    assert issues["ocr_doubtful"]["count"] == 1 and issues["ocr_doubtful"]["pages"] == [1]
    _, rep = lib()
    assert not rep.updated


def test_not_found_names_the_documents_that_could_not_be_searched(lib, cfg, fake):
    cfg.chunking.ocr = False
    engine, _ = lib()
    fake.answer = lambda msgs, tools: {"content": "Bu bilgi yüklenen dokümanlarda bulunamadı."}
    out = engine.ask("MIL-STD-1553 tRFC1 değeri nedir?")
    assert out["verification"]["not_found"] and "metni okunamadı" in out["notice"] and "1553" in out["notice"]
    assert "okunamadı" not in engine.ask("DDR4 tRFC nedir?").get("notice", ""), "it is outside this question's scope"


def test_closing_the_app_stops_between_two_pages(lib, monkeypatch):
    from techrag.ingest.pipeline import IngestStopped, WriteGate

    gate = WriteGate()
    monkeypatch.setattr(ocr, "read_page", lambda *a: gate.stop.set() or {"words": [], "lines": []})
    path_pages = []
    monkeypatch.setattr(ocr, "is_scanned", lambda page: path_pages.append(1) or True)
    with pytest.raises(IngestStopped):
        lib(gate=gate)


# ------------------------------------------------------------------------------------------- what must not be lost

def small_numbers(rng, texts=("122.1", "129.4"), rule=False):
    """Two small numbers side by side on noisy paper, as a grey picture at 300 dpi; ``rule``: a real line under them."""
    d = pymupdf.open()
    p = d.new_page(width=200, height=60)
    for i, t in enumerate(texts):
        p.insert_text((60 + 24 * i, 30), t, fontsize=7, fontname="tiro")
    if rule:
        p.draw_line((40, 33.5), (150, 33.5), width=0.5)
    pm = p.get_pixmap(dpi=300, colorspace=pymupdf.csGRAY)
    a = np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.stride)[:, :pm.w].astype(float)
    return np.clip(a * 0.9 + 12 + rng.normal(0, 12, a.shape), 0, 255).astype(np.uint8)


def test_the_feet_of_a_row_of_numbers_are_no_line():
    """They were taken for one and wiped - with the decimal point: 122.1 became 1221."""
    depth = np.zeros((9, 160), np.int32)
    for x in range(4, 60, 9):
        depth[3:6, x:x + 8] = ocr._CLIP
    for x in range(88, 150, 9):
        depth[3:6, x:x + 8] = ocr._CLIP
    assert not ocr._solid(depth[3:6, 4:150]), "between two numbers there is paper"
    assert ocr._solid(np.full((3, 160), ocr._CLIP)) and ocr._solid(depth[3:6, 4:58])
    worn = np.full((3, 300), ocr._CLIP)
    worn[:, 140:150] = 0
    assert ocr._solid(worn), "a worn spot does not end a line"


def test_a_thin_slice_through_letters_is_no_line():
    depth = np.zeros((30, 300), np.int32)
    depth[15, 20:280] = ocr._CLIP
    assert not ocr._under_letters(depth, 15, 15, 20, 280)
    for x in range(24, 270, 24):
        depth[5:15, x:x + 9] = ocr._CLIP         # stems standing on it
    assert ocr._under_letters(depth, 15, 15, 20, 280)
    depth[:] = 0
    depth[15:20, 20:280] = ocr._CLIP
    assert not ocr._under_letters(depth, 15, 15, 20, 280), "one row of a thicker line"


def test_a_line_of_bold_print_is_no_ruling_line():
    d = pymupdf.open()
    page = d.new_page(width=400, height=120)
    page.insert_text((20, 40), "The 4-20 mA loop, the 14-pin connector and paragraphs 4.5.2 apply.", fontsize=9, fontname="tibo")
    page.draw_line((20, 60), (380, 60), width=0.6)
    page.draw_rect(pymupdf.Rect(20, 80, 380, 84), color=0, fill=0)        # a bar
    pm = page.get_pixmap(dpi=200, colorspace=pymupdf.csGRAY)
    a = np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.stride)[:, :pm.w].astype(float)
    a = np.clip(a * 0.9 + 12 + np.random.default_rng(78).normal(0, 14, a.shape), 0, 255).astype(np.uint8)
    out = pymupdf.open()
    new = out.new_page(width=400, height=120)
    new.insert_image(new.rect, stream=pymupdf.Pixmap(pymupdf.csGRAY, pm.w, pm.h, a.tobytes(), False).tobytes("png"))
    lines, _ = ocr._lines(ocr._raster(new, 300)[0], 300)
    assert sorted(round(ln[1] * 0.24) for ln in lines if ln[1] == ln[3]) == [60, 82]


def test_a_point_that_is_seen_must_be_read():
    rng = np.random.default_rng(5)
    for texts, want in ((("122.1", "129.4"), True), (("1221", "3200"), False)):
        gray = small_numbers(rng, texts)
        k = 300 / 72
        for i in range(2):
            box = [(60 + 24 * i) * k, 24 * k, (60 + 24 * i + 16) * k, 30.4 * k, texts[i]]
            assert ocr._points(gray, box, 241) == ((4, [3]) if want else (4, [])), texts[i]


@pytest.mark.parametrize("readings,want", [(["1221", "1221"], "[?]"), (["122.1", "122.1"], "122.1"),
                                           (["122:1", "122:1"], "[?]")])
def test_a_number_that_lost_its_point_is_not_a_value(monkeypatch, readings, want):
    gray, k = small_numbers(np.random.default_rng(6)), 300 / 72
    word = [60 * k, 24 * k, 76 * k, 30.4 * k, readings[0]]
    monkeypatch.setattr(ocr, "_read_pieces", lambda g, boxes, paper, scale: [[[0, 0, 1, 1, readings[1]]] for _ in boxes])
    ocr._confirm(gray, [word], [], 241, gray)
    assert word[4] == want


def test_a_number_that_was_touched_by_a_removed_line_must_read_the_same_with_it(monkeypatch):
    gray, k = small_numbers(np.random.default_rng(7), ("350", "850")), 300 / 72
    clean = gray.copy()
    clean[int(27 * k):int(28 * k), :] = 241
    monkeypatch.setattr(ocr, "_soft", lambda g, times: g)
    monkeypatch.setattr(ocr, "_read_pieces", lambda g, boxes, paper, scale: [[[0, 0, 1, 1, "350" if g is clean else "850"]] for _ in boxes])
    word = [60 * k, 24 * k, 76 * k, 30.4 * k, "350"]
    ocr._confirm(clean, [word], [list(word)], 241, gray)
    assert word[4] == "[?]"


@pytest.mark.parametrize("read,letters,dots,want", [
    ("44.1.1", 4, [1, 2, 3], "4.4.1.1"), ("4.4.1.1", 4, [1, 2, 3], "4.4.1.1"), ("4.4.11", 4, [1, 2, 3], "4.4.1.1"),
    ("44.1.1", 3, [1, 2], "44.1.1"), ("44.1.1", 3, [1, 2, 3], "[?]"),           # letters grown together: where they stand is not known
    ("1221", 4, [3], "[?]"), ("12.75", 4, [1, 2], "12.75"), ("150.4", 4, [1, 3], "150.4"), ("150.4", 4, [1], "[?]"), ("12.5", 3, [2], "12.5"), ("350", 3, [], "350"), ("J1424", 5, [3], "[?]"),
    ("2:70", 3, [2], "[?]"), ("1.25", 3, [2], "[?]"), ("1:1", 2, [1], "1:1"), ("1.25", 2, [1], "1.25"), ("-1.25", 3, [1], "-1.25"), ("1,200", 4, [], "1,200")])
def test_a_paragraph_number_gets_its_points_back(read, letters, dots, want):
    assert ocr._with_points(read, letters, dots) == want


def test_readings_that_differ_in_the_points_only(monkeypatch):
    blank, readings = np.zeros((50, 300), np.uint8), {2.0: "4.41.1", 1.3: "44.11"}
    monkeypatch.setattr(ocr, "_read_pieces", lambda g, boxes, p, scale: [[[0, 0, 9, 9, readings[scale]]] for _ in boxes])
    monkeypatch.setattr(ocr, "_points", lambda g, w, p: (4, [1, 2, 3]))
    for first, want in (("4.4.1.1", "4.4.1.1"), ("441.1", "4.4.1.1"), ("4.4.7.1", "4.4.1.1")):
        words = [[10, 10, 40, 20, first]]
        ocr._confirm(blank, words, [], 255, blank)
        assert [w[4:] for w in words] == [[want]]
    readings[1.3] = "44.71"
    words = [[10, 10, 40, 20, "4.4.9.1"]]
    assert ocr._confirm(blank, words, [], 255, blank) == 1 and words[0][4] == ocr.UNREADABLE
    assert ocr._paragraph("4521.24-453", 9, [1, 2, 3, 4, 5, 7, 8]) == "4.5.2.1.2.4-4.5.3"


# ------------------------------------------------------------------------------- pages that lie crooked, sideways, upside down

@pytest.mark.parametrize("turn", [2.4, -1.6, 90, 181, 270.5])
def test_a_page_is_read_and_marked_however_it_lies(tmp_path, turn):
    path = scan(tmp_path / "s.pdf", [(REFRESH, REFRESH_SPANS)], turn=turn)
    doc = load_pdf(path, ocr=OcrOptions())
    text = table_of(doc)
    for row in ("| Refresh cycle time | tRFC1 | 8 Gb | 350 | ns |", "| Fine granularity | tRFC2 | 8 Gb | 260 | ns |"):
        assert row in text
    # each word where the picture shows it
    src = pymupdf.open()
    page = src.new_page(width=595, height=842)
    page.insert_text((40, 60), LINE, fontsize=11)
    draw(page, REFRESH, REFRESH_SPANS)
    m = pymupdf.Matrix(200 / 72, 200 / 72).prerotate(turn)
    pm = page.get_pixmap(matrix=m)
    geom, found = doc.pages[1], 0
    with pymupdf.open(str(path)) as shown:
        assert (geom.width, geom.height) == pytest.approx((shown[0].rect.width, shown[0].rect.height), abs=0.1)
    for word in ("tRFC1", "tRFC2", "granularity", "terminals:"):
        r = page.search_for(word)[0]
        want = pymupdf.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2) * m - pymupdf.Point(pm.x, pm.y)
        for w in geom.words:
            if w.text == word:
                x0, y0, x1, y1 = geom.to_display((w.x0, w.y0, w.x1, w.y1))
                assert abs((x0 + x1) / 2 * pm.width - want.x) < 12 and abs((y0 + y1) / 2 * pm.height - want.y) < 12, word    # 12 px = 4 pt
                found += 1
    assert found == 4


def test_the_lean_of_a_page_is_measured():
    d = pymupdf.open()
    page = d.new_page()
    for y in range(100, 700, 20):
        page.insert_text((60, y), "The controller shall wait for the refresh cycle time.", fontsize=10)
    for degrees in (0, 0.4, -1.2, 3.0, -4.6):
        assert ocr._skew(ocr._raster(page, 100, degrees)[0]) == pytest.approx(degrees, abs=0.11)
    assert ocr._skew(np.full((400, 400), 250, np.uint8)) == 0.0


def test_a_box_that_ends_too_early_is_widened():
    gray, k = small_numbers(np.random.default_rng(8), ("4-12", "99")), 300 / 72
    r = pymupdf.get_text_length("4-12", "tiro", 7) * k
    words = [[60 * k, 24 * k, 60 * k + 0.7 * r, 30.4 * k, "4-12"], [84 * k, 24 * k, 91 * k, 30.4 * k, "99"], [10, 10, 20, 20, "ns"]]
    ocr._fit(gray, words, 241)
    assert 60 * k + 0.93 * r <= words[0][2] < 84 * k - 2 and words[1][0] > words[0][2] and words[2] == [10, 10, 20, 20, "ns"]


def test_a_second_reading_of_the_page_confirms_a_number():
    second = [[100, 100, 160, 130, "350,"], [300, 100, 360, 130, "860"]]
    left = ocr._compare([[102, 101, 158, 131, "350"], [301, 99, 362, 131, "350"], [600, 100, 660, 130, "7.8"]], second)
    assert [(w[4], w[5]) for w in left] == [("350", ["350", "860"]), ("7.8", ["7.8", ""])], "read otherwise, or not at all: looked at again"


def test_typewriter_print_is_read(tmp_path):
    rng = np.random.default_rng(9)
    d = pymupdf.open()
    page = d.new_page(width=500, height=160)
    lines = ["MIL-STD-1553B, paragraph 4.4.1.1: the RT shall respond", "within 4.0 to 12.0 us; no response time-out 14.0 us.",
             "Peak-to-peak 18.0 V to 27.0 V, line-to-line; 1.0 MHz."]
    for i, text in enumerate(lines):
        page.insert_text((30, 40 + 26 * i), text, fontsize=10, fontname="cour")
    pm = page.get_pixmap(dpi=300, colorspace=pymupdf.csGRAY)
    a = np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.stride)[:, :pm.w].astype(float)
    a = np.clip(a * 0.9 + 12 + rng.normal(0, 4, a.shape), 0, 255).astype(np.uint8)
    out = pymupdf.open()
    new = out.new_page(width=500, height=160)
    new.insert_image(new.rect, stream=pymupdf.Pixmap(pymupdf.csGRAY, pm.w, pm.h, a.tobytes(), False).tobytes("png"))
    got = [w[4].strip(",;:.") for w in ocr._read(new)["words"]]
    for word in ("MIL-STD-1553B", "4.4.1.1", "4.0", "12.0", "14.0", "18.0", "27.0", "1.0"):
        assert word in got, word
