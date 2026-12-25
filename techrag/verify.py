"""Answer verification.

Every line of an answer is split into FRAMING (headings, greetings, lead-ins ending in ':', the not-found
sentence) and TECHNICAL claims (sentences, bullets, table rows). Technical claims are checked wherever they
appear - before or after a heading, cited or not, with or without numbers:

1. Deterministic (no LLM): the claim cites existing sources, and every number+unit and bare number in it is
   found (unit-normalised) in the evidence text of what it cites: documents, a calculation whose inputs are
   traceable to sources, or the user's own input. The user's question is never evidence for a documented
   value, and a user value may not be presented as one.
2. Entailment judge (LLM, fresh context: claim + cited evidence only). Only an explicit, well-formed
   "supported" verdict for exactly that claim id counts. Errors, timeouts, malformed JSON, missing or
   duplicate ids and unknown verdicts leave the claim UNVERIFIED - never approved.
3. The final answer is rebuilt from the parsed claims: only supported claims (plus framing) remain;
   unsupported and unverified claims are removed, or flagged when the user asks for that.

Claim status: supported | unsupported | unverified | figure (read from a figure on the cited page: its text does not
state it, a transcription of the page image does) | not_checked (verification or the judge switched off).
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Optional, Sequence

from techrag.plain import checkable
from techrag.prompts import HEADINGS, NOT_FOUND
from techrag.units import _quantity, find_quantities, is_unit_token, parse_number, short_bit, table_quantities, unit_info

SUPPORTED, UNSUPPORTED, UNVERIFIED, NOT_CHECKED = "supported", "unsupported", "unverified", "not_checked"
FIGURE = "figure"       # read from a figure on the cited page: not printed as text, so not verified like the rest
VERDICTS = ("supported", "partial", "unsupported")
FLAG = "⚠"

CITATION = re.compile(r"\[(\d+(?:\s*[,–-]\s*\d+)*)\]")
_NUMBER = re.compile(r"(?<![\w.,])(0x[0-9a-fA-F]+|\d+(?:[.,]\d+)*)")
_LIST_MARKER = re.compile(r"^(\s*(?:[-*•]|\d+[.)])\s+)")
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=\S)")
_ABBREV = re.compile(r"(?:\b(?:e\.g|i\.e|figs?|nos?|approx|min|max|typ|vs|cf|sec|eq|rev|ref|vol|pp|ch|etc|incl|resp|"
                     r"ca|örn|vb|bkz|yy|max|nom)\.|(?<![\w.°])(?<!\d )(?<!° )[A-Za-z]\.)$", re.I)
# Openers. A pleasantry followed by nothing technical is framing; after a lead-in or an affirmation
# ("Sure, ...", "Kısaca: ...") the rest of the sentence is checked like any statement.
_PLEASANTRY = re.compile(r"^(?:merhaba|selam|hello|hi|thanks|thank you|teşekkür\w*|umarım|i hope|hope this|"
                         r"kolay gelsin)\b", re.I)
_LEADIN = re.compile(r"^(?:sure|tabii|elbette|here (?:is|are)|below|the following|aşağıda(?:ki)?|kısaca|özetle|"
                     r"in short|in summary|summary|özet|sonuç olarak|cevap|answer|details|ayrıntılar|kaynaklar|"
                     r"sources)\b", re.I)
# A verdict in a word or two ("Hayır, desteklenmez.", "Uyumludur.", "Not required."): short, but the very answer to a
# yes/no question - it needs its evidence like any other statement.
_VERDICT = re.compile(r"^(?:(?:evet|hayır|hayir)\b|(?:yes|no)(?=[,.!]|$)|(?=.*[.!]$).*\b(?:uyum(?:lu|suz)|destekle|gerek|"
                      r"zorunlu|mümkün|imkansız|imkânsız|yeterli|yetersiz|geçerli|geçersiz|yasak|şart|olur|olmaz|doğrudur|yanlıştır|"
                      r"(?:kullan|bağlan|yap|ed)(?:ıl|il)?(?:abilir|ebilir|amaz|emez)|required|supported|unsupported|"
                      r"compatible|incompatible|allowed|possible|impossible|mandatory|optional|sufficient|insufficient|"
                      r"permitted|prohibited|needed|necessary)\w*)", re.I)
_TECHNICAL = re.compile(r"\d|\b\w*[A-Z]{2,}\w*\b|\b[a-z]+[A-Z]\w*\b")  # digits, acronyms (DDR5, ODT), tRFC
_CONTRAST = re.compile(r"\b(?:but|however|yet|although|though|except|ancak|fakat|ama|yalnız|lakin|"
                       r"bununla birlikte|buna rağmen)\b", re.I)
# Words that mark a value as the user's own (an assumption/input), not something a standard states. They must
# stand in the same clause as the value ("the 999 ns you gave", "Verdiğiniz 999 ns") - a stray "if" elsewhere in
# the sentence does not turn a documented-looking value into a user assumption.
_USER_MARK = re.compile(r"\b(?:user|you|your|assum\w*|suppos\w*|if|for example|e\.g\.|kullanıcı\w*|"
                        r"verdiğiniz|sizin|siz\w*|varsay\w*|örneğin|eğer|belirttiğiniz|sorudaki|"
                        r"soruda\w*)\b", re.I)
_CLAUSE = re.compile(r"[,;:.()\[\]]|\s[-–—]\s")
# A number right after these words is a reference (section, table, page), not a value.
_REFERENCE = re.compile(r"(?:section|sec\.|§|clause|chapter|bölüm\w*|madde\w*|kısım\w*|table|tablo\w*|"
                        r"figure|fig\.|şekil\w*|page|sayfa\w*|p\.|pp\.)\s*$", re.I)


_ORDINAL = re.compile(r"(?<![\w.,/-])\d{1,3}\.$")
_COUNTED = re.compile(r"(?![a-zçğıöşü]\d*[A-Z])[a-zçğıöşü]|(?:Adım|Aşama|Bölüm|Madde|Nesil|Sınıf|Satır|Sütun|Pin|Kanal|Faz|Bit|Bayt|Katman|Gün|Yıl|Revizyon|Sürüm)")


def split_sentences(text: str) -> list[str]:
    """Sentence split that tolerates lowercase symbol starts (tRFC, nCK), common abbreviations and Turkish ordinals ("14. pini",
    "3. saat çevriminde": cut there, the first half was a statement without a source and was taken out)."""
    out: list[str] = []
    for part in _SENT_SPLIT.split(text):
        if out and (_ABBREV.search(out[-1]) or _ORDINAL.search(out[-1]) and _COUNTED.match(part)):
            out[-1] += " " + part
        else:
            out.append(part)
    return out


def parse_citations(text: str) -> list[int]:
    nums: list[int] = []
    for m in CITATION.finditer(text):
        for part in re.split(r"\s*,\s*", m.group(1)):
            r = re.match(r"^(\d+)\s*[–-]\s*(\d+)$", part)
            if r and 0 < int(r.group(2)) - int(r.group(1)) < 50:
                nums.extend(range(int(r.group(1)), int(r.group(2)) + 1))
            elif part.strip().isdigit():
                nums.append(int(part))
    return nums


_CYCLES = re.compile(r"\s*(?:(?:clock|saat)\s+)?(?:cycles?|clocks?|çevrim\w*|[nt]CK)(?![A-Za-z])", re.I)


def _bare_numbers(text: str) -> list[str]:
    text = CITATION.sub(" ", text)
    text = _LIST_MARKER.sub(" ", text)
    out = []
    for m in _NUMBER.finditer(text):
        n = m.group(1).rstrip(".,")
        # (a single digit is mostly a count or a number of the text; "9 cycles" is a value)
        if n and (not (n.isdigit() and len(n) == 1) or _CYCLES.match(text, m.end())):
            out.append(n)
    return out


def is_not_found(answer: str) -> bool:
    norm = re.sub(r"\s+", " ", answer).lower()
    return any(p.lower().rstrip(".") in norm for p in NOT_FOUND.values())


def is_framing(sentence: str) -> bool:
    """True for text that states nothing technical (and so needs no evidence). A citation or a number always
    makes it a statement - even next to the not-found sentence, a greeting or a lead-in."""
    s = CITATION.sub("", sentence).strip(" *_:-–")
    if not s:
        return True
    if CITATION.search(sentence) or find_quantities(s) or _bare_numbers(s):
        return False
    if is_not_found(s):
        return not _CONTRAST.search(s)  # "... not found, but DDR5 has no ODT." still states something
    if sentence.lstrip().startswith("#"):
        return not _asserts(sentence.lstrip().lstrip("#"))
    words = s.split()
    if sentence.rstrip(" *").endswith(":"):
        return True
    m = _LEADIN.match(s)
    if _VERDICT.search(s[m.end():].lstrip(" ,;:-–—") if m else s) and (m or len(words) < 3):
        return False
    if len(words) < 3:
        return True
    m = _PLEASANTRY.match(s)
    if m:
        return not _TECHNICAL.search(s[m.end():])
    m = _LEADIN.match(s)
    if m:
        rest = s[m.end():].strip(" ,;:!.-–—")
        return len(rest.split()) <= 3 and not _TECHNICAL.search(rest)
    return False


def _asserts(text: str) -> bool:
    """A heading or bold line that states something (a value, a citation, a full sentence) is a statement."""
    t = text.strip().strip("*").strip()
    return bool(find_quantities(t) or CITATION.search(t) or t.endswith(".") or re.search(r"[:=]\s*[-+−]?\d", t))


# ------------------------------------------------------------------------------------ parsing

@dataclass
class Claim:
    id: int
    text: str
    line: int
    section: str                    # lead | documented | inference (where it was written)
    citations: list[int] = field(default_factory=list)
    kind: str = "fact"              # fact | inference
    status: str = "pending"         # supported | unsupported | unverified | figure | not_checked
    reasons: list[str] = field(default_factory=list)
    codes: list[dict] = field(default_factory=list)    # the reasons as {code, ...} (the UI words them in TR/EN)
    deterministic: str = "not_run"  # pass | fail | not_run
    judge: dict = field(default_factory=lambda: {"required": False, "called": False, "completed": False,
                                                 "verdict": "", "reason": "", "error": ""})
    values: list[dict] = field(default_factory=list)   # provenance of each value: document | calculation | user
    evidence: list[dict] = field(default_factory=list)  # locations, filled by the engine
    outcome: str = ""               # kept | flagged | removed
    citation_fix: dict = field(default_factory=dict)  # {added: n, values: [...]} when a citation was repaired
    header: list[str] = field(default_factory=list)   # a table row: the headings of its columns

    @property
    def key(self) -> tuple:
        """The same statement, cited alike: a table row says something else under other headings."""
        return self.text, tuple(self.citations), tuple(self.header)

    def as_read(self) -> str:
        """The statement as it is meant. A table row says nothing without its headings: "Parametre: tRFC | Max (us): 295"."""
        if not any(self.header):
            return self.text
        cells = _cells(self.text)
        parts = [f"{self.header[i]}: {c}" if i < len(self.header) and self.header[i] else c
                 for i, c in enumerate(cells) if c.strip("-:* ")]
        return f"(table row, heading: cell) {' | '.join(parts)}"

    @property
    def uses_user_input(self) -> bool:
        return any(v["from"] == "user" for v in self.values)

    @property
    def uses_calculation(self) -> bool:
        return any(v["from"] == "calculation" for v in self.values)

    def to_dict(self) -> dict:
        d = asdict(self)
        d.update(uses_user_input=self.uses_user_input, uses_calculation=self.uses_calculation)
        return d


@dataclass
class Segment:
    text: str
    claim: Optional[int] = None     # claim id; None = framing


@dataclass
class Line:
    kind: str                       # blank | heading | fence | code | table_sep | table_head | table_row | text
    raw: str
    prefix: str = ""
    segments: list[Segment] = field(default_factory=list)


@dataclass
class ParsedAnswer:
    lines: list[Line]
    claims: list[Claim]

    def claim(self, cid: int) -> Optional[Claim]:
        return next((c for c in self.claims if c.id == cid), None)


def _heading_name(line: str, names: Sequence[str]) -> bool:
    s = line.strip().lstrip("#").strip().strip("*").strip().rstrip(":").lower()
    return any(s.startswith(n.lower()[:20]) for n in names)


_SEP = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?$")


def _cells(row: str) -> list[str]:
    return [c.strip() for c in row.strip().strip("|").split("|")]


def parse_answer(answer: str) -> ParsedAnswer:
    doc_heads = [h[0] for h in HEADINGS.values()] + ["documented", "kaynaklarda"]
    inf_heads = [h[1] for h in HEADINGS.values()] + ["engineering inference", "mühendislik yorumu"]
    raw_lines = answer.split("\n")
    claims: list[Claim] = []
    lines: list[Line] = []
    section = "lead"
    in_fence = False
    header: list[str] = []      # of the table being read

    def add_claim(text: str, i: int, head: Sequence[str] = ()) -> int:
        kind = "inference" if section == "inference" else "fact"
        claims.append(Claim(len(claims) + 1, text, i, section, parse_citations(text), kind, header=list(head)))
        return claims[-1].id

    for i, line in enumerate(raw_lines):
        s = line.strip()
        if not s.startswith("|"):
            header = []
        if s.startswith("```"):
            in_fence = not in_fence
            lines.append(Line("fence", line))
            continue
        if in_fence:
            lines.append(Line("code", line, segments=[Segment(line, add_claim(s, i) if s else None)]))
            continue
        if not s:
            lines.append(Line("blank", line))
            continue
        if s.startswith("#") or (s.startswith("**") and s.endswith("**") and len(s) > 4):
            inner = s.lstrip("#").strip()
            if _heading_name(s, inf_heads):
                section = "inference"
            elif _heading_name(s, doc_heads):
                section = "documented"
            elif _asserts(inner):
                # A statement written as a heading or in bold is checked like any other statement.
                lead = line[:len(line) - len(line.lstrip())]
                hashes = s[:len(s) - len(s.lstrip("#"))]
                body = inner if hashes else s
                lines.append(Line("text", line, lead + (hashes + " " if hashes else ""),
                                  [Segment(body, add_claim(body, i))]))
                continue
            lines.append(Line("heading", line))
            continue
        if s.startswith("|"):
            if _SEP.match(s):
                lines.append(Line("table_sep", line))
                continue
            nxt = raw_lines[i + 1].strip() if i + 1 < len(raw_lines) else ""
            if _SEP.match(nxt):
                # Column labels need no evidence; a header that states values ("| tRFC 16Gb | 410 ns |") does.
                cid = add_claim(s, i) if (find_quantities(s.replace("|", " ")) or CITATION.search(s)) else None
                lines.append(Line("table_head", line, segments=[Segment(line, cid)] if cid else []))
                header = [CITATION.sub("", c).strip().strip("*").strip() for c in _cells(s)]
                continue
            cells = _cells(s)
            filled = [c for c in cells if c.strip("-:* ")]
            # Every data row is a statement ("| ODT | Disabled |" included); only an empty row or a single
            # group label without values ("| **Timing** | | |") is structure.
            label = len(filled) <= 1 and not (CITATION.search(s) or find_quantities(s) or _bare_numbers(s))
            cid = None if label else add_claim(s, i, header)
            lines.append(Line("table_row", line, segments=[Segment(line, cid)]))
            continue
        m = _LIST_MARKER.match(line)
        prefix = m.group(1) if m else re.match(r"^\s*", line).group(0)
        body = line[len(prefix):]
        segs = []
        for sent in split_sentences(body.strip()):
            sent = sent.strip()
            if sent:
                segs.append(Segment(sent, None if is_framing(sent) else add_claim(sent, i)))
        lines.append(Line("text", line, prefix, segs))
    return ParsedAnswer(lines, claims)


def split_claims(answer: str) -> list[Claim]:
    return parse_answer(answer).claims


# ------------------------------------------------------------------------- deterministic check

def _value_present(num: str, hay: str) -> bool:
    variants = {num}
    if "," in num and "." not in num:
        variants.add(num.replace(",", "."))
    if "." in num and "," not in num:
        variants.add(num.replace(".", ","))
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", num):
        variants.add(re.sub(r"[.,]", "", num))
    for v in variants:
        if re.search(r"(?<!\d)(?<!\d[.,])" + re.escape(v) + r"(?!\d)(?![.,]\d)", hay, re.I):
            return True
    return False


def _evidence(src) -> str:
    return checkable(f"{src.header()}\n{src.evidence()}")


def _value_evidence(src) -> str:
    """What a value may be found in: the evidence text plus the document's identity (title, standard, revision) -
    not the page or section number of the source header, which are no evidence for a value."""
    if src.kind in ("calc", "user"):
        return checkable(src.evidence())
    ident = " ".join([src.doc_title or "", " ".join(src.entities or []), src.revision or ""])
    return checkable(f"{ident}\n{src.evidence()}")


def _user_marked(text: str, value: str) -> bool:
    """The value is attributed to the user / an assumption within its own clause."""
    i = text.find(value)
    if i < 0:
        return bool(_USER_MARK.search(text))
    starts = [m.end() for m in _CLAUSE.finditer(text, 0, i)]
    start = starts[-1] if starts else 0
    m = _CLAUSE.search(text, i + len(value))
    return bool(_USER_MARK.search(text[start:m.start() if m else len(text)]))


_RINGLESS = re.compile(r"(?<![\w.,])([-+±−]?\d+(?:[.,]\d+)?)\s?([CF])(?![A-Za-z0-9°])")


def _source_quantities(src, text: str) -> list:
    """Every value a source states, with its unit: written together ("1.2 V"), in a table whose unit stands in its
    own cell or column header, and - for a verified parameter row - its min/typ/max with the row's unit."""
    out = find_quantities(text) + table_quantities(text)
    # Older standards write "-40 C", and OCR loses the small ring. (Only here: a statement's "Tablo 4 C" is no temperature.)
    out += [q for m in _RINGLESS.finditer(text) for q in find_quantities(f"{m.group(1)} °{m.group(2)}")]
    if src.kind == "parameter":
        p = (src.extra or {}).get("param") or {}
        for key in ("min", "typ", "max"):
            v = str(p.get(key) or "").strip()
            if v and p.get("unit"):
                for num in re.findall(r"[-+±−]?\d+(?:[.,]\d+)*", v):
                    q = _quantity(num, str(p["unit"]).strip())
                    if q:
                        out.append(q)
    return out


