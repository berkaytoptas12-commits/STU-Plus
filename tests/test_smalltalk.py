"""Questions about the library itself and greetings: answered at once, without a search and without the model."""

from types import SimpleNamespace

import pytest

from techrag.smalltalk import GREETING, LIBRARY, MAX_LISTED, reply


def doc(title, bucket="ddr", entities=(), **more):
    revision = more.get("revision", "")
    return SimpleNamespace(**{"title": title, "full_title": f"{title} rev {revision}" if revision else title, "path": f"{bucket}/{title}.pdf", "rel_path": "", "bucket": bucket, "bucket_id": bucket, "domain": bucket, "entities": list(entities),
                              "n_pages": 7, "doc_date": "", "superseded_by": None, "metadata": {}, "missing": False, "revision": "", **more})


DOCS = [doc("JESD79-4C DDR4 SDRAM", entities=["JESD79-4"], doc_date="2020-01", superseded_by=9), doc("JESD79-5 DDR5 SDRAM", entities=["JESD79-5"], revision="A", metadata={"ocr_pages": [3]}),
        doc("UM10204 I2C bus", "i2c", missing=True), doc("My notes", "", bucket_id="kisisel:x")]


@pytest.mark.parametrize("text", [
    "Hangi belgeler yüklü?", "hangi belgeler yuklu", "HANGİ BELGELER YÜKLÜ", "Kütüphanede ne var?", "Yüklü standartları listele", "Kaç belge var?", "Şu an hangi dokümanlar yüklü",
    "Sende hangi standartlar var?", "Bana bütün belgeleri listeler misin", "Elinde neler var, belgelerin listesi?", "Which documents are loaded?", "list the documents",
    "What standards do you have?", "How many documents are there in the library?", "Show me all loaded standards please"])
def test_what_is_loaded(text):
    kind, answer = reply(text, lambda: DOCS, "tr")
    assert kind == LIBRARY and answer.startswith("Kütüphanede 4 belge yüklü.")
    assert "- JESD79-4C DDR4 SDRAM (7 sayfa, 2020-01, eski revizyon)" in answer and "- JESD79-5 DDR5 SDRAM rev A (7 sayfa, taranmış)" in answer
    assert "**i2c**\n\n- UM10204 I2C bus (7 sayfa, dosyası bulunamıyor)" in answer and "**Genel** (kişisel)\n\n- My notes (7 sayfa)" in answer


@pytest.mark.parametrize("text,titles", [("DDR5 ile ilgili hangi belgeler var?", ["JESD79-5"]), ("i2c için yüklü belgeler neler", ["UM10204"]), ("which DDR documents are loaded", ["JESD79-4C", "JESD79-5"]),
                                         ("JESD79 belgelerini listele", None), ("list the JESD79 documents", ["JESD79-4C", "JESD79-5"])])
def test_what_is_loaded_on_a_subject(text, titles):
    got = reply(text, lambda: DOCS, "tr")
    if titles is None:
        assert got is None or got[0] == LIBRARY
        return
    assert got[0] == LIBRARY and all(x in got[1] for x in titles) and got[1].count("\n- ") == len(titles), got


@pytest.mark.parametrize("text", [
    "Hangi belgede tRFC tanımlı?", "Hangi standartlar tRFC değerini verir?", "Which documents define tRFC?", "Which standard specifies the I2C rise time?", "What documents are required by JESD79-5?",
    "DDR5 tRFC kaç ns?", "Bu belgede ne var?", "What is in this document?", "DDR4 ile DDR5 standartları arasındaki farklar neler?", "Kaynak direnci kaç ohm?", "Kaynak voltajı ne kadar olmalı",
    "Show the timing diagram", "Hangi bankalar var?", "PCIe için hangi belgeler var?", "Which specifications have a maximum?", "", "?", "tRFC", "Yenileme komutları neler?", "Merhaba, tRFC kaç ns?",
    "list the requirements of the standard", "Kütüphanede hangi belgede tRFC var ve değeri nedir, hangi koşulda geçerli, hangi sayfada yazıyor?"])
