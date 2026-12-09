"""Row validation and data-quality reporting for Data Studio imports.

Two responsibilities:

- turn a source row into the target dataset row (type coercion + required-field
  checks), reporting every problem instead of guessing;
- accumulate exact statistics over the whole file so the committed dataset
  version carries a quality report computed from the real data, not a sample.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.services.fields import CanonicalField, DatasetKind, fields_for, find_field
from app.services.inference import (
    DATE_FORMATS,
    ColumnProfile,
    coerce_value,
    detect_date_format,
)

# Issues stored per import (the full count is always reported separately).
MAX_STORED_ISSUES = 200
# Distinct-value tracking for non-identifier columns; identifier columns are
# tracked exactly because uniqueness is the point of an identifier.
DISTINCT_CAP = 20_000

WEIGHTS = {"completeness": 0.25, "validity": 0.35, "uniqueness": 0.20, "consistency": 0.20}


class MappingError(ValueError):
    """The column mapping cannot produce a valid dataset."""


@dataclass(frozen=True)
class TargetColumn:
    """One column of the dataset being written."""

    source: str
    name: str
    type: str
    required: bool
    unique: bool
    date_formats: tuple[str, ...] = DATE_FORMATS

    def as_dict(self) -> dict[str, object]:
        return {
            "source": self.source,
            "name": self.name,
            "type": self.type,
            "required": self.required,
            "unique": self.unique,
        }


def is_identifier(name: str) -> bool:
    """`id`, `uuid`, `customer_id` … - columns whose values should be unique."""
    return name in ("id", "uuid") or name.endswith(("_id", "_uuid"))


def build_targets(
    kind: DatasetKind,
    mapping: dict[str, str],
    profiles: dict[str, ColumnProfile],
) -> list[TargetColumn]:
    """Compile `source -> target` into typed target columns, or raise `MappingError`.

    Target type comes from the canonical field when the name is a canonical
    field of `kind`, otherwise from the source column's inferred type - so a
    free-form column keeps whatever the file actually contained.
    """
    targets: list[TargetColumn] = []
    seen_targets: set[str] = set()

    for source, target in mapping.items():
        if not target:
            continue
        if source not in profiles:
            raise MappingError(f"The mapping references an unknown column '{source}'.")
        if target in seen_targets:
            raise MappingError(f"Two source columns are both mapped to '{target}'.")
        seen_targets.add(target)

        canonical = find_field(kind, target)
        if canonical is not None:
            target_type = canonical.type
            required = canonical.required
        else:
            target_type = profiles[source].inferred_type
            required = False

        date_formats = DATE_FORMATS
        if target_type in ("date", "datetime"):
            date_formats = detect_date_format(profiles[source].sample_values)

        targets.append(
            TargetColumn(
                source=source,
                name=target,
                type=target_type,
                required=required,
                unique=is_identifier(target),
                date_formats=date_formats,
            )
        )

    if not targets:
        raise MappingError("Map at least one source column before importing.")

    for canonical in required_fields(kind):
        if canonical.name not in seen_targets:
            raise MappingError(
                f"'{canonical.name}' ({canonical.label}) is required for a "
                f"{kind.value} dataset but no source column is mapped to it."
            )
    return targets


def required_fields(kind: DatasetKind) -> tuple[CanonicalField, ...]:
    """Required canonical fields of a kind (empty for `custom`)."""
    return tuple(canonical for canonical in fields_for(kind) if canonical.required)


def validate_row(
    raw_values: list[str | None], targets: list[TargetColumn]
) -> RowResult:
    """Coerce one source row into target values, collecting every problem."""
    values: list[str | None] = []
    issues: list[dict[str, object]] = []
    type_errors = 0
    present = 0

    for target, raw in zip(targets, raw_values, strict=True):
        if raw is not None and raw.strip():
            present += 1
        normalised, error = coerce_value(raw, target.type, target.date_formats)
        if error is not None:
            type_errors += 1
            issues.append(
                {
                    "column": target.name,
                    "issue": "invalid_type",
                    "message": error,
                    "value": raw,
                }
            )
            values.append(None)
        elif normalised is None:
            if target.required:
                issues.append(
                    {
                        "column": target.name,
                        "issue": "missing_required",
                        "message": f"'{target.name}' is required but the cell is empty",
                        "value": None,
                    }
                )
            values.append(None)
        else:
            values.append(normalised)

    return RowResult(
        values=values,
        issues=issues,
        type_errors=type_errors,
        present_cells=present,
        valid=not issues,
    )


@dataclass
class RowResult:
    """Outcome of validating a single row."""

    values: list[str | None]
    issues: list[dict[str, object]]
    type_errors: int
    present_cells: int
    valid: bool


@dataclass(slots=True)
class ColumnStat:
    """Running per-column statistics for one committed version."""

    name: str
    type: str
    required: bool
    unique: bool
    nulls: int = 0
    filled: int = 0
    distinct: int = 0
    duplicates: int = 0
    type_errors: int = 0
    _seen: set[str] = field(default_factory=set, repr=False)
    _capped: bool = field(default=False, repr=False)

    def observe(self, value: str | None) -> None:
        if value is None:
            self.nulls += 1
            return
        self.filled += 1
        if self._capped:
            return
        if value in self._seen:
            self.duplicates += 1
            return
        self._seen.add(value)
        if not self.unique and len(self._seen) >= DISTINCT_CAP:
            self._capped = True

    def as_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "type": self.type,
            "required": self.required,
            "unique": self.unique,
            "nulls": self.nulls,
            "filled": self.filled,
            "distinct": len(self._seen) if not self._capped else None,
            "duplicates": self.duplicates,
            "type_errors": self.type_errors,
            "distinct_tracked_up_to": None if not self._capped else DISTINCT_CAP,
        }


class QualityAccumulator:
    """Exact quality statistics across every row of an import."""

    def __init__(self, targets: list[TargetColumn]) -> None:
        self.rows_total = 0
        self.rows_valid = 0
        self.rows_rejected = 0
        self.type_errors = 0
        self.present_cells = 0
        self.columns = {
            target.name: ColumnStat(
                name=target.name,
                type=target.type,
                required=target.required,
                unique=target.unique,
            )
            for target in targets
        }
        self._targets = targets

    def add(self, result: RowResult) -> None:
        self.rows_total += 1
        if result.valid:
            self.rows_valid += 1
        else:
            self.rows_rejected += 1
        self.type_errors += result.type_errors
        self.present_cells += result.present_cells

        for target, value in zip(self._targets, result.values, strict=True):
            self.columns[target.name].observe(value)

        # Attribute type errors to the column that produced them.
        for issue in result.issues:
            if issue["issue"] == "invalid_type":
                stat = self.columns.get(str(issue["column"]))
                if stat is not None:
                    stat.type_errors += 1

    def report(self) -> dict[str, Any]:
        """The quality report stored on the dataset version (JSON-shaped)."""
        cells = self.rows_total * len(self._targets)
        filled = sum(stat.filled for stat in self.columns.values())
        completeness = _ratio(filled, cells)

        # `present_cells` already includes the cells that failed to parse, so
        # validity is simply the share of present values that parsed cleanly.
        validity = 1.0 - _ratio(self.type_errors, self.present_cells)

        unique_stats = [stat for stat in self.columns.values() if stat.unique]
        if unique_stats:
            uniqueness = sum(
                _ratio(stat.filled - stat.duplicates, stat.filled) for stat in unique_stats
            ) / len(unique_stats)
        else:
            uniqueness = 1.0

        consistency = _ratio(self.rows_valid, self.rows_total)
        score = round(
            WEIGHTS["completeness"] * completeness
            + WEIGHTS["validity"] * validity
            + WEIGHTS["uniqueness"] * uniqueness
            + WEIGHTS["consistency"] * consistency,
            4,
        )

        return {
            "rows_total": self.rows_total,
            "rows_valid": self.rows_valid,
            "rows_rejected": self.rows_rejected,
            "completeness": round(completeness, 4),
            "validity": round(validity, 4),
            "uniqueness": round(uniqueness, 4),
            "consistency": round(consistency, 4),
            "score": score,
            "has_identifier": bool(unique_stats),
            "weights": dict(WEIGHTS),
            "columns": [stat.as_dict() for stat in self.columns.values()],
        }


def _ratio(part: int | float, whole: int | float) -> float:
    return float(part) / float(whole) if whole else 0.0
