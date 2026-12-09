"""Enumerations shared across the DUO domain model.

B2B and B2C differences stay explicit: e.g. `customers` (B2C) and `accounts`
(B2B) are separate entities with separate statuses.
"""

from __future__ import annotations

from enum import StrEnum

__all__ = [
    "AccountStatus",
    "BusinessModel",
    "DatasetKind",
    "ExperimentStatus",
    "FeatureStage",
    "ImportSourceType",
    "ImportStatus",
    "MemberRole",
    "ModelRunStatus",
    "ModelTaskType",
    "Priority",
    "RecommendationStatus",
    "RoadmapStatus",
    "StoryStatus",
    "StrEnum",
    "SubscriptionStatus",
    "TransactionStatus",
]


class BusinessModel(StrEnum):
    B2B = "b2b"
    B2C = "b2c"


class MemberRole(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    ANALYST = "analyst"
    VIEWER = "viewer"


class DatasetKind(StrEnum):
    CUSTOMERS = "customers"
    PRODUCTS = "products"
    TRANSACTIONS = "transactions"
    ACCOUNTS = "accounts"
    SUBSCRIPTIONS = "subscriptions"
    EVENTS = "events"
    COMPETITORS = "competitors"
    FEATURES = "features"
    CUSTOM = "custom"


class ImportSourceType(StrEnum):
    CSV = "csv"
    EXCEL = "excel"
    SQLITE = "sqlite"
    POSTGRES = "postgres"
    REST_API = "rest_api"
    EVENTS = "events"
    MANUAL = "manual"


class ImportStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class TransactionStatus(StrEnum):
    PENDING = "pending"
    PAID = "paid"
    REFUNDED = "refunded"
    CANCELLED = "cancelled"
    FAILED = "failed"


class AccountStatus(StrEnum):
    PROSPECT = "prospect"
    ACTIVE = "active"
    ON_HOLD = "on_hold"
    CHURNED = "churned"


class SubscriptionStatus(StrEnum):
    TRIAL = "trial"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    CANCELLED = "cancelled"
    ENDED = "ended"


class RecommendationStatus(StrEnum):
    DETECTED = "detected"
    REVIEWED = "reviewed"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    IMPLEMENTED = "implemented"
    OUTCOME_MEASURED = "outcome_measured"


class Priority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ModelTaskType(StrEnum):
    FORECASTING = "forecasting"
    CLASSIFICATION = "classification"
    REGRESSION = "regression"
    ANOMALY_DETECTION = "anomaly_detection"


class ModelRunStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class FeatureStage(StrEnum):
    IDEA = "idea"
    PLANNED = "planned"
    IN_PROGRESS = "in_progress"
    RELEASED = "released"
    RETIRED = "retired"


class StoryStatus(StrEnum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"


class RoadmapStatus(StrEnum):
    PLANNED = "planned"
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class ExperimentStatus(StrEnum):
    DRAFT = "draft"
    RUNNING = "running"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