_QUALIFIER_WORDS = {
    "min": re.compile(r"\b(?:min(?:imum)?|en az|asgari|en düşük|en küçük|alt sınır)\b", re.I),
    "typ": re.compile(r"\b(?:typ(?:ical)?|nom(?:inal)?|tipik)\b", re.I),
    "max": re.compile(r"\b(?:max(?:imum)?|maks(?:imum)?|en fazla|en çok|azami|en yüksek|en büyük|üst sınır)\b", re.I)}
_CELL_NUMBER = r"([-+±]?\d+(?:[.,]\d+)*)(?:\s*([^\s\d.,<>≤≥~–—-][^\s–—]{0,7}?))?"
_NUMBER_CELL = re.compile(rf"[<>≤≥~=]?\s*{_CELL_NUMBER}(?:\s*(?:-|–|—|~|\.\.\.?|…|to|ile)\s*{_CELL_NUMBER})?")
_VALUE_HEADING = re.compile(r"\b(?:değer\w*|value|sınır\w*|limit|aralık|range)\b", re.I)
_ORDER_HEADING = re.compile(r"(?:#|n[or°]\.?|sıra(?:\s*no\.?)?|s\.?\s*no\.?|adım|step|item|satır|row|index|idx|madde)", re.I)


def _qualifier(heading: str) -> str:
    """min | typ | max when the heading says exactly one of them."""
    found = [q for q, pat in _QUALIFIER_WORDS.items() if pat.search(heading)]
    return found[0] if len(found) == 1 else ""