def test_a_question_to_the_standards_goes_the_normal_way(text):
    assert reply(text, lambda: DOCS, "tr") is None


@pytest.mark.parametrize("text,start", [("Merhaba", "Merhaba!"), ("selam!", "Merhaba!"), ("Merhaba, nasılsın?", "Merhaba!"), ("Teşekkürler", "Rica"), ("Çok teşekkür ederim.", "Rica"), ("sağol", "Rica"),
                                        ("Tamam, teşekkürler", "Rica"), ("tamam", "Başka"), ("Neler yapabilirsin?", "Yüklü standartlarda"), ("Selam, sen kimsin?", "Yüklü standartlarda")])
def test_a_greeting(text, start):
    kind, answer = reply(text, lambda: DOCS, "tr")
    assert kind == GREETING and answer.startswith(start)
    assert reply("hello", list, "en")[1].startswith("Hello!")


def test_an_empty_library_a_long_one_and_a_selection():
    assert "boş" in reply("Hangi belgeler yüklü?", list, "tr")[1]
    many = reply("Hangi belgeler yüklü?", lambda: [doc(f"Doc {i:03}") for i in range(MAX_LISTED + 7)], "tr")[1]
    assert many.startswith(f"Kütüphanede {MAX_LISTED + 7} belge") and many.count("\n- ") == MAX_LISTED and "7 belge daha" in many
    assert reply("Hangi belgeler var?", lambda: DOCS[:1], "tr", scoped=True)[1].startswith("Seçtiğiniz kaynaklarda 1 belge")


def test_the_model_is_not_asked(engine, fake):
    before = len(fake.requests) if hasattr(fake, "requests") else None
    events = list(engine.ask_stream("Hangi belgeler yüklü?"))
    assert [e["type"] for e in events] == ["final"] and events[0]["verification"]["status"] == LIBRARY
    assert "DDR4" in events[0]["answer"] and "Kütüphanede 3 belge" in events[0]["answer"] and events[0]["sources"] == []
    one = next(d.id for d in engine.store.documents() if "79-5" in d.path)
    assert "DDR4" not in engine.ask("which documents are loaded?", doc_ids=[one])["answer"]
    assert engine.ask("Merhaba")["verification"]["status"] == GREETING
    if before is not None:
        assert len(fake.requests) == before


def test_a_reply_to_a_clarifying_question_is_no_greeting(engine):
    pending = {"question": "tRFC kaç ns?", "language": "tr", "questions": [], "round": 1}
    kinds = [e["type"] for e in engine.ask_stream("tamam", clarification=pending)]
    assert "plan" in kinds
    assert engine.ask("Hangi belgeler yüklü?", clarification=pending)["verification"]["status"] == LIBRARY, "but a question of its own is answered"


@pytest.mark.parametrize("title,revision,full", [
    ("JESD79-5 DDR5 SDRAM", "A", "JESD79-5 DDR5 SDRAM rev A"), ("JESD79-4C DDR4 SDRAM", "C", "JESD79-4C DDR4 SDRAM"), ("MIL-STD-1553B", "B", "MIL-STD-1553B"),
    ("PCI Express Base Specification Revision 5.0", "5.0", "PCI Express Base Specification Revision 5.0"), ("USB 2.0 Specification", "", "USB 2.0 Specification"),
    ("Data bus", "a", "Data bus rev a"), ("UM10204 v7", "7", "UM10204 v7"), ("AN 15", "1", "AN 15 rev 1"), ("X", "1(+", "X rev 1(+")])
def test_a_document_with_its_revision(engine, title, revision, full):
    d = engine.store.documents()[0]
    d.title, d.revision = title, revision
    assert d.full_title == full == d.to_dict()["full_title"]
