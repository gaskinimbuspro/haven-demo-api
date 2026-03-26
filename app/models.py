import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class CategoryEnum(str, enum.Enum):
    pothole = "pothole"
    streetlight = "streetlight"
    park = "park"
    waste = "waste"
    other = "other"


class StatusEnum(str, enum.Enum):
    open = "open"
    in_progress = "in_progress"
    resolved = "resolved"
    closed = "closed"


class PriorityEnum(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"
    urgent = "urgent"


class ServiceRequest(Base):
    __tablename__ = "service_requests"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[CategoryEnum] = mapped_column(
        Enum(CategoryEnum, values_callable=lambda e: [x.value for x in e]),
        nullable=False,
    )
    status: Mapped[StatusEnum] = mapped_column(
        Enum(StatusEnum, values_callable=lambda e: [x.value for x in e]),
        nullable=False,
        default=StatusEnum.open,
    )
    priority: Mapped[PriorityEnum] = mapped_column(
        Enum(PriorityEnum, values_callable=lambda e: [x.value for x in e]),
        nullable=False,
        default=PriorityEnum.medium,
    )
    reporter_name: Mapped[str] = mapped_column(String(150), nullable=False)
    reporter_email: Mapped[str] = mapped_column(String(255), nullable=False)
    location: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )

    status_updates: Mapped[list["StatusUpdate"]] = relationship(
        back_populates="service_request", cascade="all, delete-orphan", order_by="StatusUpdate.created_at"
    )


class StatusUpdate(Base):
    __tablename__ = "status_updates"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("service_requests.id", ondelete="CASCADE"), nullable=False
    )
    old_status: Mapped[StatusEnum] = mapped_column(
        Enum(StatusEnum, values_callable=lambda e: [x.value for x in e]),
        nullable=False,
    )
    new_status: Mapped[StatusEnum] = mapped_column(
        Enum(StatusEnum, values_callable=lambda e: [x.value for x in e]),
        nullable=False,
    )
    comment: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    service_request: Mapped["ServiceRequest"] = relationship(back_populates="status_updates")
