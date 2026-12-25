"""Lists of techrag.facts as Excel workbooks: the compliance matrix of a standard, and the differences of two documents."""

from __future__ import annotations

import io
from datetime import datetime
from typing import Any, Iterable, Sequence

from techrag import __version__
from techrag.config import APP_TITLE

TEXT = {
    "tr": {"req": "Gereksinimler", "about": "Bilgi", "values": "Değerler", "heads": "Başlıklar", "no": "No", "para": "Madde", "title": "Başlık", "page": "Sayfa",
           "kind": "Tür", "text": "Gereksinim", "state": "Uygunluk", "proof": "Kanıt / açıklama", "who": "Sorumlu", "must": "Zorunlu", "never": "Yasak", "should": "Öneri",
           "states": ["Uygun", "Kısmen", "Uygun değil", "Uygulanmaz"], "change": "Değişiklik", "changed": "Değişti", "added": "Eklendi", "removed": "Çıkarıldı",
           "name": "Parametre", "column": "Sütun", "old": "Eski", "new": "Yeni", "old_page": "Eski sayfa", "new_page": "Yeni sayfa", "table": "Tablo", "doc": "Belge",
           "old_doc": "Eski belge", "new_doc": "Yeni belge", "made": "Oluşturan", "date": "Tarih", "note": "Not",
           "req_note": "Belgedeki \"shall\", \"must\", \"should\" ve benzeri cümleler, model kullanılmadan, olduğu gibi alındı. Resim içindeki ya da alışılmadık "
                       "biçimde yazılmış gereksinimler eksik kalabilir; listeyi belgeyle karşılaştırın.",
           "cmp_note": "Tablo değerleri ve gereksinim cümleleri model kullanılmadan karşılaştırıldı. Çizgisiz ya da resim tablolar ve yeniden düzenlenmiş "
                       "tablolar eksik ya da \"eklendi/çıkarıldı\" görünebilir; kullanmadan önce sayfadan kontrol edin."},
    "en": {"req": "Requirements", "about": "About", "values": "Values", "heads": "Headings", "no": "No.", "para": "Paragraph", "title": "Heading", "page": "Page",
           "kind": "Kind", "text": "Requirement", "state": "Compliance", "proof": "Evidence / remark", "who": "Responsible", "must": "Mandatory", "never": "Forbidden",
           "should": "Recommended", "states": ["Compliant", "Partly", "Not compliant", "Not applicable"], "change": "Change", "changed": "Changed", "added": "Added",
           "removed": "Removed", "name": "Parameter", "column": "Column", "old": "Old", "new": "New", "old_page": "Old page", "new_page": "New page", "table": "Table",
           "doc": "Document", "old_doc": "Old document", "new_doc": "New document", "made": "Made with", "date": "Date", "note": "Note",
           "req_note": "The sentences with \"shall\", \"must\", \"should\" and the like, taken over word by word without a model. Requirements inside pictures or in an "
                       "unusual form can be missing; compare the list with the document.",
           "cmp_note": "Table values and requirement sentences were compared without a model. Tables without lines, pictures of tables and rearranged tables can be "
                       "missing or show as added/removed; check on the page before use."}}


def _put(ws, row: int, values: Sequence[Any]) -> None:
    for i, v in enumerate(values, 1):
        cell = ws.cell(row=row, column=i)
        cell.value = v
        if isinstance(v, str):
            cell.data_type = "s"            # a document's text is text, also when it begins with "="


def _sheet(book, title: str, head: Sequence[str], widths: Sequence[int], lines: Iterable[Sequence[Any]]):
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    ws = book.create_sheet(title)
    _put(ws, 1, head)
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
        ws.cell(row=1, column=i).font, ws.cell(row=1, column=i).fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3A5F")
    n = 1
    for n, line in enumerate(lines, 2):
        _put(ws, n, line)
        for c in ws[n]:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(head))}{max(n, 1)}"
    return ws


def _about(book, w: dict, lines: Sequence[tuple[str, str]], note: str) -> None:
    from openpyxl.styles import Alignment, Font

    ws = book.create_sheet(w["about"])
    for i, (k, v) in enumerate([*lines, (w["made"], f"{APP_TITLE} {__version__}"), (w["date"], datetime.now().strftime("%d.%m.%Y %H:%M")), (w["note"], note)], 1):
        _put(ws, i, (k, v))
        ws.cell(row=i, column=1).font = Font(bold=True)
        ws.cell(row=i, column=2).alignment = Alignment(wrap_text=True, vertical="top")
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 18, 100


def _bytes(book) -> bytes:
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def matrix(document: str, requirements: Sequence, lang: str) -> bytes:
    """A compliance matrix: a line per requirement, with columns to fill in and a choice of states."""
    import openpyxl
    from openpyxl.worksheet.datavalidation import DataValidation

    w = TEXT.get(lang, TEXT["en"])
    book = openpyxl.Workbook()
    book.remove(book.active)
    ws = _sheet(book, w["req"], [w["no"], w["para"], w["title"], w["page"], w["kind"], w["text"], w["state"], w["proof"], w["who"]],
                [7, 12, 26, 8, 12, 80, 16, 40, 16],
                [(i, r.number, r.title, r.page, w[r.kind], r.text, "", "", "") for i, r in enumerate(requirements, 1)])
    choice = DataValidation(type="list", formula1='"' + ",".join(w["states"]) + '"', allow_blank=True)
    ws.add_data_validation(choice)
    choice.add(f"G2:G{max(2, len(requirements) + 1)}")
    _about(book, w, [(w["doc"], document)], w["req_note"])
    return _bytes(book)


def differences(old: str, new: str, d: dict, lang: str) -> bytes:
    """The result of techrag.facts.compare: a sheet each for values, requirements and headings."""
    import openpyxl

    w = TEXT.get(lang, TEXT["en"])
    book = openpyxl.Workbook()
    book.remove(book.active)
    v, r, h = d["values"], d["requirements"], d["sections"]
    _sheet(book, w["values"], [w["change"], w["name"], w["column"], w["old"], w["new"], w["old_page"], w["new_page"], w["table"]], [12, 44, 18, 20, 20, 11, 11, 50],
           [(w["changed"], x["new"]["label"], x["new"]["column"], x["old"]["value"], x["new"]["value"], x["old"]["page"], x["new"]["page"], x["new"]["caption"]) for x in v["changed"]]
           + [(w["added"], x["label"], x["column"], "", x["value"], "", x["page"], x["caption"]) for x in v["added"]]
           + [(w["removed"], x["label"], x["column"], x["value"], "", x["page"], "", x["caption"]) for x in v["removed"]])
    _sheet(book, w["req"], [w["change"], w["para"], w["old"], w["new"], w["old_page"], w["new_page"]], [12, 14, 70, 70, 11, 11],
           [(w["changed"], x["new"]["number"] or x["new"]["title"], x["old"]["text"], x["new"]["text"], x["old"]["page"], x["new"]["page"]) for x in r["changed"]]
           + [(w["added"], x["number"] or x["title"], "", x["text"], "", x["page"]) for x in r["added"]]
           + [(w["removed"], x["number"] or x["title"], x["text"], "", x["page"], "") for x in r["removed"]])
    _sheet(book, w["heads"], [w["change"], w["title"]], [12, 100], [(w["added"], x) for x in h["added"]] + [(w["removed"], x) for x in h["removed"]])
    _about(book, w, [(w["old_doc"], old), (w["new_doc"], new)], w["cmp_note"])
    return _bytes(book)
