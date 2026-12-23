"""Two evaluation reports side by side: only questions both runs can be compared on, the outcome order wrong < no
answer < correct, honest about chance, and what was different between the runs - without keys or server addresses."""

import json
import re
from pathlib import Path

import pytest
from test_feedback_eval import CUSTOM, _wait, client  # noqa: F401 - client is a fixture

import techrag
from techrag.evalcompare import METRICS, compare, run_setup, sign_test

FACT = {"facts": [{"parameter": ["tRFC"], "value": "295"}], "answerable": True}


def q(i, outcome="correct", rank=1, **kw):
    r = {"id": i, "question": f"Soru {i}?", "status": "draft", "answerable": True, "first_hit_rank": rank,
         "answered": outcome in ("correct", "wrong"), "correct": outcome == "correct", "wrong": outcome == "wrong",
         "clarified": False, "seconds": 10.0, "error": None, "expected": dict(FACT)}
    return {**r, **kw}


def rep(*results, **kw):
    return {"results": list(results), "set": "s.yaml", "retrieval_only": False, "timestamp": "2026-12-23T10:00:00", **kw}


def change(before, after, i="1", **kw):
    c = compare(rep(before, **kw), rep(after, **kw))
    return next(x["change"] for x in c["questions"] if x["id"] == i), c


@pytest.mark.parametrize("before,after,expected,new_wrong", [
    ("missed", "correct", "better", 0), ("wrong", "missed", "better", 0), ("wrong", "correct", "better", 0),
    ("correct", "missed", "worse", 0), ("missed", "wrong", "worse", 1), ("correct", "wrong", "worse", 1),
    ("wrong", "wrong", "same", 0)])
def test_a_wrong_answer_is_worse_than_none(before, after, expected, new_wrong):
    got, c = change(q("1", before), q("1", after))
    assert (got, c["new_wrong"]) == (expected, new_wrong)


def test_unanswerable_and_clarifying_questions():
    un = {"answerable": False, "expected": {"answerable": False}}
    assert change(q("1", "missed", correct=True, **un), q("1", answered=True, correct=False, wrong=True, **un))[0] == "worse"
    clar = {"expected": {**FACT, "clarify": True}}
    assert change(q("1", "missed", **clar), q("1", clarified=True, answered=False, **clar))[0] == "better"
    assert change(q("1"), q("1", "missed", clarified=True, correct=False))[0] == "worse", "asked without need"


def test_an_item_that_expects_nothing_is_never_better_or_worse():
    none = {"correct": None, "wrong": None, "expected": {"answerable": True}}
    assert change(q("1", answered=True, **none), q("1", answered=False, **none))[0] == "same"


def test_only_what_can_be_compared_is_compared_and_the_rest_is_listed():
    other = {"expected": {"facts": [{"parameter": ["tRFC"], "value": "410"}], "answerable": True}}
    a = rep(q("1", "wrong"), q("2"), q("3"), q("4"), q("nur-a", "wrong"), q("6"))
    b = rep(q("1"), q("2", **other), q("3", error="timeout"), q("4"), q("nur-b"), q("6", question="Başka soru?"))
    c = compare(a, b)
    assert c["common"] == 2 and (c["better"], c["worse"], c["same"]) == (1, 0, 1)
    assert c["left_out"] == {"only_a": ["nur-a", "6"], "only_b": ["nur-b", "6"], "changed": ["2"], "errors": ["3"]}
    acc = next(m for m in c["metrics"] if m["name"] == "fact_accuracy_of_all_answerable")
    assert acc["counts"] == [[1, 2], [2, 2]] and acc["change"] == "better", "rates over the common questions only"


def test_a_changed_note_does_not_make_another_question():
    a, b = q("1"), q("1", expected={**FACT, "note": "sayfa 6'ya bakın", "kind": "value", "clarify": False})
    assert compare(rep(a), rep(b))["common"] == 1
    assert compare(rep(q("1", expected={})), rep(b))["common"] == 1, "old reports did not keep what was expected"


def test_directions_of_the_measures():
    c = compare(rep(*[q(str(i)) for i in range(4)]), rep(*[q(str(i), "wrong" if i else "correct", seconds=20.0) for i in range(4)]))
    m = {x["name"]: x["change"] for x in c["metrics"]}
    assert m["wrong_answer_rate_of_all"] == m["fact_accuracy_of_all_answerable"] == m["avg_seconds"] == "worse"
    assert m["answered_rate"] == "", "answering more is neither good nor bad by itself"
    near = compare(rep(q("1", seconds=10.0)), rep(q("1", seconds=10.5)))
    assert next(x for x in near["metrics"] if x["name"] == "avg_seconds")["change"] == "", "servers are never equally busy"


