"""Why a cited source got no highlight: a missing highlight carries the step that failed (rec["reason"]) and its
figures (rec["diag"]); what is marked does not change. The UI words every reason in Turkish and English, and the
log gets one line per missing highlight without the document's text.

Synthetic PDFs, as in test_highlight: these check the mechanics, not how often real answers are located."""

import logging
from pathlib import Path
from types import SimpleNamespace

from test_tables_evidence import HEAD, _locator, one_page

import techrag
from techrag.evidence import REASONS
from techrag.geometry import ground_cell
from techrag.tools import Source

EQUALIZER = "During link training the receiver adapts its equalizer settings to the channel."


def _src(text, kind="passage", doc_id=1):
    return Source(1, kind, text, doc_id=doc_id, page_start=1, page_end=1, doc_title="PCIe Base 5.0")


def _rec(body, claim, source_text=None, rows=()):
    _, g = one_page(list(rows), body=body)
    rec = _locator({1: g}).locate(claim, _src(body.replace(". ", ".\n") if source_text is None else source_text))
    assert rec.get("reason") is None or rec["reason"] in REASONS, rec
    return rec


def test_a_located_source_has_no_reason():
    rec = _rec("The refresh cycle time tRFC is 295 ns.", "tRFC 295 ns'dir [1].")
    assert rec["status"] == "located" and "reason" not in rec and "diag" not in rec


def test_a_turkish_claim_sharing_no_number_or_term_with_the_source():
    rec = _rec(EQUALIZER, "Bağlantı eğitimi sırasında alıcı, eşitleyici ayarlarını kanala uyarlar [1].")
    assert (rec["status"], rec["reason"], rec["regions"]) == ("not_located", "no_support_terms", [])


def test_numbers_the_source_does_not_write():
    rec = _rec("The refresh cycle time tRFC is 295 ns.", "tRFC 350 ns'dir [1].")
    assert (rec["status"], rec["reason"]) == ("not_located", "no_support_numbers")


def test_two_equally_good_sentences_say_tie():
    rec = _rec("RTT is set by MR1. The RTT value is also listed in MR2.", "RTT değeri tabloda verilir [1].")
    assert (rec["status"], rec["reason"], rec["regions"]) == ("not_located", "tie", [])


def test_a_sentence_matching_the_page_only_partly_reports_its_coverage():
    # the indexed sentence and the page's text layer differ (cleanup, another page, a transcription ...)
    rec = _rec("The refresh cycle time is defined in Table 4 for each density.", "tRFC 295 ns'dir [1].",
               source_text="The refresh cycle time tRFC is 295 ns.")
    assert (rec["status"], rec["reason"]) == ("not_located", "low_match")
    assert 0.5 < rec["diag"]["coverage"] < 0.8 and rec["diag"]["page"] == 1


def test_a_sentence_printed_twice_on_the_page():
    body = "The receiver shall be reset after 2 ms. Other text sits in between. The receiver shall be reset after 2 ms."
    rec = _rec(body, "Alıcı 2 ms sonra sıfırlanmalıdır [1].", source_text="The receiver shall be reset after 2 ms.")
    assert (rec["status"], rec["reason"], rec["diag"]) == ("ambiguous", "repeated", {"alternatives": 2, "page": 1})


def test_cell_grounding_says_which_relation_failed():
    _, g = one_page([HEAD, ["Refresh cycle", "tRFC", "350", "-", "ns"]])
    assert ground_cell(g, "350", ["tRFC"], ["Min"]).why == ""
    assert ground_cell(g, "999", ["tRFC"], ["Min"]).why == "value_missing"
    assert ground_cell(g, "350", ["tXS"], ["Min"]).why == "row_missing"
    assert ground_cell(g, "350", ["tRFC"], ["Max"]).why == "conflict"
    _, plain = one_page([["Name", "Sym", "Col A", "Col B"], ["Refresh cycle", "tRFC", "350", "-"]])
    assert ground_cell(plain, "350", ["tRFC"], ["Max"]).why == "header_missing"


def test_a_table_row_whose_label_is_not_on_the_page():
    source = "| " + " | ".join(HEAD) + " |\n|---|---|---|---|---|\n| Exit cycle | tXX | 350 | - | ns |"
    rec = _rec("", "tXX en az 350 ns'dir [1].", source_text=source, rows=[HEAD, ["Refresh cycle", "tRFC", "350", "-", "ns"]])
    assert (rec["status"], rec["reason"], rec["diag"]) == ("not_located", "cell_row_missing", {"value": "350"})


def test_a_parameter_row_without_cell_positions():
    _, g = one_page([], body="Some text on the page.")
    rec = _locator({1: g}).locate("tRFC en az 350 ns'dir [1].", _src("tRFC min 350 ns", kind="parameter"))
    assert (rec["status"], rec["reason"]) == ("not_located", "param_no_position")


def test_no_positions_for_the_page_and_a_document_gone_from_the_library():
    src = _src("The refresh cycle time tRFC is 295 ns.")
    assert _locator({}).locate("tRFC 295 ns'dir [1].", src)["reason"] == "no_page"
    gone = _locator({}).locate("tRFC 295 ns'dir [1].", _src(src.text, doc_id=7))
    assert (gone["status"], gone["reason"]) == ("not_located", "no_document")


def test_a_missing_highlight_is_logged_without_the_documents_text(caplog):
    from techrag.engine import RAGEngine
    from techrag.verify import Claim

    _, g = one_page([], body=EQUALIZER)
    loc = _locator({1: g})
    src = _src(EQUALIZER)
    claim = Claim(3, "Bağlantı eğitimi sırasında alıcı, eşitleyici ayarlarını kanala uyarlar [1].", 0, "documented",
                  citations=[1], outcome="kept")
    with caplog.at_level(logging.INFO, logger="techrag.engine"):
        RAGEngine._locate(SimpleNamespace(store=loc.store, catalog=loc.catalog), [claim], SimpleNamespace(get=lambda n: src))
    assert claim.evidence[0]["reason"] == "no_support_terms"
    lines = [r.getMessage() for r in caplog.records if "evidence not located" in r.getMessage()]
    assert len(lines) == 1 and "claim 3 cites [1]" in lines[0] and "no_support_terms" in lines[0], lines
    assert "equalizer" not in lines[0] and "eşitleyici" not in lines[0], "no source or answer text in the log"


def test_every_reason_is_worded_in_both_languages():
    js = (Path(techrag.__file__).parent / "web" / "app.js").read_text(encoding="utf-8")
    for reason in REASONS:
        assert js.count(f"locWhy_{reason}:") == 2, reason
