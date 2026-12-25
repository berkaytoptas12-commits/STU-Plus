"""The page's words and rarer states, in a real browser: every text exists in both languages with its placeholders
filled, document and model text never becomes markup, a technical failure is worded as one, and the admin screens for
comparing evaluations, the shared key and the judge's reply form. (test_ui covers the everyday flows.)"""

import json
import os
import re
from dataclasses import asdict
from pathlib import Path

import pytest

if not os.environ.get("TECHRAG_REQUIRE_UI"):
    pytest.importorskip("playwright.sync_api")

from test_no_silent_failures import LENGTH, STOP, THINK, _say, _sse, answers  # noqa: E402
from test_ui import _admin, _ask, ui  # noqa: E402, F401 - ui is a fixture

import techrag  # noqa: E402
from techrag.evalcompare import compare  # noqa: E402
from techrag.evaluation import EvalResult, save_report, summarize  # noqa: E402
from techrag.evidence import REASONS  # noqa: E402
from techrag.prompts import NOT_FOUND  # noqa: E402

JS = (Path(techrag.__file__).parent / "web" / "app.js").read_text(encoding="utf-8")
Q = "DDR5 tRFC değeri nedir?"
EVIL = '<img src=x onerror="window.pwned=1"><script>window.pwned=1</script>"\'><b>kalın</b>'


# ------------------------------------------------------------------------------------------ the texts

def test_no_text_is_defined_twice():
    """JavaScript takes the last one without a word: the first was never seen by anyone."""
    body = JS[JS.index("const I18N = {"):]
    body = re.sub(r'"(?:[^"\\]|\\.)*"', '""', body[:body.index("\n};\n")])
    for part in body.split("\n  en: {", 1):
        keys = re.findall(r"(?:^|[\s,{])([A-Za-z_]\w*):", part)
        assert len(keys) > 700 and sorted({k for k in keys if keys.count(k) > 1}) == []


def test_both_languages_have_the_same_texts_with_the_same_placeholders(ui):  # noqa: F811
    bad = ui.evaluate("""() => {
      const holes = (s) => [...new Set(String(s).match(/\\{\\w+\\}/g) || [])].sort().join();
      const keys = new Set([...Object.keys(I18N.tr), ...Object.keys(I18N.en)]);
      return [...keys].filter((k) => !(k in I18N.tr) || !(k in I18N.en) || holes(I18N.tr[k]) !== holes(I18N.en[k]));
    }""")
    assert bad == []


def test_every_text_the_page_asks_for_exists(ui):  # noqa: F811
    asked = set(re.findall(r'\bt\("(\w+)"[),]', JS)) | set(re.findall(r'data-i18n(?:-title)?="(\w+)"',
                                                           (Path(techrag.__file__).parent / "web/index.html").read_text(encoding="utf-8")))
    assert len(asked) > 300
    assert ui.evaluate("(keys) => keys.filter((k) => !(k in I18N.en))", sorted(asked)) == []


def test_placeholders_are_filled_everywhere_and_values_are_taken_literally(ui):  # noqa: F811
    assert ui.evaluate("() => t('m_recall', 5)").count("5") == 2, "a text may use a value twice"
    assert ui.evaluate("() => t('evalFailed', '$& $1 {0}')").endswith("$& $1 {0}")


def test_every_reason_for_a_missing_highlight_reads_as_a_sentence(ui):  # noqa: F811
    recs = [{"n": 1, "status": "not_located", "reason": r, "error": "X",
             "diag": {"coverage": 0.62, "page": 5, "alternatives": 3, "value": "350"}} for r in REASONS]
    for lang in ("tr", "en"):
        texts = ui.evaluate("([lang, recs]) => { LANG = lang; return recs.map((r) => locNote([r]).full); }", [lang, recs])
        assert len(set(texts)) == len(REASONS), "each says something else"
        assert not [x for x in texts if "{" in x or "locWhy" in x or "undefined" in x or not x.endswith(".")]
    assert "%62" in ui.evaluate("([r]) => { LANG = 'tr'; return locWhy(r); }", [recs[REASONS.index("low_match")]])


# ------------------------------------------------------------------------------------------ text is never markup

def test_text_from_documents_and_the_model_is_never_markup(ui, fake):  # noqa: F811
    """A PDF or an answer could carry HTML: it is shown, never run."""
    answers(fake, _sse(_say(f"DDR5 8Gb için tRFC değeri 295 ns'dir [1]. {EVIL} | {EVIL} [1]."), STOP))
    _ask(ui, f"{Q} {EVIL}")
    ui.evaluate("""(evil) => {
      const box = document.createElement("div"); box.id = "probe"; document.body.append(box);
      const md = ["# " + evil, "- " + evil, "1. **" + evil + "**", "| a | b |", "|---|---|", "| " + evil + " | `" + evil + "` |", "```", evil, "```", "*" + evil + "*"].join("\\n");
      box.innerHTML = renderMarkdown(md) + markQuotes(renderMarkdown(evil, false), [evil])
        + evalResultsHtml({ results: [{ id: evil, question: evil, answer: evil, cited: [evil], error: evil, verification_status: evil,
            expected: { document: evil, note: evil, keywords: [evil] }, facts: [{ parameter: evil, value: evil, result: "correct" }], removed: [{ text: evil, reasons: [evil] }] }] });
      state.traces.unshift({ question: evil, at: new Date(), plan: "", reasoning: evil, tools: [evil], sources: [{ n: 1, doc_title: evil, section: evil }], status: evil });
    }""", EVIL)
    ui.wait_for_timeout(300)
    assert ui.evaluate("() => window.pwned") is None
    assert ui.evaluate("() => document.querySelectorAll('.messages img, .messages script, #probe img, #probe script, #probe b').length") == \
        ui.evaluate("() => [...document.querySelectorAll('#probe .ev-body b, #probe summary b')].length"), "only the page's own bold labels"
    assert "onerror" in ui.inner_text("#probe"), "shown as text"


