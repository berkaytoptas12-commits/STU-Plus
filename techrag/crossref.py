"""Which document a reference means. "Table 4-12 of JESD79-5" in a DDR4 document is not the DDR4 document's own
Table 4-12: it is looked up in the document it names when that one is loaded (and may be used for the question), and
is not followed at all when it is not - never answered with the table of the same number at hand."""

from __future__ import annotations

import re
from typing import Iterable, Optional

from techrag.ingest.metadata import doc_series

# identifiers of published standards, as standards cite each other
_ID = re.compile(r"(?<![\w-])(?:(?:JESD|JEP|JEDEC|IEEE|IEC|ISO|ANSI|TIA|EIA|ARINC|MIL-?STD|MIL-?HDBK|RTCA|SFF|ETSI|ITU|"
                 r"VESA|SAE|ECSS|INCITS|RFC|IPC|CISPR|ASTM|STANAG|SMPTE|NASA-?STD)(?=[\s\-/\d])|AEC[\s-](?=Q\d)|"
                 r"EN (?=\d{4})|UL (?=\d{2})|(?:DO|ED)-(?=\d))[\w./\- ]{0,24}?\d[\w\-/]*(?:\.\d[\w\-/]*)*")
_JEDEC = re.compile(r"(?:JESD\s?|JEDEC\s+Standard\s+No\.?\s*)(\d+)(?:-(\d+))?([A-Z]{0,2})(?![A-Za-z])")
# "Table 4-12 [and Table 4-13] of the ..." - what follows is the document's name
_OF = re.compile(r"(?:\s*(?:,|and|or|to|through|ve|ile)\s*(?:(?:tables?|sections?|clauses?|tablo|bölüm)\s*)?[A-Z]?\d[\d.\-–]*[a-z]?)*"
                 r"\s*,?\s*\(?\s*(?:of|in|from)\s+(?:the\s+)?", re.I)
_END = re.compile(r"[;()]|\.\s|\n\s*\n")
# between a document's name and the reference that follows it: "JESD79-5, Table 4-12", "JESD79-5'teki Tablo 4-12"
_JOIN = re.compile(r"(?:\s*,?\s*(?:rev(?:ision)?\.?\s*)?[\dA-Z.]{0,4})?(?:['’´]\w{1,6})?"
                   r"(?:\s*(?:base\s+)?(?:standard|spec|specification|document|doküman|belge|şartname|standart|standard[ıi])\w*)?"
                   r"\s*[,:(]?\s*(?:see\s+|bkz\.?\s+)?", re.I)
# Words that send the reader to another document ("shall be tested per JESD22-A114", "see the ..."); a standard that is
# only mentioned (a comparison, a list of references) is not missing from an answer.
_DEFERS = re.compile(r"\b(?:see|refer\w*|per|specified|defined|described|given|listed|shown|detailed|stated|provided|found|"
                     r"documented|established|accord(?:ance|ing)|conform\w*|compl(?:y|ies|iant|iance)|requirements?|provisions?|"
                     r"procedures?|methods?|limits?|tested|measured|meets?|satisf\w+|follow(?:s|ing)?|bkz|bakınız|"
                     r"(?:tables?|sections?|clauses?|annex|tablo|bölüm)\s+[A-Z]?\d[\w.\-–]*)\b(?:(?!\.\s|\n\s*\n)[^;|]){0,60}$", re.I)
_DEFERS_TR = re.compile(r"\s*(?:(?:standard|standart|şartname|belge|doküman)\w*)?['’´]?\w{0,5}\s+(?:göre|uygun|uyarınca|gereğince|"
                        r"tanımla\w*|belirt\w*|veril\w*|bak\w*)", re.I)
_YEAR = re.compile(r"[A-Z]+ (?:19|20)\d\d")          # "(c) ISO 2018": the footer of a standard, not its number
_STOP = re.compile(r"[.;]\s+(?=[A-Z(\[])|\n\s*\n|\n(?=\|)")
_LEAD = 32          # the name starts this soon after "of the" ("of the current JEDEC standard JESD79-5")


def _series_pattern(key: str) -> Optional[re.Pattern]:
    words = list(dict.fromkeys(key.split()))    # file name and title often say the same twice
    if len(words) < 2:
        return None
    body = r"[\s\-_]+".join(re.escape(w) for w in words)
    return re.compile(r"(?<!\w)" + body.replace(r"pci[\s\-_]+express", r"pci[\s\-]?e(?:xpress)?") + r"(?!\w)", re.I)


