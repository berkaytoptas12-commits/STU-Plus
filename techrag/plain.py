"""The ways a model writes a value, read as one.

A chat model asked for plain text still writes "$350\\,\\mathrm{ns}$", "**350** ns" or "350 nanosaniyedir". The screen would show
the formula's source, and the check of numbers and units would see a number without its unit - so a wrong unit passed it.

* ``readable`` turns formulas and HTML marks of an answer into ordinary characters ("350 ns", "tRFC", "≤"). The answer is
  shown, checked and saved in that form.
* ``checkable`` is what the check of values reads: also without emphasis, with Turkish endings taken off unit words, with
  numbers before a unit in figures ("üç yüz elli nanosaniye") and with powers of ten and hexadecimal numbers in one spelling. It is applied to the source as well where the spelling may differ.
"""

from __future__ import annotations

import re

from techrag.units import is_unit_token

_COMMANDS = {
    "mu": "µ", "Omega": "Ω", "omega": "ω", "Delta": "Δ", "delta": "δ", "alpha": "α", "beta": "β", "gamma": "γ", "theta": "θ",
    "lambda": "λ", "pi": "π", "tau": "τ", "sigma": "σ", "phi": "φ", "rho": "ρ", "eta": "η", "epsilon": "ε", "varepsilon": "ε",
    "pm": "±", "mp": "∓", "times": "×", "cdot": "·", "div": "÷", "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥", "neq": "≠",
    "ne": "≠", "approx": "≈", "sim": "~", "infty": "∞", "circ": "°", "degree": "°", "rightarrow": "→", "to": "→", "Rightarrow": "⇒",
    "leftarrow": "←", "ldots": "...", "dots": "...", "min": "min", "max": "max", "log": "log", "ln": "ln", "left": "", "right": "",
    "quad": " ", "qquad": " ", "displaystyle": "", "big": "", "Big": "",
}
_WRAP = r"text|mathrm|mathbf|mathit|mathsf|textbf|textit|textrm|operatorname|mbox|rm"
_WRAPPED = re.compile(rf"\\(?:{_WRAP})\s*\{{([^{{}}]*)\}}")
_FRACTION = re.compile(r"\\d?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}")
_ROOT = re.compile(r"\\sqrt\s*\{([^{}]*)\}")
_SPACE = re.compile(r"\\[,;:! ]|(?<!\\)~")
_COMMAND = re.compile(r"\\([A-Za-z]+)")
_SUB = re.compile(r"_\{([^{}]*)\}|_([A-Za-z0-9])")
_SUP = re.compile(r"\^\{([^{}]*)\}|\^([A-Za-z0-9+\-°])")
_MATH = re.compile(r"\\\((.+?)\\\)|\\\[(.+?)\\\]|\$\$(.+?)\$\$|(?<![\w$])\$(?=\S)([^$\n]{1,300}?)(?<=\S)\$(?![\w$])", re.S)
_LOOSE = re.compile(rf"\\(?:(?:{_WRAP}|d?frac|sqrt)\s*\{{|(?:mu|Omega|pm|times|cdot|leq|geq|le|ge|approx|circ)(?![A-Za-z])|,)")
_CODE = re.compile(r"(```.*?```|`[^`\n]+`)", re.S)
_POWERS = {"2": "²", "3": "³"}


def _power(text: str) -> str:
    text = text.strip()
    return "°" if text in ("°", "\\circ") else _POWERS.get(text) or f"^{text}"


_US, _GAP = "\x01", "\x02"      # a literal underscore; a gap that keeps "\\mu" and "s" from becoming "\\mus"


def _formula(text: str) -> str:
    text = text.replace("\\%", "%").replace("\\_", _US).replace("\\&", "&").replace("\\#", "#").replace("\\$", "$")
    text = re.sub(r"\\mu\s+(?=[A-Za-z\\])", lambda m: "\\mu" + _GAP, text)       # "\\mu s" is one unit
    for _ in range(5):          # nested braces, from the inside out
        new = _WRAPPED.sub(lambda m: _GAP + m.group(1).replace("_", _US) + _GAP, text)
        new = re.sub(r"\^\{([^{}]*)\}", lambda m: _power(m.group(1)), new)
        new = re.sub(r"_\{([^{}]*)\}", lambda m: _GAP + m.group(1), new)
        new = _FRACTION.sub(lambda m: "/".join(p if re.fullmatch(rf"[\w.,µΩ{_GAP}]+", p.strip()) else f"({p.strip()})" for p in m.groups()), new)
        new = _ROOT.sub(r"√(\1)", new)
        if new == text:
            break
        text = new
    text = _SPACE.sub(" ", text)
    text = _COMMAND.sub(lambda m: _COMMANDS.get(m.group(1), m.group(1)), text)
    text = _SUP.sub(lambda m: _power(m.group(1) or m.group(2)), text)
    text = _SUB.sub(lambda m: m.group(1) or m.group(2), text)
    text = text.replace("{", "").replace("}", "").replace("\\", "").replace(_GAP, "").replace(_US, "_")
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def _marks(text: str) -> str:
    """Sub- and superscripts written without $...$: "V_{DD}", "10^{-12}"; an escaped underscore ("R\\_ON"); "I$^2$C"."""
    text = re.sub(r"\$\^\{?(\d{1,2})\}?\$", lambda m: _power(m.group(1)), text)
    text = re.sub(r"(?<=[A-Za-z])_\{([A-Za-z0-9 ,/()+-]{1,20})\}", r"\1", text)
    text = re.sub(r"(?<=[\w)])\^\{([-+−]?\w{1,6})\}", lambda m: _power(m.group(1)), text)
    return re.sub(r"(?<=\w)\\_(?=\w)", "_", text)


