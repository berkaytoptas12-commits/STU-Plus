"""An answer as a Word or PDF file: what the page shows, with the same marks, its sources and the marked piece of the page -
and nothing that could carry a formula, a script or a path into the file."""

import io

import docx
import pymupdf
import pytest
from fastapi.testclient import TestClient

from techrag import export

ANSWER = """tRFC en az **350 ns [1]** olmalıdır. İğne, şişe, ĞÜŞİÖÇ ğüşıöç ≤ 5 mm² 240 Ω µs.

### Kaynaklarda belirtilen
1. REFRESH verilir [1].

2. tRFC beklenir [1-2].
   - 8 Gb için

| Parametre | Min (ns) |
|---|---|
| tRFC | 350 [1] |

DQ iki kenarda değişir [2]. *(şekilden okundu)*

```
a | b
```"""


def turn(answer=ANSWER, status="figure", **final):
    return {"q": "DDR4 tRFC nedir?", "final": {
        "answer": answer, "notice": "Bir not.\nİkinci not.", "model": {"name": "qwen-x"},
        "verification": {"status": status, "kept": 5, "figure": 1, "removed": ["x"], "flagged": [], "details": [
            {"outcome": "kept", "evidence": [{"n": 1, "quotes": ["tRFC for an 8Gb device is 350 ns."], "regions": [{"page": 6, "rects": [[.1, .2, .5, .25]]}]}]},
            {"outcome": "removed", "evidence": [{"n": 1, "quotes": ["çıkarılan ifadenin cümlesi"]}]}]},
        "sources": [{"n": 1, "cited": True, "kind": "passage", "doc_title": "JESD79-4C", "revision": "C", "section": "3.2 Refresh", "page_start": 6,
                     "page_end": 6, "page_label": "4", "extra": {"ocr": True}},
                    {"n": 2, "cited": True, "kind": "calc", "text": "2*3 = 6\nInputs: 2"},
                    {"n": 3, "cited": False, "kind": "passage", "doc_title": "Not cited", "page_start": 1}], **final}}


def text_of(fmt, data):
    if fmt == "pdf":
        with pymupdf.open("pdf", data) as d:
            return "\n".join(p.get_text() for p in d)
    d = docx.Document(io.BytesIO(data))
    return "\n".join([p.text for p in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells])


@pytest.mark.parametrize("fmt", ["docx", "pdf"])
def test_the_file_says_what_the_page_says(fmt):
    text = " ".join(text_of(fmt, export.make(fmt, "", [turn()], "tr", "STU Plus")).split())
    for part in ("DDR4 tRFC nedir?", "350 ns [1]", "ĞÜŞİÖÇ ğüşıöç ≤ 5 mm² 240 Ω", "Kaynaklarda belirtilen", "8 Gb için", "Min (ns)", "(şekilden okundu)",
                 "1 ifade yalnızca şekilden okundu", "Bir not.", "İkinci not.", "JESD79-4C", "rev. C", "s. 6 (4)", "tRFC for an 8Gb device is 350 ns.",
                 "taranmış sayfa", "Hesap", "2*3 = 6", "qwen-x", "standardın yerini tutmaz"):
        assert part in text, part
    assert "**" not in text and "Not cited" not in text and "çıkarılan ifadenin" not in text and "|---" not in text


@pytest.mark.parametrize("fmt", ["docx", "pdf"])
def test_a_conversation_and_what_ended_otherwise(fmt):
    raw = [turn(), {"q": "İkinci?", "cancelled": True}, {"q": "Üçüncü?", "error": "boom http://server:8000 key"}]
    text = text_of(fmt, export.make(fmt, "Refresh notları", raw, "en", "STU Plus"))
    assert "Refresh notları" in text and "1. DDR4 tRFC nedir?" in text and "2. İkinci?" in text
    assert "The answer was stopped." in text and "No answer could be given." in text and "server:8000" not in text


