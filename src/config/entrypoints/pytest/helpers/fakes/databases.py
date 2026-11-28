"""What stands behind the database factories in a test process: nothing live.

Installed once by the test entrypoint, before any module under test is imported, so a test never has to know.

Redis is fakeredis, put in place one level above the config: the `Redis` classes the config module imports are the
fake ones, so every client it builds (`from_url`, sync or async) lands on an in-memory server keyed by the URL - the
dramatiq broker, its result backend and the cache alike. `config.databases.redis` takes the classes by name when it is
imported, so the swap only works before that: imported earlier, the config would build real clients, and the reset
after every test would flush a real server. `install_fake_databases` refuses to run once that has happened.

Kafka is in memory one level below the config (`ddkafka.testing.use_in_memory_kafka`): the producer ddkafka builds
keeps every record in memory by topic, so the application's own `kafka_producer_impl` produces as it does in
production. A test that cares what was produced reads it back with `InMemoryKafkaProducer.produced`; any other test
never knows it happened. A consumer is refused: the loop that reads a topic is wiring around the library, which is
not tested.

Postgres, ClickHouse and Aerospike are reached only through repositories, and above its own tests a repository is
mocked, so a real one being reached is reported as such rather than as a connection timeout. Postgres is refused at
the engine, not at the session: an application opens a unit of work (`async with postgres_session_factory()`)
around its repository calls, and that costs no connection until a query runs. ClickHouse and Aerospike connect when
their client is made, so they are refused there.

The `reset_databases` fixture (helpers/fixtures) empties Redis and Kafka after every test.
"""

import sys
from typing import Any

import fakeredis
import fakeredis.aioredis
import redis
import redis.asyncio
from sqlalchemy import event

from ddkafka.testing import use_in_memory_kafka

from config.databases.aerospike import aerospike_client_registries
from config.databases.clickhouse import clickhouse_client_registries
from config.databases.postgres import postgres_engines

REDIS_CONFIG_MODULE = 'config.databases.redis'


def _refuse(database: str) -> Any:
    def create(*args: Any, **kwargs: Any) -> Any:  # noqa: ARG001
        raise RuntimeError(
            f'No {database} in a test process: it is reached only through repositories - mock the repository '
            '(dddesign.unittest.magic_mock.MagicMock(spec=...))'
        )

    return create


def install_fake_databases() -> None:
    """Run once, before the modules under test are imported."""
    if REDIS_CONFIG_MODULE in sys.modules:
        raise RuntimeError(
            f'{REDIS_CONFIG_MODULE} was imported before the fake Redis was installed and holds the real Redis classes: '
            'install the fake databases in the test entrypoint before anything imports the config'
        )
    redis.Redis = fakeredis.FakeRedis  # type: ignore[assignment]
    redis.asyncio.Redis = fakeredis.aioredis.FakeRedis  # type: ignore[assignment]
    use_in_memory_kafka()
    for engine in postgres_engines.values():
        event.listen(engine.sync_engine, 'do_connect', _refuse('Postgres'))
    for database, registries in (('ClickHouse', clickhouse_client_registries), ('Aerospike', aerospike_client_registries)):
        for registry in registries.values():
            registry.create_func = _refuse(database)