def _loose(text: str) -> str:
    """Formula commands written without $...$: only the known ones, nothing else of the line is touched."""
    text = re.sub(r"\s*\^\s*\{?\\circ\}?\s*", "°", text)
    text = re.sub(r"\\mu\s*(?=\\)", "µ", text)
    text = _WRAPPED.sub(r"\1", text)
    text = _FRACTION.sub(r"\1/\2", text)
    text = _ROOT.sub(r"√(\1)", text)
    text = re.sub(r"\\,", " ", text)
    return re.sub(r"\\(mu|Omega|pm|times|cdot|leq|geq|le|ge|approx|circ)(?![A-Za-z])\s?", lambda m: _COMMANDS[m.group(1)], text)


def _html(text: str) -> str:
    text = re.sub(r"&nbsp;|\u00a0|\u202f|\u2009", " ", text)
    text = re.sub(r"\s*<br\s*/?>\s*", "; ", text)
    text = re.sub(r"<sup>\s*([^<]{1,20}?)\s*</sup>", lambda m: _power(m.group(1)), text)
    text = re.sub(r"<sub>\s*([^<]{1,30}?)\s*</sub>", r"\1", text)
    return re.sub(r"&(lt|gt|amp|deg|plusmn|le|ge|micro|ohm|times);",
                  lambda m: {"lt": "<", "gt": ">", "amp": "&", "deg": "°", "plusmn": "±", "le": "≤", "ge": "≥", "micro": "µ", "ohm": "Ω",
                             "times": "×"}[m.group(1)], text)


def _readable(text: str) -> str:
    if "$" in text or "\\(" in text or "\\[" in text:
        text = _MATH.sub(lambda m: _formula(next(g for g in m.groups() if g is not None)), text)
    if "{" in text or "\\_" in text or "$^" in text:
        text = _marks(text)
    if "\\" in text and _LOOSE.search(text):
        text = _loose(text)
    return _html(text) if "<" in text or "&" in text or "\u00a0" in text or "\u202f" in text or "\u2009" in text else text


def readable(text: str) -> str:
    """An answer with its formulas as ordinary characters; code stays as written."""
    if not text or not re.search(r"[$\\<&{\u00a0\u202f\u2009]", text):
        return text
    return "".join(p if p.startswith("`") else _readable(p) for p in _CODE.split(text))


_TR_UNIT = re.compile(
    r"(?<![A-Za-zçğıöşüÇĞİÖŞÜ])((?:mili|mikro|nano|piko|kilo|mega|giga)?(?:saniye|volt|amper|metre|ohm|farad|watt|hertz|dakika|saat|gün|bar|gram|paskal|kelvin|inç))"
    r"(?:l[iıuü]k)?(?:l[ea]r)?(?:[iıuü]?n[iıuü]n|[iıuü]|[ys][iıuü]|[dt][ea]n?|y?[ea]|n[ea]|y?l[ea])?(?:[dt][iıuü]r)?(?![A-Za-zçğıöşüÇĞİÖŞÜ])", re.I)
_BRACKET_UNIT = re.compile(r"(?<=\d)\s*[(\[]\s*([^()\[\]\s]{1,8})\s*[)\]]")
_SUPERSCRIPT = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "0123456789-+")
_TEN = re.compile(r"(?:(?<![\w.,])1(?:[.,]0+)?\s*[×x*·]\s*)?(?<![\w.,])10\s*\^\s*\{?([-+−–]?\d+)\}?")
_SCIENTIFIC = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)[eE]([-+−]?\d{1,3})(?!\w)")
_HEX = re.compile(r"(?<![\w.])(?=[0-9A-F]*[0-9]|[A-F]{2})([0-9A-F]{1,8})h(?!\w)")


# "saat" is an hour and a clock: "2 saat çevrimi" are no hours
_CLOCK = re.compile(r"\bsaat(?=\s+(?:çevrim|darbe|vuruş|periyo|sinyal|kenar|frekans|hız))", re.I)
_SIGN = re.compile(r"(?<!\w)(?:(eksi|minus|negatif|negative)|artı|plus)\s+(?=\d)", re.I)


