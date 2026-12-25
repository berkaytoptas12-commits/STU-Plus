"""PDF pages as they really come: a licence line printed over a scan, a scan in strips, another program's OCR, a font whose
characters say nonsense, letters drawn as outlines, a table pasted as a picture, a file that ends in the middle."""

import re
import threading
import time

import numpy as np
import pymupdf
import pytest

from techrag.ingest import ocr, ocrpool, pagekind
from techrag.ingest.loaders import PICTURE_TEXT, OcrOptions, load_pdf

TEXT = ["4.4.1.1 The remote terminal shall respond within 4.0 to 12.0 us.", "The line-to-line voltage shall be 18.0 V to 27.0 V.",
        "The terminal shall operate from -40 C to +125 C ambient."]
LICENCE = "Copyright SAE International. Provided by IHS under license with SAE. Not for resale."


def picture(lines=TEXT, table=False, dpi=200):
    d = pymupdf.open()
    p = d.new_page(width=500, height=240)
    for i, t in enumerate(lines):
        p.insert_text((30, 40 + 24 * i), t, fontsize=11, fontname="tiro")
    if table:
        for y in (120, 140, 160, 180):
            p.draw_line((30, y), (430, y), width=0.8)
        for x in (30, 230, 330, 430):
            p.draw_line((x, 120), (x, 180), width=0.8)
        for r, row in enumerate((["Parameter", "Max", "Unit"], ["Response time", "12.0", "us"], ["Bus dead time", "14.0", "us"])):
            for c, t in enumerate(row):
                p.insert_text(((34, 234, 334)[c], 134 + 20 * r), t, fontsize=10)
    return p.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)


def page_with(path, pix=None, text=(), size=(500, 240), where=None, hidden=()):
    d = pymupdf.open()
    p = d.new_page(width=size[0], height=size[1])
    if pix is not None:
        p.insert_image(pymupdf.Rect(where) if where else p.rect, pixmap=pix)
    for x, y, t, s in text:
        p.insert_text((x, y), t, fontsize=s)
    for x, y, t, s in hidden:
        p.insert_text((x, y), t, fontsize=s, render_mode=3)
    d.save(str(path))
    return path


def kind(path):
    with pymupdf.open(str(path)) as d:
        return pagekind.look(d[0])


def text_of(doc):
    return " ".join(b.text for b in doc.blocks).replace("\n", " ")


def test_a_licence_line_over_a_scan_does_not_make_it_text(tmp_path):
    """The page counted as read and looked fine in the report: nothing of the standard was in the index."""
    p = page_with(tmp_path / "a.pdf", picture(), [(30, 233, LICENCE, 6)])
    doc = load_pdf(p, ocr=OcrOptions())
    assert kind(p).kind == "scan" and doc.ocr_pages == [1] and "12.0 us" in text_of(doc)
    off = load_pdf(p)
    assert off.unread_pages == [1], "and without OCR it is said"


def test_a_scan_in_strips_is_a_scan(tmp_path):
    pm = picture()
    a = np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.stride)[:, :pm.w]
    d = pymupdf.open()
    p = d.new_page(width=500, height=240)
    h = pm.h // 12 + 1
    for i in range(12):
        s = np.ascontiguousarray(a[i * h:(i + 1) * h])
        p.insert_image(pymupdf.Rect(0, i * h * 0.36, 500, (i * h + len(s)) * 0.36), pixmap=pymupdf.Pixmap(pymupdf.csGRAY, s.shape[1], len(s), s.tobytes(), False))
    d.save(str(tmp_path / "s.pdf"))
    assert kind(tmp_path / "s.pdf").kind == "scan"


def test_the_text_another_program_read(tmp_path):
    good = [(30, 40 + 24 * i, t, 11) for i, t in enumerate(TEXT)]
    doc = load_pdf(page_with(tmp_path / "good.pdf", picture(), hidden=good), ocr=OcrOptions())
    assert doc.foreign_pages == [1] and not doc.ocr_pages and doc.pages[1].ocr, "used, and known as OCR"
    bad = [(30, 40, "4.4.l.l The rernote terrninal shall respond within 4.O to l2.O us.", 11), (30, 64, "The voltage shall be l8.O V to 27.O V.", 11)]
    doc = load_pdf(page_with(tmp_path / "bad.pdf", picture(), hidden=bad), ocr=OcrOptions())
    assert doc.ocr_pages == [1] and "12.0 us" in text_of(doc) and "l2.O" not in text_of(doc), "read again"