def _heading_unit(heading: str) -> str:
    """The unit a heading gives its column: "Max (us)", "Süre [ns]", "Min ns". A single letter counts only in brackets."""
    for m in re.finditer(r"[(\[]\s*([^()\[\]]{1,10}?)\s*[)\]]", heading):
        if unit_info(m.group(1)):
            return m.group(1)
    words = re.split(r"[\s,/]+", heading.strip())
    last = words[-1] if len(words) > 1 else ""
    return last if len(last) > 1 and is_unit_token(last) and unit_info(last) else ""


def _bare_label(text: str) -> tuple[str, str]:
    """("tAA", "max") for "tAA (max)", ("", "max") for "Max (ns)": what a label names, and the one end of a range it says."""
    q = _qualifier(text)
    if not q:
        return text, ""
    rest = _QUALIFIER_WORDS[q].sub(" ", text)
    rest = re.sub(r"[(\[]\s*([^()\[\]]{0,10}?)\s*[)\]]", lambda m: " " if not m.group(1) or unit_info(m.group(1)) else m.group(0), rest)
    return " ".join(rest.strip(" .,:;*_()[]").split()), q


def _is_order(c: Claim, i: int, cell: str) -> bool:
    """A cell that only numbers the rows ("#", "No", "Adım") states nothing."""
    return i < len(c.header) and bool(_ORDER_HEADING.fullmatch(c.header[i].strip(" *"))) and bool(re.fullmatch(r"\W*\d{1,3}\W*", cell))


