"""A reference that names another document: "Table 4-12 of JESD79-5" is followed into that document when it is loaded
and may be used for the question - and never answered with this document's own Table 4-12."""

from types import SimpleNamespace

import pytest

from techrag.config import Config
from techrag.crossref import DocumentNames, choose
from techrag.domains import DomainRegistry
from techrag.retrieval import _XREF, Scope
from test_references import _refs, _xref_pdf

REG = DomainRegistry.load(Config().domains_file)


def doc(i, title, entities, revision="", version="", doc_type="base", key="", path=""):
    return SimpleNamespace(id=i, title=title, path=path or f"x/{title.replace(' ', '_')}.pdf", entities=entities, revision=revision,
                           version=version, doc_type=doc_type, doc_key=key)


DDR4 = doc(1, "JESD79-4C DDR4 SDRAM", ["DDR4"], "C")
DDR5 = doc(2, "JESD79-5B DDR5 SDRAM", ["DDR5"], "B")
BASE4, BASE5 = doc(3, "PCI Express Base 4.0", ["PCIe 4.0"], "1.0", "4.0"), doc(4, "PCI Express Base 5.0", ["PCIe 5.0"], "1.0", "5.0")
CEM5 = doc(5, "PCIe CEM 5.0", ["PCIe CEM"], "1.0", "5.0")
ESD = doc(6, "IEC 61000-4-2 ESD immunity", [])
ERRATA5 = doc(7, "JESD79-5B errata", ["DDR5"], doc_type="errata")
DOCS = [DDR4, DDR5, BASE4, BASE5, CEM5, ESD, ERRATA5]


def target(text, own, docs=DOCS, allowed=None):
    """own | id of the other document | None (named, but not to be followed)"""
    m = _XREF.search(text)
    meant = DocumentNames(docs, REG).meant(text, m.start(), m.end(), own)
    if meant is None:
        return "own"
    return choose(meant, own, allowed if allowed is not None else {d.id for d in docs})


@pytest.mark.parametrize("text,own,want", [
    ("The values are listed in Table 4-12.", DDR4, "own"),
    ("see Table 4-12 of this standard", DDR4, "own"),
    ("Table 4-12 in the range of 1.1 V applies", DDR4, "own"),
    ("see Table 4-12 of JESD79-4", DDR4, "own"),
    ("JEDEC Standard No. 79-4C\nTable 4-12 Refresh timing", DDR4, "own"),
    ("IEC 61000-4-2\nTable 1 Test levels", ESD, "own"),
    ("DDR5 and DDR4 differ. The values are listed in Table 4-12", DDR4, "own"),
    ("see Table 4-12 of JESD79-5", DDR4, 2),
    ("see Table 4-12 of the JEDEC standard JESD79-5B for details", DDR4, 2),
    ("see Table 4-12 and Table 4-13 of JESD79-5", DDR4, 2),
    ("as specified in JESD79-5, Table 4-12.", DDR4, 2),
    ("JESD79-5'teki Tablo 4-12 geçerlidir", DDR4, 2),
    ("JESD79-5 standardındaki Tablo 4-12 geçerlidir", DDR4, 2),
    ("JEDEC Standard No. 79-5, Table 4-12", DDR4, 2),
    ("Section 4.2.6 of the PCI Express 4.0 Base Specification", CEM5, 3),
    ("Section 4.2.6 of the PCI Express Base Specification", CEM5, 4),       # its own version (5.0)
    ("see Table 1 of IEC 61000-4-2", DDR4, 6),
    ("see Table 4-12 of JESD79-5", ERRATA5, 2),
    ("see Table 4-12 of JESD79-5C", DDR4, None),        # another revision is loaded
    ("see Table 3 of JESD8-12", DDR4, None),            # not loaded
    ("see Table 3 of IEC 61000-4-21", DDR4, None),
    ("see Table 5 in MIL-STD-1553B.", DDR4, None),
    ("Section 4.2.6 of the PCI Express Base Specification", DDR4, None)])   # 4.0 or 5.0? never guessed
def test_the_document_a_reference_names(text, own, want):
    assert target(text, own) == want


def test_a_document_that_may_not_be_used_is_not_opened():
    assert target("see Table 4-12 of JESD79-5", DDR4, allowed={1}) is None
    assert target("see Table 4-12 of JESD79-5", DDR4, docs=[DDR4]) is None


@pytest.fixture
def two(cfg, make_engine, monkeypatch):
    import test_references

    cfg.retrieval.final_top_k, cfg.retrieval.section_expand_tokens, cfg.retrieval.neighbor_window = 1, 0, 0
    monkeypatch.setattr(test_references, "OVERVIEW", "The quokka controller refresh overview. The quokka refresh timing values are "
                        "listed in Table 4-12 of JESD79-5. The exit procedure is described in Section 5.3.")
    _xref_pdf(cfg.sources_dir / "ddr" / "JESD79-4_DDR4.pdf")
    monkeypatch.setattr(test_references, "OVERVIEW", "General remarks.")

    def make(with_ddr5=True):
        if with_ddr5:
            _xref_pdf(cfg.sources_dir / "ddr" / "JESD79-5_DDR5.pdf", standard="DDR5")
        return make_engine()
    return make


def test_the_table_of_the_named_document_is_brought(two):
    engine = two()
    res = engine.retrieve("quokka refresh overview")
    first = next(p for p in res.passages if not p.referenced_as)
    refs = _refs(res)
    assert "DDR4" in first.entities and set(refs) == {"Table 4-12", "Section 5.3"}
    assert refs["Table 4-12"].entities == ["DDR5"] and refs["Section 5.3"].doc_id == first.doc_id


def test_never_the_own_table_of_the_same_number(two):
    refs = _refs(two(with_ddr5=False).retrieve("quokka refresh overview"))
    assert set(refs) == {"Section 5.3"}, "JESD79-5 is not loaded: its Table 4-12 is not this document's"


def test_a_standard_named_in_the_question_is_not_left(two):
    engine = two()
    res = engine.retrieve("DDR4 quokka refresh overview")
    assert res.scope.reason == "entity" and all(p.entities == ["DDR4"] for p in res.passages)
    assert set(_refs(res)) == {"Section 5.3"}
    ids = {d.id for d in engine.store.documents()}
    assert engine.catalog.allowed(Scope(doc_ids=[1], reason="user")) == {1}
    assert engine.catalog.allowed(Scope(doc_ids=[1], reason="domain")) == ids == engine.catalog.allowed(None)
