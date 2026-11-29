from pathlib import Path
from typing import Any

from ddsql.adapter import Adapter, AdapterDescriptor
from ddsql.serializers.clickhouse import ClickhouseSerializer
from ddsql.serializers.postgres import PostgresSerializer
from ddsql.sqlbase import SQLBase

from config.databases.clickhouse import clickhouse_client_factory
from config.databases.postgres import postgres_session_factory
from config.settings import settings

# Root of the file-based SQL templates: `Query(model=..., path=SQL_TEMPLATES_DIR / '<context>' / '<name>.sql')`
SQL_TEMPLATES_DIR = Path(settings.ROOT_DIR) / 'templates' / 'sql'


class PostgresAdapter(Adapter):
    serializer: PostgresSerializer = PostgresSerializer()

    async def _execute(self) -> list[dict[str, Any]]:
        async with postgres_session_factory(alias=self.alias) as postgres_session:
            query = await self.get_query()
            # The query is complete SQL and goes to the driver as it is: `text(query)` would read a `:name` inside
            # a string literal as a bind parameter, and the driver a `%` as a placeholder of its own
            connection = await postgres_session.connection()
            result = await connection.exec_driver_sql(query, execution_options={'no_parameters': True})
            return [dict(zip(result.keys(), row, strict=False)) for row in result.fetchall()]


class ClickhouseAdapter(Adapter):
    serializer: ClickhouseSerializer = ClickhouseSerializer()

    async def _execute(self) -> list[dict[str, Any]]:
        async with clickhouse_client_factory(alias=self.alias) as client:
            query = await self.get_query()
            result = await client.query(query)
            return [dict(zip(result.column_names, row, strict=False)) for row in result.result_rows]


class SQL(SQLBase):
    postgres: PostgresAdapter = AdapterDescriptor(adapter_class=PostgresAdapter)  # type: ignore
    clickhouse: ClickhouseAdapter = AdapterDescriptor(adapter_class=ClickhouseAdapter)  # type: ignore