def _row_text(c: Claim) -> str:
    """The claim as its values are looked for in it: a table row without the numbers of its rows."""
    if not c.header:
        return c.text
    return "| " + " | ".join("" if _is_order(c, i, CITATION.sub("", x)) else x for i, x in enumerate(_cells(c.text))) + " |"


@dataclass
class RowValue:
    number: str
    unit: str = ""
    loose: bool = False         # the unit is the row's; whether it belongs to this column, too, is not said
    qualifier: str = ""         # min | typ | max
    label: str = ""             # what the value is of


def _row_values(c: Claim) -> list[RowValue]:
    """Each number cell of a table row, the unit from its own cell, its heading or the row's unit column. "Min" and "Max" stand
    in the heading, in the cell itself or - a table lying on its side, "tAA max" - in the row's label."""
    cells = [checkable(CITATION.sub(" ", x)).strip() for x in _cells(c.text)]
    row_unit = next((x for i, x in enumerate(cells) if i < len(c.header) and re.search(r"\b(?:units?|birim\w*)\b", c.header[i], re.I)
                     and unit_info(x)), "") or next((x for x in reversed(cells) if x and not re.search(r"\d", x) and unit_info(x)
                                                     and (len(x) > 1 or x in "VAΩW%")), "")
    first = next((x for x in cells if re.search(r"[^\W\d]", x)), "")
    name, side = _bare_label(first)
    if " " in name:
        side = ""               # "Maximum average refresh interval" is a name, not the maximum of something
    side_unit = _heading_unit(first) if side and not name else ""
    out = []
    for i, x in enumerate(cells):
        if _is_order(c, i, x):
            continue
        own = _qualifier(x)
        if own:
            x = _QUALIFIER_WORDS[own].sub(" ", x)
            x = re.sub(r"[(\[]\s*[)\]]", " ", x).strip(" .:=,")
        m = _NUMBER_CELL.fullmatch(x)
        if not m or any(u and not unit_info(u) for u in (m.group(2), m.group(4))):
            continue
        head = checkable(c.header[i]) if i < len(c.header) else ""
        told = _heading_unit(head) or side_unit
        for number, unit in ((m.group(1), m.group(2) or m.group(4)), (m.group(3), m.group(4))):
            if number:
                q = "" if m.group(3) else own or _qualifier(head) or side
                out.append(RowValue(number, unit or told or row_unit, not (unit or told) and not (q or not head or _VALUE_HEADING.search(head)),
                                    q, name or head))
    return out


def _same_number(a: str, b: str) -> bool:
    return any(abs(x - y) <= 1e-9 * max(abs(x), abs(y), 1e-30) for x in parse_number(a) for y in parse_number(b))


def _listed_under(src, number: str, label: str) -> Optional[set[str]]:
    """The columns (min/typ/max) a source's table or parameter row lists this number in; None when it also stands in the
    running text, where its column cannot be told. Rows that carry the statement's own label decide alone."""
    if src.kind == "parameter":
        p = (src.extra or {}).get("param") or {}
        return {q for q in ("min", "typ", "max") if any(_same_number(number, n) for n in _bare_numbers(str(p.get(q) or "")))}
    own: set[str] = set()
    every: set[str] = set()
    head: list[str] = []
    prose = []
    want = {t for t in re.findall(r"\w{2,}", label.lower()) if not t.isdigit()}
    lines = src.evidence().split("\n")
    for i, line in enumerate(lines):
        s = line.strip()
        if not s.startswith("|"):
            head = []
            prose.append(s)
            continue
        if _SEP.match(s):
            continue
        cells = _cells(s)
        if i + 1 < len(lines) and _SEP.match(lines[i + 1].strip()):
            head = cells
            continue
        side = _qualifier(" ".join(x for x in cells if not re.search(r"\d", x)))        # "tAA (max)" as the row's name
        for j, cell in enumerate(cells):
            if (q := (_qualifier(head[j]) if j < len(head) else "") or side) and any(_same_number(number, n) for n in _bare_numbers(cell)):
                every.add(q)
                if want & set(re.findall(r"\w{2,}", " ".join(cells[:3]).lower())):
                    own.add(q)
    if any(_same_number(number, n) for n in _bare_numbers(" ".join(prose))):
        return None
    return own or every


# Symbols of electrical and timing parameters; other words in capitals (READ, CKE, RESET) name no quantity.
_SYMBOL = re.compile(
    r"(?<![A-Za-z0-9_])(?:t[A-Z][A-Za-z0-9]*|[VI](?:DD|SS|PP|REF|IH|IL|OH|OL|TT|CC|EE|ID|OD|CM|IN|OUT|DIFF|SW|BAT)[A-Za-z0-9]*|"
    r"R(?:ON|TT|ZQ|DS|TERM)[A-Za-z0-9]*|C(?:IN|IO|OUT|CK|DIO)[A-Za-z0-9]*|f(?:CK|SCL|SW|CLK|MAX)|T(?:A|J|CASE|OPER|STG))"
    r"(?:_[A-Za-z0-9]+)*(?![A-Za-z0-9_])")
# What may stand between a symbol and its value: "tRFC (8Gb) için en az 350 ns", "tRFC shall be at least 350 ns".
_BETWEEN = re.compile(
    r"(?:\s|[=:≤≥<>~()'’,]|değeri|süresi|için|en|az|fazla|çok|min\w*\.?|max\w*\.?|maks\w*\.?|typ\w*\.?|tipik|olarak|yaklaşık|is|are|of|at|least|most|"
    r"shall|must|be|a|the|value|time|specified|as|for|device|aygıt\w*|\d+\s?G[bB]?(?:it)?|n?[iıuü]n|d[iıuü]r|s[iıuü])*", re.I)
