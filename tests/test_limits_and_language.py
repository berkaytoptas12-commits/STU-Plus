"""How long a reply may be while the model thinks, and the language of a question that is only symbols."""

import pytest

from techrag.query import detect_language, question_language
from techrag.settings import update_settings


def limits(engine, fake, window, question="DDR5 tRFC değeri nedir?"):
    engine.llm._context, engine.llm._context_probed = window, True
    before = len(fake.calls)
    engine.ask(question)
    return [c["body"]["max_tokens"] for c in fake.calls[before:] if "ANSWER CONTRACT" in str(c["body"].get("messages", [{}])[:1])]


def test_thinking_gets_room_of_its_own(engine, fake, cfg):
    assert (cfg.llm.max_tokens, cfg.llm.thinking_tokens) == (4096, 4096)
    assert limits(engine, fake, 65536)[0] == 8192
    assert limits(engine, fake, None)[0] == 4096, "the context is not known: a request that does not fit would be refused"
    tight = limits(engine, fake, 9000)[0]
    assert 4096 <= tight < 8192, "only as far as there is room beside the request"
    cfg.llm.thinking_tokens = 0
    assert limits(engine, fake, 65536)[0] == 4096
    cfg.llm.thinking_tokens, cfg.llm.thinking = 4096, "off"
    assert limits(engine, fake, 65536)[0] == 4096


def test_the_limits_are_settings_with_bounds(cfg, tmp_path, monkeypatch):
    monkeypatch.setenv("TECHRAG_SETTINGS", str(tmp_path / "settings.json"))
    got = update_settings(cfg, {"llm": {"max_tokens": 8192, "thinking_tokens": 16384}})
    assert (got.llm.max_tokens, got.llm.thinking_tokens) == (8192, 16384)
    for bad in ({"max_tokens": 10}, {"thinking_tokens": -1}):
        with pytest.raises(ValueError):
            update_settings(cfg, {"llm": bad})


@pytest.mark.parametrize("text,want", [
    ("DDR5 tRFC 16Gb", ""), ("PCIe 5.0 lane-to-lane skew", ""), ("DO-254 DAL A", ""), ("tREFI?", ""),
    ("DDR4 tRFC nedir", "tr"), ("VDD toleransı", "tr"), ("What is tRFC?", "en"), ("DDR4 vs DDR5 difference", "en")])
def test_the_words_of_a_question_tell_its_language(text, want):
    assert detect_language(text, "") == want


def test_a_question_of_symbols_is_answered_in_the_users_language(engine, cfg):
    en = [{"role": "user", "content": "What is VDD?"}, {"role": "assistant", "content": "Bu bir cevap."}]
    assert question_language("DDR5 tRFC 16Gb", [], "tr") == "tr" and question_language("DDR5 tRFC 16Gb", en, "tr") == "en"
    assert question_language("DDR5 tRFC nedir", en, "en") == "tr" and question_language("tREFI?", [], "") == "en"
    assert cfg.ui.language == "tr" and engine.planner.plan("DDR5 tRFC 16Gb").language == "tr", "it was answered in English"
