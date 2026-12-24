"""Evidence locations: where on the PDF page the text or table cell behind a claim's citation is.

Location and verification are separate results. A region says WHERE the cited text sits on the page;
the claim's verification status says WHETHER that text supports the claim. Locations come only from the
text-layer word positions stored at ingestion (no VLM call, no OCR guess); when the supporting text cannot
be tied to exactly one place, no region is returned and the status says why.

A location record (per claim and cited source):
    {"n": 3, "kind": "passage", "status": "located" | "ambiguous" | "not_located" | "no_text_layer" |
     "legacy_index" | "not_pdf" | "not_applicable",
     "quotes": ["the supporting sentence/row as in the source text"],
     "regions": [{"doc_id", "doc_sha256", "page", "page_label", "role", "rects": [[x0, y0, x1, y1] 0..1 of the
                  rendered page], "pdf_rects": [[...] PDF points], "quote", "match": "exact" | "approximate"}],
     "by_model": True,  # the sentence was named by the model (see locate_quote); it stands in the source as marked
     "inputs": [...],   # calculations: the inputs and where each of them is located
     "reason": "...", "diag": {...}}   # only when nothing was marked: why (see REASONS), with its figures

The reason never changes what is marked; it says which step failed, so a missing highlight can be told apart
from another (and the cases that are common in real documents can be found).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Optional

from techrag.domains import fold_tr
from techrag.figures import caption_box
from techrag.geometry import PageGeom, TableGrid, ground_cell, norm_tokens, row_key
from techrag.units import find_quantities, table_quantities
from techrag.verify import CITATION, _bare_numbers, split_sentences

_STOP = set("""a an and are as at be by for from in is it of on or the to with this that these those shall should
may must can will its their there which who what when where how than then also ve veya ile bir bu için
olarak de da göre olan""".split())
_SEP = re.compile(r"^\|?\s*:?-{2,}")

# Why a cited source got no region (rec["reason"]); diag holds the figures: coverage (0..1) and page of the
# nearest match, alternatives (how many places), value (the table value tried).
REASONS = (
    "no_support_numbers",   # no sentence/row of the source writes the claim's numbers
    "no_support_terms",     # none shares enough words or technical terms with the claim (Turkish claim, English source)
    "tie",                  # two different sentences carry the claim equally well: none is chosen
    "low_match",            # a sentence was chosen, but its words match the page's text layer only partly (diag.coverage)
    "repeated",             # the chosen sentence occurs in several places on the page
    "cell_value_missing",   # a table value: not in the page's text layer
    "cell_row_missing",     # on the page, but not in the row of its label
    "cell_header_missing",  # in its row, but no matching column header above it
    "cell_conflict",        # in its row, but under another column header
    "cell_ambiguous",       # fits several cells
    "value_repeated",       # a value of a table's header row printed in several places
    "param_no_position",    # a parameter row without cell positions in the index (its table was not grounded)
    "figure_only",          # read from a figure whose caption is not found on the page: there is no text to mark
    "no_page",              # the index has no word positions for the cited page(s)
    "no_document",          # the cited document is not in the library any more
    "error",                # locating failed (rec["error"])
)
# reasons a sentence named by the model may settle: none, or no single one, was found by numbers and terms
QUOTE_REASONS = ("no_support_numbers", "no_support_terms", "tie", "low_match")
_CELL_RANK = {"conflict": 0, "header_missing": 1, "row_missing": 2, "value_missing": 3}   # nearest to grounded first


# Technical terms: acronyms and symbols (ODT, RTT, VDDQ, tRFC, tCK) and names with digits (MR1, DDR3, I2C). They are
# what a Turkish answer shares with an English standard, word for word.
_TERM = re.compile(r"\b\w*[A-Z]{2,}\w*\b|\b[a-z]+[A-Z]\w*\b|\b[A-Za-z]+\d[A-Za-z0-9]*\b")


def _key(num: str) -> str:
    return num.lstrip("±+-").replace(",", ".")


def _numbers(text: str) -> set[str]:
    text = CITATION.sub(" ", text)
    nums = {_key(q.number) for q in find_quantities(text)}
    nums |= {n.replace(",", ".") for n in _bare_numbers(text)}
    return nums


def _content(text: str) -> set[str]:
    # Turkish letters folded first: "seçilir" is one word, not "se" + "ilir".
    return {t for t in norm_tokens(fold_tr(CITATION.sub(" ", text)))
            if t not in _STOP and len(t) > 1 and not t[0].isdigit()}


def _terms(text: str, ignore: Iterable[str] = ()) -> set[str]:
    ignore = set(ignore)
    out = set()
    for m in _TERM.finditer(CITATION.sub(" ", text)):
        out.update(t for t in norm_tokens(m.group(0)) if len(t) > 1 and not t[0].isdigit() and t not in ignore)
    return out


def _quantities(u: dict) -> list:
    """The values a sentence/row states with their units; a row also takes the unit of its column header
    ("| Min (V) |")."""
    text = u["text"]
    qs = find_quantities(text)
    if u["kind"] == "row" and u.get("header"):
        head = u["header"]
        text = "| " + " | ".join(head) + " |\n|" + "---|" * len(head) + "\n" + text
    return qs + table_quantities(text)


def _cells(row: str) -> list[str]:
    return [c.strip() for c in row.strip().strip("|").split("|")]


# "350 ns", "8 Gb", "400 kbit/s", "12 cycles" - not "1000BASE-T"
_VALUE_CELL = re.compile(r"[-+±<>≤≥~]?\s*\d+(?:[.,]\d+)*(?:\s*\w{0,3}|\s*[A-Za-zµμΩ]{1,5}/\w{1,3}|\s+[a-zµμΩ%°]+)")


def _label_columns(cells: list[str]) -> list[int]:
    """The leading cells that name a row (parameter, symbol, condition) rather than hold a value."""
    out: list[int] = []
    for j, c in enumerate(cells[:3]):
        if out and re.match(r"(?:max|min)\s*\(|[-+±<>≤≥~]?\s*\d", c, re.I) and find_quantities(c):
            break               # "max(10 ns, 4 nCK)", "7.5 ns or 4 nCK"
        if c and re.search(r"[A-Za-z]", c) and not _VALUE_CELL.fullmatch(c):
            out.append(j)
        elif out:
            break
    return out


def _names(claim: str, cell: str) -> bool:
    """Does the claim write this cell's text, word for word? One or two letters ("H", "VL") only as they are written."""
    cell = CITATION.sub("", cell).strip()
    if len(cell) <= 2:
        return bool(cell) and re.search(rf"(?<!\w){re.escape(cell)}(?!\w)", claim) is not None
    want, said = norm_tokens(cell), norm_tokens(claim)
    return bool(want) and any(said[i:i + len(want)] == want for i in range(len(said) - len(want) + 1))


