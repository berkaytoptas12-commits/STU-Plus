"""The source's own sentence for a statement without a highlight (a Turkish statement, an English standard): the model
names it, and it is used only when it stands word for word in the source and is found on the page. Synthetic PDFs and a
scripted model: these check the rules, not how often a real model names the right sentence."""

import json
import re

import pytest

from conftest import judge_calls
from fakeserver import sources_in
from techrag import askctx
from techrag.evidence import quoted_units
from techrag.verify import parse_quotes, quote_schema
from test_judge import final
from test_location_reasons import EQUALIZER, _src
from test_tables_evidence import HEAD, _locator, one_page

CLAIM = "Bağlantı eğitimi sırasında alıcı, eşitleyici ayarlarını kanala uyarlar [1]."
SOURCE = f"Link training starts after reset. {EQUALIZER} The limit is 85 °C for the receiver."
TABLE = "| " + " | ".join(HEAD) + " |\n|---|---|---|---|---|\n| Refresh cycle | tRFC | 350 | - | ns |\n| Exit cycle | tXS | 360 | - | ns |"


def units(quote, claim=CLAIM, source=SOURCE):
    return [u["text"] for u in quoted_units(quote, claim, source)]


def test_a_sentence_of_the_source_is_used():
    assert units(EQUALIZER) == [EQUALIZER]
    assert units("during link training  the receiver adapts its\nequalizer settings") == [EQUALIZER], "line breaks and case aside"
    assert units(EQUALIZER + " The limit is 85 °C for the receiver.") == [EQUALIZER, "The limit is 85 °C for the receiver."]
    row = quoted_units("| Refresh cycle | tRFC | 350 | - | ns |", "Yenileme çevrimi en az 0,35 µs sürer [1].", TABLE)
    assert row[0]["kind"] == "row" and row[0]["numbers"] == ["350"], "the cell that carries the statement's value"


@pytest.mark.parametrize("quote,claim", [
    ("", CLAIM), ("after reset", CLAIM), ("85 °C", CLAIM),                                      # says nothing
    ("During link training the transmitter adapts its equalizer settings to the channel.", CLAIM),    # changed
    ("Bağlantı eğitimi sırasında alıcı eşitleyici ayarlarını kanala uyarlar.", CLAIM),            # translated
    ("The limit is 85 °C for the receiver.", "Sınır 95 °C'dir [1].")])                            # another value
def test_anything_else_is_not(quote, claim):
    assert units(quote, claim) == []


def test_words_that_stand_in_several_sentences_are_not_used():
    source = "The receiver shall be reset after power-up. The receiver shall be reset after an error."
    assert units("The receiver shall be reset", source=source) == []
    assert units("The receiver shall be reset after an error", source=source) == ["The receiver shall be reset after an error."]


def test_the_named_sentence_is_marked_on_the_page():
    _, g = one_page([], body=EQUALIZER)
    loc, src = _locator({1: g}), _src(EQUALIZER)
    assert loc.locate(CLAIM, src)["reason"] == "no_support_terms"
    rec, why = loc.locate_quote(CLAIM, src, EQUALIZER)
    assert why == "" and rec["status"] == "located" and rec["by_model"] and rec["quotes"] == [EQUALIZER]
    assert rec["regions"][0]["page"] == 1 and rec["regions"][0]["rects"]
    assert loc.locate_quote(CLAIM, src, "The receiver ignores the channel.") == (None, "not in the source")
    _, other = one_page([], body="A page with other words only.")
    assert _locator({1: other}).locate_quote(CLAIM, src, EQUALIZER)[0] is None, "in the index, but not on the page"


def test_the_reply_is_read_strictly():
    ids = [1, 2, 3]
    assert parse_quotes({"quotes": [{"id": 1, "text": " a "}, {"id": "2", "text": ""}, {"id": 9, "text": "x"}]}, ids) == {1: "a"}
    assert parse_quotes({"quotes": [{"id": 1, "text": "a"}, {"id": 1, "text": "b"}, {"id": 3}, "x"]}, ids) == {}
    assert parse_quotes(None, ids) == parse_quotes({"quotes": "x"}, ids) == parse_quotes([], ids) == {}
    schema = quote_schema(ids)["properties"]["quotes"]
    assert schema["minItems"] == schema["maxItems"] == 3 and schema["items"]["properties"]["id"]["enum"] == ids


# ------------------------------------------------------------------------------------------------ in an answer

SENTENCE = "The controller shall issue a REFRESH command every tREFI = 7.8 us."
QUESTION = "DDR4 controller REFRESH command"


def quote_calls(fake):
    return [c["body"] for c in fake.calls if "You find the place in a source" in str(c["body"].get("messages", [{}])[0].get("content", ""))]


