"""Column type inference and value coercion.

The same rules run twice: once over a *sample* when the file is uploaded (to
show the user what was detected and to pre-fill the mapping) and once over
*every* row when the import is committed (to decide which rows are valid).

Inference picks the first type at least 90% of the non-null sampled values
satisfy, checked in order of narrowing strictness. A value that does not
conform to the chosen type is not silently coerced at commit time - it makes
the row invalid and is reported in the import's issue list.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

# Order matters: `number` accepts integers, `datetime` is checked before `date`
# so a column of timestamps never collapses into plain dates.
INFERABLE_TYPES = ("integer", "number", "boolean", "datetime", "date", "string")

_INT_RE = re.compile(r"^[+-]?\d+$")
_NUMBER_RE = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$")
# A column only counts as boolean when it contains an unambiguous word; a bare
# 0/1 column stays numeric because integers are the safer interpretation.
_BOOL_TRIGGER = frozenset({"true", "yes", "no", "false"})
_BOOL_ALLOWED = frozenset({"true", "yes", "y", "t", "0", "1", "no", "false", "n", "f"})
_TRUE_TOKENS = frozenset({"true", "yes", "y", "t", "1"})
_FALSE_TOKENS = frozenset({"false", "no", "n", "f", "0"})

# Ordered so unambiguous layouts win: year-first first, then day-first, then
# month-first. `25/12/2024` rejects the month-first pattern, so ordering only
# decides genuinely ambiguous data (every field <= 12) - there we pick day-first.
DATE_FORMATS: tuple[str, ...] = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d.%m.%Y",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%Y%m%d",
)
DATETIME_FORMATS: tuple[str, ...] = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S.%f",
    "%Y-%m-%dT%H:%M:%S.%f",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%dT%H:%M",
    "%d/%m/%Y %H:%M:%S",
    "%m/%d/%Y %H:%M:%S",
)
# A trailing `Z` or numeric offset is dropped: DUO stores naive UTC throughout.
_TZ_SUFFIX_RE = re.compile(r"(?:Z|[+-]\d{2}:?\d{2})$")

CONFORMANCE_THRESHOLD = 0.90


@dataclass(frozen=True)
class ColumnProfile:
    """What the profiler learned about one column from a sample of rows."""

    name: str
    inferred_type: str
    nullable: bool
    null_count: int
    distinct_count: int
    sample_size: int
    matched_ratio: float
    sample_values: list[str]

    def as_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "inferred_type": self.inferred_type,
            "nullable": self.nullable,
            "null_count": self.null_count,
            "distinct_count": self.distinct_count,
            "sample_size": self.sample_size,
            "matched_ratio": round(self.matched_ratio, 4),
            "sample_values": self.sample_values,
        }


def _clean(value: str) -> str:
    return value.strip()


def parse_date(value: str, formats: tuple[str, ...] = DATE_FORMATS) -> datetime | None:
    """Parse a date-only value, or return `None`."""
    text = _clean(value)
    for fmt in formats:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def parse_datetime(value: str, formats: tuple[str, ...] = DATETIME_FORMATS) -> datetime | None:
    """Parse a value that carries a time component, or return `None`."""
    text = _TZ_SUFFIX_RE.sub("", _clean(value)).strip()
    for fmt in formats:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def parse_moment(value: str) -> datetime | None:
    """Parse either a datetime or a date (date-only means midnight)."""
    return parse_datetime(value) or parse_date(value)


def matches(sample_type: str, value: str) -> bool:
    """Does `value` conform to `sample_type`?"""
    if sample_type == "integer":
        return _INT_RE.match(value) is not None
    if sample_type == "number":
        return _NUMBER_RE.match(value) is not None
    if sample_type == "boolean":
        return value.lower() in _BOOL_ALLOWED
    if sample_type == "datetime":
        return parse_datetime(value) is not None
    if sample_type == "date":
        return parse_date(value) is not None
    return True


def conformance(sample_type: str, values: list[str]) -> float:
    """Share of `values` that satisfy `sample_type` (1.0 for an empty list)."""
    if not values:
        return 1.0
    return sum(1 for value in values if matches(sample_type, value)) / len(values)


def infer_column(name: str, values: list[str | None]) -> ColumnProfile:
    """Infer one column's type from a sample of raw cell values."""
    non_null = [text for text in (_clean(v) for v in values if v is not None) if text]
    null_count = len(values) - len(non_null)

    if not non_null:
        return ColumnProfile(
            name=name,
            inferred_type="string",
            nullable=True,
            null_count=null_count,
            distinct_count=0,
            sample_size=0,
            matched_ratio=1.0,
            sample_values=[],
        )

    distinct = len(set(non_null))
    samples = non_null[:5]
    has_bool_word = bool(set(non_null) & _BOOL_TRIGGER)

    for candidate in ("integer", "number", "boolean", "datetime", "date"):
        if candidate == "boolean" and not has_bool_word:
            continue
        ratio = conformance(candidate, non_null)
        if ratio >= CONFORMANCE_THRESHOLD:
            return ColumnProfile(
                name=name,
                inferred_type=candidate,
                nullable=null_count > 0,
                null_count=null_count,
                distinct_count=distinct,
                sample_size=len(non_null),
                matched_ratio=ratio,
                sample_values=samples,
            )

    return ColumnProfile(
        name=name,
        inferred_type="string",
        nullable=null_count > 0,
        null_count=null_count,
        distinct_count=distinct,
        sample_size=len(non_null),
        matched_ratio=1.0,
        sample_values=samples,
    )