# ------------------------------------------------------------------------------------------ technical failures

@pytest.mark.parametrize("events,words", [((THINK, LENGTH), "uzunluk sınırı"), ((STOP,), "boş cevap verdi")], ids=["cut-off", "empty"])
def test_no_answer_is_worded_as_a_failure(ui, fake, events, words):  # noqa: F811
    answers(fake, _sse(*events))
    ui.fill("#question", Q)
    ui.press("#question", "Enter")
    ui.wait_for_selector(".msg.assistant .verify.warning")
    text = ui.inner_text(".msg.assistant")
    assert words in text and "belgelerde olmadığı anlamına gelmez" in text and NOT_FOUND["tr"] not in text


def test_a_cut_off_answer_carries_a_notice(ui, fake):  # noqa: F811
    answers(fake, _sse(_say("DDR5 8Gb için tRFC değeri 295 ns'dir [1]. Ayrıca tREFI"), LENGTH))
    _ask(ui, Q)
    assert "295" in ui.inner_text(".msg.assistant .body") and "kesildi" in ui.inner_text(".msg.assistant .notice")


def test_a_connection_that_closes_leaves_no_draft_standing(ui):  # noqa: F811
    events = [{"type": "started", "id": "x"}, {"type": "draft", "text": "tRFC değeri yarım"}]
    ui.route("**/api/ask*", lambda route: route.fulfill(status=200, headers={"content-type": "text/event-stream"},
                                                       body="".join(f"data: {json.dumps(e)}\n\n" for e in events)))
    ui.fill("#question", Q)
    ui.press("#question", "Enter")
    ui.wait_for_selector(".msg.assistant .verify.warning")
    text = ui.inner_text(".msg.assistant")
    assert "yarıda kesildi" in text and "yarım" not in text.replace("yarıda", "")
    assert not ui.is_disabled("#btn-send"), "the next question can be asked"


# ------------------------------------------------------------------------------------------ time and tokens

def test_time_panel_shows_the_prompt_and_what_came_from_the_cache(ui):  # noqa: F811
    calls = {"answer": {"calls": 2, "seconds": 9, "completion_tokens": 120, "prompt_tokens": 31000, "cached_tokens": 28500},
             "judge": {"calls": 1, "seconds": 2, "completion_tokens": 40, "prompt_tokens": 900, "cached_tokens": 0},
             "plan": {"calls": 1, "seconds": 1, "completion_tokens": 10, "estimated": True}}
    lines = ui.evaluate("""(calls) => { const d = document.createElement("div"); d.innerHTML = timingDetailHtml({ timings: { total: 12 }, calls });
      return d.querySelector(".calls").innerHTML.split("<br>"); }""", calls)
    row = {k: next(x for x in lines if x.startswith(k)) for k in ("planlayıcı", "cevap", "denetçi")}
    assert "istem 31.000 token (önbellekten: 28.500)" in row["cevap"]
    assert "istem 900 token" in row["denetçi"] and "önbellek" not in row["denetçi"] and "istem" not in row["planlayıcı"]


# ------------------------------------------------------------------------------------------ admin

def _report(cfg, stamp, outcomes, version, context, retrieval_only=False):
    res = []
    for i, o in outcomes.items():
        res.append(EvalResult(i, f"Soru {i}?", "draft", True, 1, answered=o != "missed", correct=o == "correct", wrong=o == "wrong",
                              seconds=10.0, answer=f"cevap-{i}-{o}", expected={"answerable": True, "facts": [{"parameter": ["tRFC"], "value": "295", "unit": "ns"}]}))
    path = save_report({"summary": summarize(res), "results": [asdict(r) for r in res], "timestamp": f"2026-12-{stamp}T10:00:00", "set": "bundled",
                        "retrieval_only": retrieval_only, "model": {"mode": "deep", "name": "qwen"},
                        "setup": {"version": version, "settings": {"llm.context_tokens": context}, "library": {"content": "a"}}}, cfg.user_data_dir / "eval_reports")
    return path.rename(path.with_name(f"eval_202612{stamp}_100000.json"))


def test_two_evaluations_side_by_side(ui, cfg):  # noqa: F811
    _admin(ui, "adm-eval")
    ui.wait_for_function("() => document.querySelector('#eval-reports').textContent")
    assert ui.is_hidden("#eval-compare"), "nothing to compare yet"
    a = _report(cfg, 20, {"a": "missed", "b": "correct", "c": "correct", "d": "wrong"}, "0.1.5", 16000)
    b = _report(cfg, 21, {"a": "correct", "b": "wrong", "c": "correct", "d": "correct"}, "0.1.6", 32000)
    _report(cfg, 19, {"a": "correct"}, "0.1.5", 16000, retrieval_only=True)
    ui.evaluate("() => loadEvalInfo()")
    ui.wait_for_selector("#eval-compare:not([hidden])")
    assert (ui.input_value("#eval-cmp-a"), ui.input_value("#eval-cmp-b")) == (a.name, b.name), "the newest against the last one like it"
    ui.click("#btn-eval-compare")
    ui.wait_for_selector(".cmp-verdict")
    text = ui.inner_text("#eval-result")
    c = compare(json.loads(a.read_text(encoding="utf-8")), json.loads(b.read_text(encoding="utf-8")))
    assert (c["better"], c["worse"], c["same"], c["new_wrong"]) == (2, 1, 1, 1)
    assert "4 ortak soru: 2 iyileşti, 1 kötüleşti, 1 aynı kaldı." in text and "1 soruda yeni yanlış cevap var" in text and "rastlantı" in text
    assert "Uygulama sürümü: 0.1.5 → 0.1.6" in text and "Bağlam uzunluğu (token): 16000 → 32000" in text
    items = ui.locator("#eval-result .ev-item")
    assert items.count() == 4 and [i for i in range(4) if items.nth(i).is_visible()] == [0, 1, 2], "the unchanged one is folded away"
    assert "yeni yanlış" in items.nth(0).inner_text(), "what got worse comes first"
    items.nth(0).locator("summary").click()
    assert ui.locator(".cmp-side").nth(0).inner_text().count("cevap-b-correct") == 1 and "cevap-b-wrong" in ui.locator(".cmp-side").nth(1).inner_text()
    ui.check(".cmp-all")
    assert items.nth(3).is_visible()
    ui.select_option("#eval-cmp-a", b.name)
    ui.click("#btn-eval-compare")
    assert "İki farklı rapor seçin" in ui.inner_text("#eval-result")
    assert "{" not in text and "undefined" not in text and "NaN" not in text