@pytest.fixture
def asked(engine, fake):
    """One statement whose source sentence shares neither a number nor a term with it; the judge confirms it."""
    def answer(msgs, tools):
        src = sources_in(msgs)
        n = next(k for k in sorted(src) if SENTENCE.split(" = ")[0] in re.sub(r"\s+", " ", src[k]))
        return {"content": f"Denetleyici yenileme komutunu düzenli aralıklarla göndermelidir [{n}]."}
    fake.answer = answer
    fake.judge = lambda msgs: json.dumps({"verdicts": [{"id": int(i), "verdict": "supported", "reason": ""}
                                                       for i in re.findall(r"^CLAIM (\d+):", msgs[-1]["content"], re.M)]})

    def ask(quote):
        fake.quote = quote if callable(quote) else lambda msgs: json.dumps({"quotes": [{"id": 1, "text": quote}]})
        with askctx.active(askctx.AskContext()):
            return final(engine, QUESTION)
    return ask


def record(ev):
    claim = next(c for c in ev["verification"]["details"] if c["outcome"] == "kept")
    return claim, claim["evidence"][0]


def test_an_answer_gets_the_missing_highlight(asked, fake):
    ev = asked(SENTENCE)
    claim, rec = record(ev)
    assert claim["status"] == "supported" and rec["status"] == "located" and rec["by_model"] and rec["regions"]
    assert "REFRESH command" in rec["quotes"][0] and "reason" not in rec
    assert len(quote_calls(fake)) == 1 and ev["calls"]["quote"]["calls"] == 1, "one request, shown in the time panel"
    prompt = quote_calls(fake)[0]["messages"][-1]["content"]
    assert "STATEMENT: Denetleyici" in prompt and "REFRESH command" in prompt
    assert len(judge_calls(fake)) == 1 and "REFRESH" not in ev["answer"], "neither the answer nor its verdicts change"


@pytest.mark.parametrize("reply", [
    "The controller shall issue a REFRESH command every tREFI = 3.9 us.", "", lambda msgs: "no JSON at all",
    lambda msgs: json.dumps({"quotes": [{"id": 7, "text": SENTENCE}]})])
def test_an_unusable_reply_leaves_the_answer_as_it_was(asked, reply):
    claim, rec = record(asked(reply))
    assert claim["status"] == "supported" and rec["status"] == "not_located" and rec["reason"] == "no_support_terms"
    assert not rec["regions"] and "by_model" not in rec


def test_a_failing_model_leaves_the_answer_as_it_was(asked, engine, monkeypatch):
    real = engine.llm.chat

    def chat(msgs, **kw):
        if "You find the place" in str(msgs[0]["content"]):
            raise RuntimeError("server gone")
        return real(msgs, **kw)
    monkeypatch.setattr(engine.llm, "chat", chat)
    claim, rec = record(asked(SENTENCE))
    assert claim["outcome"] == "kept" and rec["reason"] == "no_support_terms"


def test_stopping_the_question_stops_here_too(asked, engine, monkeypatch):
    real = engine.llm.chat

    def chat(msgs, **kw):
        if "You find the place" in str(msgs[0]["content"]):
            raise askctx.Cancelled()
        return real(msgs, **kw)
    monkeypatch.setattr(engine.llm, "chat", chat)
    with pytest.raises(askctx.Cancelled):
        asked(SENTENCE)


def test_no_request_when_there_is_nothing_to_ask(asked, engine, fake, cfg):
    cfg.answer.source_quotes = False
    assert record(asked(SENTENCE))[1]["reason"] == "no_support_terms" and not quote_calls(fake), "switched off"
    cfg.answer.source_quotes = True
    cfg.answer.judge = False
    asked(SENTENCE)
    assert not quote_calls(fake), "a statement the judge did not confirm gets no sentence from the model"
    cfg.answer.judge = True
    fake.answer = fake.judge = None
    ev = final(engine, "DDR5 tRFC nedir?")
    assert all(r["status"] == "located" for c in ev["verification"]["details"] if c["outcome"] == "kept" for r in c["evidence"])
    assert not quote_calls(fake), "every highlight was found"


def test_the_request_fits_the_model_context(engine, monkeypatch):
    from types import SimpleNamespace

    from techrag.tools import SourceRegistry
    from techrag.retrieval import Passage

    reg = SourceRegistry()
    for i in range(1, 7):
        reg.add_passage(Passage(1, "D", "d.pdf", "x", "s", i, i, "text", f"Source {i}. " + "Some long running text. " * 200, 1.0, [i], [i]))
    claims = [SimpleNamespace(id=i, text=f"İfade {i} [{i}].", evidence=[{"n": i, "kind": "passage"}]) for i in range(1, 7)]
    seen = {}

    def chat(msgs, **kw):
        seen.update(tokens=sum(engine._tokens(m["content"]) for m in msgs) + kw["max_tokens"], ids=kw["schema"]["properties"]["quotes"]["maxItems"])
        return SimpleNamespace(content="{}", finish_reason="stop")
    monkeypatch.setattr(engine.llm, "chat", chat)
    monkeypatch.setattr(engine, "context_tokens", lambda: 5000)
    engine._locate_by_quote([(c, 0) for c in claims], reg)
    assert seen["tokens"] <= 5000 and 1 <= seen["ids"] < 6