_PARTS = re.compile(r"[;\n]|[,.](?=\s)|\s(?:ve|and|ise|while|whereas|iken|but|ancak)\s")


def _symbol(text: str) -> str:
    """One spelling of a symbol: tRFC_min, tRFCmin and tRFC are one parameter."""
    return re.sub(r"(?:min|max|typ|nom)$", "", text.replace("_", "").lower())


def _same_symbol(a: str, b: str) -> bool:
    return a.startswith(b) or b.startswith(a)       # tRFC / tRFC1, VDD / VDDQ


def _stated_values(c: Claim) -> list[tuple[str, Any]]:
    """(symbol, value) where a statement gives a value to one parameter by its symbol."""
    out = []
    if c.header:
        names = {m.group(0) for m in _SYMBOL.finditer(" ".join([c.text, *c.header]))}
        if len(names) == 1:
            out = [(name, q) for v in _row_values(c) if v.unit and (q := _quantity(v.number, v.unit)) for name in names]
        return out
    text = checkable(CITATION.sub(" ", c.text))
    for part in _PARTS.split(text):
        names = list(_SYMBOL.finditer(part))
        if len({_symbol(m.group(0)) for m in names}) != 1:
            continue
        for q in find_quantities(part):
            at = part.find(q.text.strip())
            if at >= names[-1].end() and _BETWEEN.fullmatch(part[names[-1].end():at]):
                out.append((names[-1].group(0), q))
    return out


def _given_for(src, q) -> Optional[set[str]]:
    """The symbols a source gives this value for; None when it also gives it without one (nothing can be said then)."""
    out: set[str] = set()
    prose, head = [], []
    lines = src.evidence().split("\n")
    for i, line in enumerate(lines):
        s = line.strip()
        if not s.startswith("|"):
            prose.append(s)
            head = []
            continue
        if _SEP.match(s):
            continue
        cells = _cells(s)
        if i + 1 < len(lines) and _SEP.match(lines[i + 1].strip()):
            head = cells
            continue
        for j, cell in enumerate(cells):
            if any(_same_number(q.number, n) for n in _bare_numbers(cell)) or any(q.matches(x) for x in find_quantities(checkable(cell))):
                names = {m.group(0) for m in _SYMBOL.finditer(s + " " + (head[j] if j < len(head) else ""))}
                if not names:
                    return None
                out |= names
    for part in _PARTS.split(checkable(" ".join(prose))):
        if any(q.matches(x) for x in find_quantities(part)):
            names = {m.group(0) for m in _SYMBOL.finditer(part)}
            if not names:
                return None
            out |= names
    return out


def _check_parameter(c: Claim, docs: list, fail: Callable) -> None:
    """A value given to another parameter than in the source: "tRCD 350 ns" from "tRFC is 350 ns". Only where every place of the
    value names a parameter and none of them is the statement's; anything less certain is the judge's."""
    for name, q in _stated_values(c):
        given = [_given_for(s, q) for s in docs]
        found = set().union(*(g for g in given if g))
        if None in given or not found or any(_same_symbol(_symbol(name), _symbol(x)) for x in found):
            continue
        fail("value_other_parameter", f"value '{q.text.strip()}' is given for {', '.join(sorted(found)[:3])} in the cited sources, not for {name}",
             value=q.text.strip(), symbol=name, found=sorted(found)[:3])


def _check_row(c: Claim, docs: list, qty: dict, fail: Callable) -> list[dict]:
    """A table row read with its headings: the unit and the column (min/typ/max) belong to the value as much as in a
    sentence. Returns the origins of the values whose unit was found; what a source contradicts fails."""
    out = []
    for v in _row_values(c):
        number, unit, qualifier = v.number, v.unit, v.qualifier
        q = _quantity(number, unit) if unit else None
        if q is not None and docs:
            hit = [s.n for s in docs if any(q.matches(x) for x in qty[s.n])]
            if hit:
                out.append({"text": f"{number} {unit}", "from": "document", "sources": hit, "number": number})
            elif any(_same_number(number, x.number) and (not v.loose or x.base == q.base) for s in docs for x in qty[s.n]):
                fail("value_not_found", f"value '{number} {unit}' not found in the cited sources (they give this number with another "
                     "unit)", value=f"{number} {unit}", elsewhere=[])
                continue
        if qualifier and docs:
            listed = [_listed_under(s, number, v.label) for s in docs]
            found = set().union(*(x for x in listed if x))
            if None not in listed and found and qualifier not in found:
                fail("value_other_column", f"value '{number}' is given as {'/'.join(sorted(found))} in the cited sources, not as "
                     f"{qualifier}", value=number, column=qualifier, found=sorted(found))
    return out