def test_the_page_and_the_comparison_judge_an_outcome_alike(ui):  # noqa: F811
    """The badge (page) and better/worse (server) come from two places: they must agree on what is right and wrong."""
    base = {"id": "1", "question": "q", "status": "draft", "answerable": True, "first_hit_rank": 1, "expected": {}}
    from techrag.evalcompare import _outcome
    cases = [dict(base, answered=a, correct=c, wrong=w, clarified=cl, answerable=an, expected={"clarify": ec}) for a, c, w in
             ((True, True, False), (True, False, True), (False, False, False), (True, None, None), (False, None, None), (False, True, False))
             for cl in (False, True) for an in (True, False) for ec in (False, True) if not (cl and a)]
    page = ui.evaluate("(cs) => cs.map((c) => evVerdict(c)[0])", cases)
    want = {0: "bad", 1: "miss", 2: "ok", None: "none"}
    assert [(c, p) for c, p in zip(cases, page) if want[_outcome(c, False)] != p] == []


def test_the_shared_key_is_written_only_when_asked(ui, cfg, tmp_path):  # noqa: F811
    share = tmp_path / "ortak"
    share.mkdir()
    ui.evaluate("() => postJSON('/api/settings', { auth: { api_key: 'sk-ortak-1' } }, 'PUT')")

    def save(tick=None):
        ui.evaluate("() => loadAdminSettings()")
        ui.fill("#org-path", str(share))
        start = ui.is_checked("#org-include-key")
        if tick is not None:
            ui.set_checked("#org-include-key", tick)
        ui.evaluate("() => saveOrg()")
        return start, "sk-ortak-1" in (share / "kurum-ayarlari.yaml").read_text(encoding="utf-8"), ui.inner_text("#org-save-status")
    _admin(ui, "adm-settings")
    assert save()[:2] == (False, False), "a new setup: not ticked, not written"
    assert save(True)[:2] == (False, True)
    assert save()[:2] == (True, True), "saving again takes the key away from nobody"
    start, there, said = save(False)
    assert (start, there) == (True, False) and "kaldırıldı" in said


def test_a_key_everyone_can_read_is_said_in_words(ui, tmp_path, monkeypatch):  # noqa: F811
    from techrag import readers

    share = tmp_path / "ortak"
    share.mkdir()
    who = [["authenticated", "domain_users"]]
    monkeypatch.setattr(readers, "crowds", lambda p: who[0])
    ui.evaluate("() => postJSON('/api/settings', { auth: { api_key: 'sk-ortak-2' } }, 'PUT')")
    _admin(ui, "adm-settings")
    ui.evaluate("() => loadAdminSettings()")
    assert ui.inner_text("#org-key-open") == ""
    ui.fill("#org-path", str(share))
    ui.set_checked("#org-include-key", True)
    ui.evaluate("() => saveOrg()")
    text = ui.inner_text("#org-key-open")
    assert "Authenticated Users (oturum açan herkes), Domain Users" in text and "BT biriminden" in text and "sk-ortak" not in text
    for who[0], words in ((None, "öğrenilemedi"), ([], "")):        # opened again later
        ui.evaluate("() => loadAdminSettings()")
        ui.wait_for_function("(w) => { const x = document.querySelector('#org-key-open').textContent; return w ? x.includes(w) : !x; }", arg=words)
    who[0] = ["everyone"]
    ui.set_checked("#org-include-key", False)
    ui.evaluate("() => saveOrg()")
    assert ui.inner_text("#org-key-open") == "", "no key in the file"


@pytest.mark.parametrize("form,words", [("enforced", "uyguluyor"), ("ignored", "uygulamıyor"), ("refused", "desteklemiyor"), (None, "")])
def test_the_connection_test_says_whether_the_judges_form_is_enforced(ui, form, words):  # noqa: F811
    ui.route("**/api/settings/models*", lambda r: r.fulfill(json={"ok": True, "models": ["chat"]}))
    ui.route("**/api/settings/test*", lambda r: r.fulfill(json={"ok": True, "detail": "reply: 'OK'", "latency_ms": 5, **({"reply_form": form} if form else {})}))
    ui.click("#btn-settings")
    card = ui.locator('#svc-grid .svc[data-svc="llm"]')
    card.locator(".test").click()
    ui.wait_for_function("() => /✓/.test(document.querySelector('#svc-grid .svc[data-svc=\"llm\"] .result').textContent)")
    text = card.locator(".result").inner_text()
    assert ("Denetçi kalıbı" in text) == bool(form) and words in text


def test_an_unreachable_server_is_worded_for_the_place_it_is_seen(ui, engine, monkeypatch):  # noqa: F811
    from techrag import tls
    from techrag.llm import LLMError

    def down(*a, **k):
        raise LLMError("LLM server unreachable: connection refused", tls.CONNECT)
    monkeypatch.setattr(engine.llm, "stream", down)
    ui.fill("#question", Q)
    ui.press("#question", "Enter")
    ui.wait_for_selector(".msg.assistant .verify.warning")
    assert "Model sunucusuna bağlanılamadı" in ui.inner_text(".msg.assistant"), "a question: what the user can do"