_COLUMN_WORDS = {"min": "min", "minimum": "min", "asgari": "min", "az": "min", "max": "max", "maksimum": "max",
                 "maximum": "max", "azami": "max", "fazla": "max", "cok": "max", "typ": "typ", "typical": "typ", "tipik": "typ",
                 "nom": "typ", "nominal": "typ"}


def _said(text: str) -> set[str]:
    return {_COLUMN_WORDS.get(t, t) for t in norm_tokens(fold_tr(CITATION.sub(" ", text)))}


def _named_columns(columns: list[int], cells: list[str], u: dict, want: set[str]) -> list[int]:
    """Of several cells of a row with the same value, those whose column the claim names ("DDR4-3200 için", "en az"):
    a value printed under four speeds is evidence for the one that was asked. All of them when it names none."""
    said, header = _said(u.get("claim") or ""), u.get("header") or []
    out = []
    for n in want:
        same = [j for j in columns if n in _numbers(cells[j])]
        fit = {j: len(said & _said(header[j]) - {n}) if j < len(header) else 0 for j in same}
        best = max(fit.values(), default=0)
        out += [j for j in same if fit[j] == best]
    return sorted(set(out))


def units_of(text: str) -> list[dict]:
    """Source text -> sentences (lines of a paragraph re-joined) and table rows (each row knows its table's
    header row)."""
    out: list[dict] = []
    header: Optional[list[str]] = None
    rows: list[int] = []        # row_key of every row of the current table, shared by its rows
    para: list[str] = []

    def flush():
        if para:
            for sent in split_sentences(" ".join(para)):
                if len(sent.split()) >= 2:
                    out.append({"kind": "text", "text": sent})
            para.clear()

    lines = text.split("\n")
    for i, line in enumerate(lines):
        s = line.strip()
        if not s:
            flush()
            header = None
            rows = []
            continue
        if s.startswith("|"):
            flush()
            if _SEP.match(s):
                continue
            nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
            if _SEP.match(nxt):
                header, rows = _cells(s), []
                # values printed in the header itself (speed bins: "DDR3-800 | DDR3-1066 | ...")
                out.append({"kind": "header", "text": s, "cells": header, "table": rows})
                continue
            cells = _cells(s)
            rows.append(row_key(cells))
            out.append({"kind": "row", "text": s, "cells": cells, "header": header or [], "table": rows})
            continue
        header = None
        rows = []
        para.append(s)
    flush()
    return out


