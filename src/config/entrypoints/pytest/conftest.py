"""The test entrypoint: what a pytest process is wired to, next to the FastAPI, dramatiq and scheduler ones.

Named `conftest.py` as pytest's world names the file that sets a test run up, and loaded as a plugin by
`pytest.toml` (`-p config.entrypoints.pytest.conftest`) before collection starts: pytest reads a `conftest.py` by
itself only from the tree it collects, and this one has to be in place before the first module under test is
imported. The entrypoints beside it connect a process to its databases, brokers and logging; the test process gets
the opposite, a fixed environment and nothing live behind the modules under test: Redis and Kafka are in memory,
the feature flags a dict, Postgres, ClickHouse and Aerospike refuse to connect (`helpers/fakes/databases.py`,
`helpers/fakes/feature_flags.py`), and so does every HTTP request (`helpers/fakes/http.py`). The `reset_databases`
fixture empties what a test left behind.

Environment: `config.settings` reads `src/config/.env`, which is not in git and locally may point at any stand. The
committed template `src/config/init_dot_env` is loaded into the process first; a process variable beats the `.env`
file for pydantic-settings, so every run sees the same values whatever the developer's `.env` says. A variable
already set in the process (by CI, by the shell) is kept.

Test helpers come in three kinds, `fakes/`, `fixtures/`, `factories/`: `helpers/` beside this file for what config
wires for everyone (the databases, the feature flags, HTTP) and anything with no better home, `<context>/tests/helpers/`
for a context's own. The global pytest fixtures are registered below. See docs/conventions/TESTING.md.
"""

import os

from dotenv import load_dotenv

CONFIG_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # entrypoints/pytest/ -> config/

load_dotenv(os.path.join(CONFIG_DIR, 'init_dot_env'), override=False)

# After the environment, before anything under test: the settings are read on import of the
# database modules, and the swap has to be in place before the dramatiq config builds its broker.
from config.entrypoints.pytest.helpers.fakes.databases import install_fake_databases  # noqa: E402
from config.entrypoints.pytest.helpers.fakes.feature_flags import install_fake_feature_flags  # noqa: E402
from config.entrypoints.pytest.helpers.fakes.http import install_fake_http  # noqa: E402

install_fake_databases()
install_fake_feature_flags()
install_fake_http()

pytest_plugins = [
    'config.entrypoints.pytest.helpers.fixtures.reset_databases',
]
