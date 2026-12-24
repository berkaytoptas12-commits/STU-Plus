"""Standards the documents send the reader to that are not loaded: named with an answer when the referring sentence is
about the question, and listed for the whole library in the quality report. Never for a standard that is only mentioned
or that is loaded in another revision."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from techrag.config import Config
from techrag.crossref import DocumentNames, standard_key
from techrag.domains import DomainRegistry
from techrag.gaps import answer_gaps, library_gaps

REG = DomainRegistry.load(Config().domains_file)


def doc(i, title, entities=(), revision="", key="", path=""):
    return SimpleNamespace(id=i, title=title, path=path or f"x/{title.replace(' ', '_')}.pdf", entities=list(entities),
                           revision=revision, version="", doc_type="base", doc_key=key)


NAMES = DocumentNames([doc(1, "JESD79-4C DDR4 SDRAM", ["DDR4"], "C"), doc(2, "IEC 61000-4-2 ESD immunity"),
                       doc(3, "Digital multiplex data bus", ["MIL-STD-1553"], "B", path="x/databus.pdf"),
                       doc(4, "Boundary scan", key="ieee 1149.1", path="x/scan.pdf")], REG)


@pytest.mark.parametrize("text,want", [
    ("ESD sensitivity shall be tested per JESD22-A114.", ["JESD22-A114"]),
    ("The device shall meet the requirements of MIL-STD-883, Method 3015.", ["MIL-STD-883"]),
    ("Temperature cycling is performed in accordance with\nJESD22-A104 and the results are recorded.", ["JESD22-A104"]),
    ("See Table 3 of JESD8-12 for the input levels.", ["JESD8-12"]),
    ("| ESD | HBM, per JESD22-A114 | 2000 | V |", ["JESD22-A114"]),
    ("Seviyeler JESD8-12'ye göre belirlenir.", ["JESD8-12"]),
    ("Kartlar IPC-6012 standardına uygun üretilir.", ["IPC-6012"]),
    ("Qualified as specified in AEC-Q100. Limits are defined in CISPR 32 and EN 55032.", ["AEC-Q100", "CISPR 32", "EN 55032"]),
    ("Refer to JESD22-A114 and see JESD 22-A114F for the waveform.", ["JESD22-A114"]),              # once
    # loaded: under its title, its file's key or its standard - in any revision
    ("Refresh is described in JESD79-4.", []), ("Refresh is described in JESD79-4B.", []),
    ("Tested according to IEC 61000-4-2.", []), ("Timing is defined in MIL-STD-1553B.", []),
    ("The test port is specified in IEEE Std 1149.1.", []),
    ("Tested according to IEC 61000-4-21.", ["IEC 61000-4-21"]),
    # mentioned only
    ("JESD79-3 devices run at 1.5 V.", []), ("[4] JESD22-A114, Electrostatic Discharge Testing", []),
    ("Unlike JESD79-5, this standard has no on-die ECC.", []),
    ("The limits are given below. JESD22-A114 was withdrawn.", []),
    ("All limits are specified in this document.\n(c) ISO 2018 - All rights reserved", []),
    ("tRFC 350 ns is specified in Table 4", [])])
def test_what_counts_as_a_missing_standard(text, want):
    assert [n for n, _ in NAMES.unloaded(text)] == want


def test_the_same_standard_written_differently_is_one():
    assert standard_key("JESD 22-A114F") == standard_key("JESD22-A114") != standard_key("JESD22-A115")
    assert standard_key("IEEE Std 1149.1") == standard_key("IEEE 1149.1") != standard_key("IEEE 1149.6")
    assert standard_key("MIL-STD-883") == standard_key("MIL STD 883")


def source(n, text, doc_id=1):
    return SimpleNamespace(n=n, doc_id=doc_id, page_start=10 + n, doc_title="JESD79-4C", evidence=lambda: text)


def test_named_only_when_the_sentence_is_about_the_question():
    ratings = source(1, "The storage temperature is measured per JESD51-2. The ESD level is tested per JESD22-A114.")
    got = answer_gaps(NAMES, [ratings], ["DDR4 depolama sıcaklığı", "DDR4 storage temperature range"])
    assert got == [{"name": "JESD51-2", "n": 1, "page": 11, "title": "JESD79-4C"}]
    assert answer_gaps(NAMES, [ratings], ["DDR4 tRFC minimum value"]) == []
    # the sentence an answer's statement stands on counts whatever the question's words were
    assert [g["name"] for g in answer_gaps(NAMES, [ratings], ["dayanım"], ["The ESD level is tested per JESD22-A114."])] == ["JESD22-A114"]
    assert answer_gaps(NAMES, [source(1, "tested per JESD22-A114", doc_id=None)], ["tested"]) == [], "a calculation is no document"


@pytest.fixture
def lib(cfg, make_engine):
    d = cfg.sources_dir / "ddr"
    d.mkdir(parents=True)
    (d / "Quokka_guide.md").write_text(
        "# Quokka controller guide\n\n## 1 Quokka storage temperature\n\nThe quokka storage temperature range is 110 C. The quokka "
        "storage temperature is measured per JESD51-2.\n\n## 2 Handling\n\nHandling precautions follow JESD625.\n", encoding="utf-8")
    (d / "Wombat_guide.md").write_text(
        "# Wombat controller guide\n\n## 1 Wombat thermal test\n\nThe wombat case temperature is measured as described in JESD51-2A.\n",
        encoding="utf-8")
    return make_engine()


def _say(fake, text):
    fake.answer = lambda msgs, tools: {"content": text}


def test_an_answer_names_the_standard_its_source_defers_to(lib, fake):
    _say(fake, "The quokka storage temperature range is 110 C [1].")
    out = lib.ask("What is the quokka storage temperature?")
    assert out["verification"]["status"] == "supported", out["answer"]
    assert [g["name"] for g in out["missing_standards"]] == ["JESD51-2"]
    assert "JESD51-2 ([1], p. 1)" in out["notice"] and "not in the library" in out["notice"] and "JESD625" not in out["notice"]
    assert "JESD51-2" not in out["answer"], "said beside the answer, not in it"


def test_a_not_found_says_where_it_may_stand(lib, fake):
    _say(fake, "Bu bilgi yüklenen dokümanlarda bulunamadı.")
    out = lib.ask("Quokka storage temperature nasıl ölçülür?")
    assert out["verification"]["status"] == "not_found"
    assert "JESD51-2" in out["notice"] and "o belgede olabilir" in out["notice"]


def test_nothing_is_said_when_nothing_is_missing(lib, fake):
    _say(fake, "Bu bilgi yüklenen dokümanlarda bulunamadı.")
    out = lib.ask("How are parity errors reported?")
    assert "missing_standards" not in out and "notice" not in out


def test_the_library_list_names_the_standard_most_documents_need(lib, cfg):
    from techrag.server import create_app

    got = library_gaps(lib.shared, lib.catalog.names())
    assert [(g["name"], g["n_documents"]) for g in got] == [("JESD51-2", 2), ("JESD625", 1)]
    with TestClient(create_app(cfg, lib, warmup=False), base_url="http://127.0.0.1") as c:
        first = c.get("/api/library/gaps").json()["standards"]
        assert first == got == c.get("/api/library/gaps").json()["standards"]
        assert {d["title"] for d in first[0]["documents"]} == {d.title for d in lib.store.documents()}
