"""Where a statement and the place it cites differ in a word that turns the meaning: "not", "at most" for "at least", "shall" for
"should", an "unless" left out, another standard.

The automatic check compares numbers, units and names; such words it cannot judge, since the statement is mostly Turkish and the
standard English. The judge model can, but overlooks them easily. It is told where to look - never what to decide: a hint is no
verdict, and nothing is shown to the user because of one.
"""

from __future__ import annotations

import re
from typing import Callable, Sequence

from techrag.verify import split_sentences

# "Not more than", "geçemez": limits, not negations. They count as max/min below.
_LIMITS = [
    ("max", re.compile(r"\b(?:shall|must|may|can|should|does|do|will)?\s*(?:not|never)\s+(?:be\s+)?(?:exceed|(?:more|greater|higher|longer|later|larger)\s+than|above)\w*|"
                       r"\bno\s+(?:more|greater|higher|longer|later|larger)\s+than\b|\b(?:cannot)\s+exceed\b|\bat\s+most\b|\bup\s+to\b|"
                       r"\b(?:aş|geç)(?:a|e)?(?:maz|mez|mamalı|memeli)\w*", re.I)),
    ("min", re.compile(r"\b(?:shall|must|may|can|should)?\s*not\s+(?:be\s+)?(?:less|lower|smaller|shorter|earlier|fewer)\s+than\b|\bno\s+(?:less|lower|smaller|shorter|fewer)\s+than\b|"
                       r"\bat\s+least\b|\baltına\s+(?:düşmemeli|inmemeli|düşemez|inemez)\w*|\b\w+(?:den|dan|ten|tan)\s+az\s+ol(?:amaz|mamalı)\w*", re.I)),
    ("min", re.compile(r"\b(?:min(?:imum)?|en az|asgari|en düşük|en küçük|alt sınır)\b", re.I)),
    ("max", re.compile(r"\b(?:max(?:imum)?|maks(?:imum)?|en fazla|en çok|azami|en yüksek|en büyük|üst sınır)\b", re.I)),
    ("typ", re.compile(r"\b(?:typ(?:ical(?:ly)?)?|nom(?:inal)?|tipik)\b", re.I))]
_NEGATED = re.compile(r"\b(?:not|never|cannot|prohibited|forbidden|neither|nor)\b|n['’]t\b|\bno\s+(?!\d)|\b(?:değil\w*|yasak\w*|hiçbir|yok(?:tur)?)\b|"
                      r"\b\w{2,}(?:maz|mez|mamalı|memeli|mıyor|miyor|muyor|müyor|mamıştır|memiştir)(?:lar|ler)?(?:d[ıiuü]r)?\b", re.I)
_BOUND = re.compile(r"\b(?:shall|must|mandatory|required)\b|\bzorunlu\w*|\bşart(?:tır)?\b|\b(?!temeli|ameli|emeli)\w{2,}(?:malı|meli)(?:d[ıi]r)?(?:lar|ler)?\b|\bgerek(?:ir|lidir|mektedir)\b", re.I)
_FREE = re.compile(r"\b(?:should|recommended|optional(?:ly)?|may)\b|\bönerilir\b|\btavsiye\b|\bisteğe bağlı\b|\bopsiyonel\w*|\w+(?:abilir|ebilir)(?:ler)?\b", re.I)
_EXCEPT = re.compile(r"\b(?:except|unless|only (?:if|when|for|in)|provided that|other than|with the exception)\b[^.;]*", re.I)
_SAYS_EXCEPT = re.compile(r"\b(?:except|unless|only|provided|other than|if|when|hariç|dışında|yalnızca|yalnız|sadece|ancak|koşul\w*|durum\w*|takdirde|sürece|ise|iken|\w+(?:sa|se|ken))\b", re.I)
_NUMBER = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?")
_NAME = re.compile(r"\b(?:[a-z][A-Z][\w#]*|[A-Z][A-Z0-9_#]+|[A-Za-z]+\d\w*)\b")


def _terms(text: str) -> set[str]:
    return {x.replace(",", ".") for x in _NUMBER.findall(text)} | {x.lower() for x in _NAME.findall(text)}


def _latin(text: str) -> set[str]:
    return {w.lower() for w in re.findall(r"[A-Za-z]{4,}", text)}


def nearest(claim: str, text: str) -> str:
    """The sentence of a source a statement most likely rests on: it shares its numbers and names. "" when none stands out."""
    want, words = _terms(claim), _latin(claim)
    best, place, second = 0.0, "", 0.0
    for s in split_sentences(re.sub(r"\s+", " ", " ".join(x for x in text.split("\n") if not x.lstrip().startswith("|")))):
        score = 2 * len(want & _terms(s)) + 0.5 * len(words & _latin(s))
        if score > best:
            best, place, second = score, s, best
        elif s != place:
            second = max(second, score)
    return place if best >= 2 and best > second and len(place) <= 600 else ""


def _limit(text: str) -> str:
    kinds = {k for k, rx in _LIMITS if rx.search(text)}
    return kinds.pop() if len(kinds) == 1 else ""


def _negated(text: str) -> bool:
    for _, rx in _LIMITS:
        text = rx.sub(" ", text)
    return bool(_NEGATED.search(text))


def hints(claim: str, sources: Sequence, detect: Callable[[str], list[str]] = lambda text: []) -> list[str]:
    """What the judge should look at for a statement. ``sources``: the cited ones (n, kind, entities, evidence()); ``detect``: the
    standards a text names."""
    claim = re.sub(r"\[[\d,\s–-]+\]", " ", claim)
    texts = [s for s in sources if s.kind in ("passage", "page", "table", "parameter")]
    out = []
    named = {x.lower() for x in detect(claim)}
    about = {e.lower() for s in texts for e in s.entities}
    if named and about and not named & about:
        out.append(f"the claim is about {', '.join(sorted(x.upper() for x in named))}, the cited document is {', '.join(sorted(x.upper() for x in about))}: "
                   "does the source state it for the claim's standard?")
    for s in texts:
        place = nearest(claim, s.evidence())
        if not place:
            continue
        found = []
        if _negated(claim) != _negated(place):
            found.append("one of them says NOT, the other does not")
        a, b = _limit(claim), _limit(place)
        if a and b and a != b and set(_NUMBER.findall(claim)) & set(_NUMBER.findall(place)):
            found.append(f"the claim gives a {a}imum, the source a {b}imum".replace("typimum", "typical value"))
        elif _BOUND.search(claim) and not _BOUND.search(place) and _FREE.search(place):
            found.append("the claim makes it a requirement, the source a recommendation or an option")
        elif not _BOUND.search(claim) and _FREE.search(claim) and _BOUND.search(place) and not _FREE.search(place):
            found.append("the source makes it a requirement, the claim a recommendation or an option")
        if (m := _EXCEPT.search(place)) and not _SAYS_EXCEPT.search(claim):
            found.append(f"the source adds a condition the claim leaves out (\"{m.group(0).strip()[:120]}\")")
        out += [f"[{s.n}] \"{place[:300]}\" - {x}" for x in found]
    return out[:4]
