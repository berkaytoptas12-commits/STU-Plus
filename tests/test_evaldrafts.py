"""Questions the model drafts from the documents' rules: only what holds against the passage becomes a draft, only what a
person approved is measured."""

import json
import re
import time

import pytest
import yaml
from fastapi.testclient import TestClient

from techrag.evaldrafts import APPROVED, DRAFT, QuestionStore, check, export_yaml, items, make_drafts, passages
from techrag.evaluation import load_items_text

PASSAGE = ("5.3 Self refresh\nThe clock must be stable before self refresh exit. After self refresh exit the controller shall wait\n"
           "tXS (321 ns) before it issues a valid command. Any command may be used afterwards.")
QUOTE = "After self refresh exit the controller shall wait tXS (321 ns) before it issues a valid command."
GOOD = {"question": "DDR4 için self refresh çıkışından sonra geçerli komut vermeden önce hangi süre beklenmelidir?",
        "answer": "tXS süresi (321 ns) beklenmelidir.", "quote": QUOTE, "keywords": ["tXS"]}


@pytest.mark.parametrize("change,why", [
    ({}, ""),
    ({"quote": "After self refresh exit the controller waits for tXS."}, "quote not in the passage"),
    ({"quote": "tXS (321 ns)"}, "quote not in the passage"),                                     # no sentence
    ({"answer": "tXS süresi (312 ns) beklenmelidir."}, "a number of the answer is not in the quote"),
    ({"keywords": ["tRFC"]}, "no key word of the quote"), ({"keywords": []}, "no key word of the quote"),
    ({"question": "DDR4 için self refresh çıkışından sonra tXS süresi beklenmeli midir?"}, "the question gives the answer away"),
    ({"question": "DDR4 self refresh çıkışını anlatın."}, "no question"),
    ({"question": "", "answer": "", "quote": ""}, "nothing suitable"), ({"answer": None}, "form")])
def test_a_draft_must_hold_against_its_passage(change, why):
    draft, reason = check({**GOOD, **change}, PASSAGE, "DDR4")
    assert reason == why and (draft is None) == bool(why)
    if draft:
        assert draft["keywords"] == ["tXS"] and QUOTE in draft["note"] and draft["question"] == GOOD["question"]


def test_a_question_that_forgets_its_standard_gets_it():
    q = {**GOOD, "question": "Self refresh çıkışından sonra geçerli komut vermeden önce hangi süre beklenmelidir?"}
    assert check(q, PASSAGE, "DDR4")[0]["question"].startswith("DDR4: ")
    assert check("no json", PASSAGE, "DDR4") == (None, "form")


# ------------------------------------------------------------------------------------------- with a real library
def _drafting(fake, monkeypatch, reply=None):
    """The fake model drafts from the first 'shall' sentence of the passage it is given."""
    asked = []
    real = fake.chat

    def chat(body):
        system = body["messages"][0]["content"]
        if not (isinstance(system, str) and system.startswith("You write one examination question")):
            return real(body)
        name = re.search(r'name the standard \("(.+?)"\)', system).group(1)
        text = body["messages"][1]["content"].split("PASSAGE:\n", 1)[1]
        asked.append((name, text))
        if reply is not None:
            return fake._sse({"content": reply})
        s = next((" ".join(x.split()) for x in re.split(r"(?<=\.)\s+", text) if re.search(r"\bshall\b", x)), "")
        key = next(iter(re.findall(r"\bREFRESH\b|\bVDD\b|\bohms\b", s)), "")
        return fake._sse({"content": json.dumps({"question": f"{name} standardında bu konuda hangi kural geçerlidir?" if s else "",
                                                 "answer": "Kural budur." if s else "", "quote": s, "keywords": [key] if key else []})})
    monkeypatch.setattr(fake, "chat", chat)
    return asked


@pytest.fixture
def qs(tmp_path):
    return QuestionStore(tmp_path / "u")


def test_drafts_come_from_the_documents_and_are_not_measured(engine, fake, monkeypatch, qs):
    asked = _drafting(fake, monkeypatch)
    out = make_drafts(engine.store, engine.llm, qs, 10)
    drafts = qs.questions()
    assert out["made"] == len(drafts) >= 2 and all(d["status"] == DRAFT for d in drafts)
    assert {n for n, _ in asked} >= {"DDR4", "DDR5"}, "spread over the documents, named by their standard"
    d = next(d for d in drafts if d["keywords"] == ["REFRESH"] and "DDR4" in d["question"])
    assert d["document"] == "ddr/JESD79-4C_DDR4_Mini.pdf" and d["pages"] == [6]
    assert items(qs) == [] and yaml.safe_load(export_yaml(qs)) == [], "nothing counts before a person approved it"
    n = len(asked)
    again = make_drafts(engine.store, engine.llm, qs, 10)
    assert again["made"] == 0 and len(asked) == n, "a passage is never asked for twice"
    assert not passages(engine.shared, {d["key"] for d in qs.items()})