def deterministic_check(claims: list[Claim], registry) -> None:
    """Sets status/reasons/values on each claim in place (registry: tools.SourceRegistry). Only what a claim
    CITES counts as its evidence; the user's question is a separate 'user input' source."""
    pools_all = {s.n: _evidence(s) for s in registry.items}          # incl. page/section: for references
    pools_val = {s.n: _value_evidence(s) for s in registry.items}    # for values
    qty_all = {s.n: _source_quantities(s, pools_val[s.n]) for s in registry.items}
    for c in claims:
        c.reasons, c.codes, c.values = [], [], []
        unverifiable = False

        def fail(code: str, reason: str, **kw) -> None:
            c.reasons.append(reason)              # noqa: B023 - only called in this round of the loop
            c.codes.append(dict(code=code, **kw))   # noqa: B023

        invalid = [n for n in c.citations if registry.get(n) is None]
        if invalid:
            fail("invalid_citation", "cites non-existent source(s) " + ", ".join(f"[{n}]" for n in invalid),
                 sources=invalid)
        cited = [registry.get(n) for n in dict.fromkeys(c.citations) if registry.get(n) is not None]
        if not cited:
            fail("no_citation", "no citation: a technical statement must cite the source it comes from"
                 if c.kind == "fact" else
                 "no citation: an engineering inference must cite the sources its premises come from",
                 inference=c.kind != "fact")
        docs = [s for s in cited if s.kind not in ("calc", "user")]
        good_docs = [s for s in docs if s.verified]
        weak_docs = [s for s in docs if not s.verified]
        calcs = [s for s in cited if s.kind == "calc"]
        users = [s for s in cited if s.kind == "user"]
        if docs and not good_docs and not calcs and not users:
            fail("unverified_source", "cites only unverified extraction(s) "
                 + ", ".join(f"[{s.n}]" for s in weak_docs) + " - not usable as evidence",
                 sources=[s.n for s in weak_docs])
            unverifiable = True
        for s in calcs:
            if not s.extra.get("traceable"):
                bad = [i["value"] for i in s.extra.get("inputs", []) if not i.get("sources")]
                if bad:
                    fail("calc_input_unsourced", f"calculation [{s.n}] uses input(s) not found in any source: "
                         f"{', '.join(bad)}", source=s.n, values=bad)
                else:
                    fail("calc_no_input", f"calculation [{s.n}] has no input taken from a source", source=s.n)
        # A calculation fed by a value from the question gives a user value, not a documented one.
        user_calcs = [s for s in calcs if any("user" in i.get("kinds", []) for i in s.extra.get("inputs", []))]
        pools = [("document", good_docs), ("user", users + user_calcs),
                 ("calculation", [s for s in calcs if s not in user_calcs])]
        text = checkable(CITATION.sub(" ", _row_text(c)))
        quantities = find_quantities(text)
        in_row = _check_row(c, good_docs, qty_all, fail) if c.header else []
        if good_docs:
            _check_parameter(c, good_docs, fail)
        for q in quantities:
            origin = None
            for name, srcs in pools:
                hit = [s.n for s in srcs if any(q.matches(x) for x in qty_all[s.n])]
                if hit:
                    origin = {"text": q.text.strip(), "from": name, "sources": hit}
                    break
            if origin is None and short_bit(q) and not any(x.base == "byte" and x.number == q.number
                                                           for s in good_docs for x in qty_all[s.n]):
                # A density ("for an 8Gb device") is mostly a condition, and stands in a source as "8Gb" but also as
                # "8G" or bare under "Density": its number is checked like any other number (a single digit is left to
                # the judge) - unless the source states it as bytes: 8 Gb is not 8 GB.
                if q.number.isdigit() and len(q.number) == 1:
                    continue
                same = [s.n for s in good_docs if _value_present(q.number, pools_val[s.n])]
                origin = {"text": q.text.strip(), "from": "document", "sources": same} if same else None
            if origin:
                c.values.append(origin)
                continue
            value = q.text.strip()
            if any(any(q.matches(x) for x in qty_all[s.n]) for s in weak_docs):
                fail("value_unverified_extraction", f"value '{value}' appears only in an unverified extraction",
                     value=value)
                unverifiable = True
                continue
            if any(s.evidence_text and any(q.matches(x) for x in _source_quantities(s, s.text)) for s in good_docs):
                fail("value_image_only", f"value '{value}' appears only in a page-image transcription "
                     "(unverified extraction), not in the page's text layer", value=value)
                unverifiable = True
                continue
            elsewhere = [n for n, qs in qty_all.items() if n not in c.citations and any(q.matches(x) for x in qs)]
            note = f" (it appears in [{elsewhere[0]}]: wrong citation)" if elsewhere else ""
            fail("value_not_found", f"value '{value}' not found in the cited sources{note}", value=value,
                 elsewhere=elsewhere[:3])
        qty_numbers = {q.number.lstrip("±+-") for q in quantities}
        for v in in_row:        # the unit stands in the heading or in a cell of its own: the pair was found in a source
            if v["number"].lstrip("±+-") not in qty_numbers:
                qty_numbers.add(v["number"].lstrip("±+-"))
                c.values.append({k: v[k] for k in ("text", "from", "sources")})
        for num in _bare_numbers(text):
            if num.lstrip("-") in qty_numbers:
                continue
            at = text.find(num)
            hay = pools_all if at >= 0 and _REFERENCE.search(text[max(0, at - 14):at]) else pools_val
            origin = None
            for name, srcs in pools:
                hit = [s.n for s in srcs if _value_present(num, hay[s.n])]
                if hit:
                    origin = {"text": num, "from": name, "sources": hit}
                    break
            if origin:
                c.values.append(origin)
            elif any(_value_present(num, hay[s.n]) for s in weak_docs) or \
                    any(s.evidence_text and _value_present(num, s.text) for s in good_docs):
                fail("number_unverified_extraction", f"number '{num}' appears only in an unverified extraction",
                     value=num)
                unverifiable = True
            else:
                fail("number_not_found", f"number '{num}' not found in the cited sources", value=num,
                     reference=hay is pools_all)
        if c.kind == "fact" and any(v["from"] == "user" and not _user_marked(text, v["text"]) for v in c.values):
            fail("user_value_as_documented", "a value from the user's question is presented as documented; say "
                 "it is the user's input/assumption")
        c.deterministic = "fail" if c.reasons else "pass"
        if c.reasons:
            # Only-unverifiable evidence is "cannot be verified", not "contradicted".
            only_unverifiable = unverifiable and all(
                ("unverified extraction" in r) for r in c.reasons)
            c.status = UNVERIFIED if only_unverifiable else UNSUPPORTED
        else:
            c.status = "pending"


_VALUE_CODES = ("value_not_found", "number_not_found")


def _states_all(src, codes: list[dict]) -> bool:
    """The source states every value the claim could not find in its own citations."""
    hay = _value_evidence(src)
    qty = None
    for k in codes:
        value = str(k.get("value") or "")
        if k["code"] == "value_not_found":
            qs = find_quantities(value)
            if not qs:
                return False
            if qty is None:
                qty = _source_quantities(src, hay)
            if not any(qs[0].matches(x) for x in qty):
                return False
        elif not _value_present(value, _evidence(src) if k.get("reference") else hay):
            return False
    return True


def _insert_citation(text: str, n: int) -> str:
    marks = list(CITATION.finditer(text))
    if not marks:
        return text
    end = marks[-1].end()
    return f"{text[:end]}[{n}]{text[end:]}"


def repair_citations(parsed: ParsedAnswer, registry) -> list[Claim]:
    """Wrong-citation repair. A claim whose ONLY problem is that its values are not in the sources it cites,
    while another verified document source given with the answer states every one of them, gets that source's
    citation added next to its own (the original citation stays). The claim is then checked again from the start
    and still needs the judge's verdict; nothing else in its text changes. Preference: a source from the same
    document as the claim's own citations, then the better ranked source. Returns the repaired claims."""
    docs = [s for s in registry.items if s.kind not in ("calc", "user") and s.verified]
    order = {s.n: i for i, s in enumerate(registry.items)}
    fixed = []
    for c in parsed.claims:
        if c.status != UNSUPPORTED or not c.citations or not c.codes:
            continue
        if any(k["code"] not in _VALUE_CODES for k in c.codes):
            continue
        own_docs = {registry.get(n).doc_id for n in c.citations if registry.get(n) is not None}
        cands = [s for s in docs if s.n not in c.citations and _states_all(s, c.codes)]
        if not cands:
            continue
        best = min(cands, key=lambda s: (s.doc_id not in own_docs, order[s.n]))
        old = (c.text, list(c.citations))
        values = [k["value"] for k in c.codes]
        c.text = _insert_citation(c.text, best.n)
        c.citations = parse_citations(c.text)
        deterministic_check([c], registry)
        if c.deterministic != "pass":   # should not happen; never show a changed text that still fails
            c.text, c.citations = old
            deterministic_check([c], registry)
            continue
        c.citation_fix = {"added": best.n, "values": values}
        for ln in parsed.lines:
            for seg in ln.segments:
                if seg.claim == c.id:
                    seg.text = _insert_citation(seg.text, best.n)
                    if ln.kind == "table_head":
                        ln.raw = _insert_citation(ln.raw, best.n)
        fixed.append(c)
    return fixed


