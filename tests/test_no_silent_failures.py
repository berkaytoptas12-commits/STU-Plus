"""A technical failure is said to be one. An answer the model could not write (its limit used up by thinking, the
server's engine stopped, an empty reply) was shown as "not found in the loaded documents" - to an engineer that means
the standard does not say it - and counted as an abstention by the evaluation. The same for what the search could not
do, and for data that would be wrong without a sign: broken embeddings, formulas in the usage log."""

import csv
import json
import logging

import httpx
import numpy as np
import pytest
from fakeserver import _text
from test_judge import final

from techrag.api import APIError, error_code
from techrag.config import EmbeddingConfig
from techrag.embeddings import APIEmbedder
from techrag.evaluation import EvalItem, run_eval
from techrag.llm import LLMError
from techrag.prompts import ANSWER_NOW, NOT_FOUND
from techrag.tools import safe_eval
from techrag.usage import UsageLog

Q = "DDR5 tRFC değeri nedir?"
THINK = {"choices": [{"delta": {"reasoning_content": "Let me think. " * 30}}]}
LENGTH, STOP = ({"choices": [{"delta": {}, "finish_reason": r}]} for r in ("length", "stop"))
ENGINE_DEAD = {"error": {"message": "EngineDeadError: the engine loop died", "code": 500}}


def _say(text):
    return {"choices": [{"delta": {"content": text}}]}


def _sse(*events):
    return httpx.Response(200, text="".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n",
                          headers={"content-type": "text/event-stream"})


def answers(fake, *replies):
    """The answer requests get these replies in turn (a callable or None: the fake server's own answer)."""
    chat, seen, left = fake.chat, [], list(replies)

    def handle(body):
        if "ANSWER CONTRACT" not in _text(body["messages"][0]["content"]) or body.get("response_format"):
            return chat(body)
        seen.append(body)
        reply = left.pop(0) if len(left) > 1 else left[0]
        return reply if isinstance(reply, httpx.Response) else chat(body)
    fake.chat = handle
    return seen


def thinking(body):
    return body["chat_template_kwargs"]["enable_thinking"]


def test_an_answer_lost_to_thinking_is_asked_again_without_it(engine, fake):
    seen = answers(fake, _sse(THINK, LENGTH), None)
    f = final(engine, Q)
    assert f["verification"]["status"] == "supported" and "295" in f["answer"]
    assert "düşünmeden yazıldı" in f["notice"] and f["thinking"] is False, "said, not passed over"
    assert thinking(seen[0]) and not any(thinking(b) for b in seen[1:])


@pytest.mark.parametrize("reply,code", [((THINK, LENGTH), "answer_cut_off"), ((STOP,), "answer_empty"),
                                        ((THINK, ENGINE_DEAD), "answer_broken"), ((_say("tRFC değeri"), ENGINE_DEAD), "answer_broken")],
                         ids=["thinking-to-the-limit", "empty", "engine-dead", "broken-off"])
def test_no_answer_is_an_error_and_never_not_found(engine, fake, reply, code):
    answers(fake, _sse(*reply))
    with pytest.raises(LLMError) as err:
        final(engine, Q)
    assert error_code(err.value) == code
    for words in NOT_FOUND.values():
        assert words not in str(err.value)


def test_a_model_that_stops_without_a_word_is_told_to_answer(engine, fake):
    seen = answers(fake, _sse(STOP), None)
    assert final(engine, Q)["verification"]["status"] == "supported"
    assert seen[1]["messages"][-1] == {"role": "user", "content": ANSWER_NOW}


def test_a_tool_call_written_as_text_is_no_answer(engine, fake):
    seen = answers(fake, _sse(_say('<tool_call>\n{"name": "search_docs", "arguments": {}}\n</tool_call>'), STOP), None)
    f = final(engine, Q)
    assert f["verification"]["status"] == "supported" and "tool_call" not in f["answer"] and len(seen) >= 2


def test_a_real_not_found_stays_one(engine, fake):
    engine.cfg.answer.search_before_not_found = False
    answers(fake, _sse(_say(NOT_FOUND["tr"]), STOP))
    f = final(engine, Q)
    assert f["verification"]["status"] == "not_found" and f["answer"] == NOT_FOUND["tr"]


def test_an_answer_cut_off_at_the_end_says_so(engine, fake):
    answers(fake, _sse(_say("DDR5 8Gb için tRFC değeri 295 ns'dir [1]. Ayrıca tREFI değeri en fazla"), LENGTH))
    f = final(engine, Q)
    assert "295" in f["answer"] and str(engine.cfg.llm.max_tokens) in f["notice"] and "kesildi" in f["notice"]


def test_the_evaluation_counts_a_failure_as_an_error_not_as_abstaining(engine, fake):
    answers(fake, _sse(STOP))
    s = run_eval(engine, [EvalItem("t", Q, keywords=["295"])])["summary"]
    assert s["errors"] == 1 and s["counts"]["abstention_rate"] == [0, 0]


def test_tool_results_that_do_not_fit_the_context_are_left_out(engine, fake):
    full = httpx.Response(400, json={"error": {"message": "This model's maximum context length is 16384 tokens. However, you requested 17000"}})
    chat, sizes = fake.chat, []

    def handle(body):
        if "ANSWER CONTRACT" in _text(body["messages"][0]["content"]) and not body.get("response_format"):
            tool = any(m["role"] == "tool" for m in body["messages"])
            sizes.append((tool, bool(body.get("tools"))))
            if tool:
                return full
        return chat(body)
    fake.chat = handle
    stages = [e.get("stage") for e in engine.ask_stream(Q)]
    assert "context_full" in stages and sizes[0] == (False, True) and sizes[1] == (True, True) and sizes[-1] == (False, False)


