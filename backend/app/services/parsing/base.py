"""Shared parsing primitives: the reader contract and header normalisation."""

from __future__ import annotations

from collections.abc import Iterator, Sequence

# Rows kept in memory when profiling an import (inference + preview).
SAMPLE_ROWS = 1_000
# Rows returned to the UI as a preview before anything is committed.
PREVIEW_ROWS = 50


class ParseError(ValueError):
    """The uploaded file cannot be read as a supported tabular file.

    Message is user-facing: it is returned verbatim by the API, so it must
    explain what is wrong and what the user can do about it.
    """


class TableReader:
    """What every supported parser exposes to the ingest pipeline.

    Subclasses set `columns` in their constructor and implement `iter_rows`,
    which yields data rows (header excluded) already fitted to `columns`.
    """

    columns: list[str]

    @property
    def meta(self) -> dict[str, object]:
        """Parser-specific facts worth showing in the UI (delimiter, sheet, …)."""
        raise NotImplementedError

    def iter_rows(self) -> Iterator[list[str | None]]:
        """Yield data rows, each padded/truncated to `len(columns)`."""
        raise NotImplementedError


def normalize_headers(raw: Sequence[str]) -> list[str]:
    """Turn raw header cells into unique, non-empty column names.

    Column names are the keys of the mapping dict sent by the client, so they
    must be unique. Uniqueness is case-insensitive (`Email` and `email` would
    otherwise collide), duplicates get a `_2`, `_3` … suffix, and blank cells
    fall back to `column_<position>`.
    """
    seen: set[str] = set()
    out: list[str] = []
    for position, cell in enumerate(raw, start=1):
        base = (cell or "").strip() or f"column_{position}"
        candidate = base
        suffix = 1
        while candidate.lower() in seen:
            suffix += 1
            candidate = f"{base}_{suffix}"
        seen.add(candidate.lower())
        out.append(candidate)
    return out


def is_blank_row(row: Sequence[str | None]) -> bool:
    """True when a row carries no value at all (blank CSV line / empty xlsx row)."""
    return all(value is None or not str(value).strip() for value in row)