# ----------------------------------------------------------------------------------- judge

def verdict_schema(ids: Sequence[int]) -> dict:
    """The judge's reply as a JSON schema: as many verdicts as claims, only these claim ids, only the known verdicts.
    The model server holds the judge to it while it writes, so a misspelt verdict, another field name or a missing
    claim cannot cost a correct statement its place in the answer. Only plain schema features, which every grammar
    engine of vLLM/SGLang knows. An id could still come twice: parse_verdicts refuses that, and the claims are asked
    again one by one, where it is impossible."""
    item = {"type": "object",
            "properties": {"id": {"type": "integer", "enum": list(ids)},
                           "verdict": {"type": "string", "enum": list(VERDICTS)},
                           "reason": {"type": "string"}},
            "required": ["id", "verdict", "reason"], "additionalProperties": False}
    return {"type": "object",
            "properties": {"verdicts": {"type": "array", "items": item, "minItems": len(ids), "maxItems": len(ids)}},
            "required": ["verdicts"], "additionalProperties": False}


def correction_schema(ids: Sequence[int]) -> dict:
    """The reply to a correction request as a JSON schema: one text for every statement that failed (empty: remove
    it). A reply in another form would lose all of them."""
    item = {"type": "object", "properties": {"id": {"type": "integer", "enum": list(ids)}, "text": {"type": "string"}},
            "required": ["id", "text"], "additionalProperties": False}
    return {"type": "object",
            "properties": {"fixes": {"type": "array", "items": item, "minItems": len(ids), "maxItems": len(ids)}},
            "required": ["fixes"], "additionalProperties": False}


def quote_schema(ids: Sequence[int]) -> dict:
    """The reply to a request for the source's own sentences: one text per item (empty: there is none)."""
    item = {"type": "object", "properties": {"id": {"type": "integer", "enum": list(ids)}, "text": {"type": "string"}},
            "required": ["id", "text"], "additionalProperties": False}
    return {"type": "object",
            "properties": {"quotes": {"type": "array", "items": item, "minItems": len(ids), "maxItems": len(ids)}},
            "required": ["quotes"], "additionalProperties": False}


def parse_quotes(obj, ids: Sequence[int]) -> dict[int, str]:
    """{item id: text} for the items that got one text; an id named twice says nothing."""
    out: dict[int, str] = {}
    twice: set[int] = set()
    for q in (obj.get("quotes") if isinstance(obj, dict) else None) or []:
        if not isinstance(q, dict) or not isinstance(q.get("text"), str):
            continue
        try:
            i = int(q.get("id"))
        except (TypeError, ValueError):
            continue
        if i in out:
            twice.add(i)
        if i in ids:
            out[i] = q["text"].strip()
    return {i: text for i, text in out.items() if text and i not in twice}


def parse_verdicts(obj, ids: Sequence[int]) -> dict[int, tuple[str, str]]:
    """{claim id: (verdict, reason)}. verdict is one of VERDICTS, or 'missing' / 'invalid' when the judge's
    output does not give exactly one recognised verdict for that id."""
    if not isinstance(obj, dict) or not isinstance(obj.get("verdicts"), list):
        return {i: ("invalid", "judge output is not {\"verdicts\": [...]}") for i in ids}
    seen: dict[int, tuple[str, str]] = {}
    dup: set[int] = set()
    wanted = set(ids)
    for v in obj["verdicts"]:
        if not isinstance(v, dict):
            continue
        raw = v.get("id")
        if isinstance(raw, bool):
            continue
        if isinstance(raw, int):
            cid = raw
        elif isinstance(raw, str) and raw.strip().isdigit():
            cid = int(raw.strip())
        else:
            continue
        if cid not in wanted:
            continue
        if cid in seen:
            dup.add(cid)
        seen[cid] = (str(v.get("verdict", "")).strip().lower(), str(v.get("reason", "") or "").strip())
    out = {}
    for i in ids:
        if i in dup:
            out[i] = ("invalid", "several verdicts for this claim")
        elif i not in seen:
            out[i] = ("missing", "no verdict for this claim")
        elif seen[i][0] not in VERDICTS:
            out[i] = ("invalid", f"unrecognised verdict '{seen[i][0]}'")
        else:
            out[i] = seen[i]
    return out


JUDGE_FAILURE_CODES = ("judge_error", "judge_cut_off", "judge_no_verdict")


def apply_verdict(c: Claim, verdict: str, reason: str) -> None:
    c.judge.update(called=True, verdict=verdict, reason=reason)
    c.codes = [k for k in c.codes if k["code"] not in JUDGE_FAILURE_CODES]   # an earlier failed try is settled
    if verdict == "supported":
        c.judge.update(completed=True, error="")
        c.status = SUPPORTED
    elif verdict in ("partial", "unsupported"):
        c.judge.update(completed=True, error="")
        c.status = UNSUPPORTED
        c.reasons.append(f"judge: {verdict}" + (f" - {reason}" if reason else ""))
        c.codes.append({"code": f"judge_{verdict}", "detail": reason[:300]})
    else:
        c.judge.update(completed=False, error=reason or verdict)
        c.status = UNVERIFIED
        c.codes.append({"code": "judge_no_verdict", "detail": (reason or verdict)[:300]})


def read_from_figure(c: Claim) -> None:
    """The text of the cited page does not state it, the page's figure does (as the vision model reads it)."""
    c.status = FIGURE
    c.reasons, c.codes = [], [{"code": "read_from_figure"}]


def _distinct(problems: list[dict]) -> list[dict]:
    out, seen = [], set()
    for k in problems:
        key = (k.get("code"), k.get("tokens"), bool(k.get("thinking")))
        if key not in seen:
            seen.add(key)
            out.append({x: k[x] for x in ("code", "tokens", "thinking") if x in k})
    return out


def judge_failed(c: Claim, error: str, code: str = "judge_error", **info) -> None:
    """The judge could not be asked (server/network error, context too long, reply cut off): a technical
    failure, not a verdict on the claim. ``code`` judge_cut_off carries ``tokens`` (the reply's limit) and
    ``thinking`` (how many of them the model spent thinking)."""
    c.judge.update(called=True, completed=False, verdict="", error=error)
    c.status = UNVERIFIED
    c.codes = [k for k in c.codes if not k["code"].startswith("judge_")]
    c.codes.append(dict({"code": code, "detail": error[:300]}, **info))


# ------------------------------------------------------------------------------ verification