# ------------------------------------------------------------------------ sentences named by the model, own questions

def test_a_sentence_named_by_the_model_is_marked_and_said_so(ui, engine, fake):  # noqa: F811
    from fakeserver import sources_in

    def answer(msgs, tools):
        src = sources_in(msgs)
        n = next(k for k in sorted(src) if "REFRESH command every" in re.sub(r"\s+", " ", src[k]))
        return {"content": f"Denetleyici yenileme komutunu düzenli aralıklarla göndermelidir [{n}]."}
    fake.answer = answer
    fake.judge = lambda msgs: json.dumps({"verdicts": [{"id": int(i), "verdict": "supported", "reason": ""}
                                                       for i in re.findall(r"^CLAIM (\d+):", msgs[-1]["content"], re.M)]})
    fake.quote = lambda msgs: json.dumps({"quotes": [{"id": 1, "text": "The controller shall issue a REFRESH command every tREFI = 7.8 us."}]})
    _ask(ui, "DDR4 controller REFRESH command")
    ui.click(".msg.assistant .body button.cite")
    ui.wait_for_selector("#tab-source .hl", timeout=15000)
    note = ui.locator("#tab-source .pv-note")
    assert "Cümleyi model gösterdi" in note.inner_text() and "aynen geçiyor" in note.get_attribute("title")
    assert "⚠" not in note.inner_text(), "it was found: no warning"
    assert ui.evaluate("() => t('cStage_quote')") == "alıntı yeri"


def test_questions_from_the_library_s_own_tables(ui):  # noqa: F811
    _admin(ui, "adm-eval")
    ui.wait_for_function("() => document.querySelector('#eval-set-library').textContent.includes('4 soru')")
    ui.fill("#eval-library-limit", "2")
    with ui.expect_download() as d:
        ui.click("#btn-eval-download-library")
    text = Path(d.value.path()).read_text(encoding="utf-8")
    assert d.value.suggested_filename == "library_questions.yaml" and text.count("- id: lib-") == 2
    ui.check("input[name=eval-set][value=library]")
    ui.check("#eval-retrieval-only")
    ui.click("#btn-eval-run")
    ui.wait_for_selector(".ev-item >> nth=1", timeout=30000)
    assert ui.locator(".ev-item").count() == 2
    ui.wait_for_function("() => document.querySelector('#eval-reports').textContent.includes('kütüphane tablolarından')")


def test_a_library_without_checked_tables_offers_no_own_questions(ui, engine):  # noqa: F811
    with engine.store.connect() as con:
        con.execute("UPDATE parameters SET verified = 0")
    _admin(ui, "adm-eval")
    ui.wait_for_function("() => document.querySelector('#eval-set-library').textContent.includes('0 soru')")
    assert ui.is_disabled("input[name=eval-set][value=library]") and ui.is_disabled("#btn-eval-download-library")


def test_a_damaged_organization_file_is_worded_as_one(ui):  # noqa: F811
    say = lambda o: ui.evaluate("(o) => orgLine(o) + orgIgnoredLine(o)", {"path": "X/kurum-ayarlari.yaml", "source": "env", **o})  # noqa: E731
    assert "bozuk" in say({"loaded": True, "cached": True, "error": "damaged"}) and "son okunan kopya" in say({"loaded": True, "cached": True, "error": "damaged"})
    assert "bozuk" in say({"loaded": False, "cached": False, "error": "damaged"})
    assert "ulaşılamadı" in say({"loaded": True, "cached": True, "error": "not_found"})
    assert say({"loaded": True, "error": "", "ignored": ["answer.judge_batch"]}).endswith("atlandı: answer.judge_batch.")



# ------------------------------------------------------------------------------------------ figures

def test_what_was_read_from_a_figure_looks_different_and_figures_can_be_opened(ui, fake):  # noqa: F811
    from fakeserver import sources_in

    def answer(msgs, tools):
        src = sources_in(msgs)
        page = next(n for n, s in src.items() if "(page" in s.split("\n")[0])
        text = next(n for n, s in src.items() if "350 ns" in s and n != page)
        return {"content": f"The refresh cycle time tRFC for an 8Gb device is 350 ns [{text}]. "
                           f"The REFRESH command comes before the first ACTIVATE edge [{page}]."}

    def judge(msgs):
        body = msgs[-1]["content"]
        ids = [int(i) for i in re.findall(r"^CLAIM (\d+):", body, re.M)]
        ok = {i: "350 ns" in c or "TRANSCRIPTION OF THE PAGE" in c for i, c in zip(ids, re.split(r"^CLAIM \d+:", body, flags=re.M)[1:])}
        return json.dumps({"verdicts": [{"id": i, "verdict": "supported" if ok[i] else "unsupported", "reason": ""} for i in ids]})
    fake.answer, fake.judge = answer, judge
    fake.describe = lambda msgs: "Figure 3-2 Refresh timing: the REFRESH command comes before the first ACTIVATE edge."
    _ask(ui, "DDR4 refresh timing diagram")
    ui.wait_for_selector(".msg.assistant .verify.figure")
    box = ui.inner_text(".msg.assistant .verify")
    assert "yalnızca sayfadaki şekilden okundu" in box and "Kalan 1 ifade metinle doğrulandı" in box and "✓" not in box
    assert ui.locator(".msg.assistant .body em", has_text="read from the figure").count() + \
        ui.locator(".msg.assistant .body em", has_text="şekilden okundu").count() == 1
    ui.locator(".msg.assistant .verify details summary").last.click()
    assert "şekilden okundu" in ui.inner_text(".msg.assistant .verify .badge.st-figure")
    ui.click(".msg.assistant .body button.cite >> nth=-1")
    ui.wait_for_function("() => /Sayfa 7/.test((document.querySelector('#tab-source .pv-label') || {}).textContent || '')")
    ui.wait_for_selector("#tab-source .hl", state="attached")
    fig = ui.locator(".rel-figs button")
    assert fig.count() >= 1 and "Şekil 3-2 — Refresh timing · s. 7" in ui.inner_text(".rel-figs")
    if os.environ.get("SHOT"):
        ui.screenshot(path=os.environ["SHOT"])
    ui.evaluate("""() => { const el = document.querySelector('.msg.assistant'); window.pwned = 0;
      const b = el.cloneNode(true); document.body.append(b);
      renderFinal(b, { answer: 'x', figures: [{ doc_id: 1, page: 7, label: '<img src=x onerror=pwned=1>', title: '<b>t</b>', doc_title: '"><i>' }] }); }""")
    assert ui.locator(".rel-figs img, .rel-figs b, .rel-figs i").count() == 0 and ui.evaluate("() => window.pwned") == 0


