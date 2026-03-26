import asyncio
import json
import logging
from typing import Any

import aio_pika
from aio_pika.abc import AbstractIncomingMessage

from app.config import get_settings

logger = logging.getLogger(__name__)

_connection: aio_pika.abc.AbstractRobustConnection | None = None
_channel: aio_pika.abc.AbstractChannel | None = None
_consumer_task: asyncio.Task | None = None

QUEUE_CREATED = "service_requests.created"
QUEUE_STATUS_CHANGED = "service_requests.status_changed"


async def connect_rabbitmq() -> None:
    """Initialize the RabbitMQ connection, channel, and queues."""
    global _connection, _channel
    settings = get_settings()
    try:
        _connection = await aio_pika.connect_robust(
            settings.resolved_rabbitmq_url,
            timeout=10,
        )
        _channel = await _connection.channel()

        # Declare queues (idempotent)
        await _channel.declare_queue(QUEUE_CREATED, durable=True)
        await _channel.declare_queue(QUEUE_STATUS_CHANGED, durable=True)

        logger.info("RabbitMQ connected: %s", settings.resolved_rabbitmq_url)
    except Exception as e:
        logger.warning("RabbitMQ connection failed (app will run without messaging): %s", e)
        _connection = None
        _channel = None


async def close_rabbitmq() -> None:
    """Close the RabbitMQ connection."""
    global _connection, _channel, _consumer_task
    if _consumer_task and not _consumer_task.done():
        _consumer_task.cancel()
        try:
            await _consumer_task
        except asyncio.CancelledError:
            pass
        _consumer_task = None

    if _connection:
        await _connection.close()
        _connection = None
        _channel = None
        logger.info("RabbitMQ connection closed")


async def publish_message(queue_name: str, body: dict[str, Any]) -> None:
    """Publish a message to a queue. Silently fails if RabbitMQ unavailable."""
    if _channel is None:
        logger.debug("RabbitMQ unavailable, skipping publish to '%s'", queue_name)
        return
    try:
        message = aio_pika.Message(
            body=json.dumps(body, default=str).encode(),
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
        )
        await _channel.default_exchange.publish(message, routing_key=queue_name)
        logger.info("Published message to '%s': %s", queue_name, body.get("event", "unknown"))
    except Exception as e:
        logger.warning("RabbitMQ publish error for '%s': %s", queue_name, e)


async def _on_message(message: AbstractIncomingMessage) -> None:
    """Process an incoming RabbitMQ message."""
    async with message.process():
        try:
            body = json.loads(message.body.decode())
            logger.info(
                "Received message from '%s': event=%s, request_id=%s",
                message.routing_key or "unknown",
                body.get("event", "unknown"),
                body.get("request_id", "unknown"),
            )
        except Exception as e:
            logger.error("Error processing message: %s", e)


async def start_consumer() -> None:
    """Start consuming messages from all queues as a background task."""
    global _consumer_task
    if _channel is None:
        logger.debug("RabbitMQ unavailable, skipping consumer start")
        return

    async def _consume() -> None:
        try:
            queue_created = await _channel.get_queue(QUEUE_CREATED)
            queue_status = await _channel.get_queue(QUEUE_STATUS_CHANGED)

            await queue_created.consume(_on_message)
            await queue_status.consume(_on_message)

            logger.info("RabbitMQ consumer started for queues: %s, %s", QUEUE_CREATED, QUEUE_STATUS_CHANGED)

            # Keep the consumer running
            await asyncio.Future()
        except asyncio.CancelledError:
            logger.info("RabbitMQ consumer stopped")
        except Exception as e:
            logger.error("RabbitMQ consumer error: %s", e)

    _consumer_task = asyncio.create_task(_consume())


def is_connected() -> bool:
    """Check if RabbitMQ is connected."""
    return _connection is not None and not _connection.is_closed
