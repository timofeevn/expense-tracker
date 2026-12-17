"""Сборка роутеров API версии 1."""

from fastapi import APIRouter

from app.api.routers import (
    analytics,
    auth,
    categories,
    export,
    groups,
    recurring,
    transactions,
)

api_router = APIRouter(prefix="/api/v1")
for module in (auth, categories, transactions, groups, analytics, recurring, export):
    api_router.include_router(module.router)