def test_the_figure_setting_is_saved(ui):  # noqa: F811
    _admin(ui, "adm-settings")
    ui.evaluate("() => document.querySelectorAll('#adm-settings details').forEach((d) => { d.open = true; })")
    ui.wait_for_function("() => document.querySelector('#ctx-info').textContent.length > 0")
    assert ui.is_checked("#set-figures")
    ui.uncheck("#set-figures")
    ui.click("#btn-save-admin-settings")
    ui.wait_for_function("() => document.querySelector('#adm-settings-status').textContent.length > 0")
    s = ui.evaluate("async () => (await (await fetch('/api/settings')).json())")
    assert s["answer"]["figure_statements"] is False and s["answer"]["source_quotes"] is True


# ------------------------------------------------------------------------------------------ expert questions

def test_an_expert_reviews_the_drafts(ui, cfg):  # noqa: F811
    from techrag.evaldrafts import QuestionStore

    qs = QuestionStore(cfg.user_data_dir)
    base = {"status": "draft", "kind": "design", "keywords": ["REFRESH", ["7.8 us", "7,8 us"]], "document": "ddr/JESD79-4C_DDR4_Mini.pdf",
            "doc_title": "JESD79-4C " + EVIL, "pages": [6], "note": "Beklenen " + EVIL}
    qs.extend([{**base, "id": "ex-a", "key": "a", "question": "REFRESH ne sıklıkla verilir? " + EVIL},
               {**base, "id": "ex-b", "key": "b", "question": "İkinci soru?"}])
    _admin(ui, "adm-eval")
    ui.wait_for_function("() => document.querySelector('#eval-set-expert').textContent.includes('0 onaylı, 2 taslak')")
    assert ui.is_disabled("input[name=eval-set][value=expert]"), "drafts cannot be measured"
    ui.click("#btn-ex-review")
    ui.wait_for_selector(".ex-card[data-id=ex-a]")
    assert ui.locator(".ex-card img, .ex-card script, .ex-card b").count() == 0 and not ui.evaluate("() => window.pwned")
    assert ui.input_value(".ex-card[data-id=ex-a] .ex-k") == "REFRESH; 7.8 us | 7,8 us"
    if os.environ.get("SHOT2"):
        ui.screenshot(path=os.environ["SHOT2"])
    ui.fill(".ex-card[data-id=ex-a] .ex-k", " ; ")
    ui.click(".ex-card[data-id=ex-a] .ex-ok")
    ui.wait_for_function("() => /keyword/.test(document.querySelector('.ex-card[data-id=ex-a] .ex-msg').textContent)")
    ui.fill(".ex-card[data-id=ex-a] .ex-k", "REFRESH; 7.8 us | 7,8 us")
    ui.fill(".ex-card[data-id=ex-a] .ex-q", "DDR4 REFRESH aralığı nedir?")
    ui.click(".ex-card[data-id=ex-a] .ex-ok")
    ui.wait_for_function("() => document.querySelector('#eval-set-expert').textContent.includes('1 onaylı, 1 taslak')")
    assert "onaylı" in ui.inner_text(".ex-card[data-id=ex-a] .ex-state") and ui.is_enabled("input[name=eval-set][value=expert]")
    ui.click(".ex-card[data-id=ex-b] .ex-no")
    ui.wait_for_function("() => !document.querySelector('.ex-card[data-id=ex-b]')")
    got = {d["id"]: d for d in qs.items()}
    assert got["ex-a"]["status"] == "expert_verified" and got["ex-a"]["question"] == "DDR4 REFRESH aralığı nedir?"
    assert got["ex-a"]["keywords"] == ["REFRESH", ["7.8 us", "7,8 us"]] and got["ex-b"] == {"id": "ex-b", "key": "b", "status": "rejected"}
    ui.click(".ex-card[data-id=ex-a] .ex-open")
    ui.wait_for_function("() => /Sayfa 6/.test((document.querySelector('#tab-source .pv-label') || {}).textContent || '')")


def test_drafting_says_what_it_did(ui):  # noqa: F811
    _admin(ui, "adm-eval")
    ui.click("#btn-ex-make")       # the test's model answers "OK": nothing usable
    ui.wait_for_function("() => /Yeni taslak çıkmadı|taslak hazır/.test(document.querySelector('#eval-status').textContent)")
    assert "Yeni taslak çıkmadı" in ui.inner_text("#eval-status") and ui.is_enabled("#btn-ex-make") and ui.is_enabled("#btn-eval-run")


# ------------------------------------------------------------------------------------------ saved chats and changed libraries

def _open_last_chat(ui):  # noqa: F811
    ui.evaluate("async () => { document.querySelector('#tab-source').innerHTML = '';"
                " const c = (await getJSON('/api/chats')).chats[0]; await openConv(c.id); }")
    ui.click(".msg.assistant .body button.cite >> nth=0")


def _shown(ui):  # noqa: F811
    ui.wait_for_function("() => { const i = document.querySelector('#tab-source .page-view:not([hidden]) img'); return i && i.naturalWidth > 0; }")
    return ui.evaluate("async () => { const m = /documents\\/(\\d+)\\/page\\/(\\d+)/.exec(document.querySelector('#tab-source img').src);"
                       " const d = await getJSON(`/api/documents/${m[1]}`); return [d.rel_path || d.path, +m[2]]; }")


