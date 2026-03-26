import logging
import math
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models import CategoryEnum, ServiceRequest, StatusEnum, StatusUpdate
from app.rabbitmq import QUEUE_CREATED, QUEUE_STATUS_CHANGED, publish_message
from app.redis_client import cache_delete, cache_delete_pattern, cache_get, cache_set
from app.schemas import (
    PaginatedResponse,
    ServiceRequestCreate,
    ServiceRequestDetail,
    ServiceRequestResponse,
    ServiceRequestUpdate,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["requests"])


@router.get("/categories")
async def list_categories():
    """List all valid categories."""
    return [{"value": c.value, "label": c.value.replace("_", " ").title()} for c in CategoryEnum]


@router.get("/requests", response_model=PaginatedResponse)
async def list_requests(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    status: StatusEnum | None = None,
    category: CategoryEnum | None = None,
    db: AsyncSession = Depends(get_db),
):
    """List service requests with pagination and optional filters."""
    # Build query
    query = select(ServiceRequest)
    count_query = select(func.count(ServiceRequest.id))

    if status:
        query = query.where(ServiceRequest.status == status)
        count_query = count_query.where(ServiceRequest.status == status)
    if category:
        query = query.where(ServiceRequest.category == category)
        count_query = count_query.where(ServiceRequest.category == category)

    # Get total count
    total_result = await db.execute(count_query)
    total = total_result.scalar_one()

    # Paginate
    offset = (page - 1) * per_page
    query = query.order_by(ServiceRequest.created_at.desc()).offset(offset).limit(per_page)

    result = await db.execute(query)
    items = result.scalars().all()

    return PaginatedResponse(
        items=[ServiceRequestResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        per_page=per_page,
        pages=math.ceil(total / per_page) if total > 0 else 0,
    )


@router.post("/requests", response_model=ServiceRequestResponse, status_code=201)
async def create_request(
    payload: ServiceRequestCreate,
    db: AsyncSession = Depends(get_db),
):
    """Create a new service request."""
    request_obj = ServiceRequest(
        title=payload.title,
        description=payload.description,
        category=payload.category,
        priority=payload.priority,
        status=StatusEnum.open,
        reporter_name=payload.reporter_name,
        reporter_email=payload.reporter_email,
        location=payload.location,
    )
    db.add(request_obj)
    await db.flush()
    await db.refresh(request_obj)

    # Invalidate stats cache
    await cache_delete("stats")
    await cache_delete_pattern("requests:*")

    # Publish to RabbitMQ
    await publish_message(QUEUE_CREATED, {
        "event": "service_request.created",
        "request_id": str(request_obj.id),
        "title": request_obj.title,
        "category": request_obj.category.value,
        "priority": request_obj.priority.value,
        "reporter_name": request_obj.reporter_name,
        "location": request_obj.location,
    })

    logger.info("Created service request %s: %s", request_obj.id, request_obj.title)
    return ServiceRequestResponse.model_validate(request_obj)


@router.get("/requests/{request_id}", response_model=ServiceRequestDetail)
async def get_request(
    request_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """Get a service request with its status history."""
    # Try cache first
    cache_key = f"requests:{request_id}"
    cached = await cache_get(cache_key)
    if cached:
        return ServiceRequestDetail(**cached)

    query = (
        select(ServiceRequest)
        .where(ServiceRequest.id == request_id)
        .options(selectinload(ServiceRequest.status_updates))
    )
    result = await db.execute(query)
    request_obj = result.scalar_one_or_none()

    if not request_obj:
        raise HTTPException(status_code=404, detail="Service request not found")

    response = ServiceRequestDetail.model_validate(request_obj)

    # Cache for 30s
    await cache_set(cache_key, response.model_dump(mode="json"), ttl=30)

    return response


@router.patch("/requests/{request_id}", response_model=ServiceRequestResponse)
async def update_request(
    request_id: uuid.UUID,
    payload: ServiceRequestUpdate,
    db: AsyncSession = Depends(get_db),
):
    """Update a service request. Status changes create a StatusUpdate record."""
    query = select(ServiceRequest).where(ServiceRequest.id == request_id)
    result = await db.execute(query)
    request_obj = result.scalar_one_or_none()

    if not request_obj:
        raise HTTPException(status_code=404, detail="Service request not found")

    update_data = payload.model_dump(exclude_unset=True)
    status_comment = update_data.pop("status_comment", None) or ""

    # Handle status change
    new_status = update_data.get("status")
    old_status = request_obj.status

    if new_status and new_status != old_status:
        # Create status update record
        status_update = StatusUpdate(
            request_id=request_id,
            old_status=old_status,
            new_status=new_status,
            comment=status_comment,
        )
        db.add(status_update)

        # Set resolved_at timestamp
        if new_status == StatusEnum.resolved and old_status != StatusEnum.resolved:
            update_data["resolved_at"] = datetime.now(timezone.utc)
        elif new_status != StatusEnum.resolved and old_status == StatusEnum.resolved:
            update_data["resolved_at"] = None

        # Publish status change to RabbitMQ
        await publish_message(QUEUE_STATUS_CHANGED, {
            "event": "service_request.status_changed",
            "request_id": str(request_id),
            "old_status": old_status.value,
            "new_status": new_status.value,
            "comment": status_comment,
        })

    # Apply updates
    for key, value in update_data.items():
        setattr(request_obj, key, value)

    await db.flush()
    await db.refresh(request_obj)

    # Invalidate caches
    await cache_delete(f"requests:{request_id}")
    await cache_delete("stats")

    logger.info("Updated service request %s", request_id)
    return ServiceRequestResponse.model_validate(request_obj)


@router.delete("/requests/{request_id}", status_code=204)
async def delete_request(
    request_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """Delete a service request."""
    query = select(ServiceRequest).where(ServiceRequest.id == request_id)
    result = await db.execute(query)
    request_obj = result.scalar_one_or_none()

    if not request_obj:
        raise HTTPException(status_code=404, detail="Service request not found")

    await db.delete(request_obj)

    # Invalidate caches
    await cache_delete(f"requests:{request_id}")
    await cache_delete("stats")

    logger.info("Deleted service request %s", request_id)
