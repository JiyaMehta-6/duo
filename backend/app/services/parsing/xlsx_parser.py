"""Excel `.xlsx` parsing using only `zipfile` and `xml.etree.ElementTree`.

An `.xlsx` file is a ZIP archive of XML parts. This reader supports the subset
that Excel, LibreOffice and openpyxl actually write:

- `xl/workbook.xml` + relationships → worksheet names and their part paths
- `xl/sharedStrings.xml` → the shared string table
- `xl/styles.xml` → which cell styles render numbers as dates/times
- `xl/worksheets/sheetN.xml` → rows, streamed with `iterparse` so memory stays
  bounded by one row rather than by the size of the sheet

Supported cell types: shared string (`t="s"`), inline string, boolean, number,
formula result (`t="str"`), error (`t="e"`) and ISO date (`t="d"`). Numbers
whose style uses a date format are converted from Excel's serial-date epoch.
"""

from __future__ import annotations

import re
import zipfile
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree as ET

from app.services.parsing.base import (
    ParseError,
    TableReader,
    is_blank_row,
    normalize_headers,
)

MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
DOC_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"

_CELL_REF = re.compile(r"([A-Za-z]+)(\d+)$")
# Built-in number-format ids that render a date or a time.
BUILTIN_DATE_FORMATS = frozenset(range(14, 23)) | {45, 46, 47}
ELAPSED_TIME_RE = re.compile(r"\[[hmsS]\]")

MAX_ROWS = 200_000


def column_index(ref: str) -> int:
    """`"A1"` → 0, `"AA1"` → 26; `-1` when the reference is unusable."""
    match = _CELL_REF.match(ref)
    if not match:
        return -1
    index = 0
    for char in match.group(1).upper():
        index = index * 26 + (ord(char) - 64)
    return index - 1


def _strip_format_literals(code: str) -> str:
    """Remove quoted literals, escapes and `[...]` sections from a number format."""
    out: list[str] = []
    in_quote = False
    position = 0
    while position < len(code):
        char = code[position]
        if char == '"':
            in_quote = not in_quote
        elif char == "\\" and position + 1 < len(code):
            position += 1
        elif not in_quote:
            if char == "[":
                closing = code.find("]", position)
                position = closing if closing != -1 else len(code)
            else:
                out.append(char)
        position += 1
    return "".join(out)


def is_date_format(num_fmt_id: int, code: str | None) -> bool:
    """True when a number format renders a date or a time rather than a number."""
    if num_fmt_id in BUILTIN_DATE_FORMATS:
        return True
    if num_fmt_id < 164 or not code:
        return False
    # `[h]:mm` is an elapsed duration, not a timestamp.
    if ELAPSED_TIME_RE.search(code):
        return False
    return any(char in _strip_format_literals(code) for char in "ymdhsYMDHS")


def format_number(raw: str) -> str:
    """Render a numeric cell without the trailing `.0` Excel stores."""
    try:
        value = float(raw)
    except ValueError:
        return raw
    if value.is_integer() and abs(value) < 1e18:
        return str(int(value))
    return f"{value:.10g}"


def serial_to_text(raw: str) -> str:
    """Convert an Excel serial date to `YYYY-MM-DD`, `YYYY-MM-DD HH:MM:SS` or `HH:MM:SS`."""
    try:
        serial = float(raw)
    except ValueError:
        return raw
    if serial < 0:
        return raw
    if serial < 1:
        # Pure time value: the date part (1899-12-30) carries no meaning.
        seconds = round(serial * 86400)
        hours, remainder = divmod(seconds, 3600)
        minutes, secs = divmod(remainder, 60)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    if serial == 60:
        # Excel's fictitious 1900-02-29 (the 1900 leap-year bug).
        return "1900-03-01"
    # Before 1900-03-01 Excel counts from 1899-12-31, after it from 1899-12-30.
    base = datetime(1899, 12, 31) if serial < 60 else datetime(1899, 12, 30)
    moment = base + timedelta(days=serial)
    if moment.time() == datetime.min.time():
        return moment.strftime("%Y-%m-%d")
    return moment.strftime("%Y-%m-%d %H:%M:%S")


