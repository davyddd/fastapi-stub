from config.databases.aerospike import aerospike_client_factory
from config.databases.clickhouse import clickhouse_client_factory
from config.databases.kafka import kafka_producer_factory
from config.databases.postgres import postgres_session_factory
from config.databases.redis import redis_client_factory


async def close_connections() -> None:
    """Close every database client opened on the current loop.

    What a process runs on shutdown, after its last unit of work: the FastAPI lifespan, the dramatiq
    worker. The Kafka producer goes first - its buffer only reaches Kafka while the process runs.
    Postgres sessions are scoped to the task that opened them; the registry is cleared all the same.
    """
    await kafka_producer_factory.close()
    await redis_client_factory.close()
    await aerospike_client_factory.close()
    await clickhouse_client_factory.close()
    await postgres_session_factory.close()
