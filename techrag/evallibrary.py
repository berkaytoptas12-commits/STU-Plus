"""Evaluation questions made from the library itself.

A table cell that was checked against the printed page while indexing (value, column, row label, unit) is a question
with a known answer: "DDR5 için tRFC minimum değeri nedir? Koşul: 8Gb." -> 295 ns, page 6. No model writes these; the
same library always gives the same questions, enough of them to tell a real change from chance (techrag.evalcompare).

What such a set does NOT measure: values the extraction missed or never saw, rules, comparisons, design questions, and
whether a confirmed cell was understood correctly. It is a regression check for value questions; questions checked by
an engineer are still needed for a benchmark. Items are therefore ``status: candidate``.

A row is left out whenever its answer would not be unique or could not be judged fairly: without a symbol, with an
expression, a range, an ambiguous number ("1,200") or a unit without an SI meaning, with several values in the row,
or when another row of the document gives the same symbol another value and the conditions do not tell them apart.
"""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from typing import Iterable, Optional

import yaml

from techrag.ingest.metadata import AMENDING_TYPES
from techrag.units import find_quantities, value_kind

DEFAULT_LIMIT, MAX_LIMIT = 100, 2000
_FIELDS = {"min": "minimum", "typ": "tipik", "max": "maksimum"}
_SYMBOL = re.compile(r"(?=.*[A-Z])[A-Za-z][\w()/#+.\-]{1,23}")
_SYMBOL_QUALIFIER = re.compile(r"min|max|typ", re.I)     # "tRFC(min)": an answer writes it in many ways
MAX_CONDITION, MAX_KEY_CONDITION = 60, 24


def _tight(text: str) -> str:
    return re.sub(r"\s+", "", text or "").lower()


def _symbol(row) -> str:
    for s in (row["symbol"], row["parameter"]):
        s = (s or "").strip()
        if _SYMBOL.fullmatch(s) and not _SYMBOL_QUALIFIER.search(s):
            return s
    return ""


def _values(row) -> list[tuple[str, str]]:
    return [(k, row[k].strip()) for k in _FIELDS if value_kind(row[k] or "") != "empty"]


def _quantity(value: str, unit: str):
    """The one quantity a plain number with a known unit is; None for everything else."""
    if value_kind(value) != "number" or not (unit or "").strip():
        return None
    qs = find_quantities(f"{value} {unit}")     # several values: an ambiguous number ("1,200")
    return qs[0] if len(qs) == 1 and len(qs[0].values) == 1 else None


def _document_names(docs: list) -> dict[int, str]:
    """How a question names each document: by its standard when no other document covers it, else by its title;
    documents whose title is not their own are left out."""
    standards, titles = defaultdict(set), defaultdict(set)
    for d in docs:
        titles[_tight(d.title)].add(d.id)
        for e in d.entities:
            standards[e].add(d.id)
    out = {}
    for d in docs:
        own = next((e for e in d.entities if len(standards[e]) == 1), "") if len(d.entities) == 1 else ""
        if own or (d.title and len(titles[_tight(d.title)]) == 1):
            out[d.id] = own or d.title
    return out


def _row_items(rows: list, doc, name: str) -> list[dict]:
    """The questions about one symbol of one document (all rows that name it)."""
    by_condition: dict[str, list] = defaultdict(list)
    for r in rows:
        if _values(r):
            by_condition[_tight(r["conditions"])].append(r)
    several = len(by_condition) > 1
    out = []
    for cond, same in by_condition.items():
        stated = {(k, v, _tight(r["unit"])) for r in same for k, v in _values(r)}
        row = next((r for r in same if r["verified"] and r["status"] == "grounded"), None)
        if len(stated) != 1 or row is None:
            continue
        fieldname, value = _values(row)[0]
        q = _quantity(value, row["unit"])
        text = " ".join((row["conditions"] or "").split())
        if q is None or len(text) > MAX_CONDITION:
            continue
        if several and (not cond or len(text) > MAX_KEY_CONDITION or re.search(r"[,;]", text)
                        or any(cond in other for other in by_condition if other != cond)
                        or any(c.base == q.base for c in find_quantities(text))):
            continue        # the condition decides the value, but an answer could not be held to it reliably
        symbol, parameter = _symbol(row), " ".join((row["parameter"] or "").split())
        named = parameter if parameter and _tight(parameter) != _tight(symbol) and len(parameter) <= 80 else ""
        fact = {"parameter": [symbol] + ([named] if named else []), "value": value, "unit": row["unit"].strip(),
                "qualifier": fieldname}
        if several:
            fact["conditions"] = [text]
        key = "|".join((doc.rel_path or doc.path, _tight(symbol), fieldname, cond))
        out.append({
            "id": "lib-" + hashlib.sha256(key.encode()).hexdigest()[:12], "status": "candidate", "kind": "value",
            "question": f"{name} için {symbol}{f' ({named})' if named else ''} {_FIELDS[fieldname]} değeri nedir?"
                        + (f" Koşul: {text}." if text else ""),
            "document": doc.rel_path or doc.path, "pages": sorted({r["page"] for r in same if r["page"]}),
            "facts": [fact], "note": f"{doc.title} — {row['caption'] or ''}".strip(" —")})
    return out


def library_items(store, limit: Optional[int] = DEFAULT_LIMIT) -> tuple[list[dict], int]:
    """(questions, how many the library could give). With a limit they are spread evenly over the documents; a larger
    limit keeps the questions of a smaller one."""
    store = getattr(store, "shared", store)         # never questions about the user's personal files
    docs = [d for d in store.documents() if not d.missing and d.superseded_by is None
            and d.doc_type not in AMENDING_TYPES]
    names = _document_names(docs)
    groups: dict[tuple[int, str], list] = defaultdict(list)
    for r in store.value_rows(list(names)):
        symbol = _symbol(r)
        if symbol:
            groups[(r["doc_id"], symbol.lower())].append(r)
    by_id = {d.id: d for d in docs}
    per_doc: dict[int, list[dict]] = defaultdict(list)
    for (doc_id, _), rows in groups.items():
        per_doc[doc_id] += _row_items(rows, by_id[doc_id], names[doc_id])
    queues = [sorted(per_doc[i], key=lambda it: it["id"]) for i in sorted(per_doc, key=lambda i: by_id[i].path)]
    total = sum(len(q) for q in queues)
    want = total if limit is None else min(total, max(1, min(int(limit), MAX_LIMIT)))
    out: list[dict] = []
    n = 0
    while len(out) < want:
        out += [q[n] for q in queues if n < len(q)][:want - len(out)]
        n += 1
    return out, total


def export_yaml(items: Iterable[dict]) -> str:
    items = list(items)
    head = ("# Value questions made from table cells of this library - NOT a validated benchmark.\n"
            "# They measure whether the assistant still finds and states values the indexing already read correctly;\n"
            "# they say nothing about values it missed, rules, comparisons or design questions.\n"
            "# An engineer who checked an item against the document sets `status: expert_verified`.\n")
    return head + (yaml.safe_dump(items, allow_unicode=True, sort_keys=False, width=110) if items else "[]\n")