@dataclass
class Verification:
    claims: list[Claim] = field(default_factory=list)
    not_found: bool = False
    regenerated: bool = False
    removed: list[str] = field(default_factory=list)
    flagged: list[str] = field(default_factory=list)
    enabled: bool = True             # deterministic checks ran
    judge_enabled: bool = True
    judge_called: bool = False       # at least one judge request was sent
    judge_completed: bool = False    # every claim that needed the judge got a valid verdict
    judge_errors: list[str] = field(default_factory=list)       # what stayed unresolved
    judge_problems: list[dict] = field(default_factory=list)    # the same, as codes (judge_cut_off ...)
    judge_retried: int = 0           # claims a retry settled after a failed request
    parse_failed: bool = False       # an answer with no checkable statements
    citation_fixes: list[int] = field(default_factory=list)   # claims whose citation was repaired
    clarify: bool = False
    status: str = "pending"

    @property
    def failing(self) -> list[Claim]:
        return [c for c in self.claims if c.status == UNSUPPORTED]

    def count(self, status: str) -> int:
        return sum(1 for c in self.claims if c.status == status)

    def summary(self) -> dict:
        return {
            "status": self.status, "claims": len(self.claims),
            "supported": self.count(SUPPORTED), "unsupported": self.count(UNSUPPORTED),
            "unverified": self.count(UNVERIFIED), "not_checked": self.count(NOT_CHECKED), "figure": self.count(FIGURE),
            "kept": sum(1 for c in self.claims if c.outcome in ("kept", "flagged")),
            "removed": self.removed, "flagged": self.flagged, "regenerated": self.regenerated,
            "not_found": self.not_found, "parse_failed": self.parse_failed, "clarify": self.clarify,
            "citation_fixes": len(self.citation_fixes),
            "deterministic": {"enabled": self.enabled},
            "judge": {"enabled": self.judge_enabled, "called": self.judge_called,
                      "completed": self.judge_completed, "errors": self.judge_errors[:5],
                      "problems": _distinct(self.judge_problems)[:5], "retried": self.judge_retried},
            "details": [c.to_dict() for c in self.claims],
        }

    def problems_text(self) -> str:
        return "\n".join(f"- id {c.id}: \"{c.text}\" -> {'; '.join(c.reasons)}"
                         + (f" (its columns: {' | '.join(c.header)})" if any(c.header) else "") for c in self.failing)


def _replacement(kind: str, text: Optional[str]) -> Optional[str]:
    """A corrected statement that fits where the old one stood: one line; a table row only by a table row.
    None = no usable replacement (the statement stays as it was); "" = remove it."""
    if text is None:
        return None
    text = " ".join(text.split())
    if not text:
        return ""
    if kind in ("table_row", "table_head"):
        return text if text.startswith("|") and text.endswith("|") else None
    if kind == "code":
        return None
    return text


def render(parsed: ParsedAnswer, decide: Callable[[Claim], str], replace: Optional[dict] = None,
           figure_mark: str = "") -> str:
    """Rebuild the answer from its parsed lines. decide(claim) -> 'keep' | 'flag' | 'figure' | 'drop' (flag and figure
    keep the statement with a mark: FLAG, or ``figure_mark`` for one read from a figure). Lines whose
    claims are all dropped disappear, then empty tables, lead-ins and headings. ``replace``: {claim id:
    corrected text ("" = remove)} - the targeted correction of failed statements; the rest stays as written."""
    replace = replace or {}
    marks = {"flag": FLAG, "figure": figure_mark}
    out: list[tuple[str, str]] = []  # (kind, text)
    skip_table = False
    for ln in parsed.lines:
        if skip_table and ln.kind in ("table_sep", "table_row"):
            continue
        skip_table = False
        if ln.kind == "table_head" and ln.segments:
            new = _replacement(ln.kind, replace.get(ln.segments[0].claim))
            if new:   # a header is only ever replaced by a header, never removed by a correction
                out.append(("table_head", new))
                continue
            d = decide(parsed.claim(ln.segments[0].claim))
            if d == "drop":  # a header stating values that failed: the rows cannot stand without it
                skip_table = True
                continue
            out.append(("table_head", ln.raw if d == "keep" else ln.raw.rstrip().rstrip("|") + f" {marks.get(d, FLAG)} |"))
            continue
        if ln.kind in ("blank", "heading", "fence", "table_sep", "table_head"):
            out.append((ln.kind, ln.raw))
            continue
        has_claim = any(s.claim is not None for s in ln.segments)
        parts, kept = [], False
        for seg in ln.segments:
            c = parsed.claim(seg.claim) if seg.claim is not None else None
            if c is None:
                parts.append(seg.text)
                continue
            new = _replacement(ln.kind, replace.get(c.id)) if c.id in replace else None
            if new == "":
                continue                      # removed by the correction
            d = decide(c)
            if new is not None and d != "drop":
                parts.append(new)
                kept = True
            elif d == "keep":
                parts.append(seg.text)
                kept = True
            elif d in marks:
                parts.append(f"{seg.text} {marks[d]}" if ln.kind != "table_row" else seg.text.rstrip().rstrip("|")
                             + f" {marks[d]} |")
                kept = True
        if has_claim and not kept:
            continue
        if ln.kind in ("table_row", "code"):
            out.append((ln.kind, parts[0] if parts else ln.raw))
        else:
            out.append(("text", (ln.prefix + " ".join(parts)).rstrip()))
    out = _drop_empty_structures(out)
    text = "\n".join(t for _, t in out)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _drop_empty_structures(items: list[tuple[str, str]]) -> list[tuple[str, str]]:
    def next_item(i: int) -> Optional[tuple[str, str]]:
        return next(((k, t) for k, t in items[i + 1:] if k != "blank"), None)

    def level(t: str) -> int:
        return (len(t) - len(t.lstrip().lstrip("#"))) if t.lstrip().startswith("#") else 9

    changed = True
    while changed:
        changed = False
        res: list[tuple[str, str]] = []
        skip = set()
        for i, (kind, text) in enumerate(items):
            if i in skip:
                continue
            nxt = next_item(i)
            drop = False
            if kind == "table_head":
                after = [k for k, _ in items[i + 1:] if k != "blank"][:2]
                drop = after[:2] != ["table_sep", "table_row"]
            elif kind == "table_sep":
                prev = [k for k, _ in res if k != "blank"]
                drop = not prev or prev[-1] != "table_head"
            elif kind == "fence" and nxt and nxt[0] == "fence":
                skip.add(next(j for j in range(i + 1, len(items)) if items[j][0] == "fence"))
                drop = True
            elif kind == "text" and text.rstrip(" *").endswith(":"):
                drop = nxt is None or nxt[0] == "heading" or (nxt[0] == "text" and nxt[1].rstrip(" *").endswith(":"))
            elif kind == "heading":
                drop = nxt is None or (nxt[0] == "heading" and level(nxt[1]) <= level(text))
            if drop:
                changed = True
                continue
            res.append((kind, text))
        items = res
    return items
