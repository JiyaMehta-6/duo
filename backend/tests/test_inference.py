"""Type inference and value coercion rules used by Data Studio."""

from __future__ import annotations

from collections.abc import Sequence

from app.services.inference import (
    DATE_FORMATS,
    coerce_value,
    conformance,
    detect_date_format,
    infer_column,
    parse_date,
    parse_datetime,
)


def types(values: Sequence[str | None]) -> str:
    return infer_column("col", list(values)).inferred_type


# ------------------------------------------------------------- inference


def test_integer_column() -> None:
    assert types(["1", "42", "-7", "0"]) == "integer"


def test_decimal_column_is_number() -> None:
    assert types(["1.5", "2", "3.25"]) == "number"


def test_zero_one_column_stays_numeric() -> None:
    # 0/1 is ambiguous, but integers are the safer reading.
    assert types(["0", "1", "1", "0"]) == "integer"


def test_yes_no_column_is_boolean() -> None:
    assert types(["yes", "no", "Yes", "NO"]) == "boolean"


def test_true_false_column_is_boolean() -> None:
    assert types(["true", "false", "TRUE"]) == "boolean"


def test_iso_date_column() -> None:
    assert types(["2024-01-15", "2023-11-30", "2024-06-01"]) == "date"


def test_datetime_column() -> None:
    assert types(["2024-01-15 10:30:00", "2024-02-01 00:00:00"]) == "datetime"


def test_slash_dates_are_dates() -> None:
    assert types(["25/12/2024", "01/01/2024"]) == "date"


def test_mixed_types_fall_back_to_string() -> None:
    assert types(["1", "two", "3"]) == "string"


def test_mostly_integer_column_with_junk_is_still_integer() -> None:
    values = [str(n) for n in range(20)] + ["N/A"]
    assert types(values) == "integer"


def test_all_null_column_is_a_nullable_string() -> None:
    profile = infer_column("col", [None, "", None])
    assert profile.inferred_type == "string"
    assert profile.nullable is True
    assert profile.null_count == 3
    assert profile.sample_values == []


def test_profile_reports_nulls_and_distinct_values() -> None:
    profile = infer_column("col", ["a", "b", "a", None])
    assert profile.nullable is True
    assert profile.null_count == 1
    assert profile.distinct_count == 2
    assert profile.sample_size == 3
    assert profile.sample_values == ["a", "b", "a"]


def test_conformance_of_an_empty_list_is_perfect() -> None:
    assert conformance("integer", []) == 1.0


def test_conformance_measures_type_agreement() -> None:
    assert conformance("integer", ["1", "2", "x"]) == 2 / 3


def test_date_only_values_do_not_become_datetimes() -> None:
    # `parse_datetime` must not silently accept a bare date, otherwise every
    # date column would be classified as a datetime.
    assert parse_datetime("2024-01-15") is None
    assert parse_date("2024-01-15") is not None


# ------------------------------------------------------------ date formats


def test_detect_date_format_prefers_iso() -> None:
    assert detect_date_format(["2024-01-15", "2023-07-04"]) == ("%Y-%m-%d",)


def test_detect_date_format_resolves_day_first_when_unambiguous() -> None:
    assert detect_date_format(["25/12/2024", "01/01/2024"]) == ("%d/%m/%Y",)


def test_detect_date_format_resolves_month_first_when_unambiguous() -> None:
    assert detect_date_format(["12/25/2024", "01/02/2024"]) == ("%m/%d/%Y",)


def test_detect_date_format_picks_day_first_when_ambiguous() -> None:
    # Every field is <= 12, so both layouts parse; we pick day-first and only
    # that format is used from then on.
    assert detect_date_format(["01/02/2024", "03/04/2024"]) == ("%d/%m/%Y",)


def test_detect_date_format_keeps_all_options_for_mixed_files() -> None:
    # No single layout covers every value, so rows are tried against all of them.
    assert detect_date_format(["2024-01-15", "15/01/2024"]) == DATE_FORMATS


def test_datetime_values_with_timezone_suffix_parse() -> None:
    assert parse_datetime("2024-01-15T10:30:00Z") is not None
    assert parse_datetime("2024-01-15 10:30:00+05:30") is not None


# --------------------------------------------------------------- coercion


def test_coerce_empty_value_is_null_without_error() -> None:
    assert coerce_value(None, "string") == (None, None)
    assert coerce_value("   ", "number") == (None, None)


def test_coerce_string_trims() -> None:
    assert coerce_value("  hi  ", "string") == ("hi", None)


def test_coerce_integer_accepts_integral_floats() -> None:
    assert coerce_value("42", "integer") == ("42", None)
    assert coerce_value("42.0", "integer") == ("42", None)


def test_coerce_integer_rejects_decimals() -> None:
    value, error = coerce_value("4.2", "integer")
    assert value is None
    assert error is not None
    assert "whole number" in error


def test_coerce_number_normalises_precision() -> None:
    assert coerce_value("3.1400000000", "number") == ("3.14", None)
    assert coerce_value("1e3", "number") == ("1000", None)


def test_coerce_number_rejects_text() -> None:
    value, error = coerce_value("abc", "number")
    assert value is None
    assert error is not None


def test_coerce_boolean_accepts_common_spellings() -> None:
    for raw in ("true", "YES", "y", "1"):
        assert coerce_value(raw, "boolean") == ("true", None)
    for raw in ("false", "No", "n", "0"):
        assert coerce_value(raw, "boolean") == ("false", None)


def test_coerce_boolean_rejects_anything_else() -> None:
    value, error = coerce_value("maybe", "boolean")
    assert value is None
    assert error is not None


def test_coerce_date_normalises_to_iso() -> None:
    assert coerce_value("15/01/2024", "date") == ("2024-01-15", None)


def test_coerce_date_accepts_a_datetime_value() -> None:
    assert coerce_value("2024-01-15 10:30:00", "date") == ("2024-01-15", None)


def test_coerce_datetime_accepts_a_bare_date() -> None:
    assert coerce_value("2024-01-15", "datetime") == ("2024-01-15 00:00:00", None)


def test_coerce_datetime_drops_the_timezone_offset() -> None:
    assert coerce_value("2024-01-15T10:30:00Z", "datetime") == ("2024-01-15 10:30:00", None)


def test_coerce_date_reports_a_helpful_error() -> None:
    value, error = coerce_value("not-a-date", "date")
    assert value is None
    assert error is not None
    assert "YYYY-MM-DD" in error


def test_coerce_uses_a_narrowed_format_when_the_sample_proved_one() -> None:
    assert coerce_value("15/01/2024", "date", ("%d/%m/%Y",)) == ("2024-01-15", None)
    # The narrowed format rejects the other layout rather than guessing.
    value, error = coerce_value("01/15/2024", "date", ("%d/%m/%Y",))
    assert value is None
    assert error is not None


def test_coerce_unknown_target_type_passes_text_through() -> None:
    assert coerce_value("whatever", "json") == ("whatever", None)
