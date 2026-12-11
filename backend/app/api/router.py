"""API v1 router aggregating feature module routers and health endpoints."""

from fastapi import APIRouter

from app.core.config import get_settings
from app.database.connection import check_database_health
from app.modules.analytics.report_exports import router as report_exports_router
from app.modules.analytics.restock import router as restock_router
from app.modules.analytics.router import router as analytics_router
from app.modules.analytics.sales_reports import router as reports_router
from app.modules.auth.router import router as auth_router
from app.modules.business.router import router as business_router
from app.modules.commands.router import router as commands_router
from app.modules.history.router import router as history_router
from app.modules.inventory.router import router as inventory_router
from app.modules.products.router import router as products_router
from app.modules.sales.router import router as sales_router
from app.modules.voice.router import router as voice_router
from app.shared.schemas import HealthResponse

api_router = APIRouter()


@api_router.get("/health", response_model=HealthResponse, tags=["health"])
async def health_check_v1() -> HealthResponse:
    """Report application and PostgreSQL connectivity status."""
    settings = get_settings()
    db_ok = await check_database_health()
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        environment=settings.app_env,
        database="connected" if db_ok else "unavailable",
    )


api_router.include_router(auth_router)
api_router.include_router(business_router)
api_router.include_router(products_router)
api_router.include_router(inventory_router)
api_router.include_router(commands_router)
api_router.include_router(analytics_router)
api_router.include_router(report_exports_router)
api_router.include_router(reports_router)
api_router.include_router(restock_router)
api_router.include_router(history_router)
api_router.include_router(sales_router)
api_router.include_router(voice_router)