def support_units(claim: str, source_text: str, limit: int = 3, ignore: Iterable[str] = ()) -> list[dict]:
    """The smallest parts of the source that carry the claim: the best-scoring sentence/row, plus more only
    when the claim's numbers are spread over several of them.

    A number counts when the part writes it as the claim does or states the same quantity in another unit
    (1250 ps = 1.25 ns, as the verification compares them); ``numbers`` are then the numbers as the source
    writes them. A claim without numbers is carried by its words or, in another language than the source, by
    its technical terms (RTT, MR1, tRFC); ``ignore`` names terms every part shares (the document's standard).
    When two different parts carry such a claim equally well, none is returned - no guess."""
    return _support(claim, source_text, limit, ignore)[0]


def _written(u: dict, nums: set[str], claim_q: list) -> dict[str, str]:
    """The claim's numbers this part of the source states: claim's number -> the number as the source writes it."""
    un = _numbers(u["text"])
    hits = {n: n for n in nums & un}
    if len(hits) < len(nums) and claim_q:
        qs = None
        for q in claim_q:
            k = _key(q.number)
            if k in hits:
                continue
            qs = _quantities(u) if qs is None else qs
            same = next((_key(x.number) for x in qs if q.matches(x) and _key(x.number) in un), None)
            if same:
                hits[k] = same
    return hits


def _claim_quantities(claim: str, nums: set[str]) -> list:
    return [q for q in find_quantities(CITATION.sub(" ", claim)) if _key(q.number) in nums]


def quoted_units(quote: str, claim: str, source_text: str, limit: int = 3) -> list[dict]:
    """The sentence(s)/row a quotation stands in, or [] when it cannot be used: it is not in the source word for word,
    stands in several different places, is too short to say anything, or gives another value of the claim's unit."""
    want = norm_tokens(CITATION.sub(" ", quote or ""))
    if len(want) < 3 or not any(len(t) >= 3 and t.isalpha() for t in want):
        return []
    units = units_of(source_text)
    stream = [(t, i) for i, u in enumerate(units) for t in norm_tokens(CITATION.sub(" ", u["text"]))]
    tokens, n = [t for t, _ in stream], len(want)
    places = {tuple(sorted({i for _, i in stream[k:k + n]})) for k in range(len(tokens) - n + 1)
              if tokens[k] == want[0] and tokens[k:k + n] == want}
    if len({tuple(units[i]["text"] for i in place) for place in places}) != 1:
        return []
    chosen = [units[i] for i in min(places)]
    if len(chosen) > limit:
        return []
    nums = _numbers(claim)
    claim_q = _claim_quantities(claim, nums)
    same_unit = [(q, x) for u in chosen for x in _quantities(u) for q in claim_q if x.base == q.base]
    if same_unit and not any(q.matches(x) for q, x in same_unit):
        return []
    return [dict(u, numbers=sorted(set(_written(u, nums, claim_q).values())), claim=claim) for u in chosen]


