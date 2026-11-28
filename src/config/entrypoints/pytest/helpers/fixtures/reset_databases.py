from collections.abc import AsyncIterator

import pytest_asyncio

from ddkafka.testing import InMemoryKafkaProducer

from config.databases.redis import RedisConnectionAlias, redis_client_factory
from config.entrypoints.pytest.helpers.fakes.feature_flags import reset_fake_feature_flags


@pytest_asyncio.fixture(autouse=True)
async def reset_databases() -> AsyncIterator[None]:
    """After every test, what it left in the stand-ins of the databases is gone: the application's Redis keys, the
    Kafka records, the feature flags.

    The one `autouse` fixture: it hands the test nothing and means nothing to it. The clients stay open - each event
    loop has a client of its own (`process_loop_scope`) and every test runs its own loop. Async for that reason: the
    Redis client of the test's loop is the one that empties its server. The dramatiq queues are left alone, nothing
    reads them back.
    """
    yield
    for alias in RedisConnectionAlias:
        async with redis_client_factory(alias=alias) as client:
            await client.flushall()
    InMemoryKafkaProducer.clear()
    reset_fake_feature_flags()
