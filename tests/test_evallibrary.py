"""Questions made from the library's own checked table cells: only rows with one certain answer, always the same, and
judged by the ordinary evaluation (synthetic library and a scripted model)."""

import json
from types import SimpleNamespace

import pytest
import yaml
from fastapi.testclient import TestClient

from techrag.evallibrary import export_yaml, library_items
from techrag.evaluation import judge_fact, load_items_text, parse_items
from test_feedback_eval import _wait

COLUMNS = ("page", "caption", "parameter", "symbol", "min", "typ", "max", "unit", "conditions", "verified", "status")


def row(symbol="tRFC", parameter="Refresh cycle time", unit="ns", conditions="", page=6, verified=1, status="grounded", doc_id=1, **values):
    r = dict.fromkeys(COLUMNS, "")
    r.update(doc_id=doc_id, symbol=symbol, parameter=parameter, unit=unit, conditions=conditions, page=page,
             verified=verified, status=status, caption="Table 3-1 Timing", **values)
    return r


def doc(i=1, title="JESD79-5 DDR5", entities=("DDR5",), **kw):
    d = dict(id=i, title=title, entities=list(entities), path=f"ddr/{i}.pdf", rel_path=f"ddr/{i}.pdf", missing=False,
             superseded_by=None, doc_type="base")
    d.update(kw)
    return SimpleNamespace(**d)


def make(*rows, docs=None, limit=None):
    docs = docs or [doc()]
    store = SimpleNamespace(documents=lambda: docs, value_rows=lambda ids: [r for r in rows if r["doc_id"] in ids])
    items, total = library_items(store, limit)
    parse_items(items)      # the evaluation reads every item
    return items if limit is None else (items, total)


def test_a_checked_cell_becomes_a_question_with_its_answer():
    (it,) = make(row(min="295", conditions="8Gb"))
    assert it["question"] == "DDR5 için tRFC (Refresh cycle time) minimum değeri nedir? Koşul: 8Gb."
    assert it["facts"] == [{"parameter": ["tRFC", "Refresh cycle time"], "value": "295", "unit": "ns", "qualifier": "min"}]
    assert (it["document"], it["pages"], it["status"], it["kind"]) == ("ddr/1.pdf", [6], "candidate", "value")
    fact = parse_items([it])[0].facts[0]
    assert judge_fact(fact, "DDR5 için tRFC en az 295 ns'dir [1].") == "correct"
    assert judge_fact(fact, "DDR5 için tRFC en az 350 ns'dir [1].") == "conflict"


@pytest.mark.parametrize("bad", [
    row(min="295", verified=0, status="conflict"),              # not confirmed on the page
    row(min="295", verified=1, status="legacy_unchecked"),
    row(symbol="", min="295"),                                  # nothing an answer in another language would name
    row(symbol="tRFC(min)", min="295"),
    row(min="max(10 ns, 4 tCK)"), row(min="10 - 20"),           # not one number
    row(min="1,200"),                                           # 1200 or 1.2?
    row(min="295", unit=""), row(min="4", unit="tCK"),          # no quantity to compare
    row(min="1.14", max="1.26", unit="V"),                      # an answer giving both could not be judged
    row(min="295", conditions="a long condition " * 5)])
def test_rows_without_one_certain_answer_are_left_out(bad):
    assert make(bad) == []


def test_the_same_symbol_with_another_value_is_left_out():
    assert make(row(min="295"), row(min="350", page=9)) == [], "which of the two?"
    assert make(row(min="295"), row(min="350", page=9, verified=0, status="conflict")) == [], "also when that row is unsure"
    (it,) = make(row(min="295"), row(min="295", page=9))
    assert it["pages"] == [6, 9], "the same value on two pages is one question"


def test_conditions_that_tell_the_values_apart_are_required_in_the_answer():
    items = make(row(min="295", conditions="16Gb"), row(min="195", conditions="8Gb"))
    assert [(i["facts"][0]["value"], i["facts"][0]["conditions"]) for i in sorted(items, key=lambda i: i["facts"][0]["value"])] == \
        [("195", ["8Gb"]), ("295", ["16Gb"])]
    fact = next(parse_items([i])[0].facts[0] for i in items if "16Gb" in i["question"])
    assert judge_fact(fact, "8Gb için tRFC 195 ns'dir [1].") == "absent" and judge_fact(fact, "16Gb için tRFC 295 ns'dir [1].") == "correct"
    left = make(row(min="295", conditions="16Gb"), row(min="195", conditions="6Gb"), row(min="410", conditions=""))
    assert [i["facts"][0]["value"] for i in left] == ["295"], '"6Gb" is part of "16Gb", and one row names no condition'
    assert make(row(min="295", conditions="tCK = 5 ns"), row(min="195", conditions="tCK = 6 ns")) == [], "a second time value"