def resolve_part(target: str) -> str:
    """Turn a relationship target (`worksheets/sheet1.xml`) into an archive path."""
    if target.startswith("/"):
        return target.lstrip("/")
    return str(PurePosixPath("xl") / PurePosixPath(target))


class XlsxTable(TableReader):
    """A single worksheet, read row by row from the archive."""

    def __init__(self, path: Path, sheet: str | int | None = None) -> None:
        self._path = path
        self._ragged = 0
        self._width = 0
        self.columns: list[str] = []
        self._shared: list[str] = []
        self._date_styles: set[int] = set()

        try:
            archive = zipfile.ZipFile(path)
        except zipfile.BadZipFile as exc:
            raise ParseError(
                "This file is not a valid .xlsx workbook. Save it as .xlsx and try again "
                "(legacy .xls files are not supported)."
            ) from exc

        with archive:
            if "xl/workbook.xml" not in archive.namelist():
                raise ParseError(
                    "This file is not a valid .xlsx workbook (it has no workbook part)."
                )
            sheets = self._sheet_parts(archive)
            if not sheets:
                raise ParseError("The workbook contains no worksheets.")
            self._sheets = sheets
            self._shared = self._read_shared_strings(archive)
            self._date_styles = self._read_date_styles(archive)
            self._sheet_name, self._sheet_part = self._select_sheet(sheets, sheet)

            header = None
            for values in self._iter_raw(archive, self._sheet_part):
                header = values
                break
            if header is None:
                raise ParseError("The selected worksheet is empty.")

            self.columns = normalize_headers([cell or "" for cell in header])
            self._width = len(self.columns)

    # ------------------------------------------------------------- workbook

    @staticmethod
    def _sheet_parts(archive: zipfile.ZipFile) -> list[tuple[str, str]]:
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        targets: dict[str, str] = {}
        if "xl/_rels/workbook.xml.rels" in archive.namelist():
            rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
            for rel in rels.findall(f"{PKG_REL}Relationship"):
                target = rel.get("Target")
                rel_id = rel.get("Id")
                if target and rel_id:
                    targets[rel_id] = target

        parts: list[tuple[str, str]] = []
        available = set(archive.namelist())
        for sheet in workbook.findall(f"{MAIN}sheets/{MAIN}sheet"):
            name = sheet.get("name") or ""
            rel_id = sheet.get(f"{DOC_REL}id") or ""
            target = targets.get(rel_id, "")
            part = resolve_part(target) if target else ""
            if part not in available:
                # Some writers omit relationships; fall back to positional parts.
                position = len(parts) + 1
                part = f"xl/worksheets/sheet{position}.xml"
            if part in available:
                parts.append((name, part))
        return parts

    @staticmethod
    def _read_shared_strings(archive: zipfile.ZipFile) -> list[str]:
        if "xl/sharedStrings.xml" not in archive.namelist():
            return []
        root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
        return [
            "".join(text.text or "" for text in item.iter(f"{MAIN}t"))
            for item in root.findall(f"{MAIN}si")
        ]

    @staticmethod
    def _read_date_styles(archive: zipfile.ZipFile) -> set[int]:
        """`cellXfs` indexes whose number format renders a date or a time."""
        if "xl/styles.xml" not in archive.namelist():
            return set()
        root = ET.fromstring(archive.read("xl/styles.xml"))
        custom: dict[int, str] = {}
        for fmt in root.findall(f"{MAIN}numFmts/{MAIN}numFmt"):
            fmt_id = fmt.get("numFmtId")
            code = fmt.get("formatCode")
            if fmt_id and code:
                custom[int(fmt_id)] = code

        cell_xfs = root.find(f"{MAIN}cellXfs")
        if cell_xfs is None:
            return set()
        date_styles: set[int] = set()
        for index, xf in enumerate(cell_xfs.findall(f"{MAIN}xf")):
            cell_fmt_id = int(xf.get("numFmtId") or 0)
            if is_date_format(cell_fmt_id, custom.get(cell_fmt_id)):
                date_styles.add(index)
        return date_styles

    @staticmethod
    def _select_sheet(
        sheets: list[tuple[str, str]], requested: str | int | None
    ) -> tuple[str, str]:
        if requested is None or requested == "":
            return sheets[0]
        text = str(requested).strip()
        if text.isdigit():
            position = int(text) - 1
            if 0 <= position < len(sheets):
                return sheets[position]
            raise ParseError(
                f"Sheet {text} does not exist; the workbook has {len(sheets)} sheet(s)."
            )
        for name, part in sheets:
            if name.lower() == text.lower():
                return name, part
        available = ", ".join(name for name, _ in sheets)
        raise ParseError(f"Sheet '{text}' was not found. Available sheets: {available}.")

    # ----------------------------------------------------------------- rows

    def _iter_raw(self, archive: zipfile.ZipFile, part: str) -> Iterator[list[str | None]]:
        """All non-blank rows of the worksheet, header included."""
        rows_seen = 0
        with archive.open(part) as handle:
            for _event, element in ET.iterparse(handle, events=("end",)):
                if element.tag != f"{MAIN}row":
                    continue
                values = self._row_values(element)
                element.clear()
                if is_blank_row(values):
                    continue
                rows_seen += 1
                if rows_seen > MAX_ROWS:
                    raise ParseError(
                        f"This worksheet has more than {MAX_ROWS:,} rows; split it before "
                        "importing."
                    )
                yield values

    def _row_values(self, row: ET.Element) -> list[str | None]:
        cells: list[str | None] = []
        for cell in row.findall(f"{MAIN}c"):
            ref = cell.get("r") or ""
            index = column_index(ref) if ref else len(cells)
            if index < 0:
                index = len(cells)
            while len(cells) < index:
                cells.append(None)
            cells.append(self._cell_value(cell))

        if self._width:
            # Only over-wide rows are "ragged": worksheets store cells sparsely,
            # so trailing empties are simply omitted and are not a defect.
            if len(cells) > self._width:
                self._ragged += 1
                cells = cells[: self._width]
            elif len(cells) < self._width:
                cells = cells + [None] * (self._width - len(cells))
        return cells

    def _cell_value(self, cell: ET.Element) -> str | None:
        cell_type = cell.get("t")
        if cell_type == "inlineStr":
            inline = cell.find(f"{MAIN}is")
            if inline is None:
                return None
            text = "".join(node.text or "" for node in inline.iter(f"{MAIN}t"))
            return text or None

        value_node = cell.find(f"{MAIN}v")
        raw = None if value_node is None else value_node.text

        if cell_type == "s":
            if raw is None:
                return None
            try:
                position = int(raw)
            except ValueError:
                return None
            if 0 <= position < len(self._shared):
                shared = self._shared[position]
                return shared or None
            return None
        if cell_type == "b":
            return "TRUE" if raw == "1" else "FALSE"
        if raw is None:
            return None
        if cell_type in (None, "n"):
            style = cell.get("s")
            if style is not None and style.isdigit() and int(style) in self._date_styles:
                return serial_to_text(raw)
            return format_number(raw)
        # `t="str"` (formula result), `t="e"` (#DIV/0!) and `t="d"` (ISO date).
        return raw or None

    @property
    def meta(self) -> dict[str, object]:
        return {
            "kind": "excel",
            "sheet": self._sheet_name,
            "sheets": [name for name, _ in self._sheets],
            "ragged_rows": self._ragged,
        }

    def iter_rows(self) -> Iterator[list[str | None]]:
        self._ragged = 0
        with zipfile.ZipFile(self._path) as archive:
            header_seen = False
            for values in self._iter_raw(archive, self._sheet_part):
                if not header_seen:
                    header_seen = True
                    continue
                yield values