def _support(claim: str, source_text: str, limit: int = 3, ignore: Iterable[str] = ()) -> tuple[list[dict], str]:
    """support_units, with the reason when it chooses nothing: no_support_numbers, no_support_terms or tie."""
    nums, words = _numbers(claim), _content(claim)
    terms = _terms(claim, {t for e in ignore for t in norm_tokens(e)})
    claim_q = _claim_quantities(claim, nums)
    bare = CITATION.sub(" ", claim)
    scored = []
    for u in units_of(source_text):
        if u["kind"] == "header" and not nums:
            continue
        hits = _written(u, nums, claim_q)
        if nums and not hits:
            continue
        shared = terms & set(norm_tokens(u["text"]))
        hit_w = len(words & _content(u["text"])) / max(1, len(words))
        if not nums and hit_w < 0.4 and not (len(shared) >= 2 or (shared and len(terms) == 1)):
            continue
        named = sum(_names(bare, u["cells"][j]) for j in _label_columns(u["cells"])) if u["kind"] == "row" else 0
        scored.append((3 * len(hits) + len(shared) + hit_w + named, u, hits))
    scored.sort(key=lambda x: -x[0])
    if not scored:
        return [], ("no_support_numbers" if nums else "no_support_terms")
    equal = list({u["text"]: (u, hits) for s, u, hits in scored if s == scored[0][0]}.values())
    if len(equal) > 1:
        # Nothing tells them apart. Rows the claim names (both hold the value of the symbol it asks about) are all
        # evidence; rows it does not name are other parameters with the same number, and one would be a guess.
        rows = [u for u, _ in equal if u["kind"] == "row"]
        if not nums or (rows and (len(equal) > limit or scored[0][0] <= 3 * len(equal[0][1]))):
            return [], "tie"
        if len(rows) == len(equal) and all(set(h) == set(equal[0][1]) for _, h in equal):
            return [dict(u, numbers=sorted(set(h.values())), claim=claim) for u, h in equal], ""
    chosen, covered = [], set()
    for _score, u, hits in scored:
        got = set(hits)
        if chosen and (not nums or got <= covered):
            continue
        chosen.append(dict(u, numbers=sorted(set(hits.values())), claim=claim))
        covered |= got
        if len(chosen) >= limit or (nums and covered >= nums) or not nums:
            break
    return chosen, ""


