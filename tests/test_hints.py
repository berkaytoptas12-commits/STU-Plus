"""What the judge is told to look at: words that turn a statement's meaning (techrag/hints.py). A hint is never a verdict."""

from types import SimpleNamespace

import pytest

from conftest import judge_calls
from fakeserver import sources_in
from techrag.hints import hints, nearest


def src(text, entities=("JESD79-5",), kind="passage", n=1):
    return SimpleNamespace(n=n, kind=kind, entities=list(entities), evidence=lambda: text)


OTHER = " The clock shall be stable. All banks are idle after reset."


@pytest.mark.parametrize("claim,text,word", [
    ("CKE öz yenileme sırasında HIGH tutulmalıdır.", "CKE shall not be held HIGH during self refresh.", "NOT"),
    ("CKE must be held HIGH in self refresh.", "CKE must not be held HIGH in self refresh.", "NOT"),
    ("ODT, MR1 yazılırken kapatılmamalıdır.", "ODT must be turned off when MR1 is written.", "NOT"),
    ("tRFC en fazla 295 ns'dir.", "The value of tRFC shall be at least 295 ns.", "the claim gives a maximum, the source a minimum"),
    ("tRFC en az 295 ns'dir.", "tRFC shall not exceed 295 ns.", "the claim gives a minimum, the source a maximum"),
    ("tAA is at most 16 ns.", "Typical tAA is 16 ns.", "the source a typical value"),
    ("VREF için 0.1 uF kapasitör kullanılmalıdır.", "A capacitor of 0.1 uF should be used at VREF.", "the source a recommendation"),
    ("VREF için 0.1 uF kapasitör önerilir.", "A capacitor of 0.1 uF shall be used at VREF.", "the source makes it a requirement"),
    ("tREFI 7.8 us'dir.", "tREFI is 7.8 us unless the temperature exceeds the normal range.", "leaves out (\"unless the temperature exceeds the normal range\")")])
def test_a_word_that_turns_the_meaning(claim, text, word):
    got = hints(f"{claim} [1]", [src(text + OTHER)])
    assert len(got) == 1 and word in got[0] and got[0].startswith("[1] \""), got


@pytest.mark.parametrize("claim,text", [
    ("tRFC en az 295 ns'dir.", "tRFC shall not be less than 295 ns."), ("tRFC 295 ns'yi geçmemelidir.", "The maximum tRFC is 295 ns."), ("tRFC en fazla 295 ns'dir.", "tRFC shall not exceed 295 ns."),
    ("tRFC altına düşmemeli: 295 ns.", "tRFC is at least 295 ns."), ("CKE HIGH tutulmamalıdır.", "CKE shall not be held HIGH."), ("VDD değeri 1.1 V'tur.", "VDD is 1.1 V."),
    ("ODT kapatılmalıdır, MR1 yazılırken.", "ODT must be turned off when MR1 is written."), ("Sıcaklık normal aralıktaysa tREFI 7.8 us'dir.", "tREFI is 7.8 us unless the temperature exceeds the normal range."),
    ("tREFI 7.8 us'dir, yüksek sıcaklık hariç.", "tREFI is 7.8 us except at high temperature."), ("VREF için 0.1 uF önerilir.", "0.1 uF is recommended at VREF."),
    ("Denetleyici komut gönderir.", "The controller shall not send a command while CKE is low."),          # nothing in common that says: this sentence
    ("tRFC 295 ns'dir.", "tRFC is 295 ns. tRFC is not 295 ns in mode B.")])                               # two places alike
def test_no_hint_where_nothing_differs_or_the_place_is_open(claim, text):
    assert hints(f"{claim} [1]", [src(text)]) == []


def test_another_standard():
    def detect(text):
        return [x for x in ("JESD79-4", "JESD79-5") if x in text]
    got = hints("JESD79-4 bu değeri 295 ns olarak verir [1].", [src("tRFC is 295 ns.")], detect)
    assert got == ["the claim is about JESD79-4, the cited document is JESD79-5: does the source state it for the claim's standard?"]
    assert hints("JESD79-5 için tRFC 295 ns'dir [1].", [src("tRFC is 295 ns.")], detect) == []
    assert hints("JESD79-4: sonuç 295 [1].", [src("295", (), "calc")], detect) == []


def test_the_place_a_statement_rests_on():
    text = "tRFC is 295 ns.\n| tRFC | 350 |\nCKE must be LOW."
    assert (nearest("tRFC 295 ns'dir", text), nearest("CKE LOW olmalı", text), nearest("Başka bir şey", text)) == ("tRFC is 295 ns.", "CKE must be LOW.", "")


def test_the_judge_is_told_and_decides_itself(engine, fake):
    def answer(msgs, tools):
        n = next(k for k, v in sorted(sources_in(msgs).items()) if "295 ns" in v and "Calculation" not in v and "USER INPUT" not in v)
        return {"content": f"DDR5 için tRFC 295 ns değildir [{n}]. DDR5'te tRFC 295 ns'dir [{n}]."}
    fake.answer = answer
    fin = next(e for e in engine.ask_stream("DDR5 tRFC değeri nedir?") if e["type"] == "final")
    prompts = [c["body"]["messages"][-1]["content"] for c in judge_calls(fake)]
    asked = {m.split("\n", 1)[0]: "LOOK AT: [" in m for p in prompts for m in p.split("CLAIM ")[1:]}
    assert [v for k, v in sorted(asked.items())] == [True, False], asked
    assert all("LOOK AT" in c["body"]["messages"][0]["content"] for c in judge_calls(fake))
    assert fin["verification"]["claims"] == 2 and "LOOK AT" not in fin["answer"]