@pytest.fixture
def asked(ui):  # noqa: F811
    _ask(ui, Q)
    ui.wait_for_selector(".msg.assistant .msg-actions:not([hidden])")
    ui.click(".msg.assistant .body button.cite >> nth=0")
    return _shown(ui)


def test_an_old_chat_finds_its_document_after_everything_was_indexed_again(ui, asked, cfg, clients, registry):  # noqa: F811
    """Every document gets another number then: the citations of all saved chats led nowhere."""
    from techrag.ingest.pipeline import Ingestor
    from techrag.store import Store
    before = {d.path: d.id for d in Store(cfg.db_path).documents()}
    st = Store(cfg.db_path)
    Ingestor(cfg, st, clients["embedder"], registry, llm=clients["llm"], vision=clients["vision"]).run(rebuild=True)
    assert not set(before.values()) & {d.id for d in st.documents()}
    _open_last_chat(ui)
    assert _shown(ui) == asked and "DDR5" in asked[0]
    ui.wait_for_selector("#tab-source .hl", state="attached")


def test_an_old_chat_never_shows_another_librarys_page(ui, asked, cfg, clients, registry, tmp_path):  # noqa: F811
    """The same number is another document there: its page stood under the old title, marked as the evidence."""
    import copy

    from conftest import make_standard_pdf

    from techrag.ingest.pipeline import Ingestor
    from techrag.store import Store
    other = tmp_path / "lib2"
    for n, trfc in ((1, "111"), (2, "222"), (3, "333")):
        make_standard_pdf(_dir(other / "sources" / "x") / f"{n}_LPDDR3.pdf", "DDR3", trfc, "9.9", "Z")
    c2 = copy.deepcopy(cfg)
    c2.paths.library_dir = str(other)
    Ingestor(c2, Store(c2.db_path), clients["embedder"], registry, llm=clients["llm"], vision=clients["vision"]).run()
    ui.evaluate("async (p) => { await postJSON('/api/library/open', { path: p, read_only: false }); await loadInfo(); await loadDocs(); }", str(other))
    _open_last_chat(ui)
    ui.wait_for_selector("#tab-source .doc-gone")
    assert "başka bir belgenin sayfası gösterilmez" in ui.inner_text("#tab-source .doc-gone")
    assert ui.locator("#tab-source img").count() == 0 and "295" in ui.inner_text("#tab-source .source-excerpt")
    # an answer saved by an older version has no fingerprint: file and title must fit
    old = ui.evaluate("() => { const s = document.querySelector('.msg.assistant')._sources.find((x) => x.cited); return knownDoc(Object.assign({}, s, { doc_sha: '' })); }")
    assert old is None
    # and the server refuses a page asked for by a number that changed hands
    st = ui.evaluate("async () => (await fetch('/api/documents/2/page/6.png?sha=abc')).status")
    assert st == 409


def _dir(p):
    p.mkdir(parents=True, exist_ok=True)
    return p


# ------------------------------------------------------------------------------------------ how an answer is laid out

def test_lists_keep_their_numbers_and_levels(ui):  # noqa: F811
    md = lambda s: ui.evaluate("(s) => renderMarkdown(s, false)", s)  # noqa: E731
    assert md("1. a\n\n2. b\n\n3. c") == "<ol><li>a</li><li>b</li><li>c</li></ol>", "each item was a list of its own: 1, 1, 1"
    assert md("- a\n  - b\n  - c\n- d") == "<ul><li>a<ul><li>b</li><li>c</li></ul></li><li>d</li></ul>"
    assert md("1. a\n   - b\n\n   more\n2. c") == "<ol><li>a<ul><li>b</li></ul> more</li><li>c</li></ol>"
    assert md("3. c\n4. d") == '<ol start="3"><li>c</li><li>d</li></ol>'
    assert md("- a\n- b\n\nText\n\n- c") == "<ul><li>a</li><li>b</li></ul><p>Text</p><ul><li>c</li></ul>"
    assert md("1. a\n- b") == "<ol><li>a</li></ol><ul><li>b</li></ul>" and md("a\n\n---\n\nb") == "<p>a</p><hr><p>b</p>"
    assert "<code>a|b</code>" in md("| A | B |\n|---|---|\n| `a|b` | 2 |")


def test_a_full_rebuild_says_so_and_is_for_once(ui):  # noqa: F811
    _admin(ui, "adm-library")
    ui.evaluate("() => document.querySelectorAll('#adm-library details').forEach((d) => { d.open = true; })")
    ui.check("#lib-rebuild")
    ui.click("#btn-reindex-all")
    ui.wait_for_selector("#dlg-folder[open] .rebuild-note")
    text = ui.inner_text("#dlg-folder")
    assert "bütün belgeler (3)" in text and "Yalnızca yeni/değişmiş" not in text
    ui.evaluate("() => document.querySelector('#dlg-folder').close('cancel')")
    ui.wait_for_function("() => !document.querySelector('#lib-rebuild').checked", timeout=5000)      # left ticked, the next small rescan would take hours


def test_the_reply_limits_are_saved(ui):  # noqa: F811
    _admin(ui, "adm-settings")
    ui.evaluate("() => document.querySelectorAll('#adm-settings details').forEach((d) => { d.open = true; })")
    ui.wait_for_function("() => document.querySelector('#ctx-info').textContent.length > 0")
    assert (ui.input_value("#set-max-tokens"), ui.input_value("#set-think-tokens")) == ("4096", "4096")
    ui.fill("#set-think-tokens", "12288")
    ui.click("#btn-save-admin-settings")
    ui.wait_for_function("() => document.querySelector('#adm-settings-status').textContent.length > 0")
    s = ui.evaluate("async () => (await (await fetch('/api/settings')).json())")
    assert (s["llm"]["max_tokens"], s["llm"]["thinking_tokens"]) == (4096, 12288)


