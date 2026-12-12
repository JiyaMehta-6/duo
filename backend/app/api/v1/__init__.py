"""API v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1 import (
    analytics,
    auth,
    business,
    customers,
    data_studio,
    decisions,
    health,
    market,
    predictive,
    product,
    studio,
    workspaces,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(workspaces.router)
api_router.include_router(data_studio.router)
api_router.include_router(analytics.router)
api_router.include_router(business.router)
api_router.include_router(customers.router)
api_router.include_router(product.router)
api_router.include_router(market.router)
api_router.include_router(predictive.router)
api_router.include_router(studio.router)
api_router.include_router(decisions.router)

__all__ = ["api_router"]
