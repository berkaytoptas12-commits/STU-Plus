"""Self-test for packaged builds (`STUPlus.exe selftest result.json`): exercises PDF parsing, indexing,
retrieval, the bundled web UI/resources and the API without any model server."""

from __future__ import annotations

import json
import sys
import tempfile
import traceback
from pathlib import Path

from techrag.config import APP_TITLE


def _make_pdf(path: Path) -> None:
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 80), "3.2 Refresh Timing", fontsize=14)
    page.insert_textbox(pymupdf.Rect(72, 100, 540, 200),
                        "DDR4 SDRAM. The refresh cycle time tRFC for an 8Gb device is 350 ns.", fontsize=11)
    rows = [["Parameter", "Min", "Max", "Unit"], ["tRFC", "350", "-", "ns"]]
    for r, row in enumerate(rows):
        for c, cell in enumerate(row):
            page.insert_text((76 + c * 110, 255 + r * 22), cell, fontsize=10)
    for r in range(3):
        page.draw_line((72, 240 + r * 22), (512, 240 + r * 22))
    for c in range(5):
        page.draw_line((72 + c * 110, 240), (72 + c * 110, 284))
    doc.set_toc([[1, "3.2 Refresh Timing", 1]])
    doc.save(str(path))
    doc.close()


def _ocr(tmp: Path) -> str:
    """The built-in OCR and its language data are in the package and read a picture of the test page."""
    import pymupdf

    from techrag.ingest import ocr, ocrpool, pagekind

    assert ocr.available(), "the OCR language data is not bundled"
    _make_pdf(tmp / "page.pdf")
    with pymupdf.open(str(tmp / "page.pdf")) as src, pymupdf.open() as scan:
        page = scan.new_page(width=src[0].rect.width, height=src[0].rect.height)
        page.insert_image(page.rect, stream=src[0].get_pixmap(dpi=200).tobytes("png"))
        assert pagekind.look(page).kind == "scan"
        scan.save(str(tmp / "scan.pdf"))
    before, ocrpool.WORKERS = ocrpool.WORKERS, 1
    helped = []
    here, ocrpool._here = ocrpool._here, lambda *a: (helped.append(1), here(*a))
    try:                # in a helper process, as in the app: the package can start one
        got = ocrpool.read_pages(tmp / "scan.pdf", [(1, None)])[1, None]
    finally:
        ocrpool.WORKERS, ocrpool._here = before, here
    words = [w[4] for w in got["words"]]
    assert "tRFC" in words and "350" in words, words
    assert not helped, "no helper process could be started for OCR"
    return f"{len(words)} words in a helper process"


def _slides(tmp: Path) -> str:
    """The reader of presentations is in the package."""
    import zipfile

    from techrag.ingest.loaders import load_document

    names = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
             'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
    kind = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    rel = '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{}" Target="{}"/></Relationships>'
    with zipfile.ZipFile(tmp / "s.pptx", "w") as z:
        z.writestr("_rels/.rels", rel.format(f"{kind}/officeDocument", "ppt/presentation.xml"))
        z.writestr("ppt/presentation.xml", f'<p:presentation {names}><p:sldIdLst><p:sldId id="256" r:id="rId1"/></p:sldIdLst></p:presentation>')
        z.writestr("ppt/_rels/presentation.xml.rels", rel.format(f"{kind}/slide", "slides/slide1.xml"))
        z.writestr("ppt/slides/slide1.xml", f"<p:sld {names}><p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>VDD is 1.1 V</a:t></a:r></a:p></p:txBody></p:sp>"
                                            "</p:spTree></p:cSld></p:sld>")
    assert [b.text for b in load_document(tmp / "s.pptx").blocks] == ["# Slide 1", "VDD is 1.1 V"]
    return "read"


def _excel(tmp: Path) -> str:
    """The reader of Excel workbooks is in the package."""
    import openpyxl

    from techrag.ingest.loaders import load_document

    book = openpyxl.Workbook()
    for row in (["Pin", "Signal"], [14, "RESET_n"]):
        book.active.append(row)
    book.save(tmp / "pins.xlsx")
    text = " ".join(b.text for b in load_document(tmp / "pins.xlsx").blocks)
    assert "| 14 | RESET_n |" in text, text
    return "read"


