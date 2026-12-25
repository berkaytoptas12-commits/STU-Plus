"""Engineering quantities: parse "400 ns", "0,4 µs", "8.0 GT/s", "±10%", "1.14 - 1.26 V" and normalise
them to SI so the verifier can tell that "0.4 µs" in an answer equals "400 ns" in a source."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Optional

PREFIX = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "m": 1e-3, "": 1.0,
          "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9, "T": 1e12}

# unit spelling -> (canonical base, factor to base). Prefixable units are marked True.
BASES: dict[str, tuple[str, float, bool]] = {
    "s": ("s", 1.0, True), "sec": ("s", 1.0, True), "secs": ("s", 1.0, True),       # msec, usec, nsec
    "Hz": ("Hz", 1.0, True),
    "V": ("V", 1.0, True), "A": ("A", 1.0, True), "W": ("W", 1.0, True),
    "Ω": ("ohm", 1.0, True), "ohm": ("ohm", 1.0, True), "ohms": ("ohm", 1.0, True), "Ohm": ("ohm", 1.0, True),
    "Ohms": ("ohm", 1.0, True),
    "F": ("F", 1.0, True), "H": ("H", 1.0, True),
    "bps": ("bit/s", 1.0, True), "b/s": ("bit/s", 1.0, True), "bit/s": ("bit/s", 1.0, True),
    "bits/s": ("bit/s", 1.0, True), "B/s": ("byte/s", 1.0, True), "Bps": ("byte/s", 1.0, True),
    "T/s": ("T/s", 1.0, True), "T/sec": ("T/s", 1.0, True), "baud": ("baud", 1.0, True), "Bd": ("baud", 1.0, True),
    "m": ("m", 1.0, True), "inch": ("m", 0.0254, False), "inches": ("m", 0.0254, False), "mil": ("m", 25.4e-6, False),
    "mils": ("m", 25.4e-6, False), "ft": ("m", 0.3048, False), "feet": ("m", 0.3048, False),
    "inç": ("m", 0.0254, False),
    "dB": ("dB", 1.0, False), "dBm": ("dBm", 1.0, False), "%": ("%", 1.0, False),
    "percent": ("%", 1.0, False), "per cent": ("%", 1.0, False),
    # the degree sign is often another character in a PDF (see normalize_signs) or a lost superscript o
    "°C": ("degC", 1.0, False), "° C": ("degC", 1.0, False), "℃": ("degC", 1.0, False), "oC": ("degC", 1.0, False),
    "degC": ("degC", 1.0, False), "deg C": ("degC", 1.0, False), "degrees C": ("degC", 1.0, False),
    "degrees Celsius": ("degC", 1.0, False), "ppm": ("ppm", 1.0, False),
    "UI": ("UI", 1.0, False), "bit": ("bit", 1.0, True), "bits": ("bit", 1.0, True),
    "byte": ("byte", 1.0, True), "bytes": ("byte", 1.0, True), "B": ("byte", 1.0, True), "bayt": ("byte", 1.0, True),
    "Byte": ("byte", 1.0, True), "Bytes": ("byte", 1.0, True), "Bit": ("bit", 1.0, True), "Bits": ("bit", 1.0, True),
    # a small b is a bit only with its prefix ("16 Gb"); alone it is a letter
    **{f"{p}b": ("bit", PREFIX[p], False) for p in "kKMGT"},
    "minute": ("s", 60.0, False), "minutes": ("s", 60.0, False), "dakika": ("s", 60.0, False),
    "hour": ("s", 3600.0, False), "hours": ("s", 3600.0, False), "hr": ("s", 3600.0, False), "hrs": ("s", 3600.0, False),
    "saat": ("s", 3600.0, False), "day": ("s", 86400.0, False), "days": ("s", 86400.0, False), "gün": ("s", 86400.0, False),
    "cm": ("m", 0.01, False), "yard": ("m", 0.9144, False), "yards": ("m", 0.9144, False),
    # pressure, mass, acceleration, torque: environmental requirements (MIL-STD-810, DO-160) are full of them
    "Pa": ("Pa", 1.0, True), "hPa": ("Pa", 100.0, False), "bar": ("Pa", 1e5, True), "bars": ("Pa", 1e5, False), "atm": ("Pa", 101325.0, False),
    "psi": ("Pa", 6894.757293, False), "psia": ("Pa", 6894.757293, False), "psig": ("Pa", 6894.757293, False),
    "kg": ("kg", 1.0, False), "mg": ("kg", 1e-6, False), "gram": ("kg", 1e-3, False), "grams": ("kg", 1e-3, False),
    "kilogram": ("kg", 1.0, False), "kilograms": ("kg", 1.0, False), "lb": ("kg", 0.45359237, False), "lbs": ("kg", 0.45359237, False),
    "pound": ("kg", 0.45359237, False), "pounds": ("kg", 0.45359237, False),
    "g": ("g", 1.0, False),         # shock and vibration ("20 g"); a mass is written in kg, mg or "grams". (G is a density: "8G")
    "Nm": ("Nm", 1.0, False), "N·m": ("Nm", 1.0, False), "N-m": ("Nm", 1.0, False), "rpm": ("rpm", 1.0, False),
    "°F": ("degF", 1.0, False), "° F": ("degF", 1.0, False), "℉": ("degF", 1.0, False), "degF": ("degF", 1.0, False),
    "deg F": ("degF", 1.0, False), "degrees F": ("degF", 1.0, False), "degrees Fahrenheit": ("degF", 1.0, False),
    "kelvin": ("K", 1.0, False), "ppb": ("ppb", 1.0, False),
    "dBi": ("dBi", 1.0, False), "dBc": ("dBc", 1.0, False), "dBV": ("dBV", 1.0, False), "dBµV": ("dBµV", 1.0, False), "dBuV": ("dBµV", 1.0, False),
    "J": ("J", 1.0, True), "eV": ("eV", 1.0, True), "VA": ("VA", 1.0, True), "Wh": ("Wh", 1.0, True), "Ah": ("Ah", 1.0, True),
    "mT": ("T", 1e-3, False), "lux": ("lux", 1.0, False), "krad": ("rad", 1e3, False), "Mrad": ("rad", 1e6, False),
}


def _spelled_out() -> dict[str, tuple[str, float, bool]]:
    """Units written as words, as standards do in running text ("5 volts", "20 nanoseconds") and a Turkish answer
    may ("5 saniye")."""
    out = {}
    for words, prefixes, plural in (
            ({"second": "s", "volt": "V", "amp": "A", "ampere": "A", "hertz": "Hz", "farad": "F", "ohm": "ohm", "watt": "W",
              "meter": "m", "metre": "m", "henry": "H"},
             {"": 1.0, "milli": 1e-3, "micro": 1e-6, "nano": 1e-9, "pico": 1e-12, "kilo": 1e3, "mega": 1e6, "giga": 1e9}, "s"),
            ({"saniye": "s", "volt": "V", "amper": "A", "metre": "m", "ohm": "ohm", "farad": "F", "watt": "W"},
             {"": 1.0, "mili": 1e-3, "mikro": 1e-6, "nano": 1e-9, "piko": 1e-12, "kilo": 1e3, "mega": 1e6}, "")):
        for word, base in words.items():
            for prefix, factor in prefixes.items():
                for w in {prefix + word, prefix + word + plural}:
                    for spelling in (w, w[0].upper() + w[1:]):
                        out.setdefault(spelling, (base, factor, False))
    return out


BASES.update({k: v for k, v in _spelled_out().items() if k not in BASES})
# "in" is a word of every sentence: an inch only below a fraction line ("0.5 dB/in").
_PER = {"in": ("m", 0.0254)}

_units_sorted = sorted(BASES, key=len, reverse=True)
_prefixable = [u for u in _units_sorted if BASES[u][2]]
_fixed = [u for u in _units_sorted if not BASES[u][2]]
_ONE_UNIT = (r"(?:" + "|".join(re.escape(u) for u in _fixed) + r"|(?:[pnuµμmkKMGT])?(?:"
             + "|".join(re.escape(u) for u in _prefixable) + r"))")
# A rate is a unit of its own: 1 V/ns is neither 1 V nor 1 V/µs.
UNIT_RE = r"(?:" + _ONE_UNIT + r"(?:/(?:" + _ONE_UNIT + "|" + "|".join(_PER) + r")(?![A-Za-z0-9]))?)"
NUM_RE = r"[-+±]?\d+(?:[.,]\d+)*"
# Voltage/current spellings with a qualifier glued to the unit: 800 mVpp, 5 VDC, 3.3Vaux, 1 Arms. The number and
# its unit are what the verifier compares; whether "peak-to-peak" was kept is the judge's question.
_SUFFIX = r"(?P<suf>pp|p-p|ppd|PP|P-P|dc|DC|ac|AC|rms|RMS|pk|PK|aux)?"
_QTY = re.compile(
    r"(?<![\w.,])(?P<a>" + NUM_RE + r")(?:\s*(?:–|-|to|ile|ila|~|\.\.\.?)\s*(?P<b>" + NUM_RE + r"))?"
    r"(?:\s?|-)(?P<u>" + UNIT_RE + r")" + _SUFFIX + r"(?![A-Za-z0-9])"   # "1.2 V", "1.2V", "1.2-V signaling"
)
# Turkish writes the sign first: "%5", "%45-55", "yüzde 5".
_PERCENT_FIRST = re.compile(r"(?:(?<![\d%])%|(?<!\w)[Yy]üzde\s)(?P<a>" + NUM_RE + r")(?:\s?[–-]\s?(?P<b>" + NUM_RE + r"))?(?![\d%]|\s?%)")


@dataclass
class Quantity:
    text: str
    number: str
    unit: str
    base: str
    values: tuple[float, ...]       # SI values; several when the number is ambiguous ("1,200")

    def matches(self, other: "Quantity", rel: float = 1e-6) -> bool:
        if self.base != other.base:
            return False
        return any(_close(a, b, rel) for a in self.values for b in other.values)


def _close(a: float, b: float, rel: float) -> bool:
    return a == b or abs(a - b) <= rel * max(abs(a), abs(b))


def parse_number(s: str) -> list[float]:
    """All plausible readings of a number string: '1,2' -> 1.2 (TR decimal); '1,200' -> 1200 or 1.2."""
    s = normalize_signs(s).replace("±", "").replace("+", "").strip()
    neg = s.startswith("-")
    s = s.lstrip("-")
    out: list[float] = []
    if "," in s and "." in s:
        # 1,234.5 (EN) or 1.234,5 (TR)
        out += [_f(s.replace(",", "")), _f(s.replace(".", "").replace(",", "."))]
    elif "," in s:
        out.append(_f(s.replace(",", ".")) if s.count(",") == 1 else None)
        if re.fullmatch(r"\d{1,3}(,\d{3})+", s):
            out.append(_f(s.replace(",", "")))
    elif s.count(".") > 1:
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
            out.append(_f(s.replace(".", "")))
    else:
        out.append(_f(s))
    vals = [v for v in out if v is not None]
    return [-v for v in vals] if neg else vals


def _f(s: str) -> Optional[float]:
    try:
        return float(s)
    except ValueError:
        return None


def unit_info(unit: str) -> Optional[tuple[str, float]]:
    """('ns') -> ('s', 1e-9)."""
    unit = unit.strip()
    if unit in BASES:
        base, factor, _ = BASES[unit]
        return base, factor
    if len(unit) > 1 and unit[0] in PREFIX and unit[1:] in BASES and BASES[unit[1:]][2]:
        base, factor, _ = BASES[unit[1:]]
        return base, factor * PREFIX[unit[0]]
    top, slash, per = unit.partition("/")
    if slash:
        a, b = unit_info(top), _PER.get(per) or unit_info(per)
        if a and b:
            return f"{a[0]}/{b[0]}", a[1] / b[1]
    return None


_SIGNS = str.maketrans({"\u2212": "-", "\u00ba": "°", "\u02da": "°", "\u2126": "Ω"})


def normalize_signs(text: str) -> str:
    """U+2212 (−), common in PDF text layers, is a minus; so is an en/em dash directly in front of a number that
    does not follow another number ("–40 °C", but "1–5 ns" stays a range). The signs PDFs use for a degree (º, ˚) and
    for ohm (U+2126) become the usual ones. Same length as the input."""
    text = text.translate(_SIGNS)
    return re.sub(r"(?<![\w.,])[–—](?=\d)", "-", text)


# A footnote mark set apart at extraction: "295⁽1⁾" is the value 295 with footnote 1.
_FOOTNOTE_MARK = re.compile(r"⁽[^⁾\s]{1,6}⁾")


def strip_marks(text: str) -> str:
    return _FOOTNOTE_MARK.sub("", text)


_CLOCK_WORD = re.compile(r"\s+(?:çevrim|darbe|vuruş|periyo|sinyal|kenar|frekans|hız)", re.I)


def find_quantities(text: str) -> list[Quantity]:
    out: list[Quantity] = []
    text = strip_marks(normalize_signs(text))
    for m in _QTY.finditer(text):
        info = unit_info(m.group("u"))
        if not info:
            continue
        if m.group("u") == "saat" and _CLOCK_WORD.match(text, m.end()):
            continue                # "2 saat çevrimi": a clock, no hours
        base, factor = info
        if m.group("suf") and base not in ("V", "A"):
            continue
        for key in ("a", "b"):
            num = m.group(key)
            if not num:
                continue
            vals = tuple(v * factor for v in parse_number(num))
            if vals:
                out.append(Quantity(m.group(0), num, m.group("u"), base, vals))
    if "%" in text or "üzde" in text:
        for m in _PERCENT_FIRST.finditer(text):
            for num in filter(None, (m.group("a"), m.group("b"))):
                vals = tuple(parse_number(num))
                if vals:
                    out.append(Quantity(m.group(0), num, "%", "%", vals))
    return out


def short_bit(q: Quantity) -> bool:
    """"16 Gb", the bit in one letter."""
    return q.base == "bit" and q.unit.endswith("b")


_CELL_SPLIT = re.compile(r"[\s|;]+")
_KEYED = re.compile(r"^(?:min|typ|max|nom|minimum|typical|maximum|nominal)[=:]", re.I)
_PLAIN = re.compile(r"^[-+±−–]?\d+(?:[.,]\d+)*$")
_HEAD_UNIT = re.compile(r"[\(\[]\s*(" + UNIT_RE + r")\s*[\)\]]")


def _unit_token(tok: str) -> Optional[str]:
    t = tok.strip(" .,:()[]")
    m = re.fullmatch(r"(" + UNIT_RE + r")" + _SUFFIX, t)
    if not m or unit_info(m.group(1)) is None:
        return None
    if m.group("suf") and unit_info(m.group(1))[0] not in ("V", "A"):
        return None
    return m.group(1)


def _quantity(num: str, unit: str) -> Optional[Quantity]:
    info = unit_info(unit)
    vals = tuple(v * info[1] for v in parse_number(num)) if info else ()
    return Quantity(f"{num} {unit}", num, unit, info[0], vals) if vals else None


def table_quantities(text: str) -> list[Quantity]:
    """Values whose unit is written in its own table cell or column header, as standards print them:
    "VDD | 1.14 | 1.2 | 1.26 | V", "Min Typ Max Unit" rows, one cell per line, "min=1.14 | typ=1.2 ; V",
    "| Min (V) | Max (V) |". Only a run of plain numbers directly followed by a unit cell gets that unit;
    find_quantities() still covers "1.2 V" written together."""
    out: list[Quantity] = []
    text = strip_marks(normalize_signs(text))
    run: list[str] = []
    for tok in _CELL_SPLIT.split(text):
        if not tok:
            continue
        val = _KEYED.sub("", tok)
        if _PLAIN.match(val):
            run.append(val)
            continue
        if run and val.lower() in _EMPTY_VALUES:
            continue            # an empty cell ("-", "n/a") inside the row: "tRFC | 295 | - | ns"
        unit = _unit_token(tok)
        if unit and run:
            out += [q for q in (_quantity(n, unit) for n in run[-8:]) if q]
        run = []
    # markdown tables with the unit in the column header: "| Parameter | Min (V) | Max (V) |"
    cols: dict[int, str] = {}
    for line in text.split("\n"):
        s = line.strip()
        if not s.startswith("|"):
            cols = {}
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        head = {i: m.group(1) for i, c in enumerate(cells) for m in [_HEAD_UNIT.search(c)] if m}
        if head and not any(_PLAIN.match(_KEYED.sub("", c)) for c in cells):
            cols = head
            continue
        for i, unit in cols.items():
            if i < len(cells) and _PLAIN.match(cells[i]):
                q = _quantity(cells[i], unit)
                if q:
                    out.append(q)
    return out


# Units that are meaningful but have no SI conversion (clock cycles); kept as written.
NON_SI_UNITS = {"tck", "nck", "ck", "clk", "clock", "clocks", "cycle", "cycles", "tck(avg)", "tck(abs)"}
_EMPTY_VALUES = {"", "-", "--", "—", "–", "n/a", "na", "none", "x"}
_PLAIN_NUMBER = re.compile(r"^[-+±]?\d+(?:[.,]\d+)*$")
_RANGE = re.compile(r"^[-+±]?\d+(?:[.,]\d+)*\s*(?:-|–|to|~|\.\.\.?)\s*[-+±]?\d+(?:[.,]\d+)*$")


def is_unit_token(text: str) -> bool:
    t = text.strip(" .,;:()[]")
    return bool(t) and (unit_info(t) is not None or t.lower() in NON_SI_UNITS)


def value_kind(value: str) -> str:
    """empty | number | range | expression. 'max(10 ns, 4 tCK)' or '0.5 x VDD' are expressions: they are
    kept verbatim and never reduced to a single number."""
    v = normalize_signs((value or "").strip())
    if v.lower() in _EMPTY_VALUES:
        return "empty"
    if _PLAIN_NUMBER.match(v):
        return "number"
    if _RANGE.match(v):
        return "range"
    return "expression" if re.search(r"\d", v) else "empty"


def number_ambiguous(value: str) -> bool:
    """True when the digits can be read two ways ('1,200' = 1200 or 1.2)."""
    return len({round(x, 12) for x in parse_number(value)}) > 1


def to_si(value: Optional[str], unit: str) -> Optional[float]:
    """SI value of a plain number with a known unit. None for expressions, ranges, ambiguous number formats
    and units without a known SI factor (an unknown unit is never silently treated as SI)."""
    if value is None or value_kind(str(value)) != "number" or number_ambiguous(str(value)):
        return None
    nums = parse_number(str(value))
    if not nums:
        return None
    unit = (unit or "").strip()
    if not unit:
        return nums[0]
    info = unit_info(unit)
    return nums[0] * info[1] if info else None


def base_unit(unit: str) -> str:
    """Canonical base of a known unit ('ns' -> 's'); '' for an unknown unit; clock-cycle units as written."""
    unit = (unit or "").strip()
    info = unit_info(unit)
    if info:
        return info[0]
    return unit if unit.lower() in NON_SI_UNITS else ""


def format_si(value: float, base: str) -> str:
    """Pretty-print an SI value with an engineering prefix: 4e-07 s -> '400 ns'."""
    if base in ("%", "dB", "dBm", "degC", "ppm", "UI") or value == 0 or not math.isfinite(value):
        return f"{value:g} {base}"
    exp = int(math.floor(math.log10(abs(value)) / 3) * 3)
    exp = max(-12, min(12, exp))
    prefix = {-12: "p", -9: "n", -6: "µ", -3: "m", 0: "", 3: "k", 6: "M", 9: "G", 12: "T"}[exp]
    return f"{value / 10 ** exp:.6g} {prefix}{base}"
