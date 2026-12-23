"""The judge's reply is held to a JSON schema by the model server (vLLM structured outputs), and nothing gets worse on
a server that cannot do it: refused, failing or ignored, the verdicts still arrive and are still checked.

The fake server does not enforce anything itself; that the schema means what it should to the grammar engines of vLLM
(xgrammar, llguidance) was checked by hand when it was written, a real model server was not used."""

import json
import threading

import httpx
import pytest
from test_judge import _many_claims_answer, final, judge_calls

from techrag import api
from techrag.config import LLMConfig
from techrag.llm import LLMClient
from techrag.verify import VERDICTS, parse_verdicts, verdict_schema

Q = "DDR5 tRFC değeri nedir?"
SCHEMA = verdict_schema([1])


def _formats(calls):
    return [(c["body"].get("response_format") or {}).get("type") for c in calls]


def _sse(text):
    events = [{"choices": [{"delta": {"content": text}}]}, {"choices": [{"delta": {}, "finish_reason": "stop"}]}]
    return httpx.Response(200, text="".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n",
                          headers={"content-type": "text/event-stream"})


def _client(handler):
    """A client on a server whose reply depends on the response_format type it was asked for."""
    seen = []

    def handle(request):
        fmt = (json.loads(request.content).get("response_format") or {}).get("type")
        seen.append(fmt)
        return handler(fmt)
    cfg = LLMConfig(base_url="http://m/v1", model="qwen-test")
    return LLMClient(cfg, transport=httpx.MockTransport(handle)), seen


def _ask(client):
    return client.chat([{"role": "user", "content": "q"}], json_mode=True, schema=SCHEMA).content


def test_the_schema_allows_exactly_the_claims_and_the_known_verdicts():
    s = verdict_schema([3, 7])["properties"]["verdicts"]
    assert (s["minItems"], s["maxItems"]) == (2, 2)
    assert s["items"]["properties"]["id"]["enum"] == [3, 7]
    assert tuple(s["items"]["properties"]["verdict"]["enum"]) == VERDICTS
    ok = {"verdicts": [{"id": i, "verdict": "supported", "reason": ""} for i in (3, 7)]}
    assert {v for v, _ in parse_verdicts(ok, [3, 7]).values()} == {"supported"}, "what it allows is what is read"


def test_the_judge_is_asked_with_a_schema_for_its_own_claims(engine, fake):
    fake.answer = _many_claims_answer(3)
    v = final(engine, Q)["verification"]
    assert v["status"] == "supported" and v["judge"]["completed"]
    for call in judge_calls(fake):
        ids = [int(ln.split()[1].rstrip(":")) for ln in call["body"]["messages"][-1]["content"].split("\n")
               if ln.startswith("CLAIM ")]
        js = call["body"]["response_format"]["json_schema"]
        assert js["strict"] is True and js["schema"] == verdict_schema(ids)


@pytest.mark.parametrize("status,message", [
    (400, "response_format json_schema is not supported"),
    (422, "[{'type': 'literal_error', 'loc': ('body', 'response_format', 'type')}]"),
    (400, "The provided JSON schema contains features not supported by xgrammar."),
    (400, "Grammar error: unsupported keyword")])
def test_a_server_that_refuses_the_schema_gets_plain_json_from_then_on(status, message):
    client, seen = _client(lambda f: httpx.Response(status, json={"error": {"message": message}})
                           if f == "json_schema" else _sse("{}"))
    assert _ask(client) == "{}" and _ask(client) == "{}"
    assert seen == ["json_schema", "json_object", "json_object"], "refused once, not tried again"


def test_requests_refused_side_by_side_all_go_through():
    """Four judge requests run at once and are refused together, first with the schema and then with plain JSON: also
    those whose refusal arrives after another one already switched the option off."""
    gates = {f: threading.Barrier(4, timeout=10) for f in ("json_schema", "json_object")}

    def handler(fmt):
        if fmt in gates:
            gates[fmt].wait()
            return httpx.Response(400, json={"error": "response_format is not supported"})
        return _sse("free text")
    client, _ = _client(handler)
    out = []
    threads = [threading.Thread(target=lambda: out.append(_ask(client))) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    assert out == ["free text"] * 4


def test_an_unrelated_refusal_keeps_the_schema():
    client, seen = _client(lambda f: httpx.Response(400, json={"error": "maximum context length is 2048 tokens"}))
    with pytest.raises(Exception, match="context length"):
        _ask(client)
    assert seen == ["json_schema"] and client._schema_ok


def test_a_server_that_fails_on_the_schema_is_asked_without_it():
    client, seen = _client(lambda f: httpx.Response(500, json={"error": "boom"}) if f == "json_schema" else _sse("{}"))
    assert [_ask(client) for _ in range(3)] == ["{}"] * 3
    assert seen == ["json_schema", "json_object"] * 2 + ["json_object"], "once may be chance; after twice not sent"


def test_a_server_that_fails_either_way_keeps_the_schema():
    client, seen = _client(lambda f: httpx.Response(500, json={"error": "down"}))
    for _ in range(3):
        with pytest.raises(Exception, match="500"):
            _ask(client)
    assert client._schema_ok, "the server was down, the schema is not to blame"


def test_a_busy_server_is_waited_for_with_the_schema(monkeypatch):
    monkeypatch.setattr(api, "_sleep", lambda s: None)
    left = [2]

    def handler(fmt):
        left[0] -= 1
        return httpx.Response(503, json={"error": "busy"}) if left[0] >= 0 else _sse("{}")
    client, seen = _client(handler)
    assert _ask(client) == "{}" and seen == ["json_schema"] * 3


def test_a_schema_error_reported_inside_the_stream():
    err = "data: " + json.dumps({"error": {"message": "grammar compile failed", "code": 400}}) + "\n\ndata: [DONE]\n\n"
    client, seen = _client(lambda f: httpx.Response(200, text=err, headers={"content-type": "text/event-stream"})
                           if f == "json_schema" else _sse("{}"))
    assert _ask(client) == "{}" and seen == ["json_schema", "json_object"], "not taken for an empty reply"


@pytest.mark.parametrize("reply,state", [('{"color": "red"}', "enforced"), ("hello", "ignored"),
                                         ('{"text": "hello"}', "ignored"), (None, "refused")])
def test_the_connection_test_tells_whether_the_form_is_enforced(reply, state):
    client, _ = _client(lambda f: _sse(reply) if reply is not None else
                        (httpx.Response(400, json={"error": "json_schema unsupported"}) if f == "json_schema" else _sse("hello")))
    assert client.check_schema() == state


def test_the_whole_answer_on_a_server_without_schemas(engine, fake):
    fake.answer = _many_claims_answer(6)
    real, handle = fake._judge, fake.chat

    def chat(body):
        if (body.get("response_format") or {}).get("type") == "json_schema":
            return httpx.Response(400, json={"error": "response_format json_schema is not supported"})
        return handle(body)
    fake.chat, fake.judge = chat, real
    v = final(engine, Q)["verification"]
    assert v["status"] == "supported" and v["judge"]["completed"] and v["judge"]["errors"] == []
    assert v["judge"]["retried"] == 0, "no claim had to be asked again"
    assert "json_object" in _formats(judge_calls(fake))
