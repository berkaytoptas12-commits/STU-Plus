"""What standards and people write differently for the same thing. A unit that is not recognized takes a correct
statement out of the answer ("value not found in the cited sources"); one that is read too loosely lets a wrong one
pass; a standard that is not recognized is searched in every version."""

import json
import re
from types import SimpleNamespace

import pytest

from techrag.config import Config
from techrag.domains import DomainRegistry
from techrag.geometry import norm_tokens
from techrag.ingest import metadata
from techrag.retrieval import Passage
from techrag.tools import SourceRegistry
from techrag.units import find_quantities, table_quantities, unit_info
from techrag.verify import deterministic_check, parse_answer


def passes(source: str, answer: str) -> bool:
    reg = SourceRegistry()
    reg.add_passage(Passage(1, "Doc", "d.pdf", "x", "s", 1, 1, "text", source, 1.0, [1], [1]))
    parsed = parse_answer(answer + " [1].")
    deterministic_check(parsed.claims, reg)
    return all(c.deterministic == "pass" for c in parsed.claims)


@pytest.mark.parametrize("source,answer", [
    ("The device shall respond within 500 msec.", "Cihaz 500 ms içinde yanıt vermelidir"),
    ("Timeout is 100 usec.", "Zaman aşımı 100 µs'dir"),
    ("| Slew rate | 1 | 4 | V/ns |", "Yükselme hızı en az 1 V/ns olmalıdır"),
    ("| Parameter | Min (V/ns) |\n|---|---|\n| SRQ | 4 |", "SRQ en az 4 V/ns'dir"),
    ("Operating temperature: -40 to +85 ºC.", "Çalışma sıcaklığı -40 ila +85 °C'dir"),
    ("Max junction 125 ˚C.", "En yüksek jonksiyon sıcaklığı 125 °C'dir"),
    ("Storage up to 150℃.", "Depolama en fazla 150 °C'dir"),
    ("| TOPER | 0 | 85 | oC |", "TOPER en fazla 85 °C'dir"),
    ("Impedance 100 \u2126 nominal.", "Empedans 100 ohm'dur"),
    ("Tolerance of ±10 percent.", "Tolerans %10'dur"),
    ("Duty cycle 45% to 55%.", "Görev oranı %45 ile %55 arasındadır"),
    ("The 16Gb device has tRFC of 410 ns.", "16 Gb cihazda tRFC 410 ns'dir"),
    ("Density: 8G, x8.", "Yoğunluk 8 Gb'dir"),
    ("Rate of 2.5 GT/sec.", "Hız 2,5 GT/s'dir"),
    ("Up to 480 Mbits/sec.", "En fazla 480 Mb/s"),
    ("Supply of 5 volts, 2 amps.", "Besleme 5 V, 2 A'dir"),
    ("within 5 seconds", "5 saniye içinde"),
    ("Loss of 0.5 dB/inch.", "Kayıp 0,5 dB/in'dir"),
    ("16 GByte of memory", "16 GB bellek"),
    ("Drift 50 ppm/°C.", "Kayma 50 ppm/°C'dir")])
def test_another_spelling_of_the_same_value_is_accepted(source, answer):
    assert passes(source, answer)


@pytest.mark.parametrize("source,answer", [
    ("Timeout is 100 msec.", "Zaman aşımı 100 µs'dir"), ("| Slew rate | 1 | 4 | V/ns |", "Yükselme hızı en az 1 V/µs'dir"),
    ("The slew rate is 1.5 V/us.", "Yükselme hızı 1,5 V/ns'dir"), ("Memory of 8 GB.", "Yoğunluk 8 Gb'dir"), ("Density 16Gb.", "Kapasite 16 GB'dir"),
    ("Rate 10 GB/s.", "Hız 10 Gb/s'dir"), ("Tolerance ±5%.", "Tolerans %6'dır"), ("Tolerance ±5%.", "Tolerans yüzde 10'dur"),
    ("Max 85 ºC.", "En fazla 95 °C'dir"), ("Loss of 0.5 dB/m.", "Kayıp 0,5 dB/inch'tir"), ("Supply 5 volts.", "Besleme 5 mV'tur")])
def test_another_value_or_unit_is_not(source, answer):
    assert not passes(source, answer)


def test_words_and_letters_that_are_no_units():
    for text in ("5 in total", "Table 5 b", "10 min", "4 saat çevrimi", "3 a", "100 minimum", "8 Mbox", "12 volta", "2 seconds-level", "see 5/s"):
        got = [q.unit for q in find_quantities(text)]
        assert got in ([], ["seconds"]), (text, got)
    assert unit_info("V/ns") == ("V/s", pytest.approx(1e9)) and unit_info("GB/s") == ("byte/s", 1e9) and unit_info("Gb") == ("bit", 1e9)
    assert unit_info("V/x") is None and unit_info("b") is None and unit_info("/s") is None
    assert [q.number for q in find_quantities("%5-10 arası, 5% 20 ns")] == ["5", "20", "5", "10"]
    assert table_quantities("| Slew | 1 | 4 | V/ns |")[0].unit == "V/ns"


def test_the_ohm_sign_of_a_pdf_is_the_one_of_the_model():
    assert norm_tokens("240 \u2126") == norm_tokens("240 Ω") == norm_tokens("240 ohm")


@pytest.mark.parametrize("question,standard", [
    ("DDR 5 belleğinde tRFC", "DDR5"), ("DDR-4 tCK", "DDR4"), ("LPDDR 5 VDDQ", "LPDDR5"), ("Gen3 x4 PCIe bağlantısı", "PCIe 3.x"), ("Gen5 PCIe", "PCIe 5.0"),
    ("USB-C kablosu", "USB Type-C"), ("DDR5'te tRFC", "DDR5"), ("DDR4-3200", "DDR4"), ("PCIe Gen 4", "PCIe 4.0")])
def test_a_standard_is_recognized_as_people_write_it(question, standard):
    assert DomainRegistry.load(Config().domains_file).detect_entities(question) == [standard]


@pytest.mark.parametrize("text", ["DDR 5600 MT/s", "GDDR 5", "DDR 3.3 V", "USB connector", "USB cable", "Gen 4 NVMe"])
def test_nothing_is_read_into_other_words(text):
    assert DomainRegistry.load(Config().domains_file).detect_entities(text) == []


def test_an_unusable_reply_never_becomes_a_documents_identity(tmp_path):
    """The document stayed without title, standard and revision for good: the empty result was cached."""
    replies = ["", '{"title": "DDR5", "stand', '{"title": "DDR5 SDRAM", "standard": "JESD79-5"}']
    client = SimpleNamespace(model="m", chat=lambda *a, **k: SimpleNamespace(content=replies.pop(0), finish_reason="length"))
    for _ in range(2):
        with pytest.raises(ValueError, match="cut off"):
            metadata.llm_metadata(client, "front", "ab" * 32, tmp_path)
    assert not list(tmp_path.rglob("meta_*.json"))
    assert metadata.llm_metadata(client, "front", "ab" * 32, tmp_path)["standard"] == "JESD79-5"
    cached = next(tmp_path.rglob("meta_*.json"))
    assert metadata.llm_metadata(client, "front", "ab" * 32, tmp_path)["title"] == "DDR5 SDRAM", "from the cache"
    cached.write_text(json.dumps({"title": "", "standard": ""}), encoding="utf-8")      # left by an earlier version
    replies.append('{"title": "DDR5 SDRAM"}')
    assert metadata.llm_metadata(client, "front", "ab" * 32, tmp_path)["title"] == "DDR5 SDRAM" and re.search("SDRAM", cached.read_text(encoding="utf-8"))
