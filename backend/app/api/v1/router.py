from fastapi import APIRouter

from app.api.v1 import ai, audit, auth, communications, customers, dashboard, follow_ups, integration, orders, tags

api_router = APIRouter()
for module in (auth, dashboard, customers, tags, orders, communications, follow_ups, integration, ai, audit):
    api_router.include_router(module.router)
