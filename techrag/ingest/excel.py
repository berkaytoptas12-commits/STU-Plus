"""Excel workbooks as sources: pin lists, requirement lists, timing budgets.

Every visible sheet becomes a section with the sheet's name (and its number as the page). The filled areas of a sheet are read
as tables the way they are looked at: values as Excel shows them ("13.75 ns", "5 %", dates), a merged cell's text in every row
and column it covers, lines above a table as its title. Each table - long ones in parts - carries its place in the workbook
("Pinler!A2:F26"), so that an answer names the sheet and the rows it comes from.

Formulas are read with the result Excel stored; nothing is calculated here. What cannot be taken over is said in the warnings.
"""

from __future__ import annotations

import datetime as dt
import re
import zipfile
from pathlib import Path
from typing import Any

SUFFIXES = (".xlsx", ".xlsm")
MAX_ROWS, MAX_COLUMNS = 20_000, 60       # of a workbook, of a sheet: beyond that it is a data dump, not a document
ROWS_A_PART = 25
_LITERAL = re.compile(r'"([^"]*)"|\\(.)')


def _shown(value: Any, fmt: str) -> str:
    """A cell's value as Excel shows it: percent, a unit of the number format, no binary noise (0.1 + 0.2)."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, dt.datetime):
        return value.date().isoformat() if value.time() == dt.time() else value.isoformat(sep=" ", timespec="minutes")
    if isinstance(value, (dt.date, dt.time)):
        return value.isoformat()
    if isinstance(value, (int, float)):
        fmt = (fmt or "General").split(";")[0]
        plain = _LITERAL.sub("", fmt)
        if "%" in plain:
            return f"{value * 100:.12g} %"
        text = f"{value:.12g}" if abs(value) < 1e15 else f"{value:.6g}"
        after = fmt[max(fmt.rfind("0"), fmt.rfind("#")) + 1:]           # 0.00" ns"
        unit = "".join(a or b for a, b in _LITERAL.findall(after)).strip()
        return f"{text} {unit}" if unit else text
    return " ".join(str(value).split()).replace("|", "¦")


def _areas(rows: list[list[str]]) -> list[tuple[int, int, int, int]]:
    """The filled areas of a sheet (first row, last row, first column, last column), apart from each other by an empty row or
    column."""
    filled = [i for i, r in enumerate(rows) if any(r)]
    out = []
    start = prev = None
    for i in [*filled, None]:
        if start is not None and (i is None or i > prev + 1):
            block = rows[start:prev + 1]
            used = [c for c in range(len(block[0])) if any(r[c] for r in block)]
            left = last = None
            for c in [*used, None]:
                if left is not None and (c is None or c > last + 1):
                    own = [i for i, r in enumerate(block, start) if any(r[left:last + 1])]      # its neighbour may be longer
                    out.append((own[0], own[-1], left, last))
                    left = None
                if c is not None:
                    left = c if left is None else left
                    last = c
            start = None
        if i is not None:
            start = i if start is None else start
            prev = i
    return out


def _table(cells: list[list[str]]) -> tuple[list[str], list[list[str]], int]:
    """(lines above, the table from its heading on, rows before it). The heading is the first row with two filled cells."""
    for i, r in enumerate(cells):
        if sum(1 for c in r if c) >= 2 or len(cells[0]) == 1:
            return [next(c for c in x if c) for x in cells[:i] if any(x)], cells[i:], i
    return [next(c for c in x if c) for x in cells if any(x)], [], len(cells)


def _markdown(rows: list[list[str]]) -> str:
    return "\n".join(["| " + " | ".join(rows[0]) + " |", "|" + "---|" * len(rows[0])] + ["| " + " | ".join(r) + " |" for r in rows[1:]])


def _sheet_rows(ws, left: int) -> tuple[list[list[str]], int, list[tuple[str, str]]]:
    """The sheet's cells as shown (merged ones filled in), the errors in it, and its notes."""
    height, width = min(ws.max_row or 0, left), min(ws.max_column or 0, MAX_COLUMNS)
    rows, errors, notes = [], 0, []
    hidden = {i for i, d in ws.column_dimensions.items() if d.hidden}
    for r in ws.iter_rows(min_row=1, max_row=height, max_col=width):
        line = []
        gone = ws.row_dimensions[r[0].row].hidden if r else False
        for c in r:
            if getattr(c, "comment", None) is not None and c.comment.text.strip():
                notes.append((c.coordinate, " ".join(c.comment.text.split())))
            if c.data_type == "e":
                errors += 1
                line.append("")
            else:
                # (the covered cells of a merged one have no letter and no value of their own)
                letter = getattr(c, "column_letter", None)
                line.append("" if letter is None or gone or letter in hidden else _shown(c.value, c.number_format))
        rows.append(line)
    for area in ws.merged_cells.ranges:
        if area.min_row > height or area.min_col > width:
            continue
        text = rows[area.min_row - 1][area.min_col - 1]
        for i in range(area.min_row, min(area.max_row, height) + 1):
            for j in range(area.min_col, min(area.max_col, width) + 1):
                rows[i - 1][j - 1] = text
    return rows, errors, notes


