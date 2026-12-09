"""Column mapping compilation, row validation and the quality report."""

from __future__ import annotations

import pytest

from app.models.enums import DatasetKind
from app.services.fields import find_field, snake_case, suggest_mapping
from app.services.inference import ColumnProfile
from app.services.quality import (
    MappingError,
    QualityAccumulator,
    TargetColumn,
    build_targets,
    is_identifier,
    validate_row,
)


def profile(
    name: str, inferred: str = "string", samples: list[str] | None = None
) -> ColumnProfile:
    samples = samples or []
    return ColumnProfile(
        name=name,
        inferred_type=inferred,
        nullable=False,
        null_count=0,
        distinct_count=len(set(samples)),
        sample_size=len(samples),
        matched_ratio=1.0,
        sample_values=samples,
    )


# ------------------------------------------------------------ suggestions


def test_suggest_mapping_uses_canonical_names() -> None:
    mapping = suggest_mapping(
        DatasetKind.CUSTOMERS, ["Customer ID", "Email", "Country", "Lifetime Value"]
    )
    assert mapping == {
        "Customer ID": "customer_id",
        "Email": "email",
        "Country": "country",
        "Lifetime Value": "lifetime_value",
    }


def test_suggest_mapping_uses_aliases() -> None:
    mapping = suggest_mapping(
        DatasetKind.CUSTOMERS, ["external_id", "acquisition_date", "channel"]
    )
    assert mapping["external_id"] == "customer_id"
    assert mapping["acquisition_date"] == "registered_at"
    assert mapping["channel"] == "acquisition_channel"


def test_suggest_mapping_leaves_unrecognised_columns_unmapped() -> None:
    mapping = suggest_mapping(DatasetKind.CUSTOMERS, ["id", "favourite_colour"])
    assert mapping["id"] == "customer_id"
    assert mapping["favourite_colour"] == ""


def test_suggest_mapping_never_reuses_a_target() -> None:
    # `id` and `customer_id` both mean the same field; the second stays free.
    mapping = suggest_mapping(DatasetKind.CUSTOMERS, ["id", "customer_id"])
    assert mapping == {"id": "customer_id", "customer_id": ""}


def test_suggest_mapping_for_custom_datasets_keeps_every_column() -> None:
    mapping = suggest_mapping(DatasetKind.CUSTOM, ["Customer ID", "Order Total"])
    assert mapping == {"Customer ID": "customer_id", "Order Total": "order_total"}


def test_snake_case_normalises_arbitrary_headers() -> None:
    assert snake_case("Total (USD)") == "total_usd"
    assert snake_case("  ") == "column"


def test_find_field_only_returns_registered_names() -> None:
    assert find_field(DatasetKind.CUSTOMERS, "email") is not None
    assert find_field(DatasetKind.CUSTOMERS, "nope") is None


# --------------------------------------------------------- mapping compile


def test_build_targets_uses_canonical_type_over_the_source_type() -> None:
    targets = build_targets(
        DatasetKind.CUSTOMERS,
        {"cid": "customer_id", "x": "lifetime_value"},
        {"cid": profile("cid"), "x": profile("x", "string", ["10"])},
    )
    by_name = {target.name: target for target in targets}
    assert by_name["lifetime_value"].type == "number"
    assert by_name["lifetime_value"].required is False


def test_build_targets_free_form_columns_keep_their_inferred_type() -> None:
    targets = build_targets(
        DatasetKind.CUSTOM,
        {"qty": "quantity"},
        {"qty": profile("qty", "integer", ["1", "2"])},
    )
    assert targets[0].type == "integer"
    assert targets[0].required is False


def test_build_targets_requires_every_required_field() -> None:
    with pytest.raises(MappingError, match="customer_id"):
        build_targets(DatasetKind.CUSTOMERS, {"a": "email"}, {"a": profile("a")})


def test_build_targets_rejects_duplicate_targets() -> None:
    mapping = {"a": "email", "b": "email"}
    with pytest.raises(MappingError, match="both mapped to 'email'"):
        build_targets(DatasetKind.CUSTOMERS, mapping, {"a": profile("a"), "b": profile("b")})


def test_build_targets_rejects_unknown_source_columns() -> None:
    with pytest.raises(MappingError, match="unknown column 'ghost'"):
        build_targets(DatasetKind.CUSTOMERS, {"ghost": "email"}, {"a": profile("a")})


def test_build_targets_rejects_an_empty_mapping() -> None:
    with pytest.raises(MappingError, match="at least one"):
        build_targets(DatasetKind.CUSTOM, {}, {"a": profile("a")})