def run() -> dict:
    from fastapi.testclient import TestClient

    from techrag import __version__
    from techrag.config import Config
    from techrag.domains import DomainRegistry
    from techrag.embeddings import HashEmbedder
    from techrag.engine import RAGEngine
    from techrag.ingest.pipeline import Ingestor
    from techrag.server import create_app
    from techrag.store import Store

    checks: dict = {"version": __version__}
    with tempfile.TemporaryDirectory() as tmp:
        cfg = Config()
        cfg.paths.library_dir = str(Path(tmp) / "library")
        cfg.paths.cache_dir = str(Path(tmp) / "cache")
        cfg.paths.user_data_dir = str(Path(tmp) / "user")
        cfg.embedding.backend = "hash"
        cfg.reranker.enabled = False
        cfg.vision.enabled = False
        cfg.retrieval.query_rewrite = False
        (cfg.sources_dir / "ddr").mkdir(parents=True)
        _make_pdf(cfg.sources_dir / "ddr" / "JESD79-4_selftest.pdf")
        (cfg.sources_dir / "i2c").mkdir(parents=True)
        (cfg.sources_dir / "i2c" / "i2c.md").write_text("# I2C\n\nFast-mode supports up to 400 kbit/s.\n", "utf-8")

        domains = DomainRegistry.load(cfg.domains_file)
        store = Store(cfg.db_path)
        report = Ingestor(cfg, store, HashEmbedder(), domains).run()
        checks["ingest"] = report.summary()
        assert not report.failed, report.failed
        engine = RAGEngine(cfg, store=store, embedder=HashEmbedder(), reranker=None, vision=None, domains=domains)
        res = engine.retrieve("DDR4 tRFC refresh cycle time")
        checks["retrieval_scope"] = res.scope.reason
        assert res.passages and "350" in res.passages[0].text
        with TestClient(create_app(cfg, engine, warmup=False)) as client:
            assert APP_TITLE in client.get("/").text
            assert client.get("/static/app.js").status_code == 200
            info = client.get("/api/info").json()
            checks["documents"] = info["stats"]["documents"]
            png = client.get("/api/documents/1/page/1.png")
            assert png.status_code == 200 and png.content[:4] == b"\x89PNG"
            checks["eval_questions"] = client.get("/api/eval").json()["sets"]["bundled"]
            assert checks["eval_questions"] > 0, "the example question set is not bundled"
        checks["ocr"] = _ocr(Path(tmp))
        checks["excel"] = _excel(Path(tmp))
        checks["slides"] = _slides(Path(tmp))
        from techrag import export

        turn = {"q": "DDR4 tRFC?", "final": {"answer": "tRFC **350 ns** [1].\n\n| a | b |\n|---|---|\n| 1 | ş |", "verification": {"status": "supported", "kept": 1},
                                             "sources": [{"n": 1, "cited": True, "doc_title": "JESD79-4", "page_start": 1}]}}
        made = {f: export.make(f, "Deneme", [turn], "tr", APP_TITLE) for f in ("docx", "pdf")}
        assert made["docx"][:2] == b"PK" and made["pdf"][:4] == b"%PDF"
        checks["export"] = {f: len(b) for f, b in made.items()}
        store.publish(Path(tmp) / "published", cfg.sources_dir)
        checks["publish"] = (Path(tmp) / "published" / "index.sqlite").exists()
    from techrag.launcher import SIZE_DIP, render_icon

    checks["launcher_icon"] = len(render_icon(SIZE_DIP)) == SIZE_DIP * SIZE_DIP * 4
    try:
        import webview  # noqa: F401

        checks["pywebview"] = True
    except Exception as exc:  # only the desktop build needs it
        checks["pywebview"] = f"missing: {exc}"
    checks["ok"] = True
    return checks


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        result = run()
        code = 0
    except Exception:
        result = {"ok": False, "error": traceback.format_exc()}
        code = 1
    text = json.dumps(result, indent=2, default=str)
    if argv:
        Path(argv[0]).write_text(text, encoding="utf-8")
    if sys.stdout:
        print(text)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
