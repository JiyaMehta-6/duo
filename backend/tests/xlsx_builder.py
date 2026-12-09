"""Build real `.xlsx` fixtures with the standard library (no openpyxl).

The workbook produced here follows the same structure Excel writes - ZIP of XML
parts, shared string table, styles with a date format - so the parser under
test is exercised against genuine OOXML rather than a mock.
"""

from __future__ import annotations

import zipfile
from datetime import date
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_DOC_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_PKG_REL = "http://schemas.openxmlformats.org/package/2006/relationships"

# `cellXfs` index whose number format is builtin id 14 (`mm-dd-yy`).
DATE_STYLE = 1

_EPOCH = date(1899, 12, 30)


def col_letter(index: int) -> str:
    """0 → `A`, 26 → `AA`."""
    letters = ""
    remaining = index + 1
    while remaining:
        remaining, remainder = divmod(remaining - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def serial_for(iso_date: str) -> int:
    """Excel serial number for an ISO date (post-1900-03-01 layout)."""
    return (date.fromisoformat(iso_date) - _EPOCH).days


def _is_string(value: Any) -> bool:
    return isinstance(value, str)


def _text(value: str) -> str:
    return escape(value)


def _sheet_xml(rows: list[list[Any]], shared: list[str], inline: bool = False) -> str:
    out = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        f'<worksheet xmlns="{NS_MAIN}"><sheetData>',
    ]
    for row_number, row in enumerate(rows, start=1):
        out.append(f'<row r="{row_number}">')
        for column, value in enumerate(row):
            if value is None:
                continue
            ref = f"{col_letter(column)}{row_number}"
            if isinstance(value, tuple) and value and value[0] == "date":
                out.append(
                    f'<c r="{ref}" s="{DATE_STYLE}"><v>{serial_for(str(value[1]))}</v></c>'
                )
            elif isinstance(value, bool):
                out.append(f'<c r="{ref}" t="b"><v>{1 if value else 0}</v></c>')
            elif isinstance(value, int | float):
                out.append(f'<c r="{ref}"><v>{value}</v></c>')
            elif inline:
                out.append(f'<c r="{ref}" t="inlineStr"><is><t>{_text(str(value))}</t></is></c>')
            else:
                out.append(f'<c r="{ref}" t="s"><v>{shared.index(str(value))}</v></c>')
        out.append("</row>")
    out.append("</sheetData></worksheet>")
    return "".join(out)


def _shared_strings_xml(shared: list[str]) -> str:
    items = "".join(
        f'<si><t xml:space="preserve">{_text(value)}</t></si>' for value in shared
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<sst xmlns="{NS_MAIN}" count="{len(shared)}" uniqueCount="{len(shared)}">'
        f"{items}</sst>"
    )


STYLES_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    f'<styleSheet xmlns="{NS_MAIN}">'
    '<fonts count="1"><font><sz val="11"/></font></fonts>'
    '<fills count="1"><fill><patternFill patternType="none"/></fill></fills>'
    '<borders count="1"><border/></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="2">'
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="14" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
    "</cellXfs></styleSheet>"
)

CONTENT_TYPES_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
    '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
    '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
    '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>'
    "</Types>"
)

ROOT_RELS_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    f'<Relationships xmlns="{NS_PKG_REL}">'
    f'<Relationship Id="rId1" Type="{NS_DOC_REL}/officeDocument" Target="xl/workbook.xml"/>'
    "</Relationships>"
)


def build_xlsx(
    path: Path,
    sheets: list[tuple[str, list[list[Any]]]],
    inline_strings: bool = False,
) -> Path:
    """Write a workbook; each sheet is `(name, rows)` where row 1 is the header.

    Cell values may be `str` (shared string, or inline when `inline_strings`),
    `int`, `float`, `bool`, `None` (skipped cell) or `("date", "YYYY-MM-DD")`
    for a date-formatted number.
    """
    shared: list[str] = []
    for _name, rows in sheets:
        for row in rows:
            for value in row:
                if _is_string(value) and value not in shared:
                    shared.append(value)

    sheet_parts: list[tuple[str, str]] = []
    workbook_sheets: list[str] = []
    relationships: list[str] = []
    for index, (name, rows) in enumerate(sheets, start=1):
        part = f"xl/worksheets/sheet{index}.xml"
        sheet_parts.append((part, _sheet_xml(rows, shared, inline_strings)))
        workbook_sheets.append(f'<sheet name="{_text(name)}" sheetId="{index}" r:id="rId{index}"/>')
        relationships.append(
            f'<Relationship Id="rId{index}" Type="{NS_DOC_REL}/worksheet" '
            f'Target="worksheets/sheet{index}.xml"/>'
        )

    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<workbook xmlns="{NS_MAIN}" xmlns:r="{NS_DOC_REL}">'
        f'<sheets>{"".join(workbook_sheets)}</sheets></workbook>'
    )
    workbook_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="{NS_PKG_REL}">{"".join(relationships)}'
        f'<Relationship Id="rIdStyles" Type="{NS_DOC_REL}/styles" Target="styles.xml"/>'
        f'<Relationship Id="rIdStrings" Type="{NS_DOC_REL}/sharedStrings" '
        "Target=\"sharedStrings.xml\"/></Relationships>"
    )

    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", CONTENT_TYPES_XML)
        archive.writestr("_rels/.rels", ROOT_RELS_XML)
        archive.writestr("xl/workbook.xml", workbook_xml)
        archive.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        for part, xml in sheet_parts:
            archive.writestr(part, xml)
        archive.writestr("xl/styles.xml", STYLES_XML)
        archive.writestr("xl/sharedStrings.xml", _shared_strings_xml(shared))
    return path