def test_letters_drawn_as_outlines(tmp_path):
    d = pymupdf.open()
    p = d.new_page(width=500, height=240)
    for i, t in enumerate(TEXT):
        p.insert_text((30, 40 + 24 * i), t, fontsize=11)
    out = pymupdf.open("pdf", pymupdf.open("svg", p.get_svg_image(text_as_path=True).encode()).convert_to_pdf())
    out.save(str(tmp_path / "o.pdf"))
    assert kind(tmp_path / "o.pdf").kind == "scan" and "12.0 us" in text_of(load_pdf(tmp_path / "o.pdf", ocr=OcrOptions()))
    d2 = pymupdf.open()
    d2.new_page().draw_line((10, 10), (100, 100))
    d2.save(str(tmp_path / "l.pdf"))
    assert not kind(tmp_path / "l.pdf"), "a drawing is no text"


def shuffled(path, shift):
    """A page that looks right and whose font says other characters."""
    import pathlib

    fonts = pathlib.Path(pymupdf.__file__).parent
    d = pymupdf.open()
    p = d.new_page(width=500, height=240)
    p.insert_font("F1", fontbuffer=pymupdf.Font("tiro").buffer)
    for i, t in enumerate(TEXT * 2):
        p.insert_text((30, 40 + 24 * i), t, fontsize=11, fontname="F1")
    data = d.tobytes()
    d = pymupdf.open("pdf", data)
    changed = 0
    for x in range(1, d.xref_length()):
        if d.xref_get_key(x, "ToUnicode")[0] == "xref":
            cmap = int(d.xref_get_key(x, "ToUnicode")[1].split()[0])
            s = d.xref_stream(cmap).decode("latin-1")
            s = re.sub(r"<([0-9A-Fa-f]{4})>(\s*\n)", lambda m: f"<{(int(m.group(1), 16) + shift) & 0xFFFF:04X}>{m.group(2)}", s)
            d.update_stream(cmap, s.encode("latin-1"))
            changed += 1
    d.save(str(path))
    assert changed and fonts
    return path


@pytest.mark.parametrize("shift", [0xE000, 0x5F])
def test_a_text_layer_of_nonsense_is_read_from_the_picture(tmp_path, shift):
    p = shuffled(tmp_path / "g.pdf", shift)
    assert kind(p).kind == "garbled"
    doc = load_pdf(p, ocr=OcrOptions())
    assert doc.ocr_pages == [1] and "12.0 us" in text_of(doc) and not doc.garbled_pages
    off = load_pdf(p)
    assert off.garbled_pages == [1] and not off.blocks and "unreadable characters" in off.warnings[0], "without OCR: said, and no nonsense in the index"


@pytest.mark.parametrize("words", [
    "Bellek denetleyicisi yenileme komutunu en geç yedi mikrosaniye içinde vermelidir ve bu süre sıcaklığa göre değişir " * 2,
    "Der Speicher darf nicht länger als sieben Mikrosekunden ohne Auffrischung betrieben werden und die Spannung ist zu prüfen " * 2,
    "Контроллер памяти должен выдавать команду обновления не реже одного раза за семь микросекунд при температуре " * 2,
    "tRFC1 350 ns tRFC2 260 ns tREFI 7.8 µs VDD 1.14 V 1.2 V 1.26 V ± 5 % ≤ 85 °C → DQ0 DQ1 DQ2 DQS_t DQS_c CK_t CK_c A0 A1 BA0 " * 2])
def test_ordinary_text_is_not_nonsense(words):
    assert not pagekind.garbled([[0, 0, 0, 0, w] for w in words.split()])


def test_a_page_of_names_only_keeps_its_text(tmp_path):
    """A pin list has no everyday word either: what is read on its picture is no better, so its own text stays."""
    names = " ".join(f"SIG{c}{d}X" for c in "ABCDEFGH" for d in "KLMNPQRST")
    p = page_with(tmp_path / "n.pdf", text=[(30, 30 + 12 * i, " ".join(names.split()[i * 6:i * 6 + 6]), 9) for i in range(12)])
    assert kind(p).kind == "garbled"
    doc = load_pdf(p, ocr=OcrOptions())
    assert not doc.ocr_pages and not doc.garbled_pages and "SIGAKX" in text_of(doc)


BODY = [(40, 40 + 14 * i, "The values of the bus timing are given in the table below and shall be met by every terminal.", 9) for i in range(9)]


