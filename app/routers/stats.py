import logging

from fastapi import APIRouter, Depends
from sqlalchemy import case, extract, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import CategoryEnum, ServiceRequest, StatusEnum
from app.redis_client import cache_get, cache_set
from app.schemas import StatsResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["stats"])


@router.get("/stats", response_model=StatsResponse)
async def get_stats(db: AsyncSession = Depends(get_db)):
    """Get dashboard statistics. Cached in Redis for 60 seconds."""
    # Try cache first
    cached = await cache_get("stats")
    if cached:
        return StatsResponse(**cached)

    # Total requests
    total_result = await db.execute(select(func.count(ServiceRequest.id)))
    total = total_result.scalar_one()

    # By status
    status_query = select(
        ServiceRequest.status, func.count(ServiceRequest.id)
    ).group_by(ServiceRequest.status)
    status_result = await db.execute(status_query)
    by_status = {row[0].value: row[1] for row in status_result.all()}
    # Ensure all statuses present
    for s in StatusEnum:
        by_status.setdefault(s.value, 0)

    # By category
    category_query = select(
        ServiceRequest.category, func.count(ServiceRequest.id)
    ).group_by(ServiceRequest.category)
    category_result = await db.execute(category_query)
    by_category = {row[0].value: row[1] for row in category_result.all()}
    # Ensure all categories present
    for c in CategoryEnum:
        by_category.setdefault(c.value, 0)

    # Average resolution time (hours) for resolved/closed requests
    avg_query = select(
        func.avg(
            extract("epoch", ServiceRequest.resolved_at) - extract("epoch", ServiceRequest.created_at)
        )
    ).where(ServiceRequest.resolved_at.isnot(None))
    avg_result = await db.execute(avg_query)
    avg_seconds = avg_result.scalar_one()
    avg_resolution_hours = round(avg_seconds / 3600, 2) if avg_seconds else None

    response = StatsResponse(
        total_requests=total,
        by_status=by_status,
        by_category=by_category,
        avg_resolution_hours=avg_resolution_hours,
    )

    # Cache for 60s
    await cache_set("stats", response.model_dump(mode="json"), ttl=60)

    return response
