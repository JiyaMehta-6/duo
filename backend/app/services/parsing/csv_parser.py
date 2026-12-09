"""Delimited-text parsing (`.csv`, `.tsv`, `.txt`, `.tab`) using `csv`.

Design notes:

- The whole file is decoded once (UTF-8 with BOM first, then Windows-1252,
  then Latin-1 as a last resort) because a decoding error in the middle of a
  file cannot be recovered from while streaming.
- The delimiter is sniffed from the first 64 KB, with a deterministic fallback
  that picks the candidate producing the most consistent column count.
- The first non-blank row is always the header. Blank leading lines are
  skipped rather than treated as data.
- Values are whitespace-trimmed and empty fields become `None` (null), which
  is what CSV can express: an empty field carries no information.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterator
from contextlib import suppress
from pathlib import Path

from app.services.parsing.base import (
    ParseError,
    TableReader,
    is_blank_row,
    normalize_headers,
)

SNIFF_CHARS = 64_000
CANDIDATE_DELIMITERS = ",;\t|"


def decode_text(data: bytes) -> tuple[str, str]:
    """Decode file bytes; returns `(text, encoding_used)`."""
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    # Latin-1 maps every byte, so this branch always succeeds.
    return data.decode("latin-1"), "latin-1"


def sniff_delimiter(sample: str) -> str:
    """Best-effort delimiter detection over a text sample."""
    with suppress(csv.Error):
        return csv.Sniffer().sniff(sample, delimiters="".join(CANDIDATE_DELIMITERS)).delimiter

    # Fallback: the delimiter whose count is most consistent across lines.
    lines = [line for line in sample.splitlines() if line.strip()][:25]
    if not lines:
        return ","
    best = ","
    best_score = (-1, -1)
    for delimiter in CANDIDATE_DELIMITERS:
        counts = [line.count(delimiter) for line in lines]
        modal = max(set(counts), key=counts.count)
        if modal == 0:
            continue
        score = (counts.count(modal), modal)
        if score > best_score:
            best_score = score
            best = delimiter
    return best


class CsvTable(TableReader):
    """A delimited text file held as decoded text, read row by row."""

    def __init__(self, path: Path) -> None:
        data = path.read_bytes()
        if not data.strip():
            raise ParseError("The file is empty.")

        text, encoding = decode_text(data)
        delimiter = sniff_delimiter(text[:SNIFF_CHARS])
        header = self._read_header(text, delimiter)
        if header is None:
            raise ParseError("The file contains no rows.")

        self.columns = normalize_headers(header)
        self._text = text
        self._delimiter = delimiter
        self._encoding = encoding
        self._width = len(self.columns)
        self._ragged = 0

    @staticmethod
    def _read_header(text: str, delimiter: str) -> list[str] | None:
        """First non-blank row, or `None` when the file has no content."""
        for row in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter):
            if not is_blank_row(row):
                return row
        return None

    @property
    def meta(self) -> dict[str, object]:
        return {
            "kind": "csv",
            "encoding": self._encoding,
            "delimiter": self._delimiter,
            "ragged_rows": self._ragged,
        }

    def _fit(self, row: list[str]) -> list[str | None]:
        # In delimited text the field count is explicit, so a row that neither
        # matches the header nor fills it is a genuine structural problem.
        if len(row) != self._width:
            self._ragged += 1
        if len(row) > self._width:
            row = row[: self._width]
        elif len(row) < self._width:
            row = row + [""] * (self._width - len(row))
        return [value.strip() or None for value in row]

    def iter_rows(self) -> Iterator[list[str | None]]:
        self._ragged = 0
        reader = csv.reader(io.StringIO(self._text, newline=""), delimiter=self._delimiter)
        header_seen = False
        for row in reader:
            if not header_seen:
                if is_blank_row(row):
                    continue
                header_seen = True
                continue
            yield self._fit(row)
