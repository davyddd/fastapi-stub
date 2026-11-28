from dddesign.unittest.magic_mock import MagicMock

from app.probe_context.applications.probe import ProbeApp
from app.probe_context.infrastructure.repositories.probe import ProbeRepository


async def test_readiness_asks_both_databases_for_their_version() -> None:
    repo = MagicMock(spec=ProbeRepository)

    await ProbeApp(repo=repo).readiness()

    repo.get_pg_version.assert_awaited_once_with()
    repo.get_ch_version.assert_awaited_once_with()