class DocumentNames:
    """Finds the document a piece of text names among the loaded ones."""

    def __init__(self, docs: Iterable, registry=None):
        self.docs = list(docs)
        self.registry = registry
        self._series = [(d, _series_pattern(doc_series(d))) for d in self.docs]

    def _tagged(self, text: str) -> list:
        ents = {e.lower() for e in self.registry.detect_entities(text)} if self.registry is not None else set()
        return [d for d in self.docs if ents & {e.lower() for e in d.entities}] if ents else []

    def _titled(self, ident: str) -> list:
        """Documents whose title or file name carries this identifier ("IEC 61000-4-2" ~ "IEC_61000-4-2_2008.pdf",
        not "IEC 61000-4-21")."""
        parts = [p for p in re.findall(r"[A-Za-z]+|\d+", ident) if p.lower() not in ("std", "standard", "no", "part")]
        if len(parts) < 2:
            return []
        pat = re.compile(r"(?<![A-Za-z0-9])" + r"[\W_]*(?:std[\W_]*|standard[\W_]*)?".join(parts) + r"(?!\d)", re.I)
        return [d for d in self.docs if any(pat.search(x) for x in (d.title, d.path.rsplit("/", 1)[-1], doc_series(d)))]

    def _series_of(self, jedec: Optional[re.Match]) -> list:
        if jedec is None:
            return []
        key = f"jesd{jedec.group(1)}" + (f"-{jedec.group(2)}" if jedec.group(2) else "")
        return [d for d in self.docs if doc_series(d) == key]

    def mentions(self, text: str) -> list[tuple[int, int, list]]:
        """(start, end, documents meant); no document: a standard that is not loaded."""
        out: list[tuple[int, int, list]] = []
        for m in _ID.finditer(text):
            j = _JEDEC.match(m.group(0))
            found = self._series_of(j)
            if found and j.group(3):    # "JESD79-4B": the tables of another revision may be numbered differently
                found = [d for d in found if (d.revision or "").upper() == j.group(3)]
                out.append((m.start(), m.start() + j.end(), found))
                continue
            out.append((m.start(), m.end(), found or self._titled(m.group(0)) or self._tagged(m.group(0))))
        taken = [(s, e) for s, e, _ in out]

        def free(s: int, e: int) -> bool:
            return not any(s < b and a < e for a, b in taken)

        spans: dict[tuple[int, int], list] = {}
        for d, pat in self._series:
            for m in pat.finditer(text) if pat is not None else ():
                if free(*m.span()):
                    spans.setdefault(m.span(), []).append(d)
        if self.registry is not None:
            for ent in self.registry.entities.values():
                for pat in ent.patterns:
                    for m in pat.finditer(text):
                        if free(*m.span()):
                            tagged = [d for d in self.docs if ent.id in d.entities]
                            prior = spans.get(m.span())
                            spans[m.span()] = tagged if prior is None else prior + [d for d in tagged if d not in prior]
        return sorted([*out, *((s, e, ds) for (s, e), ds in spans.items())], key=lambda x: (x[0], -x[1]))

    def meant(self, text: str, start: int, end: int, own) -> Optional[list]:
        """The documents the reference text[start:end] ("Table 4-12") names; None when it names none, so that the
        document's own table is meant."""
        after = text[end:end + 140]
        m = _OF.match(after)
        if m:
            name = after[m.end():]
            stop = _END.search(name)
            name = name[:stop.start()] if stop else name
            hit = next((x for x in self.mentions(name) if x[0] <= _LEAD), None)
            if hit:
                return self._others(hit[2], own)
        before = text[max(0, start - 90):start]
        for _, e, found in reversed(self.mentions(before)):
            if _JOIN.fullmatch(before[e:]):
                return self._others(found, own)
        return None

    @staticmethod
    def _others(found: list, own) -> Optional[list]:
        """None: the document itself is meant (an errata sheet that names its standard means the standard)."""
        if any(d.id == own.id for d in found) and own.doc_type == "base":
            return None
        return [d for d in found if d.id != own.id]


    def _loaded(self, name: str) -> bool:
        """Whether the standard is loaded in any revision: "JESD79-4B" is when JESD79-4C is."""
        base = re.sub(r"(?<=\d)[A-Z]{1,2}$", "", name)
        return bool(self._series_of(_JEDEC.match(name)) or self._titled(name) or self._tagged(name)
                    or base != name and (self._titled(base) or self._tagged(base)))

    def unloaded(self, text: str) -> list[tuple[str, str]]:
        """The published standards this text sends the reader to that are not loaded: (its name as printed, the sentence
        that does). A standard that is only mentioned is left out: nothing the text says depends on it."""
        out: dict[str, tuple[str, str]] = {}
        for m in _ID.finditer(text):
            name = " ".join(m.group(0).split()).rstrip(" -/.")
            if _YEAR.fullmatch(name) or not (_DEFERS.search(text[max(0, m.start() - 160):m.start()])
                                             or _DEFERS_TR.match(text[m.end():m.end() + 60])) or self._loaded(name):
                continue
            start = max((x.end() for x in _STOP.finditer(text, max(0, m.start() - 400), m.start())), default=max(0, m.start() - 400))
            stop = _STOP.search(text, m.end(), m.end() + 400)
            out.setdefault(standard_key(name), (name, " ".join(text[start:stop.start() + 1 if stop else m.end() + 200].split())))
        return list(out.values())


def standard_key(name: str) -> str:
    """The same standard written differently: "JESD 22-A114F" ~ "JESD22-A114", "IEEE Std 1149.1" ~ "IEEE 1149.1"."""
    parts = re.findall(r"[a-z]+|\d+", re.sub(r"\b(?:std|standard|no)\b\.?", " ", name.lower()))
    if len(parts) > 2 and parts[-1].isalpha() and len(parts[-1]) <= 2:
        parts.pop()
    return "-".join(parts).replace("jedec-", "jesd-")


def choose(found: list, own, allowed: set[int]) -> Optional[int]:
    """The one document to open, or None: not loaded, outside the question's scope, or several could be meant."""
    pool = [d for d in found if d.id in allowed]
    pool = [d for d in pool if d.doc_type == "base"] or pool
    if len(pool) > 1:
        pool = [d for d in pool if d.version and d.version == own.version]
    return pool[0].id if len(pool) == 1 else None
