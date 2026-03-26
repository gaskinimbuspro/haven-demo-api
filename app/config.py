import os
from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings with dual-mode configuration.

    Priority: direct URL env vars first, then construct from individual keys.
    """

    # Application
    port: int = 8000
    cors_origins: str = "*"
    log_level: str = "info"

    # PostgreSQL - direct URL or CNPG operator secrets
    database_url: str | None = None
    # CNPG operator injects "uri" key
    uri: str | None = None
    pghost: str | None = None
    pgport: int = 5432
    pgdatabase: str = "haven_demo"
    pguser: str = "postgres"
    pgpassword: str = ""

    # Redis - direct URL or individual keys
    redis_url: str | None = None
    redis_host: str = "localhost"
    redis_port: int = 6379

    # RabbitMQ - direct URL or individual keys
    rabbitmq_url: str | None = None
    rabbitmq_host: str = "localhost"
    rabbitmq_port: int = 5672
    default_user: str = "guest"
    default_pass: str = "guest"

    model_config = {"env_file": ".env", "extra": "ignore"}

    @property
    def async_database_url(self) -> str:
        """Resolve the async database URL from available configuration."""
        if self.database_url:
            url = self.database_url
        elif self.uri:
            url = self.uri
        elif self.pghost:
            url = f"postgresql://{self.pguser}:{self.pgpassword}@{self.pghost}:{self.pgport}/{self.pgdatabase}"
        else:
            url = f"postgresql://{self.pguser}:{self.pgpassword}@localhost:{self.pgport}/{self.pgdatabase}"

        # Ensure we use the asyncpg driver
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        elif url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+asyncpg://", 1)
        return url

    @property
    def sync_database_url(self) -> str:
        """Resolve the sync database URL for Alembic migrations."""
        url = self.async_database_url
        return url.replace("postgresql+asyncpg://", "postgresql://", 1)

    @property
    def resolved_redis_url(self) -> str:
        """Resolve the Redis URL from available configuration."""
        if self.redis_url:
            return self.redis_url
        return f"redis://{self.redis_host}:{self.redis_port}/0"

    @property
    def resolved_rabbitmq_url(self) -> str:
        """Resolve the RabbitMQ URL from available configuration."""
        if self.rabbitmq_url:
            return self.rabbitmq_url
        return f"amqp://{self.default_user}:{self.default_pass}@{self.rabbitmq_host}:{self.rabbitmq_port}/"


@lru_cache
def get_settings() -> Settings:
    return Settings()