def test_a_table_pasted_as_a_picture_is_read_and_says_so(tmp_path):
    where = (40, 200, 540, 440)
    p = page_with(tmp_path / "p.pdf", picture([], table=True), BODY, (595, 842), where)
    assert kind(p).kind == "" and len(kind(p).pictures) == 1
    assert "14.0" not in text_of(load_pdf(p))
    doc = load_pdf(p, ocr=OcrOptions())
    table = next(b for b in doc.blocks if b.kind == "table")
    assert table.text.startswith(PICTURE_TEXT) and "| Bus dead time | 14.0 | us |" in table.text and doc.picture_pages == [1] and not doc.ocr_pages
    word = next(w for w in doc.pages[1].words if w.text == "14.0")
    assert 40 + 234 - 3 < word.x0 < 40 + 260 and 200 + 164 < word.y1 < 200 + 180 and len(doc.pages[1].tables) == 1, "where the picture shows it"
    from techrag.retrieval import Passage
    from techrag.tools import SourceRegistry

    src, _ = SourceRegistry().add_passage(Passage(1, "T", "a.pdf", "x", "3", 1, 1, "table", table.text, 1.0, [1], [1], [], "base", ""))
    assert src.extra["ocr"], "an answer resting on it says that it was read from a picture"


def test_logos_and_backgrounds_are_not_read(tmp_path, monkeypatch):
    p = page_with(tmp_path / "logo.pdf", picture(), BODY, (595, 842), (450, 10, 560, 50))
    assert not kind(p)
    over = [(50, 210 + 14 * i, "Text printed over a picture that is only its background, line by line.", 9) for i in range(12)]
    assert not kind(page_with(tmp_path / "bg.pdf", picture([]), BODY + over, (595, 842), (40, 200, 540, 440)))
    d = pymupdf.open()
    x = 0
    for _ in range(5):
        page = d.new_page()
        for b in BODY:
            page.insert_text(b[:2], b[2], fontsize=b[3])
        x = page.insert_image(pymupdf.Rect(40, 200, 540, 440), pixmap=picture(), xref=x) if not x else page.insert_image(pymupdf.Rect(40, 200, 540, 440), xref=x)
    d.save(str(tmp_path / "head.pdf"))
    with pymupdf.open(str(tmp_path / "head.pdf")) as d:
        assert not pagekind.look_all(d), "the same picture on every page"


def test_a_file_that_ends_in_the_middle(tmp_path):
    whole = page_with(tmp_path / "w.pdf", text=BODY).read_bytes()
    (tmp_path / "cut.pdf").write_bytes(whole[:-200])
    doc = load_pdf(tmp_path / "cut.pdf", ocr=OcrOptions())
    assert any("ends in the middle" in w for w in doc.warnings) and not any("may be scanned" in w for w in doc.warnings)
    assert not load_pdf(tmp_path / "w.pdf").warnings


# ------------------------------------------------------------------------------------------------ helper processes

NAMES = ("Alpha", "Bravo", "Charlie")


def scans(path, n):
    d = pymupdf.open()
    for i in range(n):
        p = d.new_page(width=500, height=240)
        p.insert_image(p.rect, pixmap=picture([f"{NAMES[i]} is the name of this page and shall be read.", *TEXT]))
    d.save(str(path))
    return path


def test_pages_are_read_in_helper_processes_while_the_program_goes_on(tmp_path, monkeypatch):
    monkeypatch.setattr(ocrpool, "WORKERS", 2)
    monkeypatch.setattr(ocrpool, "_here", lambda *a: pytest.fail("read in the program itself"))
    path, gaps, stop, seen = scans(tmp_path / "s.pdf", 3), [], threading.Event(), []

    def tick():
        last = time.perf_counter()
        while not stop.is_set():
            time.sleep(0.01)
            now = time.perf_counter()
            gaps.append(now - last)
            last = now
    t = threading.Thread(target=tick)
    t.start()
    got = ocrpool.read_pages(path, [(n, None) for n in (1, 2, 3)], "a" * 64, tmp_path / "c", lambda n, total: seen.append((n, total)))
    stop.set()
    t.join()
    assert [NAMES[n - 1] in [w[4] for w in got[n, None]["words"]] for n in (1, 2, 3)] == [True] * 3 and seen == [(1, 3), (2, 3), (3, 3)]
    assert max(gaps) < 1.0, "the engine keeps Python's lock: in the program itself everything stood still"
    monkeypatch.setattr(ocrpool, "ProcessPoolExecutor", lambda *a, **k: pytest.fail("all of it is in the cache"))
    assert len(ocrpool.read_pages(path, [(1, None), (2, None)], "a" * 64, tmp_path / "c")) == 2