def test_chance_is_named_as_long_as_few_questions_changed():
    assert sign_test(0, 0) == 1.0 and sign_test(3, 3) == 1.0
    assert sign_test(5, 0) == sign_test(0, 5) == pytest.approx(0.0625) and sign_test(6, 0) == pytest.approx(0.03125)

    def run(n):
        return compare(rep(*[q(str(i), "wrong") for i in range(n)]), rep(*[q(str(i)) for i in range(n)]))
    assert not run(5)["clear"] and run(6)["clear"]


def test_retrieval_only_compares_the_search_alone():
    a, b = rep(q("1", rank=None), q("2", rank=3)), rep(q("1", rank=2), q("2", rank=1), retrieval_only=True)
    for r in b["results"]:
        r.update(answered=None, correct=None, wrong=None)
    c = compare(a, b)
    assert c["retrieval_only"] and (c["better"], c["same"], c["new_wrong"]) == (1, 1, 0)
    assert {m["name"] for m in c["metrics"]} <= {"mrr", "recall@1", "recall@3", "recall@5", "recall@8"}


def test_what_was_different_between_the_runs():
    setup = {"version": "0.1.5", "settings": {"llm.context_tokens": 16000, "answer.judge": True, "llm.model": "m"},
             "library": {"documents": 2, "chunks": 90, "content": "aa"}}
    new = {"version": "0.1.6", "settings": {"llm.context_tokens": 32000, "answer.judge": True, "llm.model": "n", "yeni.ayar": 1},
           "library": {"documents": 3, "chunks": 120, "content": "bb"}}
    c = compare(rep(q("1"), setup=setup, model={"name": "m", "mode": "deep"}), rep(q("1"), setup=new, model={"name": "n", "mode": "deep"}))
    assert c["setup_known"] and {d["name"]: (d["a"], d["b"]) for d in c["differences"]} == {
        "version": ("0.1.5", "0.1.6"), "model": ("m", "n"), "llm.context_tokens": (16000, 32000), "library": ([2, 90], [3, 120])}
    old = compare(rep(q("1")), rep(q("1"), setup=new))
    assert not old["setup_known"] and [d["name"] for d in old["differences"]] == ["version"], "nothing is guessed"


def test_nothing_in_common_and_empty_reports():
    for a, b in ((rep(q("1")), rep(q("2"))), (rep(), rep()), ({}, {})):
        c = compare(a, b)
        assert c["common"] == 0 and c["metrics"] == [] and c["questions"] == [] and not c["clear"]


def test_the_setup_holds_no_key_and_no_server_address(engine, cfg):
    cfg.llm.api_key = engine.cfg.llm.api_key = "sk-gizli-anahtar"
    s = run_setup(engine)
    text = json.dumps(s)
    assert s["version"] == techrag.__version__ and s["library"]["documents"] >= 1 and len(s["library"]["content"]) == 12
    assert s["settings"]["llm.context_tokens"] == engine.cfg.llm.context_tokens and "answer.judge" in s["settings"]
    assert "sk-gizli" not in text and "api_key" not in text and "base_url" not in text and "http" not in text


def test_two_runs_compared_through_the_api(client):  # noqa: F811 - the imported fixture
    names = []
    for _ in range(2):
        job = _wait(client, client.post("/api/eval/run", json={"set": "custom", "yaml": CUSTOM, "name": "mine.yaml"}).json()["job"])
        names.append(job["report"]["name"])
    listed = client.get("/api/eval").json()["reports"]
    assert [r["version"] for r in listed] == [techrag.__version__] * 2
    c = client.get("/api/eval/compare", params={"a": names[0], "b": names[1]}).json()
    assert c["common"] == 2 and c["same"] == 2 and c["differences"] == [] and c["setup_known"], c
    get = client.get
    assert get("/api/eval/compare", params={"a": names[0], "b": names[0]}).status_code == 400
    assert get("/api/eval/compare", params={"a": names[0], "b": "../settings.json"}).status_code == 404
    assert get("/api/eval/compare", params={"a": names[0]}).status_code == 422


def test_every_measure_has_a_name_in_both_languages():
    js = (Path(techrag.__file__).parent / "web" / "app.js").read_text(encoding="utf-8")
    for m in METRICS:
        key = "m_recall" if m.startswith("recall@") else f"m_{m}"
        assert len(re.findall(rf"\b{key}:", js)) == 2, key