def test_documents_are_named_so_that_the_question_means_one():
    both = [doc(1), doc(2, "DDR5 DIMM Design", ("DDR5",))]
    names = {i["question"].split(" için ")[0] for i in make(row(min="1"), row(min="2", doc_id=2), docs=both)}
    assert names == {"JESD79-5 DDR5", "DDR5 DIMM Design"}, "one standard, two documents: by title"
    assert make(row(min="1"), row(min="2", doc_id=2), docs=[doc(1, "Untitled"), doc(2, "Untitled")]) == []
    for state in ({"missing": True}, {"superseded_by": 9}, {"doc_type": "errata"}):
        assert make(row(min="1"), docs=[doc(1, **state)]) == [], state


def test_the_set_is_stable_and_spread_over_the_documents():
    docs = [doc(1), doc(2, "UFS", ("UFS",))]
    rows = [row(symbol=f"tA{i}", min=str(i + 1)) for i in range(30)] + [row(symbol=f"tB{i}", min=str(i + 1), doc_id=2) for i in range(4)]
    ten, total = make(*rows, docs=docs, limit=10)
    assert total == 34 and len(ten) == 10 and sum(i["document"] == "ddr/2.pdf" for i in ten) == 4
    twenty, _ = make(*reversed(rows), docs=docs, limit=20)
    assert {i["id"] for i in ten} < {i["id"] for i in twenty} and len({i["id"] for i in twenty}) == 20
    assert make(*rows, docs=docs, limit=10)[0] == ten


# -------------------------------------------------------------------------------------- with a real library
@pytest.fixture
def client(engine, cfg):
    from techrag.server import create_app

    return TestClient(create_app(cfg, engine, warmup=False), base_url="http://127.0.0.1")


def test_the_admin_page_runs_it_and_offers_the_file(client, engine):
    assert client.get("/api/eval").json()["sets"]["library"] == 4
    f = client.get("/api/eval/questions?set=library&limit=2")
    assert "library_questions.yaml" in f.headers["content-disposition"] and len(load_items_text(f.text)) == 2
    assert "NOT a validated benchmark" in f.text and yaml.safe_load(f.text)[0]["status"] == "candidate"
    job = _wait(client, client.post("/api/eval/run", json={"set": "library"}).json()["job"])
    assert job["status"] == "done", job["messages"]
    rep = client.get(f"/api/eval/reports/{job['report']['name']}").json()
    by = {(r["expected"]["document"], r["expected"]["facts"][0]["parameter"][0]): r for r in rep["results"]}
    assert rep["set"] == "library" and len(by) == 4 and not rep["summary"].get("benchmark")
    right = by[("ddr/JESD79-5_DDR5_Mini.pdf", "tRFC")]
    assert right["correct"] and right["source_correct"] and right["page_correct"] and right["first_hit_rank"]
    assert client.post("/api/eval/run", json={"set": "library", "limit": 0}).status_code == 422


def test_sources_of_an_answer_carry_their_file(engine):
    """Feedback names the file, and an evaluation item may name its document by file name (both used to be empty)."""
    from techrag.feedback import FeedbackStore

    ans = engine.ask("DDR5 tRFC nedir?")
    paths = {s["doc_path"] for s in ans["sources"] if s["doc_id"]}
    assert "ddr/JESD79-5_DDR5_Mini.pdf" in paths and all(s["doc_path"] for s in ans["sources"] if s["doc_id"])
    rec = FeedbackStore(engine.cfg.user_data_dir).add({"rating": "up", "question": "q", "answer": ans["answer"], "sources": ans["sources"]})
    assert any(s["file"] == "JESD79-5_DDR5_Mini.pdf" for s in rec["sources"])


def test_an_empty_or_old_library_gives_no_questions(client, engine):
    with engine.store.connect() as con:
        con.execute("UPDATE parameters SET status = 'legacy_unchecked'")
    assert library_items(engine.store) == ([], 0) and client.get("/api/eval").json()["sets"]["library"] == 0
    r = client.post("/api/eval/run", json={"set": "library"})
    assert r.status_code == 400 and "empty" in r.json()["detail"]
    assert export_yaml([]).endswith("[]\n")


def test_the_command_line_asks_them_too(cfg, engine, monkeypatch, tmp_path):
    from techrag import cli

    said = []
    monkeypatch.setattr(cli, "_print", said.append)
    monkeypatch.setattr(cli, "_engine", lambda c: engine)
    args = cli.build_parser().parse_args(["eval", "--library", "--limit", "3", "--retrieval-only", "--out", str(tmp_path / "out")])
    assert args.func(cfg, args) == 0 and said[0].startswith("3 of 4 value questions")
    (path,) = (tmp_path / "out").glob("eval_*.json")
    assert json.loads(path.read_text(encoding="utf-8"))["set"] == "library"