def test_closing_the_program_ends_the_helpers(tmp_path, monkeypatch):
    from techrag.ingest.pipeline import IngestStopped

    monkeypatch.setattr(ocrpool, "WORKERS", 1)
    pools, real = [], ocrpool.ProcessPoolExecutor
    monkeypatch.setattr(ocrpool, "ProcessPoolExecutor", lambda *a, **k: pools.append(real(*a, **k)) or pools[-1])
    calls = []

    def check():
        calls.append(1)
        if len(calls) > 2:
            raise IngestStopped("closing")
    t = time.time()
    with pytest.raises(IngestStopped):
        ocrpool.read_pages(scans(tmp_path / "s.pdf", 2), [(1, None), (2, None)], check=check)
    assert time.time() - t < 10
    end = time.time() + 5
    helpers = list((pools[0]._processes or {}).values())
    while any(p.is_alive() for p in helpers) and time.time() < end:
        time.sleep(0.05)
    assert not any(p.is_alive() for p in helpers)


def test_without_helper_processes_the_pages_are_still_read(tmp_path, monkeypatch):
    def refuse(*a, **k):
        raise PermissionError("not allowed here")
    monkeypatch.setattr(ocrpool, "WORKERS", 2)
    monkeypatch.setattr(ocrpool, "ProcessPoolExecutor", refuse)
    monkeypatch.setattr(ocr, "_read", lambda page, clip=None: {"words": [[0, 0, 1, 1, "x"]], "lines": []})
    seen = []
    got = ocrpool.read_pages(scans(tmp_path / "s.pdf", 2), [(1, None), (2, None)], on_page=lambda n, total: seen.append(n))
    assert [g["words"][0][4] for g in got.values()] == ["x", "x"] and seen == [1, 2]


# ------------------------------------------------------------------------------------------------ in the library

def test_documents_indexed_before_are_looked_at_once(cfg, engine, registry, clients, monkeypatch):
    from techrag.ingest.pipeline import Ingestor

    run = lambda: Ingestor(cfg, engine.shared, engine.embedder, engine.domains).run()  # noqa: E731
    run()
    docs = {d.path: d for d in engine.shared.documents()}
    for d in docs.values():
        engine.shared.note_metadata(d.id, look_version=0)
    fine = [p for p in docs if p.endswith(".pdf")]
    scan = cfg.sources_dir / "gen" / "ARINC_scan.pdf"
    scan.parent.mkdir(exist_ok=True)
    page_with(scan, picture(), [(30, 233, LICENCE, 6)])
    rep = run()
    assert rep.added == ["gen/ARINC_scan.pdf"] and not rep.updated and set(fine) <= set(rep.skipped)
    assert all(d.metadata["look_version"] == pagekind.LOOK_VERSION for d in engine.shared.documents() if d.path.endswith(".pdf"))
    q = engine.shared.quality()["gen/ARINC_scan.pdf"]
    assert "ocr_pages" in [i["code"] for i in q["data"]["issues"]]
    # as an earlier version left it: the licence line only, and "fine"
    new = next(d for d in engine.shared.documents() if d.path == "gen/ARINC_scan.pdf")
    engine.shared.note_metadata(new.id, look_version=None, ocr_pages=[], unread_pages=[], ocr_version=None)
    assert run().updated == ["gen/ARINC_scan.pdf"] and not run().updated


def test_a_file_with_a_password_is_named_as_that(tmp_path, cfg, engine):
    from techrag.ingest.pipeline import Ingestor
    from techrag.ingest.quality import PasswordProtected

    p = page_with(tmp_path / "x.pdf", text=BODY)
    (cfg.sources_dir / "gen").mkdir(exist_ok=True)
    with pymupdf.open(str(p)) as d:
        d.save(str(cfg.sources_dir / "gen" / "locked.pdf"), encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="a", owner_pw="b")
        d.save(str(tmp_path / "nocopy.pdf"), encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="", owner_pw="b", permissions=0)
    with pytest.raises(PasswordProtected):
        load_pdf(cfg.sources_dir / "gen" / "locked.pdf")
    assert "bus timing" in text_of(load_pdf(tmp_path / "nocopy.pdf")), "only copying is forbidden: it opens"
    Ingestor(cfg, engine.shared, engine.embedder, engine.domains).run()
    q = engine.shared.quality()["gen/locked.pdf"]
    assert q["status"] == "failed" and [i["code"] for i in q["data"]["issues"]] == ["password"]