def test_a_question_too_long_for_the_model_is_named(engine, fake):
    answers(fake, httpx.Response(400, json={"error": "maximum context length is 2048 tokens"}))
    with pytest.raises(LLMError) as err:
        final(engine, Q)
    assert error_code(err.value) == "answer_context"


class DeadReranker:
    def score(self, query, passages):
        raise APIError("http://10.0.0.7:8002/v1/rerank -> HTTP 502", 502)


def test_without_the_reranker_the_answer_goes_on_and_says_so(engine, fake, caplog):
    assert final(engine, Q)["notice"] == ""
    engine._reranker = DeadReranker()
    with caplog.at_level(logging.WARNING, logger="techrag.retrieval"):
        f = final(engine, Q)
    assert "295" in f["answer"] and "Reranker" in f["notice"]
    assert any("reranker failed" in r.getMessage() for r in caplog.records)
    assert not any("10.0.0.7" in r.getMessage() for r in caplog.records), "no server address in the log"
    s = run_eval(engine, [EvalItem("t", Q, keywords=["295"])], retrieval_only=True)["summary"]
    assert s["errors"] == 1, "an evaluation without it would measure another system"


@pytest.mark.parametrize("reply,why", [
    (httpx.Response(500, json={"error": {"message": "http://10.0.0.7:8000 is down"}}), "APIError"),
    ({"content": '{"standalone_question": "gizli soru metni', "finish": "length"}, "cut off at the length limit"),
    ({"content": "gizli soru metni"}, "not JSON")])
def test_a_question_that_could_not_be_planned_is_said(engine, fake, monkeypatch, caplog, reply, why):
    """Without the plan a Turkish question is searched with its Turkish words only: "not found" may be wrong then."""
    from techrag.llm import ChatResult

    chat = engine.planner.llm.chat

    def planless(messages, *a, **kw):
        if "retrieval plan" not in str(messages[0]["content"]):
            return chat(messages, *a, **kw)
        if isinstance(reply, httpx.Response):
            raise APIError(f"http://10.0.0.7:8000/v1/chat/completions -> HTTP {reply.status_code}", reply.status_code)
        return ChatResult(content=reply["content"], finish_reason=reply.get("finish", "stop"))

    monkeypatch.setattr(engine.planner.llm, "chat", planless)
    with caplog.at_level(logging.WARNING, logger="techrag"):
        f = final(engine, Q)
    assert "295" in f["answer"] and "yalnızca yazdığınız kelimelerle arandı" in f["notice"] and "Reranker" not in f["notice"]
    said = " ".join(r.getMessage() for r in caplog.records)
    assert why in said and "gizli" not in said and "10.0.0.7" not in said, said
    s = run_eval(engine, [EvalItem("t", Q, keywords=["295"])], retrieval_only=True)["summary"]
    assert s["errors"] == 1, "an evaluation without it would measure another system"


def test_a_planner_switched_off_is_no_failure(engine):
    engine.planner.use_llm = False
    assert final(engine, Q)["notice"] == ""


@pytest.mark.parametrize("vectors,words", [([[1.0, 0.0]], "1 vectors for 2 texts"), ([[1.0, 0.0], [float("nan"), 1.0]], "NaN")])
def test_broken_embeddings_are_refused(vectors, words):
    body = json.dumps({"data": [{"index": i, "embedding": v} for i, v in enumerate(vectors)]})
    e = APIEmbedder(EmbeddingConfig(base_url="http://m/v1", model="emb"),
                    transport=httpx.MockTransport(lambda r: httpx.Response(200, text=body)))
    with pytest.raises(APIError, match=words):
        e.embed_documents(["a", "b"])


def test_good_embeddings_keep_their_order():
    data = {"data": [{"index": 1, "embedding": [0.0, 2.0]}, {"index": 0, "embedding": [3.0, 0.0]}]}
    e = APIEmbedder(EmbeddingConfig(base_url="http://m/v1", model="emb"),
                    transport=httpx.MockTransport(lambda r: httpx.Response(200, json=data)))
    np.testing.assert_allclose(e.embed_documents(["a", "b"]), [[1, 0], [0, 1]])


@pytest.mark.parametrize("question", ['=HYPERLINK("http://x";"tıkla")', "+1+cmd|' /C calc'!A0", "-2+3", "@SUM(1)"])
def test_a_question_is_never_a_formula_in_the_usage_log(tmp_path, question):
    log = UsageLog(tmp_path, tmp_path / "local", user="ayse", machine="pc")
    path = log.record(question, "cevaplandi", tokens={"completion": 12, "calls": 1})
    log.record("DDR5 tRFC = ?", "cevaplandi")
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh, delimiter=";"))
    assert rows[0]["soru"] == "'" + " ".join(question.split()) and rows[0]["toplam_token"] == "12"
    assert rows[1]["soru"] == "DDR5 tRFC = ?", "an ordinary question is untouched"
    assert log.summary()["users"][0]["tokens"] == 12


@pytest.mark.parametrize("expression", ["((9**100)**100)**100", "(9**100)**100**1", "2**101", "10**100**2"])
def test_a_power_tower_does_not_hang_the_calculator(expression):
    with pytest.raises(Exception, match="too large|int too large|out of range"):
        safe_eval(expression)


def test_ordinary_powers_still_work():
    assert safe_eval("2**64") == 2.0**64 and safe_eval("(1.6e9)^2") == pytest.approx(2.56e18)