def read(path: Path) -> tuple[list[tuple[int, str, str]], list[tuple[int, str, int]], int, list[str]]:
    """(blocks as (sheet number, kind, text), outline, number of sheets, warnings)."""
    import openpyxl
    from openpyxl.utils import get_column_letter

    from techrag.ingest.quality import PasswordProtected

    with open(path, "rb") as fh:
        if fh.read(8) == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":        # an encrypted workbook is wrapped into the old file format
            raise PasswordProtected("the workbook is protected by a password (or an old .xls file under another name)")
    try:
        book = openpyxl.load_workbook(str(path), data_only=True)
    except (zipfile.BadZipFile, KeyError) as exc:
        raise ValueError(f"not a readable workbook: {exc}") from exc
    blocks: list[tuple[int, str, str]] = []
    outline: list[tuple[int, str, int]] = []
    warnings: list[str] = []
    left, errors = MAX_ROWS, 0
    hidden = [ws.title for ws in book.worksheets if ws.sheet_state != "visible"]
    try:
        for n, ws in enumerate(book.worksheets, 1):
            if ws.sheet_state != "visible" or left <= 0:
                continue
            if (ws.max_column or 0) > MAX_COLUMNS:
                warnings.append(f"sheet '{ws.title}': only the first {MAX_COLUMNS} of {ws.max_column} columns are read")
            if (ws.max_row or 0) > left:
                warnings.append(f"sheet '{ws.title}': only its first {left} rows are read ({MAX_ROWS} rows of a workbook at most)")
            rows, bad, notes = _sheet_rows(ws, left)
            left -= len(rows)
            errors += bad
            if not any(any(r) for r in rows):
                continue
            outline.append((1, ws.title, n))
            blocks.append((n, "text", f"# {ws.title}"))
            line, line_row = "", 0                          # a line standing apart above a table is its title, too
            for top, bottom, first, last in _areas(rows):
                above, table, skipped = _table([r[first:last + 1] for r in rows[top:bottom + 1]])
                blocks += [(n, "text", x) for x in dict.fromkeys(above)]
                if len(table) < 2 or len(table[0]) < 2:
                    said = [" ".join(c for c in r if c) for r in table if any(r)]
                    blocks += [(n, "text", x) for x in said]
                    line, line_row = (said or above or [""])[-1][:150], bottom
                    continue
                at = top + skipped + 1                      # the heading's row in Excel's counting
                title = above[-1] if above else line if line and top - line_row <= 3 else ""
                title = f"{title} - " if title else ""
                for i in range(1, len(table), ROWS_A_PART):
                    part = table[i:i + ROWS_A_PART]
                    place = f"{ws.title}!{get_column_letter(first + 1)}{at + i}:{get_column_letter(last + 1)}{at + i + len(part) - 1}"
                    blocks.append((n, "table", f"{title}{place}\n{_markdown([table[0], *part])}"))
            blocks += [(n, "text", f"Note at {ws.title}!{where}: {text}") for where, text in notes]
    finally:
        book.close()
    if hidden:
        warnings.append(f"{len(hidden)} hidden sheet(s) are not read: {', '.join(hidden[:10])}")
    if errors:
        warnings.append(f"{errors} cell(s) hold an error (#REF!, #DIV/0! ...) and are left empty")
    missing = _formulas_without_result(path)
    if missing:
        warnings.append(f"{missing} formula(s) have no stored result; open the workbook in Excel, save it, and rescan")
    return blocks, outline, len(book.worksheets), warnings


def _formulas_without_result(path: Path) -> int:
    """A workbook written by a program, never opened in Excel, holds formulas without their values."""
    n = 0
    try:
        with zipfile.ZipFile(path) as z:
            for name in z.namelist():
                if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", name) and z.getinfo(name).file_size < 60_000_000:
                    n += len(re.findall(rb"<f[ >][^<]*</f>\s*(?:<v\s*/>|<v></v>)?\s*</c>", z.read(name)))
    except (OSError, zipfile.BadZipFile):
        return 0
    return n
