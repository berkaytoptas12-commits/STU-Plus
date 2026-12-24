"""Standards the documents send the reader to that are not in the library.

"... shall be tested per JESD22-A114" in a source of the answer, and JESD22-A114 is not loaded: the answer is complete as
far as the library goes, but not as far as the subject does - and nobody would notice. Named with the answer when the
referring sentence is about the question (``answer_gaps``), and listed for the whole library in the quality report,
most often referred to first (``library_gaps``), as a hint which document to add next.

Found in the text only, without any model: a published standard's number after words that defer to it (techrag.crossref).
"""

from __future__ import annotations

import re
from typing import Iterable, Optional, Sequence

from techrag.crossref import DocumentNames, standard_key

MAX_NAMED = 3               # with one answer
MAX_LISTED, MAX_WHERE = 100, 5
_WORD = re.compile(r"[A-Za-z][A-Za-z\-]{2,}")
# words every standard uses: sharing them does not make a sentence about the question
_COMMON = {w[:5] for w in """about according accordance after also and any apply applicable are as between both can compliance
 complies conform condition conditions data defined definition described details device devices document does each electrical
 following for from given how information into its limit limits listed may maximum method methods minimum must not only other
 parameter parameters per procedure range reference refer requirement requirements see section shall should shown signal
 specification specified standard standards such system table test tested than that the their these this those through type
 typical under unit units use used using value values version what when where which while will with within""".split()}


def _terms(texts: Iterable[str]) -> set[str]:
    return {w.lower()[:5] for t in texts for w in _WORD.findall(t or "")} - _COMMON


def answer_gaps(names: DocumentNames, sources: Sequence, asked: Sequence[str], used: Sequence[str] = ()) -> list[dict]:
    """[{name, n, page, title}] for an answer built from these sources (techrag.tools.Source). asked: the question and
    its English search phrases; used: the sentences the answer's statements were found in."""
    topic = _terms(asked)
    used = [" ".join(u.split()) for u in used if u]
    out: dict[str, dict] = {}
    for s in sources:
        if s.doc_id is None:
            continue
        for name, sentence in names.unloaded(s.evidence()):
            about = _terms([sentence.replace(name, " ")]) & topic
            if about or any(name in u for u in used):
                out.setdefault(standard_key(name), {"name": name, "n": s.n, "page": s.page_start, "title": s.doc_title})
    return list(out.values())[:MAX_NAMED]


def library_gaps(store, names: DocumentNames, doc_ids: Optional[set[int]] = None) -> list[dict]:
    """[{name, count, documents: [{doc_id, title, page}]}] of the whole library, most often referred to first."""
    found: dict[str, dict] = {}
    for doc_id, title, page, text in store.iter_texts():
        if doc_ids is not None and doc_id not in doc_ids:
            continue
        for name, _ in names.unloaded(text):
            rec = found.setdefault(standard_key(name), {"names": {}, "count": 0, "documents": {}})
            rec["count"] += 1
            rec["names"][name] = rec["names"].get(name, 0) + 1
            rec["documents"].setdefault(doc_id, {"doc_id": doc_id, "title": title, "page": page})
    out = [{"name": max(sorted(r["names"]), key=r["names"].get), "count": r["count"], "n_documents": len(r["documents"]),
            "documents": list(r["documents"].values())[:MAX_WHERE]} for r in found.values()]
    return sorted(out, key=lambda r: (-r["n_documents"], -r["count"], r["name"]))[:MAX_LISTED]
