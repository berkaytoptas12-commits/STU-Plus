"""Figures: found by their captions wherever they are printed, offered beside an answer, and what the answer reads only
from one kept with its own mark - never as verified, never with a number the page does not print."""

import json

import pymupdf
import pytest
from conftest import _draw_table
from fakeserver import sources_in

from techrag.config import Config
from techrag.figures import Figure, FigureIndex, caption_box, captions, page_of
from techrag.ingest.loaders import load_pdf
from techrag.verify import FIGURE

PROSE = ("The quokka burst read is started by a READ command. The order of the strobe edges of a quokka burst read is shown in "
         "Figure 27. The quokka read latency is 14 clocks.")
SEEN = ("Figure 27 - Quokka burst read operation. Signals from top to bottom: CK_t, DQS_t, DQ. The first rising edge of DQS_t follows "
        "the READ command by 14 clocks; DQ changes on both edges of DQS_t. A curve reaches about 63 mV.")


# ------------------------------------------------------------------------------------------------ captions
@pytest.mark.parametrize("text,want", [
    ("Figure 27 - Read burst operation", [("27", "Read burst operation")]),
    ("Figure 4-12 — State diagram", [("4-12", "State diagram")]),
    ("Fig. 3: Pin assignment", [("3", "Pin assignment")]),
    ("Şekil 5. Zamanlama diyagramı", [("5", "Zamanlama diyagramı")]),
    ("FIGURE 7 Eye mask", [("7", "Eye mask")]),
    ("Figure A.3 Test fixture", [("A.3", "Test fixture")]),
    ("Figure 8\nWrite levelling entry", [("8", "Write levelling entry")]),
    ("Figure 8\nFigure 9 Exit", [("8", ""), ("9", "Exit")]),
    # sentences about a figure, and the list of figures at the front
    ("Figure 27 shows the read burst.", []), ("Figure 27 and Figure 28 are examples.", []), ("Figure 27 is informative", []),
    ("see Figure 27 for details", []), ("Figure 27 Read burst .......................... 84", []),
    ("Figure 3 read data capture in the controller is optional", [])])
def test_what_is_a_caption(text, want):
    assert captions(f"Some text before.\n{text}\n\nAnd after.") == want


def index(*rows):
    return FigureIndex(rows)


def test_the_place_in_the_text_counts_not_the_list_at_the_front():
    ix = index((1, 4, 4, "Figure 27 Read burst operation\nFigure 28 Write burst operation"),
               (1, 84, 84, "Figure 27 Read burst operation"), (1, 90, 90, "Figure 27 Cont."), (2, 5, 5, "Figure 27 - Pinout"))
    assert ix.get(1, "27") == Figure(1, "27", "Read burst operation", 84, 84) and ix.get(2, "27").title == "Pinout"
    assert [f.page_start for f in ix.referred(1, "as in Figure 27, Figure 99 and Figure 27")] == [84]


def test_a_question_finds_the_caption_it_is_about():
    ix = index((1, 10, 10, "Figure 1 Read burst operation with auto precharge"), (1, 11, 11, "Figure 2 Write burst operation"),
               (1, 12, 12, "Figure 3 Clock"), (2, 13, 13, "Figure 4 Read burst operation"))
    assert [f.label for f in ix.search(["read burst timing"])] == ["4", "1"]
    assert [f.label for f in ix.search(["read burst timing"], allowed={1})] == ["1"]
    assert ix.search(["What is the maximum clock frequency?"]) == [], "one shared word is not enough"
    assert [f.label for f in ix.search(["Figure 3 neyi gösteriyor?"], allowed={1})] == ["3"], "its own number is"


def standard(path, prose=PROSE, figure_text=()):
    """Prose on page 2, its figure alone on page 4 (few lines, no image: no 'figure page' by its drawings)."""
    d = pymupdf.open()
    d.new_page().insert_text((72, 90), "JEDEC STANDARD DDR4 SDRAM Supplement", fontsize=14)
    p = d.new_page()
    p.insert_text((72, 90), "1 Burst read", fontsize=14)
    p.insert_textbox(pymupdf.Rect(72, 120, 540, 300), prose, fontsize=11)
    p = d.new_page()
    p.insert_text((72, 90), "2 Timing", fontsize=14)
    _draw_table(p, 190, [["Parameter", "Min", "Max", "Unit"], ["tWOMBAT", "312", "-", "ns"]])
    p = d.new_page()
    p.insert_text((72, 90), "3 Diagrams", fontsize=14)
    for k in range(6):
        p.draw_line((100 + 40 * k, 300), (120 + 40 * k, 260 if k % 2 else 300))
    for y, line in ((200, "CK_t"), (260, "DQS_t"), (300, "DQ"), *figure_text):
        p.insert_text((72, y), line, fontsize=9)
    p.insert_text((180, 420), "Figure 27 - Quokka burst read operation", fontsize=10)
    d.set_toc([[1, "1 Burst read", 2], [1, "2 Timing", 3], [1, "3 Diagrams", 4]])
    path.parent.mkdir(parents=True, exist_ok=True)
    d.save(str(path))
    return path


