"""What a PDF page needs before its text can be trusted.

A page with words is not always a page with text. Real standards come with

* a scan over which the seller printed a licence line: three words are there, the page itself is a picture ("scan");
* a scan another program read before, its words lying invisibly behind the picture: they are used, but as OCR text
  ("foreign") - and read again when the digits are full of letters ("l2.O us": "scan");
* a font whose character table is missing or shuffled: the page looks right and its text is nonsense ("garbled");
* letters drawn as outlines, without any text ("scan");
* a table pasted as a picture into a page of text (``pictures``).

Only looks; nothing is read or changed here. ``look`` takes some milliseconds a page.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

import numpy as np

LOOK_VERSION = 1        # raised when more is seen: documents indexed before are looked at again (sources.plan_changes)
MARGIN = 0.1            # of the page's height, top and bottom: where licence lines and page stamps stand
_PICTURE_AREA, _PICTURE_DPI, _PICTURES = 0.05, 90, 4       # smaller ones are logos; coarser ones cannot be read
_COMMON = set("the of and to in is for be by or on at as with from this that are not shall when "
              "ve bir bu ile için olan veya gibi olarak daha kadar değil "
              "der die und das ist von mit le la les des et est pour el los las que para".split())
_LETTERS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789çğıöşüÇĞİÖŞÜâîûÂÎÛäÄßéèêëàáíìóòôúùñÉÈÀÁÍÓÚÑåÅøØæÆ")
_SIGNS = set(".,;:!?()[]{}<>/\\|'\"`´’‘“”„«»-–—‐‑_+*=#%&@$€£~^°§©®™•·…≤≥≠≈±×÷√∞∑∫∂∆→←↑↓↔⇒⇔¹²³⁴⁵⁶⁷⁸⁹⁰⁻⁺₀₁₂₃₄₅₆₇₈₉½¼¾µ‰†‡¶■□▪●○◆✓ﬁﬂﬀﬃﬄ\u00a0\u00ad\u200b\u2212")
_MIXED = re.compile(r"(?=.*\d)(?=.*[OolI])[\dOolI][\dOolI.,]*[\dOolI]")
_NUMBER = re.compile(r"[\dOolI.,]*\d[\dOolI.,]*")


@dataclass
class Need:
    kind: str = ""              # "" the text is good | scan | foreign | garbled
    pictures: list[tuple] = field(default_factory=list)     # areas of the page that may hold writing the text does not have

    def __bool__(self) -> bool:
        return bool(self.kind or self.pictures)


def _core(word: str) -> str:
    return word.strip(" .,;:()[]'\"|_“”’")


def common(words: list) -> int:
    """How many everyday words of the languages standards are written in."""
    return sum(_core(str(w[4])).lower() in _COMMON for w in words)


def nonsense(words: list) -> bool:
    """Whether a text layer consists of characters no text has."""
    text = unicodedata.normalize("NFKC", "".join(str(w[4]) for w in words))
    # one sign many times over is a dotted line ("Total ......... 12") whose sign the font has no name for: it says nothing
    text = re.sub(r"\s+", "", re.sub(r"(.)\1{2,}", r"\1", text))
    # (letters from the Cyrillic block on are other scripts, not nonsense; private characters and U+FFFD are)
    odd = sum(ch not in _LETTERS and ch not in _SIGNS and not (0x0370 <= ord(ch) < 0xE000 and ch.isalpha()) for ch in text)
    return len(text) >= 60 and odd > 0.15 * len(text)


def garbled(words: list) -> bool:
    """Whether a text layer looks like nonsense: by its characters, or by many words and not one everyday word among them (a
    page of tables can look like that, too: the caller compares with what is read on the picture before it believes it)."""
    if nonsense(words):
        return True
    plain = [w for w in words if len(re.sub(r"[^A-Za-z]", "", str(w[4]))) >= 3]
    return len(plain) >= 60 and common(words) == 0


def misread(words: list) -> bool:
    """Whether the numbers of another program's OCR are full of letters ("l2.O", "18.O")."""
    numbers = [w for w in (_core(str(w[4])) for w in words) if len(w) > 1 and _NUMBER.fullmatch(w)]
    bad = sum(bool(_MIXED.fullmatch(w)) for w in numbers)
    return bad >= 2 and bad >= 0.05 * len(numbers)


def _hidden(page) -> float:
    """The share of the page's characters that are printed invisibly (the text layer an OCR program leaves)."""
    seen = hidden = 0
    for span in page.get_texttrace():
        n = len(span.get("chars") or ())
        seen += n
        hidden += n if span.get("type") == 3 or span.get("opacity") == 0 else 0
    return hidden / seen if seen else 0.0


def _outlined(page) -> bool:
    """Letters drawn as shapes: many curved paths on a page without words."""
    try:
        drawings = page.get_cdrawings()
    except Exception:
        return False
    return sum(sum(i[0] == "c" for i in d.get("items") or ()) for d in drawings) >= 200


def look(page, repeated: frozenset = frozenset()) -> Need:
    """``repeated``: pictures that stand on many pages (a letterhead): not worth reading."""
    import pymupdf

    words = page.get_text("words")
    infos = page.get_image_info(xrefs=True)
    turn, w, h = page.rotation_matrix, page.rect.width or 1.0, page.rect.height or 1.0
    seen = np.zeros((40, 40), bool)
    rects = []
    for info in infos:
        r = pymupdf.Rect(info["bbox"]) * turn & page.rect
        if r.is_empty:
            continue
        rects.append((r, info))
        seen[int(r.y0 / h * 40):int(np.ceil(r.y1 / h * 40)), int(r.x0 / w * 40):int(np.ceil(r.x1 / w * 40))] = True
    covered = float(seen.mean())
    if len(words) < 3:
        return Need("scan") if covered >= 0.3 or not infos and _outlined(page) else Need()
    if covered >= 0.5:
        if _hidden(page) >= 0.8:
            return Need("scan" if misread(words) or garbled(words) else "foreign")
        at = [pymupdf.Rect(x[:4]) * turn for x in words]
        aside = sum((r.y0 + r.y1) / 2 < MARGIN * h or (r.y0 + r.y1) / 2 > (1 - MARGIN) * h or r.x1 < 0.07 * w or r.x0 > 0.93 * w for r in at)
        if len(words) < 15 or aside >= 0.9 * len(words):
            return Need("scan")
    if garbled(words):
        return Need("garbled")
    pictures = []
    if not page.rotation:
        for r, info in rects:
            dots = info.get("width", 0) / max(r.width / 72, 0.01)
            inside = sum(r.contains(pymupdf.Point((x[0] + x[2]) / 2, (x[1] + x[3]) / 2)) for x in words)
            if r.width >= 140 and r.height >= 50 and r.width * r.height >= _PICTURE_AREA * w * h and dots >= _PICTURE_DPI \
                    and inside < 8 and info.get("xref", 0) not in repeated:
                pictures.append(tuple(round(v, 1) for v in r))
    return Need("", pictures[:_PICTURES])


def look_all(doc) -> dict[int, Need]:
    """The pages of a document that need something (page number -> Need)."""
    on: dict[int, int] = {}
    for page in doc:
        for x in {i[0] for i in page.get_images()}:
            on[x] = on.get(x, 0) + 1
    repeated = frozenset(x for x, n in on.items() if n >= 4)
    out = {}
    for i, page in enumerate(doc):
        try:
            need = look(page, repeated)
        except Exception:       # a damaged page is reported when it is read
            continue
        if need:
            out[i + 1] = need
    return out