def test_an_answer_and_a_conversation_are_saved_as_files(ui):  # noqa: F811
    _ask(ui, Q)
    ui.wait_for_selector(".msg.assistant .msg-actions:not([hidden])")
    for fmt in ("docx", "pdf"):
        with ui.expect_download() as d:
            ui.click(f".msg.assistant .btn-export[data-format={fmt}]")
        assert d.value.suggested_filename == f"DDR5 tRFC değeri nedir.{fmt}"
        head = Path(d.value.path()).read_bytes()[:4]
        assert head == (b"%PDF" if fmt == "pdf" else b"PK\x03\x04")
        ui.wait_for_function("() => /Dosya hazır/.test(document.querySelector('.msg.assistant .fb-state').textContent)")
    ui.click('.side-tab[data-side="side-chats"]')
    with ui.expect_download() as d:
        ui.click(".chat-export[data-format=pdf]")
    assert d.value.suggested_filename.endswith(".pdf")
    ui.click("#btn-chat-new")
    ui.click(".chat-export[data-format=pdf]")
    assert "kaydedilecek cevap yok" in ui.inner_text("#chat-export-status")


def test_a_library_another_admin_is_writing_is_named(ui):  # noqa: F811
    ui.route("**/api/rescan", lambda r: r.fulfill(status=409, json={"detail": "library_busy|ayse|PC-12|2026-12-24T09:30:00+00:00"}))
    _admin(ui, "adm-library")
    ui.click("#btn-reindex-all")
    with ui.expect_event("dialog") as d:
        ui.click("#btn-folder-go")
    assert "ayse (PC-12) yazıyor" in d.value.message and "library_busy" not in d.value.message


def test_the_answers_buttons_fit_into_a_narrow_window(ui):  # noqa: F811
    ui.set_viewport_size({"width": 1100, "height": 700})
    _ask(ui, Q)
    ui.wait_for_selector(".msg.assistant .msg-actions:not([hidden])")
    assert ui.evaluate("""() => { const m = document.querySelector('.msg.assistant').getBoundingClientRect();
        return [...document.querySelectorAll('.msg.assistant .msg-actions button')].filter((b) => b.offsetParent && b.getBoundingClientRect().right > m.right + 1).length; }""") == 0


def test_backups_are_listed_made_and_put_back(ui):  # noqa: F811
    _admin(ui, "adm-library")
    ui.evaluate("() => { document.querySelector('#adm-backups-box').open = true; }")
    ui.wait_for_function("() => /Henüz yedek yok/.test(document.querySelector('#adm-backups').textContent)")
    ui.click("#btn-backup")
    ui.wait_for_selector("#adm-backups .backup-restore")
    assert "3 belge" in ui.inner_text("#adm-backups") and "Yedek alındı" in ui.inner_text("#adm-backups-status")
    ui.click("#adm-backups .backup-restore")
    assert ui.inner_text("#btn-folder-go") == "Geri al" and "başka adla saklanır" in ui.inner_text("#folder-body")
    ui.click("#btn-folder-go")
    ui.wait_for_function("() => /Yedeğe dönüldü/.test(document.querySelector('#adm-backups-status').textContent)")


def test_the_banner_names_a_damaged_index_and_an_old_app(ui):  # noqa: F811
    info = ui.evaluate("async () => (await (await fetch('/api/info')).json())")
    ui.route("**/api/info", lambda r: r.fulfill(json={**info, "error": "index_damaged"}))
    ui.evaluate("() => loadInfo()")
    assert "dizin dosyası bozulmuş" in ui.inner_text("#banner") and "Yedekler" in ui.inner_text("#banner")
    ui.unroute("**/api/info")
    ui.route("**/api/info", lambda r: r.fulfill(json={**info, "newer_library": "9.1.0"}))
    ui.evaluate("() => loadInfo()")
    assert "9.1.0" in ui.inner_text("#banner") and "yöneticinizden" in ui.inner_text("#banner")


def test_conversations_can_be_searched(ui):  # noqa: F811
    _ask(ui, Q)
    ui.wait_for_selector(".msg.assistant .msg-actions:not([hidden])")
    ui.click('.side-tab[data-side="side-chats"]')
    ui.wait_for_selector("#chat-list .chat-item")
    ui.fill("#chat-filter", "refresh cycle")
    ui.wait_for_selector("#chat-list .chat-found")
    assert "refresh cycle" in ui.inner_text(".chat-found").lower()
    ui.fill("#chat-filter", "böyle bir şey yok")
    ui.wait_for_function("() => /sohbet yok/.test(document.querySelector('#chat-list').textContent)")
    ui.fill("#chat-filter", "")
    ui.wait_for_selector("#chat-list .chat-item")


def test_the_user_is_told_where_feedback_goes(ui):  # noqa: F811
    _ask(ui, Q)
    ui.click(".msg.assistant .btn-fb-down")
    assert "yalnızca bu bilgisayarda" in ui.inner_text("#dlg-feedback")
    ui.evaluate("() => document.querySelector('#dlg-feedback').close()")
    _admin(ui, "adm-usage")
    ui.check("#usage-share-feedback")
    ui.click("#btn-usage-save")
    ui.wait_for_selector("#usage-feedback-box:not([hidden])")
    ui.evaluate("async () => { document.querySelector('#dlg-admin').close(); await loadInfo(); }")
    ui.click(".msg.assistant .btn-fb-down")
    where = ui.inner_text("#dlg-feedback")
    assert "yöneticinize de gider" in where and "yalnızca bu bilgisayarda" not in where
    ui.fill("#fb-note", "Belge eski")
    ui.click("#btn-fb-send")
    ui.wait_for_function("() => /yöneticinize de iletildi/.test(document.querySelector('.msg.assistant .fb-state').textContent)")
    _admin(ui, "adm-usage")
    ui.wait_for_function("() => /Belge eski/.test(document.querySelector('#usage-feedback').textContent)")