def detect_date_format(values: list[str]) -> tuple[str, ...]:
    """Formats to try for a date column, narrowed when the sample is decisive.

    Returns a single-element tuple when the sample proves one layout, otherwise
    the full ordered list (which still resolves unambiguous values correctly).
    """
    for fmt in DATE_FORMATS:
        if values and all(parse_date(value, (fmt,)) is not None for value in values):
            return (fmt,)
    return DATE_FORMATS


def coerce_value(
    value: str | None,
    target_type: str,
    date_formats: tuple[str, ...] = DATE_FORMATS,
) -> tuple[str | None, str | None]:
    """Normalise one cell for `target_type`.

    Returns `(normalised_value, error_message)`. A null input yields
    `(None, None)` - whether a null is acceptable is decided by the caller,
    which knows if the target field is required.
    """
    if value is None or not value.strip():
        return None, None

    text = value.strip()

    if target_type == "string":
        return text, None

    if target_type == "integer":
        if _INT_RE.match(text):
            return str(int(text)), None
        if _NUMBER_RE.match(text) and float(text).is_integer():
            return str(int(float(text))), None
        return None, f"expected a whole number, got '{_shorten(text)}'"

    if target_type == "number":
        if _NUMBER_RE.match(text):
            return f"{float(text):.10g}", None
        return None, f"expected a number, got '{_shorten(text)}'"

    if target_type == "boolean":
        lowered = text.lower()
        if lowered in _TRUE_TOKENS:
            return "true", None
        if lowered in _FALSE_TOKENS:
            return "false", None
        return None, f"expected true/false, got '{_shorten(text)}'"

    if target_type == "date":
        moment = parse_date(text, date_formats) or parse_datetime(text)
        if moment is not None:
            return moment.strftime("%Y-%m-%d"), None
        return None, f"expected a date (YYYY-MM-DD), got '{_shorten(text)}'"

    if target_type == "datetime":
        moment = parse_datetime(text) or parse_date(text, date_formats)
        if moment is not None:
            return moment.strftime("%Y-%m-%d %H:%M:%S"), None
        return None, f"expected a date and time, got '{_shorten(text)}'"

    # Unknown target type: keep the text rather than guess.
    return text, None


def _shorten(text: str, limit: int = 40) -> str:
    return text if len(text) <= limit else f"{text[:limit]}…"
