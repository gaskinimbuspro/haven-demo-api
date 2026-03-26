import logging

from fastapi import APIRouter
from sqlalchemy import text

from app.database import async_session
from app.rabbitmq import is_connected as rabbitmq_is_connected
from app.redis_client import get_redis
from app.schemas import HealthResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Check connectivity to all backing services."""
    services: dict[str, str] = {}

    # Database check
    try:
        async with async_session() as session:
            await session.execute(text("SELECT 1"))
        services["database"] = "ok"
    except Exception as e:
        logger.warning("Health check - database unavailable: %s", e)
        services["database"] = "unavailable"

    # Redis check
    redis_client = get_redis()
    if redis_client:
        try:
            await redis_client.ping()
            services["redis"] = "ok"
        except Exception as e:
            logger.warning("Health check - redis unavailable: %s", e)
            services["redis"] = "unavailable"
    else:
        services["redis"] = "unavailable"

    # RabbitMQ check
    if rabbitmq_is_connected():
        services["rabbitmq"] = "ok"
    else:
        services["rabbitmq"] = "unavailable"

    # Overall status
    all_ok = all(v == "ok" for v in services.values())
    status = "healthy" if all_ok else "degraded"

    return HealthResponse(status=status, services=services)
