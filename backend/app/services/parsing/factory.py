"""Parser selection: pick a reader from the file name or an explicit type."""

from __future__ import annotations

from pathlib import Path

from app.services.parsing.base import ParseError, TableReader
from app.services.parsing.csv_parser import CsvTable
from app.services.parsing.xlsx_parser import XlsxTable

# Extension → source type. `.txt`/`.tab`/`.tsv` are all delimited text.
EXTENSION_TYPES: dict[str, str] = {
    ".csv": "csv",
    ".tsv": "csv",
    ".tab": "csv",
    ".txt": "csv",
    ".xlsx": "excel",
    ".xlsm": "excel",
}

SUPPORTED_EXTENSIONS = tuple(sorted(EXTENSION_TYPES))


def detect_source_type(filename: str) -> str:
    """Infer the source type from a file name, or explain what is supported."""
    suffix = Path(filename).suffix.lower()
    if suffix == ".xls":
        raise ParseError(
            "Legacy .xls files are not supported. Open it in Excel and save as .xlsx, "
            "or export it as .csv."
        )
    source_type = EXTENSION_TYPES.get(suffix)
    if source_type is None:
        supported = ", ".join(SUPPORTED_EXTENSIONS)
        raise ParseError(
            f"Unsupported file type '{suffix or filename}'. Supported types: {supported}."
        )
    return source_type


def open_table(path: Path, source_type: str, sheet: str | int | None = None) -> TableReader:
    """Open a stored upload with the parser matching its source type."""
    if source_type == "excel":
        return XlsxTable(path, sheet)
    return CsvTable(path)
