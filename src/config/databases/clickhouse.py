from functools import partial

from clickhouse_connect import create_async_client
from clickhouse_connect.driver import AsyncClient

from dddesign.structure.domains.constants import BaseEnum
from ddutils.connections import ConnectionManager, ConnectionManagerFactory
from ddutils.scoped_registry import ScopedRegistry, process_loop_scope

from config.settings import settings


class ClickhouseConnectionAlias(str, BaseEnum):
    """Cluster to run a query against, chosen per call like Postgres' `postgres_session_factory(alias=...)`."""

    PRIMARY = 'primary'

    @property
    def url(self) -> str:
        urls = {
            ClickhouseConnectionAlias.PRIMARY: settings.CLICKHOUSE_URL,
        }
        return str(urls[self])


async def _create_client(alias: ClickhouseConnectionAlias) -> AsyncClient:
    return await create_async_client(dsn=alias.url)


def _build_client_registry(alias: ClickhouseConnectionAlias) -> ScopedRegistry[AsyncClient]:
    # One client per process and loop: `AsyncClient` runs on an aiohttp session, which binds to the loop it was opened
    # in. The client is itself a pool (an aiohttp connector) and carries no per-task state (`create_async_client` leaves
    # `autogenerate_session_id` off, so concurrent queries never share a ClickHouse session); it lives until
    # `clickhouse_client_factory.close()` on shutdown.
    return ScopedRegistry[AsyncClient](
        create_func=partial(_create_client, alias), scope_func=process_loop_scope, destructor_method_name='close'
    )


clickhouse_client_registries: dict[ClickhouseConnectionAlias, ScopedRegistry[AsyncClient]] = {
    alias: _build_client_registry(alias) for alias in ClickhouseConnectionAlias
}


# `async with clickhouse_client_factory() as client`, or `(alias=ClickhouseConnectionAlias.PRIMARY)` to pick the cluster;
# the default `ConnectionManager` hands out the client of the current process and loop and closes nothing on exit.
# `clickhouse_client_factory.close()` on shutdown closes the clients of the current loop.
clickhouse_client_factory: ConnectionManagerFactory[ClickhouseConnectionAlias, AsyncClient, ConnectionManager[AsyncClient]] = (
    ConnectionManagerFactory(
        clickhouse_client_registries,
        default=ClickhouseConnectionAlias.PRIMARY,
        connection_manager_class=ConnectionManager[AsyncClient],
    )
)