class EvidenceLocator:
    def __init__(self, store, catalog):
        self.store = store
        self.catalog = catalog

    def _region(self, geom: PageGeom, doc, word_ids, role: str, quote: str, match: str = "exact") -> dict:
        boxes = geom.line_boxes(word_ids)
        return {"doc_id": doc.id, "doc_sha256": doc.sha256, "page": geom.page, "page_label": geom.label,
                "role": role, "rects": [geom.to_display(b.rect()) for b in boxes],
                "pdf_rects": [geom.to_pdf(b.rect()) for b in boxes], "quote": quote, "match": match}

    def _geoms(self, doc, first: int, last: int) -> tuple[list[PageGeom], str, str]:
        """The pages' geometry, or the status (and reason) that stops locating."""
        if doc is None:
            return [], "not_located", "no_document"
        if doc.legacy or not self.store.has_geometry:
            return [], "legacy_index", ""
        if not str(doc.path).lower().endswith(".pdf"):
            return [], "not_pdf", ""
        geoms = [g for p in range(first, max(first, last) + 1) if (g := self.store.page_geom(doc.id, p))]
        if not geoms:
            return [], "not_located", "no_page"
        if not any(g.has_text for g in geoms):
            return geoms, "no_text_layer", ""
        return geoms, "", ""

    # ------------------------------------------------------------------ public
    def locate(self, claim_text: str, src) -> dict:
        rec = {"n": src.n, "kind": src.kind, "status": "not_located", "quotes": [], "regions": []}
        if src.kind == "user":
            rec["status"] = "not_applicable"
            return rec
        if src.kind == "calc":
            rec["status"] = "not_applicable"
            rec["inputs"] = src.extra.get("inputs", [])
            return rec
        doc = self.catalog.docs().get(src.doc_id) if src.doc_id is not None else None
        if src.kind == "parameter":
            return self._parameter(rec, src, doc)
        units, why = _support(claim_text, src.evidence(), ignore=getattr(src, "entities", None) or ())
        rec["quotes"] = [u["text"] for u in units]
        geoms, problem, reason = self._geoms(doc, src.page_start, src.page_end)
        if problem:
            rec["status"] = problem
            if reason:
                rec["reason"] = reason
            return rec
        if not units:
            rec["status"] = "not_located"
            rec["reason"] = why
            return rec
        return self._place(rec, units, geoms, doc)

    def locate_figure(self, src, figure) -> dict:
        """A statement read from a figure: nothing on the page states it, so the figure's caption is marked - where to
        look, not a proof. figure: techrag.figures.Figure of the page, or None."""
        rec = {"n": src.n, "kind": src.kind, "status": "not_located", "quotes": [], "regions": [], "reason": "figure_only"}
        doc = self.catalog.docs().get(src.doc_id) if src.doc_id is not None else None
        geoms, problem, reason = self._geoms(doc, src.page_start, src.page_end)
        if problem:
            rec["status"] = problem
            if reason:
                rec["reason"] = reason
            return rec
        if figure is not None:
            for geom in geoms:
                box = caption_box(geom, figure)
                if box is not None:
                    rec["regions"] = [self._region(geom, doc, geom.visual_row(box), "figure", f"{figure.name} {figure.title}".strip())]
                    rec["status"] = "located"
                    rec.pop("reason")
                    break
        return rec

    def locate_quote(self, claim_text: str, src, quote: str) -> tuple[Optional[dict], str]:
        """The location of a sentence the model named as the claim's evidence: (record, "") when the source has it word
        for word and it is found on the page; else (None, why). The same rules as for every other location."""
        units = quoted_units(quote, claim_text, src.evidence())
        if not units:
            return None, "not in the source"
        doc = self.catalog.docs().get(src.doc_id) if src.doc_id is not None else None
        geoms, problem, _ = self._geoms(doc, src.page_start, src.page_end)
        if problem:
            return None, problem
        rec = self._place({"n": src.n, "kind": src.kind, "status": "not_located", "quotes": [u["text"] for u in units],
                           "regions": [], "by_model": True}, units, geoms, doc)
        return (rec, "") if rec["regions"] else (None, rec.get("reason", "not_located"))

    def _place(self, rec: dict, units: list[dict], geoms: list[PageGeom], doc) -> dict:
        """Mark the chosen parts of the source on the page."""
        states, diags = [], []
        for u in units:
            find = {"row": self._row, "header": self._header}.get(u["kind"], self._text)
            st, regions, diag = find(u, geoms, doc)
            states.append(st)
            diags.append(diag)
            rec["regions"] += regions
        rec["regions"] = _dedupe(rec["regions"])
        rec["status"] = "located" if rec["regions"] and all(s == "located" for s in states) else (
            "located" if rec["regions"] else ("ambiguous" if "ambiguous" in states else "not_located"))
        if rec["regions"] and any(s != "located" for s in states):
            rec["partial"] = True
        if not rec["regions"]:
            # The best-scored part's reason, from a part whose outcome is the record's status where there is one.
            diag = next((d for s, d in zip(states, diags) if d and s == rec["status"]), None) or \
                next((d for d in diags if d), {"reason": "low_match", "coverage": 0.0})
            diag = dict(diag)
            rec["reason"] = diag.pop("reason")
            if diag:
                rec["diag"] = diag
        return rec

    # ----------------------------------------------------------------- helpers
    def _text(self, u: dict, geoms: list[PageGeom], doc) -> tuple[str, list[dict], dict]:
        best = None
        amb: Optional[tuple[int, int]] = None      # (places, page)
        near = (0.0, 0)                             # the best coverage below the threshold, and its page
        for g in geoms:
            m = g.locate_text(u["text"])
            if m.status in ("exact", "approximate") and (best is None or m.score > best[1].score):
                best = (g, m)
            elif m.status == "ambiguous":
                if amb is None or m.alternatives > amb[0]:
                    amb = (max(2, m.alternatives), g.page)
            elif m.score > near[0]:
                near = (m.score, g.page)
        if best is None:
            if amb:
                return "ambiguous", [], {"reason": "repeated", "alternatives": amb[0], "page": amb[1]}
            diag = {"reason": "low_match", "coverage": round(near[0], 2)}
            if near[1]:
                diag["page"] = near[1]
            return "not_located", [], diag
        g, m = best
        return "located", [self._region(g, doc, m.words, "text", u["text"], m.status)], {}

    def _cell_region(self, geom: PageGeom, doc, rect, role: str, quote: str = "") -> Optional[dict]:
        ids = geom.cell_words(rect)
        return self._region(geom, doc, ids, role, quote or " ".join(geom.words[i].text for i in ids)) if ids else None

    def _grid_header(self, grid: TableGrid, j: int, geom: PageGeom, doc) -> list[dict]:
        """The header cells of a column, on the page they are printed on."""
        g = geom if grid.head_page in (0, geom.page) else self.store.page_geom(doc.id, grid.head_page)
        cells = grid.head[j] if g is not None and j < len(grid.head) else []
        return [r for c in cells if (r := self._cell_region(g, doc, c, "header"))]

    def _by_grid(self, u: dict, geoms: list[PageGeom], doc) -> Optional[tuple[str, list[dict], dict]]:
        """A row of a table read from the PDF itself: its cells are known, nothing has to be searched for. None when
        the row is not one of these (a transcription of the vision model, an index written before cells were kept)."""
        cells = [CITATION.sub("", c).strip() for c in u["cells"]]
        key, want = row_key(u["cells"]), set(u.get("numbers") or [])
        if u["kind"] == "header":
            at = [(g, t, -1) for g in geoms for t in g.tables if t.head_key == key]
        else:
            at = [(g, t, i) for g in geoms for t in g.tables for i, k in enumerate(t.keys) if k == key]
        if len(at) > 1:     # the same line in several tables: the one that has the source's other rows as well
            whole = [x for x in at if set(u.get("table") or ()) <= set(x[1].keys)]
            head = [x for x in whole or at if u["kind"] == "header" or x[1].head_key == row_key(u["header"])]
            at = head or whole or at
        if not at:
            return None
        if len(at) > 1:
            return "ambiguous", [], {"reason": "repeated", "alternatives": len(at), "page": at[0][0].page}
        geom, grid, i = at[0]
        if u["kind"] == "header":
            regions = [r for j, c in enumerate(cells) if c and _numbers(c) & want for r in self._grid_header(grid, j, geom, doc)
                       if _numbers(r["quote"]) & want]
            return ("located", _dedupe(regions), {}) if regions else None
        rects = grid.rows[i]
        labels = _label_columns(cells)
        places = [j for j, c in enumerate(cells) if c and j not in labels and j < len(rects) and rects[j]]
        printed = {j: " ".join(geom.words[k].text for k in geom.cell_words(rects[j]) if not geom.words[k].sup) for j in places}
        values = [j for j in places if _numbers(cells[j]) & want and _numbers(printed[j]) & want]
        # a lone digit ("CL 5", "8 weeks") is no number to search for, but it is one in the column the claim names
        claim = CITATION.sub(" ", u.get("claim") or "")
        digits = [j for j in places if not _numbers(cells[j]) and _VALUE_CELL.fullmatch(cells[j])
                  and norm_tokens(printed[j]) == norm_tokens(cells[j]) and _names(claim, cells[j])
                  and j < len(u["header"]) and _said(claim) & _said(u["header"][j])]
        regions = []
        for j in sorted({*_named_columns(values, cells, u, want), *digits}):
            if r := self._cell_region(geom, doc, rects[j], "value", cells[j]):
                regions += [r, *self._grid_header(grid, j, geom, doc)]
        if regions:
            regions += [r for j in labels if j < len(rects) and rects[j]
                        and (r := self._cell_region(geom, doc, rects[j], "label", cells[j]))]
            return "located", _dedupe(regions), {}
        # a claim without a value of its own cell: the row as a whole
        ids = sorted({w for c in rects if c for w in geom.cell_words(c)})
        return ("located", [self._region(geom, doc, ids, "row", " ".join(c for c in cells if c))], {}) if ids else None

    def _row(self, u: dict, geoms: list[PageGeom], doc) -> tuple[str, list[dict]]:
        found = self._by_grid(u, geoms, doc)
        if found is not None:
            return found
        cells, header = u["cells"], u["header"]
        labels = [CITATION.sub("", cells[j]).strip() for j in _label_columns(cells)]
        want = set(u.get("numbers") or [])
        row = [c for c in (CITATION.sub("", c).strip() for c in cells) if c]
        held = [j for j, c in enumerate(cells) if j not in _label_columns(cells) and _numbers(c) & want]
        named = _named_columns(held, cells, u, want)
        regions, state = [], "not_located"
        tried: Optional[tuple[int, str, str]] = None   # (rank, why, value): the attempt nearest to grounded
        amb_value = ""
        for j, cell in enumerate(cells):
            cell = CITATION.sub("", cell).strip()
            if not cell or cell in labels or not re.search(r"\d", cell):
                continue
            if want and j not in named:
                continue
            head = [x.strip() for x in (header[j] if j < len(header) else "").split(" / ") if x.strip()]
            if not head or not labels:
                continue
            value = cell
            nums = [q.number for q in find_quantities(cell)] or _bare_numbers(cell)
            for g in geoms:
                prev = self.store.page_geom(doc.id, g.page - 1) if g.page > 1 else None     # a header left overleaf
                res = ground_cell(g, value, labels, [head[-1]], head[:-1], prev, row_cells=row)
                if res.status == "not_found" and nums and nums[0] != value:
                    value = nums[0]
                    res = ground_cell(g, value, labels, [head[-1]], head[:-1], prev, row_cells=row)
                if res.status == "grounded":
                    regions.append(self._region(g, doc, res.value.words, "value", cell))
                    if res.label is not None:
                        regions.append(self._region(g, doc, res.label.words, "label", " ".join(labels)))
                    if res.header is not None:
                        regions.append(self._region(g if res.header_page == g.page else prev, doc, res.header.words,
                                                    "header", head[-1]))
                    state = "located"
                    break
                if res.status == "ambiguous" and state != "located":
                    state = "ambiguous"
                    amb_value = amb_value or cell
                elif res.why in _CELL_RANK and (tried is None or _CELL_RANK[res.why] < tried[0]):
                    tried = (_CELL_RANK[res.why], res.why, cell)
        if regions:
            return "located", _dedupe(regions), {}
        # Fall back to the row as a text sequence (PDF tables whose header could not be matched).
        st, regs, text_diag = self._text({"text": " ".join(CITATION.sub("", c) for c in cells)}, geoms, doc)
        for r in regs:
            r["role"] = "row"
        if regs:
            return st, regs, {}
        if state == "ambiguous":
            return state, [], {"reason": "cell_ambiguous", "value": amb_value}
        if tried:
            return state, [], {"reason": f"cell_{tried[1]}", "value": tried[2]}
        return state, [], text_diag     # no label and header to tie it to: the row matched as text

    def _header(self, u: dict, geoms: list[PageGeom], doc) -> tuple[str, list[dict]]:
        """Header cells holding the claim's numbers ("DDR3-1600"), each where it is printed once on the page."""
        found = self._by_grid(u, geoms, doc)
        if found is not None:
            return found
        want = set(u.get("numbers") or [])
        regions, state = [], "not_located"
        amb_value = ""
        for cell in u["cells"]:
            cell = CITATION.sub("", cell).strip()
            if not cell or not (_numbers(cell) & want):
                continue
            found = [(g, b) for g in geoms for b in g.find_phrase(cell)]
            if len(found) == 1:
                g, b = found[0]
                regions.append(self._region(g, doc, b.words, "header", cell))
            elif found:
                state = "ambiguous"
                amb_value = amb_value or cell
        if regions:
            return "located", _dedupe(regions), {}
        st, regs, text_diag = self._text({"text": " ".join(CITATION.sub("", c) for c in u["cells"])}, geoms, doc)
        for r in regs:
            r["role"] = "header"
        if regs:
            return st, regs, {}
        return state, [], ({"reason": "value_repeated", "value": amb_value} if state == "ambiguous" else text_diag)

    def _parameter(self, rec: dict, src, doc) -> dict:
        ev = src.extra.get("evidence") or {}
        items = ev.get("items") or []
        if not items:
            rec["status"] = "legacy_index" if (doc and doc.legacy) else "not_located"
            if rec["status"] == "not_located":
                rec["reason"] = "no_document" if doc is None else "param_no_position"
            return rec
        for it in items:
            g = self.store.page_geom(doc.id, it["page"]) if doc else None
            if g is None:
                continue
            r = it["rect"]
            rec["regions"].append({"doc_id": doc.id, "doc_sha256": doc.sha256, "page": it["page"],
                                   "page_label": g.label, "role": it["role"], "rects": [g.to_display(r)],
                                   "pdf_rects": [g.to_pdf(r)], "quote": it.get("text", ""), "match": "exact"})
        rec["quotes"] = [src.text]
        rec["status"] = "located" if rec["regions"] else "not_located"
        if not rec["regions"]:
            rec["reason"] = "no_document" if doc is None else "no_page"
        return rec


def _dedupe(regions: list[dict]) -> list[dict]:
    seen, out = set(), []
    for r in regions:
        key = (r["page"], r["role"], tuple(tuple(x) for x in r["rects"]))
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out
