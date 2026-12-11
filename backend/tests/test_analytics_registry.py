"""Registry ↔ engine consistency: one definition per KPI, one implementation.

The registry is the platform's single source of truth (ADR-013), so these
tests fail the moment a metric is documented without being computable (or
computed without being documented), or when a metric's breakdowns point at a
dimension its business model does not have.
"""

from __future__ import annotations

from app.models.enums import BusinessModel
from app.services.analytics.engine import COMPUTE
from app.services.analytics.registry import (
    DEFAULT_SCORECARD,
    DIMENSIONS,
    KINDS,
    REGISTRY,
    UNITS,
    dimensions_for,
    get_metric,
    metrics_for,
)


def test_every_metric_declares_complete_metadata() -> None:
    for metric in REGISTRY.values():
        assert metric.key and metric.label and metric.description
        assert metric.formula, f"{metric.key} has no documented formula"
        assert metric.unit in UNITS, metric.key
        assert metric.kind in KINDS, metric.key
        assert metric.models, metric.key
        assert metric.category


def test_every_registered_metric_has_exactly_one_computer() -> None:
    # Both directions: nothing documented-but-missing, nothing orphaned.
    assert set(REGISTRY) == set(COMPUTE)


def test_breakdown_dimensions_exist_for_every_model_of_the_metric() -> None:
    for metric in REGISTRY.values():
        for dimension in metric.breakdowns:
            assert dimension in DIMENSIONS, f"{metric.key}: unknown '{dimension}'"
            for model in metric.models:
                assert model in DIMENSIONS[dimension], (
                    f"{metric.key} is for {model.value} but '{dimension}' "
                    f"only exists for {[m.value for m in DIMENSIONS[dimension]]}"
                )


def test_scorecard_defaults_exist_and_apply_to_their_model() -> None:
    for model, keys in DEFAULT_SCORECARD.items():
        assert keys, model
        for key in keys:
            metric = get_metric(key)
            assert metric is not None, key
            assert metric.applies_to(model), f"{key} not computable for {model.value}"


def test_b2c_and_b2c_catalogs_do_not_leak_across_models() -> None:
    b2c_keys = {metric.key for metric in metrics_for(BusinessModel.B2C)}
    b2b_keys = {metric.key for metric in metrics_for(BusinessModel.B2B)}
    assert "revenue" in b2c_keys and "mrr" not in b2c_keys
    assert "mrr" in b2b_keys and "revenue" not in b2b_keys
    # Both sides expose at least a handful of real metrics.
    assert len(b2c_keys) >= 8
    assert len(b2b_keys) >= 6


def test_dimensions_are_scoped_to_the_models_that_have_the_column() -> None:
    assert dimensions_for(BusinessModel.B2C) == ["channel", "country", "acquisition", "category"]
    assert dimensions_for(BusinessModel.B2B) == ["country", "segment", "plan"]


def test_derived_metrics_are_the_composed_ones() -> None:
    # Derived metrics are computed by combining other metrics (ratios and
    # differences). `arr` is deliberately absent: it is a *stock* metric
    # (a point-in-time run-rate) produced by scaling mrr, not a ratio.
    derived = {m.key for m in REGISTRY.values() if m.kind == "derived"}
    assert derived == {
        "aov",
        "margin_rate",
        "refund_rate",
        "net_revenue",
        "net_new_accounts",
        "churn_rate",
    }


def test_stock_and_flow_kinds_are_used_consistently() -> None:
    # Flow metrics are period sums; stock metrics are point-in-time values.
    revenue = get_metric("revenue")
    mrr = get_metric("mrr")
    customers_total = get_metric("customers_total")
    new_accounts = get_metric("new_accounts")
    assert revenue is not None and revenue.kind == "flow"
    assert mrr is not None and mrr.kind == "stock"
    assert customers_total is not None and customers_total.kind == "stock"
    assert new_accounts is not None and new_accounts.kind == "flow"
