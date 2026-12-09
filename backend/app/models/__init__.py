"""ORM model registry.

Importing this package registers every table on `Base.metadata`, which is
what Alembic autogenerate uses to diff migrations.
"""

from app.models.audit import AuditLog
from app.models.b2b import Account, Contact, Subscription
from app.models.base import Base, TimestampMixin, WorkspaceScopedMixin, utcnow
from app.models.commerce import (
    Customer,
    InventoryRecord,
    Product,
    Transaction,
    TransactionItem,
)
from app.models.data import DataImport, Dataset, DatasetVersion
from app.models.decisions import Recommendation, RecommendationOutcome
from app.models.enums import (
    AccountStatus,
    BusinessModel,
    DatasetKind,
    ExperimentStatus,
    FeatureStage,
    ImportSourceType,
    ImportStatus,
    MemberRole,
    ModelRunStatus,
    ModelTaskType,
    Priority,
    RecommendationStatus,
    RoadmapStatus,
    StoryStatus,
    SubscriptionStatus,
    TransactionStatus,
)
from app.models.events import Event, Feature, FeatureEvent
from app.models.market import (
    Competitor,
    CompetitorPrice,
    CompetitorProduct,
    ReviewSentiment,
)
from app.models.ml import ModelRegistry, ModelRun, Prediction
from app.models.product import (
    Experiment,
    ExperimentResult,
    FeatureRequest,
    ProductRoadmap,
    UserStory,
)
from app.models.user import User
from app.models.workspace import BusinessProfile, Workspace, WorkspaceMember

__all__ = [
    "Account",
    "AccountStatus",
    "AuditLog",
    "Base",
    "BusinessModel",
    "BusinessProfile",
    "Competitor",
    "CompetitorPrice",
    "CompetitorProduct",
    "Contact",
    "Customer",
    "DataImport",
    "Dataset",
    "DatasetKind",
    "DatasetVersion",
    "Event",
    "Experiment",
    "ExperimentResult",
    "ExperimentStatus",
    "Feature",
    "FeatureEvent",
    "FeatureRequest",
    "FeatureStage",
    "ImportSourceType",
    "ImportStatus",
    "InventoryRecord",
    "MemberRole",
    "ModelRegistry",
    "ModelRun",
    "ModelRunStatus",
    "ModelTaskType",
    "Prediction",
    "Priority",
    "Product",
    "ProductRoadmap",
    "Recommendation",
    "RecommendationOutcome",
    "RecommendationStatus",
    "ReviewSentiment",
    "RoadmapStatus",
    "StoryStatus",
    "Subscription",
    "SubscriptionStatus",
    "TimestampMixin",
    "Transaction",
    "TransactionItem",
    "TransactionStatus",
    "User",
    "UserStory",
    "Workspace",
    "WorkspaceMember",
    "WorkspaceScopedMixin",
    "utcnow",
]
