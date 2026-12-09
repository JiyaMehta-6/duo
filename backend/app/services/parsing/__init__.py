"""Tabular file parsing for Data Studio.

Everything here is built on the Python standard library (`csv`, `zipfile`,
`xml.etree`) so importing data adds no third-party dependency to the project.
"""

from app.services.parsing.base import ParseError, TableReader, normalize_headers
from app.services.parsing.factory import detect_source_type, open_table

__all__ = ["ParseError", "TableReader", "detect_source_type", "normalize_headers", "open_table"]