def test_an_expert_corrects_approves_and_rejects(engine, fake, monkeypatch, qs):
    _drafting(fake, monkeypatch)
    make_drafts(engine.store, engine.llm, qs, 10)
    a, b = qs.questions()[:2]
    with pytest.raises(ValueError):
        qs.update(a["id"], {"status": APPROVED, "keywords": []})
    assert qs.counts()["approved"] == 0
    qs.update(a["id"], {"status": APPROVED, "question": "DDR4'te  REFRESH ne sıklıkla verilir?", "keywords": ["REFRESH", ["7.8 us", "7,8 us"]], "pages": [5]})
    qs.update(b["id"], {"status": "rejected"})
    assert qs.counts() == {"approved": 1, "drafts": len(qs.questions()) - 1}
    got = load_items_text(export_yaml(qs))
    assert [(i.question, i.status, i.pages, i.keywords) for i in got] == [
        ("DDR4'te REFRESH ne sıklıkla verilir?", "expert_verified", [5], ["REFRESH", ["7.8 us", "7,8 us"]])]
    assert "key" not in items(qs)[0] and "quote" not in items(qs)[0]
    left = next(d for d in qs.items() if d["id"] == b["id"])
    assert set(left) == {"id", "key", "status"}, "a rejected question leaves only its passage's key"
    assert make_drafts(engine.store, engine.llm, qs, 10)["made"] == 0
    assert qs.update("ex-none", {"status": APPROVED}) is None


def test_a_model_that_is_not_there_is_an_error_not_an_empty_result(engine, fake, monkeypatch, qs):
    import httpx

    monkeypatch.setattr(fake, "chat", lambda body: httpx.Response(401, json={"error": "bad key"}))
    with pytest.raises(RuntimeError):
        make_drafts(engine.store, engine.llm, qs, 5)
    assert qs.items() == [], "the passages can be asked for again"


def test_unusable_replies_are_counted_not_shown(engine, fake, monkeypatch, qs):
    _drafting(fake, monkeypatch, reply=json.dumps({**GOOD, "question": GOOD["question"]}))
    out = make_drafts(engine.store, engine.llm, qs, 5)
    assert out["made"] == 0 and set(out["dropped"]) == {"quote not in the passage"} and qs.questions() == []


def _wait(c, job):
    for _ in range(200):
        j = c.get(f"/api/jobs/{job}").json()
        if j["status"] not in ("queued", "running"):
            return j
        time.sleep(0.05)
    raise AssertionError("still running")


def test_the_admin_page_drafts_approves_and_runs_them(engine, cfg, fake, monkeypatch):
    from techrag.server import create_app

    _drafting(fake, monkeypatch)
    with TestClient(create_app(cfg, engine, warmup=False), base_url="http://127.0.0.1") as c:
        assert c.get("/api/eval").json()["sets"]["expert"] == {"approved": 0, "drafts": 0}
        assert c.post("/api/eval/run", json={"set": "expert"}).status_code == 400, "no approved question yet"
        job = _wait(c, c.post("/api/eval/drafts", json={"count": 2}).json()["job"])
        assert job["status"] == "done" and job["report"]["made"] == 2
        q = c.get("/api/eval/drafts").json()["questions"][0]
        assert q["doc_id"] and "key" not in q
        assert c.put(f"/api/eval/drafts/{q['id']}", json={"status": "expert_verified", "keywords": []}).status_code == 400
        r = c.put(f"/api/eval/drafts/{q['id']}", json={"status": "expert_verified", "question": "DDR5 tRFC değeri nedir?",
                                                       "keywords": ["295"], "pages": [6]})
        assert r.json()["counts"] == {"approved": 1, "drafts": 1}
        assert c.put("/api/eval/drafts/nope", json={"status": "rejected"}).status_code == 404
        job = _wait(c, c.post("/api/eval/run", json={"set": "expert"}).json()["job"])
        rep = c.get(f"/api/eval/reports/{job['report']['name']}").json()
        assert rep["set"] == "expert" and rep["summary"]["n"] == 1 and rep["summary"]["benchmark"] is True
        f = c.get("/api/eval/questions?set=expert")
        assert "expert_questions.yaml" in f.headers["content-disposition"] and len(load_items_text(f.text)) == 1
        assert c.post("/api/eval/drafts", json={"count": 0}).status_code == 422


def test_a_damaged_file_is_kept_aside(qs):
    qs.path.parent.mkdir(parents=True)
    qs.path.write_text("{", encoding="utf-8")
    qs.extend([{"id": "a", "key": "k", "status": "none"}])
    assert len(list(qs.path.parent.glob("eval_questions.damaged-*.json"))) == 1 and len(qs.items()) == 1
