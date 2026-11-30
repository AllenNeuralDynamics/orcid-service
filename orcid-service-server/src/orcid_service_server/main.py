"""Starts and runs a FastAPI Server"""

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi_cache import FastAPICache
from fastapi_cache.backends.inmemory import InMemoryBackend
from fastapi_cache.backends.redis import RedisBackend
from httpx import AsyncClient
from redis.asyncio import from_url
from redis.asyncio.retry import Retry
from redis.backoff import ExponentialBackoff
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError

from orcid_service_server import __version__ as service_version
from orcid_service_server.configs import settings
from orcid_service_server.route import router

# The log level can be set by adding an environment variable before launch.
log_level = os.getenv("LOG_LEVEL", "INFO")
logging.basicConfig(level=log_level)

description = """
## orcid-service

Service to resolve researcher names to ORCID iDs using the public ORCID
registry.

"""


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Init cache and add to lifespan of app"""
    # Shared by all lookups so they reuse connections to ORCID instead of
    # opening new ones for every lookup, e.g., when the metadata service
    # looks up everyone on a project at once.
    app.state.orcid_client = AsyncClient(
        base_url=settings.api_host.unicode_string(),
        headers={"Accept": "application/json"},
        timeout=settings.request_timeout,
    )
    if settings.redis_url is not None:
        # Time out instead of hanging if Redis is unreachable, and replace
        # dead connections (e.g., after a Redis restart) instead of failing
        redis = from_url(
            settings.redis_url.unicode_string(),
            socket_timeout=5,
            socket_connect_timeout=5,
            health_check_interval=30,
            retry=Retry(ExponentialBackoff(), 3),
            retry_on_error=[RedisConnectionError, RedisTimeoutError],
        )
        FastAPICache.init(RedisBackend(redis), prefix="fastapi-cache")
    else:
        FastAPICache.init(InMemoryBackend(), prefix="fastapi-cache")
    yield
    await app.state.orcid_client.aclose()


# noinspection PyTypeChecker
app = FastAPI(
    title="orcid-service",
    description=description,
    summary="Resolves researcher names to ORCID iDs.",
    version=service_version,
    lifespan=lifespan,
)

# noinspection PyTypeChecker
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

app.include_router(router)