@pytest.mark.parametrize("fmt", ["docx", "pdf"])
def test_document_and_model_text_is_only_text(fmt):
    evil = '<script>x</script><img src="file:///etc/passwd"> \x07 & "\' {=SUM(1)} <b>kalın</b>'
    text = text_of(fmt, export.make(fmt, evil, [{**turn(evil + " [1]"), "q": evil}], "tr", "STU Plus"))
    assert "<script>x</script>" in text and "<b>kalın</b>" in text


def test_numbering_tables_and_code_of_the_answer():
    b = export.blocks(ANSWER)
    assert [(x.kind, x.number, x.level) for x in b if x.kind == "item"] == [("item", 1, 0), ("item", 2, 0), ("item", 0, 1)]
    assert [("b", "350 ns "), ("cite", "[1]")] == b[0].runs[1:3]
    table = next(x for x in b if x.kind == "table")
    assert [["".join(t for _, t in c) for c in r] for r in table.rows] == [["Parametre", "Min (ns)"], ["tRFC", "350 [1]"]]
    assert next(x for x in b if x.kind == "code").runs == [("code", "a | b")]
    assert [x.kind for x in export.blocks("a\n\n---\n| x |\n|---|\n| 1 | 2 |")] == ["text", "rule", "table"]


@pytest.mark.parametrize("title,want", [("DDR4/DDR5: \"tRFC\"?", "DDR4 DDR5 tRFC.pdf"), ("..\\..\\a", "a.pdf"), ("", "STU Plus.pdf"), ("x" * 200, "x" * 80 + ".pdf")])
def test_the_name_of_the_file(title, want):
    assert export.file_name(title, "pdf") == want


@pytest.mark.parametrize("fmt", ["docx", "pdf"])
def test_the_marked_piece_of_the_page_comes_from_the_right_document(engine, cfg, fmt):
    from techrag.server import create_app

    out = engine.ask("DDR5 tRFC değeri nedir?")
    raw = {"q": "DDR5 tRFC değeri nedir?", "final": out}

    def pictures(data):
        if fmt == "pdf":
            with pymupdf.open("pdf", data) as d:
                return sum(len(p.get_images()) for p in d)
        return len(docx.Document(io.BytesIO(data)).inline_shapes)
    with TestClient(create_app(cfg, engine, warmup=False), base_url="http://127.0.0.1") as c:
        r = c.post("/api/export", json={"format": fmt, "lang": "tr", "turns": [raw]})
        assert r.status_code == 200 and "DDR5%20tRFC%20de%C4%9Feri%20nedir." + fmt in r.headers["content-disposition"]
        assert pictures(r.content) >= 1 and "295 ns" in text_of(fmt, r.content)
        for s in out["sources"]:
            s["doc_sha"] = "0" * 64         # another document has this number now
        r = c.post("/api/export", json={"format": fmt, "turns": [raw]})
        assert r.status_code == 200 and pictures(r.content) == 0, "never another document's page"
        assert c.post("/api/export", json={"format": "exe", "turns": [raw]}).status_code == 422
        assert c.post("/api/export", json={"format": fmt, "turns": []}).status_code == 422


@pytest.mark.parametrize("columns,width", [(5, 595), (12, 842), (19, 842), (40, 595)])
def test_no_column_of_a_wide_table_is_lost(columns, width):
    """Beyond the page's edge a table was cut off without a word: values were missing from the report."""
    head = "| " + " | ".join(f"Sütun{j}" for j in range(columns)) + " |\n|" + "---|" * columns
    rows = "\n".join("| " + " | ".join(f"v{i}x{j}" for j in range(columns)) + " |" for i in range(3))
    data = export.make("pdf", "", [turn(head + "\n" + rows)], "tr", "STU Plus")
    text = text_of("pdf", data)
    assert all(f"v{i}x{j}" in text for i in range(3) for j in range(columns)) and f"Sütun{columns - 1}" in text
    with pymupdf.open("pdf", data) as d:
        assert round(d[0].rect.width) == width
        assert all(w[2] < p.rect.width - 40 for p in d for w in p.get_text("words"))


def test_a_long_word_is_not_cut_off():
    text = text_of("pdf", export.make("pdf", "", [turn("Özet " + "0123456789" * 30 + " [1].")], "tr", "STU Plus"))
    assert sum(text.count(c) for c in "56789") >= 150