def test_the_caption_is_told_from_the_sentence_about_it(tmp_path):
    path = standard(tmp_path / "a.pdf")
    doc = load_pdf(path)
    fig = Figure(1, "27", "Quokka burst read operation", 2, 4)

    class Store:
        page_geom = staticmethod(lambda _d, n: doc.pages[n])
    assert caption_box(doc.pages[2], fig) is None and caption_box(doc.pages[4], fig) is not None
    assert page_of(fig, Store) == 4 and page_of(Figure(1, "27", "Quokka burst read operation", 2, 2), Store) == 2


# --------------------------------------------------------------------------------------------------- answers
@pytest.fixture
def lib(cfg, make_engine, fake, clients):
    """An engine whose chat model gets the page as a transcription from a vision model of its own."""
    standard(cfg.sources_dir / "ddr" / "DDR4_Supplement.pdf")
    cfg.retrieval.final_top_k = 3
    fake.describe = lambda msgs: SEEN
    engine = make_engine()
    cfg.vision.model, cfg.vision.same_as_llm = "vl-test", False
    assert not engine.chat_sees_images
    return engine


def _say(fake, *lines):
    """The model cites the page source as [P] and the passage as [T]."""
    def answer(msgs, tools):
        last = msgs[-1]["content"]
        if "CORRECTION REQUEST" in (last if isinstance(last, str) else ""):
            return {"content": '{"fixes": []}'}
        src = sources_in(msgs)
        page = next((n for n, s in src.items() if "(page" in s.split("\n")[0]), 0)
        text = next((n for n, s in src.items() if "(page" not in s.split("\n")[0] and "quokka burst read is started" in " ".join(s.split())), 0)
        return {"content": "\n".join(lines).replace("[P]", f"[{page}]").replace("[T]", f"[{text}]")}
    fake.answer = answer


def _strict(fake):
    """A judge that finds a statement only where its key words stand."""
    seen = []

    def judge(msgs):
        import re

        out = []
        for block in re.split(r"\n\n(?=CLAIM )", msgs[-1]["content"]):
            cid, claim, src = re.match(r"CLAIM (\d+): (.*?)\nTYPE: \w+\nCITED SOURCES:\n(.*)", block, re.S).groups()
            seen.append((claim, src))
            key = "both edges of DQS_t" if "both edges" in claim else "latency is 14" if "latency" in claim else "never printed"
            out.append({"id": int(cid), "verdict": "supported" if key in src else "unsupported", "reason": ""})
        return json.dumps({"verdicts": out})
    fake.judge = judge
    return seen


ASK = "Quokka burst read timing diagram: when does DQ change?"
EDGES = "DQ changes on both edges of DQS_t [P]."
LATENCY = "The quokka read latency is 14 clocks [T]."


def test_a_figure_on_another_page_is_brought_when_it_is_asked_for(lib, fake):
    _say(fake, LATENCY)
    events = list(lib.ask_stream(ASK))
    pages = [s for e in events if e["type"] == "sources" for s in e["sources"] if s["kind"] == "page"]
    assert [p["page_start"] for p in pages] == [4] and "both edges of DQS_t" in pages[0]["text"]
    assert "both edges" not in pages[0]["evidence_text"], "the transcription is no evidence"
    n = sum("Transcribe this page" in json.dumps(c["body"]) for c in fake.calls)
    assert n == 1
    list(lib.ask_stream("What is the quokka read latency?"))
    assert sum("Transcribe this page" in json.dumps(c["body"]) for c in fake.calls) == n, "not asked for: no extra model call"


def test_what_is_read_from_a_figure_is_kept_and_marked(lib, fake):
    _say(fake, LATENCY, EDGES)
    seen = _strict(fake)
    out = lib.ask(ASK)
    v = out["verification"]
    by = {c["text"][:10]: c for c in v["details"]}
    assert v["status"] == "figure" and (v["supported"], v["figure"]) == (1, 1) and not v["removed"]
    assert "edges of DQS_t [" in out["answer"] and out["answer"].count("*(read from the figure)*") == 1
    assert "clocks [" in out["answer"].split("*(read")[0]
    c = by["DQ changes"]
    assert c["status"] == FIGURE and c["codes"] == [{"code": "read_from_figure"}] and c["outcome"] == "kept"
    assert ["TRANSCRIPTION OF THE PAGE IMAGE" in s for claim, s in seen if "edges" in claim] == [False, True], \
        "first against the page's text, like every statement"
    rec = c["evidence"][0]
    assert rec["status"] == "located" and [(r["role"], r["page"]) for r in rec["regions"]] == [("figure", 4)]
    assert "Figure 27" in rec["regions"][0]["quote"]
    assert not v["regenerated"], "nothing to correct"


