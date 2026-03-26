import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.rabbitmq import close_rabbitmq, connect_rabbitmq, start_consumer
from app.redis_client import close_redis, connect_redis
from app.routers import health, requests, stats

settings = get_settings()

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle."""
    logger.info("Starting Municipal Service Request Tracker...")

    # Connect to Redis (non-blocking, app runs without it)
    await connect_redis()

    # Connect to RabbitMQ and start consumer (non-blocking)
    await connect_rabbitmq()
    await start_consumer()

    logger.info("Application started successfully")
    yield

    # Graceful shutdown
    logger.info("Shutting down...")
    await close_rabbitmq()
    await close_redis()
    logger.info("Shutdown complete")


app = FastAPI(
    title="Municipal Service Request Tracker",
    description="A demo application for tracking municipal service requests (potholes, streetlights, parks, etc.)",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS
origins = settings.cors_origins.split(",") if settings.cors_origins != "*" else ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(health.router)
app.include_router(requests.router, prefix="/api/v1")
app.include_router(stats.router, prefix="/api/v1")


@app.get("/")
async def root():
    return {
        "name": "Municipal Service Request Tracker",
        "version": "1.0.0",
        "docs": "/docs",
    }
