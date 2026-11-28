"""The dramatiq broker and the task facade, declared only.

Importing this costs nothing but the config: no task module is imported here, so an application
may import the facade to send a task without pulling every other context in behind it (the task
sweep imports every application, which is how an import cycle used to start). `startup.py` next
to this is what a process runs on start; a process that sends a task without having run it gets
the sweep on first use, see `BaseDramatiqFacade.broker`.
"""

import dramatiq
from dramatiq.brokers.redis import RedisBroker
from dramatiq.middleware import AgeLimit, AsyncIO, Callbacks, CurrentMessage, Pipelines, Retries, TimeLimit
from dramatiq.results import Results
from dramatiq.results.backends.redis import RedisBackend

from config.databases.redis import redis_dramatiq_broker_client, redis_dramatiq_result_client
from config.databases.services.connections import close_connections
from config.logging.log_properties import log_properties_registry
from config.settings import settings

from share.dramatiq.actor_middlewares import LogPropertiesManagerMiddleware, SentryTagsMiddleware, TaskLoggingMiddleware
from share.dramatiq.facade import BaseDramatiqFacade
from share.dramatiq.middleware.async_shutdown import AsyncShutdown
from share.dramatiq.middleware.health_check import HealthCheck
from share.dramatiq.middleware.prometheus import PrometheusMetrics

result_backend = RedisBackend(client=redis_dramatiq_result_client)
result_middleware = Results(
    backend=result_backend,
    result_ttl=10 * 60 * 1000,  # 10 minutes in ms
)

broker = RedisBroker(
    client=redis_dramatiq_broker_client,
    dead_message_ttl=24 * 60 * 60 * 1000,  # 24 hours in ms
    middleware=[
        AsyncIO(),
        AgeLimit(),
        TimeLimit(),
        Callbacks(),
        Retries(),
        CurrentMessage(),
        Pipelines(),
        PrometheusMetrics(),
        HealthCheck(),
        result_middleware,
        AsyncShutdown(close_connections),
    ],
)

dramatiq.set_broker(broker)


class DramatiqFacade(BaseDramatiqFacade):
    base_dir = settings.ROOT_DIR
    module_pattern = 'app.*.infrastructure.ports.tasks'
    actor_middlewares = (
        LogPropertiesManagerMiddleware(log_properties_registry),
        SentryTagsMiddleware(log_properties_registry),
        TaskLoggingMiddleware(),
    )


dramatiq_facade_impl = DramatiqFacade()
