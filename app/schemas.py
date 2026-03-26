import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.models import CategoryEnum, PriorityEnum, StatusEnum


# --- ServiceRequest schemas ---


class ServiceRequestCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    description: str = Field(..., min_length=10)
    category: CategoryEnum
    priority: PriorityEnum = PriorityEnum.medium
    reporter_name: str = Field(..., min_length=1, max_length=150)
    reporter_email: str = Field(..., max_length=255)
    location: str = Field(..., min_length=1, max_length=500)


class ServiceRequestUpdate(BaseModel):
    title: str | None = Field(None, min_length=3, max_length=255)
    description: str | None = Field(None, min_length=10)
    category: CategoryEnum | None = None
    priority: PriorityEnum | None = None
    status: StatusEnum | None = None
    status_comment: str | None = Field(None, description="Comment for status change")
    location: str | None = Field(None, min_length=1, max_length=500)


class StatusUpdateResponse(BaseModel):
    id: uuid.UUID
    request_id: uuid.UUID
    old_status: StatusEnum
    new_status: StatusEnum
    comment: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ServiceRequestResponse(BaseModel):
    id: uuid.UUID
    title: str
    description: str
    category: CategoryEnum
    status: StatusEnum
    priority: PriorityEnum
    reporter_name: str
    reporter_email: str
    location: str
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None

    model_config = {"from_attributes": True}


class ServiceRequestDetail(ServiceRequestResponse):
    status_updates: list[StatusUpdateResponse] = []


class PaginatedResponse(BaseModel):
    items: list[ServiceRequestResponse]
    total: int
    page: int
    per_page: int
    pages: int


# --- Stats schemas ---


class StatsResponse(BaseModel):
    total_requests: int
    by_status: dict[str, int]
    by_category: dict[str, int]
    avg_resolution_hours: float | None


# --- Health schemas ---


class HealthResponse(BaseModel):
    status: str
    services: dict[str, str]