def test_the_tools_find_compare_and_list(ui):  # noqa: F811
    ui.click("#btn-tools")
    assert ui.is_visible("#tools") and not ui.is_visible("#composer")
    ui.fill("#lookup-q", "tRFC")
    ui.keyboard.press("Enter")
    ui.wait_for_selector("#lookup-out tr.tool-go")
    assert ui.locator("#lookup-out tr.tool-go").count() == 2 and "295" in ui.inner_text("#lookup-out")
    ui.click("#lookup-out tr.tool-go")
    ui.wait_for_selector("#tab-source .pv img")
    ui.wait_for_function("() => document.querySelectorAll('#tab-source .hl, #tab-source [class*=hl]').length > 0")
    ui.fill("#lookup-q", "tXYZ")
    ui.keyboard.press("Enter")
    ui.wait_for_function("() => /bulunamadı/.test(document.querySelector('#lookup-out').textContent)")
    ui.click('.tool-tab[data-tool="tool-compare"]')
    ui.click("#btn-compare")
    ui.wait_for_selector("#revs-out table")
    assert "1 değer değişmiş, 1 aynı" in ui.inner_text("#revs-status") and ui.inner_text("#revs-out ins >> nth=0") == "1.1"
    with ui.expect_download() as d:
        ui.click("#btn-compare-xlsx")
    assert d.value.suggested_filename.endswith(".xlsx") and Path(d.value.path()).read_bytes()[:2] == b"PK"
    ui.click('.tool-tab[data-tool="tool-req"]')
    ui.click("#btn-req")
    ui.wait_for_selector("#req-out .req-item")
    assert "3 gereksinim" in ui.inner_text("#req-status")
    ui.fill("#req-filter", "vdd")
    ui.wait_for_function("() => document.querySelectorAll('#req-out .req-item').length === 1")
    ui.focus("#req-out .tool-go")
    ui.keyboard.press("Enter")
    ui.wait_for_function("() => /Sayfa 4/.test(document.querySelector('#tab-source').textContent)")
    with ui.expect_download() as d:
        ui.click("#btn-req-xlsx")
    assert "uygunluk matrisi" in d.value.suggested_filename
    ui.click("#btn-tools-close")
    assert ui.is_visible("#composer") and not ui.is_visible("#tools")
    ui.click("#btn-tools")
    ui.click("#btn-new-chat")
    assert ui.is_visible("#composer"), "a new conversation is shown"


def test_no_function_and_no_element_is_defined_twice():
    """The later of two functions with one name silently replaces the other (the comparison of evaluations stopped working so)."""
    web = Path(__file__).parents[1] / "techrag" / "web"
    names = re.findall(r"^(?:async )?function (\w+)|^(?:const|let) (\w+)", (web / "app.js").read_text(encoding="utf-8"), re.M)
    names = [a or b for a, b in names]
    ids = re.findall(r'\bid="([^"$]+)"', (web / "index.html").read_text(encoding="utf-8"))
    assert len(names) > 200 and sorted({x for x in names if names.count(x) > 1}) == []
    assert len(ids) > 100 and sorted({x for x in ids if ids.count(x) > 1}) == []


CONTROLS = """() => { const bad = [];
  const words = (e) => (e.getAttribute('aria-label') || '').trim() || [...(e.labels || [])].map((l) => l.textContent.trim()).join('') || e.textContent.trim() || (e.title || '').trim();
  for (const e of document.querySelectorAll('button, a[href], input:not([type=hidden]), select, textarea, [role=button], [role=tab]')) {
    const r = e.getBoundingClientRect(), shown = r.width > 0 && r.height > 0, id = e.id || e.className || e.outerHTML.slice(0, 80);
    if (!shown) continue;
    if (!words(e)) bad.push(`no name: ${id}`);
    if (e.tagName === 'BUTTON' && !e.classList.contains('cite') && (r.width < 23.5 || r.height < 23.5)) bad.push(`small: ${id} ${r.width}x${r.height}`);
  }
  return bad; }"""


def test_every_control_has_a_name_and_can_be_hit(ui):  # noqa: F811
    """A screen reader reads the name; a button under 24 px is missed by many."""
    assert ui.evaluate(CONTROLS) == []
    _ask(ui, "DDR5 tRFC değeri nedir?")
    ui.wait_for_selector(".btn-fb-up")
    assert ui.evaluate(CONTROLS) == []
    ui.click(".bucket-head .chev")
    ui.click("#btn-tools")
    ui.fill("#lookup-q", "tRFC")
    ui.keyboard.press("Enter")
    ui.click("#lookup-out .tool-go >> nth=0")
    ui.wait_for_selector("#tab-source .pv img")
    for tool in ("tool-compare", "tool-req"):
        assert ui.evaluate(CONTROLS) == [], tool
        ui.click(f'.tool-tab[data-tool="{tool}"]')
    ui.click("#btn-req")
    ui.wait_for_selector("#req-out .req-item")
    assert ui.evaluate(CONTROLS) == []
    ui.click("#btn-settings")
    ui.wait_for_selector("#dlg-settings[open]")
    assert ui.evaluate(CONTROLS) == []


def test_the_program_answers_what_is_loaded_itself(ui):  # noqa: F811
    _ask(ui, "Hangi belgeler yüklü?")
    last = ui.locator(".msg.assistant").last
    assert "DDR4" in last.inner_text() and "3 belge yüklü" in last.inner_text() and "model kullanılmadı" in last.inner_text()
    _ask(ui, "Teşekkürler")
    assert "Rica ederim" in ui.locator(".msg.assistant").last.inner_text()
    assert not ui.locator(".msg.assistant").last.locator(".verify").is_visible()