def _exponent(text: str) -> str:
    return str(int(text.replace("−", "-").replace("–", "-")))


# ------------------------------------------------------------------------------------ numbers written in words
_ONES = {w: n for words in ("bir iki üç dört beş altı yedi sekiz dokuz", "one two three four five six seven eight nine ten eleven twelve "
                            "thirteen fourteen fifteen sixteen seventeen eighteen nineteen") for n, w in enumerate(words.split(), 1)}
_TENS = {w: 10 * n for words, first in (("on yirmi otuz kırk elli altmış yetmiş seksen doksan", 1),
                                        ("twenty thirty forty fifty sixty seventy eighty ninety", 2)) for n, w in enumerate(words.split(), first)}
_SCALES = {"yüz": 100, "hundred": 100, "bin": 1000, "thousand": 1000, "milyon": 10**6, "million": 10**6}
_ZERO = {"sıfır": 0, "zero": 0}
_WORD = "|".join(sorted({*_ONES, *_TENS, *_SCALES, *_ZERO}, key=len, reverse=True))
_WORDS = re.compile(rf"(?<!\w)(?P<percent>yüzde\s+)?(?P<n>(?:{_WORD})+(?:(?:\s+(?:and\s+)?|-)(?:{_WORD})+)*(?:\s+(?:virgül|nokta|point)(?:(?:\s+|-)(?:{_WORD})+)+)?"
                    r"(?P<half>\s+buçuk)?)(?=\s+(?P<unit>[^\s.,;:()|]+)|\W|$)", re.I)


def _in_words(text: str) -> int:
    total = part = 0
    for w in re.findall(_WORD, text):
        if w in _SCALES and _SCALES[w] > 100:
            total, part = total + (part or 1) * _SCALES[w], 0
        elif w in _SCALES:
            part = (part or 1) * 100
        else:
            part += _ONES.get(w) or _TENS.get(w) or 0
    return total + part


def _number_words(text: str) -> str:
    """"üç yüz elli nanosaniye", "one point two volts", "yüzde beş" with their numbers in figures. Only before a unit: "iki" of
    "iki aygıt" and the "on" and "bin" of an English sentence stay words."""
    def figures(m: re.Match) -> str:
        words = m.group("n").replace("İ", "i").lower()
        unit = m.group("unit") or ""
        spelled = bool(re.fullmatch(_TR_UNIT, unit)) or len(unit) > 3 and is_unit_token(unit)
        lone = len(re.findall(_WORD, words)) == 1 and not m.group("half")
        if not m.group("percent") and (not (spelled or is_unit_token(unit)) or lone and (
                words in ("bir", "one") or not spelled and (words in ("on", "bin") or len(unit) == 1 and unit not in "VΩ"))):
            return m.group(0)       # ("the two A sides" are no amperes)
        whole, _, rest = re.sub(r"\s+buçuk$", "", words).partition(next((w for w in (" virgül", " nokta", " point") if w in words), "\0"))
        number = str(_in_words(whole))
        if rest:                    # "virgül on dört" is 14, "point one four" is 1 4
            parts = re.findall(_WORD, rest)
            number += "." + ("".join(str(_in_words(w)) for w in parts) if "point" in words else
                             "0" * sum(w in _ZERO for w in parts) + (str(_in_words(rest)) if any(w not in _ZERO for w in parts) else ""))
        elif m.group("half"):
            number += ".5"
        return ("%" if m.group("percent") else "") + number
    return _WORDS.sub(figures, text)


def checkable(text: str) -> str:
    """The text the values are looked for in: one spelling for what means the same."""
    text = readable(text)
    text = re.sub(r"(?<=\d)[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+", lambda m: "^" + m.group(0).translate(_SUPERSCRIPT), text)
    text = re.sub(r"\*\*|__(?=\d)|(?<=\d)__|`", "", text)
    text = re.sub(r"(?<![\w*])\*([^*\s][^*\n]*?)\*(?!\w)", r"\1", text)
    text = _SCIENTIFIC.sub(lambda m: f"10^{_exponent(m.group(2))}" if re.fullmatch(r"1(?:[.,]0+)?", m.group(1))
                           else f"{m.group(1)} × 10^{_exponent(m.group(2))}", text)
    text = _TEN.sub(lambda m: f"10^{_exponent(m.group(1))}", text)
    text = _HEX.sub(lambda m: f"0x{m.group(1)}", text)
    # "350 (us)"; one letter in brackets is a mark as often as a unit ("Tablo 3 (A)")
    text = _BRACKET_UNIT.sub(lambda m: f" {m.group(1)}" if (len(m.group(1)) > 1 or m.group(1) in "Ω%") and is_unit_token(m.group(1))
                             else m.group(0), text)
    text = _number_words(_TR_UNIT.sub(r"\1", _CLOCK.sub("clock", text)))
    return _SIGN.sub(lambda m: "-" if m.group(1) else "+", text)        # "eksi 40 °C"