def test_build_targets_narrows_date_formats_from_the_sample() -> None:
    targets = build_targets(
        DatasetKind.CUSTOMERS,
        {"cid": "customer_id", "d": "registered_at"},
        {"cid": profile("cid"), "d": profile("d", "string", ["15/01/2024", "02/03/2024"])},
    )
    by_name = {target.name: target for target in targets}
    assert by_name["registered_at"].date_formats == ("%d/%m/%Y",)


def test_identifier_columns_are_detected() -> None:
    assert is_identifier("id")
    assert is_identifier("uuid")
    assert is_identifier("customer_id")
    assert not is_identifier("name")
    assert not is_identifier("grid")


# -------------------------------------------------------------- validation


CLEAN_TARGETS = [
    TargetColumn(source="id", name="id", type="string", required=True, unique=True),
    TargetColumn(source="qty", name="quantity", type="integer", required=True, unique=False),
]


def test_validate_row_accepts_a_clean_row() -> None:
    result = validate_row(["a-1", "3"], CLEAN_TARGETS)
    assert result.valid is True
    assert result.values == ["a-1", "3"]
    assert result.issues == []


def test_validate_row_reports_a_type_error() -> None:
    result = validate_row(["a-1", "three"], CLEAN_TARGETS)
    assert result.valid is False
    assert result.values == ["a-1", None]
    assert result.issues[0]["issue"] == "invalid_type"
    assert result.type_errors == 1


def test_validate_row_reports_a_missing_required_value() -> None:
    result = validate_row([None, "3"], CLEAN_TARGETS)
    assert result.valid is False
    assert result.issues[0]["issue"] == "missing_required"
    assert result.type_errors == 0


def test_validate_row_treats_optional_nulls_as_fine() -> None:
    targets = [
        TargetColumn(source="a", name="a", type="string", required=False, unique=False),
        TargetColumn(source="b", name="b", type="integer", required=False, unique=False),
    ]
    result = validate_row([None, None], targets)
    assert result.valid is True
    assert result.values == [None, None]
    assert result.present_cells == 0


def test_validate_row_counts_present_cells_before_coercion() -> None:
    result = validate_row(["a-1", "x"], CLEAN_TARGETS)
    assert result.present_cells == 2
    assert result.type_errors == 1


# --------------------------------------------------------- quality report


def build_accumulator() -> tuple[QualityAccumulator, list[TargetColumn]]:
    targets = [
        TargetColumn(source="id", name="id", type="string", required=True, unique=True),
        TargetColumn(source="amount", name="amount", type="number", required=True, unique=False),
    ]
    accumulator = QualityAccumulator(targets)
    rows: list[list[str | None]] = [["1", "10"], ["2", "20"], ["2", "30"], [None, "abc"]]
    for row in rows:
        accumulator.add(validate_row(row, targets))
    return accumulator, targets


def test_quality_report_counts_and_scores() -> None:
    accumulator, _ = build_accumulator()
    report = accumulator.report()

    assert report["rows_total"] == 4
    assert report["rows_valid"] == 3
    assert report["rows_rejected"] == 1
    # 6 filled cells out of 4 rows x 2 columns.
    assert report["completeness"] == 0.75
    # 1 unparseable value among 7 present values.
    assert report["validity"] == round(1 - 1 / 7, 4)
    # One duplicate id out of three filled ids.
    assert report["uniqueness"] == round(2 / 3, 4)
    assert report["consistency"] == 0.75
    assert report["has_identifier"] is True
    assert 0.0 < report["score"] < 1.0


def test_quality_report_score_is_the_documented_weighted_mean() -> None:
    accumulator, _ = build_accumulator()
    report = accumulator.report()
    expected = (
        0.25 * report["completeness"]
        + 0.35 * report["validity"]
        + 0.20 * report["uniqueness"]
        + 0.20 * report["consistency"]
    )
    assert report["score"] == round(expected, 4)


def test_quality_report_without_identifier_columns() -> None:
    targets = [
        TargetColumn(source="name", name="name", type="string", required=False, unique=False),
    ]
    accumulator = QualityAccumulator(targets)
    accumulator.add(validate_row(["Widget"], targets))
    report = accumulator.report()
    assert report["has_identifier"] is False
    assert report["uniqueness"] == 1.0
    assert report["score"] == 1.0


def test_quality_report_column_breakdown() -> None:
    accumulator, _ = build_accumulator()
    columns = {column["name"]: column for column in accumulator.report()["columns"]}

    assert columns["id"]["nulls"] == 1
    assert columns["id"]["filled"] == 3
    assert columns["id"]["duplicates"] == 1
    assert columns["id"]["type_errors"] == 0

    assert columns["amount"]["filled"] == 3
    assert columns["amount"]["type_errors"] == 1