def test_a_statement_the_figure_does_not_show_is_removed(lib, fake):
    _say(fake, LATENCY, EDGES, "CK_t stops during the burst [P].")
    _strict(fake)
    out = lib.ask(ASK)
    assert "CK_t stops" not in out["answer"] and len(out["verification"]["removed"]) == 1
    assert out["verification"]["status"] == "figure"


def test_a_number_only_the_image_reading_has_is_removed(lib, fake):
    """63 mV is what the vision model read off a curve; the page prints no such number."""
    _say(fake, LATENCY, "The curve reaches 63 mV [P].")
    fake.judge = lambda msgs: json.dumps({"verdicts": [{"id": i, "verdict": "supported", "reason": ""} for i in (1, 2)]})
    out = lib.ask(ASK)
    assert "63" not in out["answer"] and out["verification"]["figure"] == 0


def test_a_statement_without_the_figures_page_is_not_saved_by_it(lib, fake):
    _say(fake, LATENCY, "DQ changes on both edges of DQS_t [T].")
    _strict(fake)
    out = lib.ask(ASK)
    assert "both edges" not in out["answer"] and out["verification"]["figure"] == 0


def test_switched_off_they_are_removed_as_before(lib, fake, cfg):
    cfg.answer.figure_statements = False
    _say(fake, LATENCY, EDGES)
    seen = _strict(fake)
    out = lib.ask(ASK)
    assert "both edges" not in out["answer"] and out["verification"]["status"] == "corrected"
    assert not any("TRANSCRIPTION OF THE PAGE" in s for _, s in seen)


def test_a_failed_second_look_changes_nothing(lib, fake):
    _say(fake, LATENCY, EDGES)
    _strict(fake)
    strict = fake.judge

    def judge(msgs):
        return "no json" if "TRANSCRIPTION OF THE PAGE" in msgs[-1]["content"] else strict(msgs)
    fake.judge = judge
    out = lib.ask(ASK)
    assert "both edges" not in out["answer"] and out["verification"]["status"] == "corrected"


def test_a_model_that_sees_the_image_is_checked_against_a_transcription(lib, fake, cfg):
    cfg.vision.same_as_llm, cfg.vision.model = True, ""
    assert lib.chat_sees_images
    _say(fake, LATENCY)
    _strict(fake)
    lib.ask(ASK)
    assert not any("Transcribe this page" in json.dumps(c["body"]) for c in fake.calls), "only when a statement needs it"
    _say(fake, LATENCY, EDGES)
    out = lib.ask(ASK)
    assert out["verification"]["figure"] == 1 and "both edges" in out["answer"]


# ------------------------------------------------------------------------------------- figures to open, and the tool
def test_related_figures_are_offered_with_the_answer(lib, fake):
    _say(fake, "The quokka burst read is started by a READ command [T].")
    figs = lib.ask("How is a quokka burst read started?")["figures"]
    assert [(f["label"], f["page"], f["title"]) for f in figs] == [("27", 4, "Quokka burst read operation")]
    _say(fake, "tWOMBAT is 312 ns [1].")
    assert "figures" not in lib.ask("tWOMBAT minimum value?")


def test_the_agent_can_look_a_figure_up(lib):
    from techrag.query import QueryPlan
    from techrag.retrieval import Scope
    from techrag.tools import SourceRegistry, ToolExecutor

    def run(scope, **args):
        plan = QueryPlan(question="q", standalone="q", english="q", language="en")
        ex = ToolExecutor(lib.store, lib.retriever, SourceRegistry(), plan, lib.render_page, scope=scope,
                          resolve_standard=lib.domains.detect_entities)
        out = ex.run("find_figure", args)
        assert not out.new_sources, "a caption is no evidence"
        return out.text
    doc = lib.store.documents()[0]
    assert f"document_id {doc.id}" in run(Scope(), query="burst read") and "page 4" in run(Scope(), query="Figure 27")
    assert "No figure caption matches" in run(Scope(), query="thermal resistance")
    assert "Figure 27" not in run(Scope(doc_ids=[], reason="user"), query="burst read")


def test_personal_documents_figures_are_found_too(lib):
    from techrag.library import PERSONAL_OFFSET, LibraryView

    view = LibraryView(lib.shared, lib.shared)
    rows = view.figure_texts()
    assert {r[0] >= PERSONAL_OFFSET for r in rows} == {False, True}
    ix = FigureIndex(rows)
    own = next(f for f in ix.figures if f.doc_id >= PERSONAL_OFFSET)
    assert page_of(own, view) == 4


def test_the_setting_is_on_by_default():
    assert Config().answer.figure_statements
