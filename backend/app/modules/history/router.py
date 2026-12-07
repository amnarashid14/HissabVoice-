"""HTTP routes for unified business audit history timeline."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_business_context
from app.database.connection import get_db_session
from app.modules.business.service import BusinessContext
from app.modules.history.schemas import HistoryEventResponse
from app.modules.history.service import HistoryService

router = APIRouter(prefix="/history", tags=["history"])


@router.get(
    "/timeline",
    response_model=list[HistoryEventResponse],
    summary="Get chronological audit timeline of stock movements and voice commands",
)
async def get_audit_timeline(
    limit: int = Query(default=30, ge=1, le=100),
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> list[HistoryEventResponse]:
    service = HistoryService(session)
    return await service.get_audit_timeline(context.business.id, limit=limit)
