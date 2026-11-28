## Testing

Unit tests with pytest, run inside the application container. The test process is an entrypoint like the server
and the worker, the tests sit next to the code they cover, and every layer is tested on its own before the layer
above it reuses the result.

### Running

```shell
fab tests                                    # the whole suite, from /app/src
pytest                                       # the same, inside the container
pytest app/probe_context/tests               # one context
pytest app/probe_context/tests/applications  # one layer of it
pytest --cov --cov-config=pytest.toml        # with coverage, from the repository root
```

Configuration is `pytest.toml` in the repository root, next to the other tool configs: tests are `test_*.py` under
`src`, `src` is on the import path, every `async def test_*` runs on its own event loop (`asyncio_mode = auto`,
loop scope `function` for tests and fixtures). The same file carries the coverage settings, read only when asked
for: `pytest --cov --cov-config=pytest.toml` from the repository root.

### The test entrypoint

`config/entrypoints/pytest/conftest.py` lives with the other entrypoints and carries the name pytest's world gives
the file that sets a run up. It is loaded by `pytest.toml` as a plugin (`-p config.entrypoints.pytest.conftest`)
before collection starts, because pytest reads a `conftest.py` by itself only from the tree it collects, and this
one has to be in place before the first module under test is imported. For the same reason its directory is in
`norecursedirs`: found during collection, the file would be registered a second time, as a directory conftest,
where `pytest_plugins` is not allowed. There is no root `conftest.py`. The entrypoint does three things.

- **A fixed environment.** `config.settings` reads `src/config/.env`, which is not in git and locally may point at
  any stand. The entrypoint loads the committed template `src/config/init_dot_env` into the process before anything
  imports the settings; a process variable beats the `.env` file for pydantic-settings, so every run sees the same
  values. A variable already set in the process (by CI, by the shell) is kept.
- **Nothing live behind the process.** `helpers/fakes/databases.py`, `helpers/fakes/feature_flags.py` and
  `helpers/fakes/http.py` are installed right after the environment, and a test never has to know:
  - Redis is fakeredis one level above the config: the `Redis` classes `config.databases.redis` imports are the
    fake ones, so every client the config builds lands on an in-memory server keyed by the URL - the cache, the
    dramatiq broker and its result backend alike. The config takes the classes by name on import, so the swap has
    to come first: `install_fake_databases` refuses to run once `config.databases.redis` is imported, rather than
    leave real clients behind for the reset to flush.
  - Kafka is in memory one level below the config (`ddkafka.testing.use_in_memory_kafka`): the producer ddkafka
    builds keeps the records by topic, so the application's own `kafka_producer_impl` produces as in production. A
    test that cares what was produced reads it back with `InMemoryKafkaProducer.produced(topic, Model)`. A consumer
    is refused: the loop that reads a topic is wiring around the library, and wiring is not tested.
  - The feature flags are a dict: the application's `feature_flags` gets ddutils' `InMemoryFeatureFlagStorage`, and
    a test sets a flag the way an admin panel writes one: `await feature_flags.storage.put(name, FeatureFlagRecord(...))`.
  - Postgres, ClickHouse and Aerospike are reached only through repositories, so they refuse to connect, with a
    message saying to mock the repository. Postgres refuses at the engine: a unit of work opens without a
    connection, a query does not.
  - HTTP refuses the same way, every httpx request at the transport, with a message saying to mock the adapter or
    its answer. Above an adapter the adapter is mocked; the adapter's own test mocks the answer where the refusal
    sits and reads what was sent from the mock:
    `mock.patch.object(httpx.AsyncHTTPTransport, 'handle_async_request', return_value=httpx.Response(...))`.
- **One fixture.** `reset_databases`, the one `autouse` fixture, listed in `pytest_plugins`: after every test it
  empties the application's Redis, the Kafka topics and the feature flags, so nothing of one test is seen by the
  next. The clients stay open: each event loop has its own, and every test runs a loop of its own.

Nothing live is behind the modules under test: no database, no broker, no network, so the suite runs on the bare
image with no services beside it. The suite holds unit and component tests only; integration tests, the ones that
need a real Postgres, ClickHouse or Redis, are not part of it.

### Layout

Tests live in `tests/` at the root of the package they cover, mirroring its layout, a test module per module
(`test_probe.py` for `probe.py`). Every directory has an `__init__.py`.

```text
src/
├── config/entrypoints/pytest/
│   ├── conftest.py                          # the test entrypoint, loaded by pytest.toml
│   └── helpers/                             # global: what config wires for everyone, and whatever has no better home
│       ├── fakes/                           #   what stands behind the whole process, one per file
│       │   ├── databases.py                 #     fakeredis, ddkafka's in-memory Kafka, the rest refusing
│       │   ├── feature_flags.py             #     ddutils' InMemoryFeatureFlagStorage behind the application's flags
│       │   └── http.py                      #     every httpx request refused
│       └── fixtures/                        #   pytest fixtures, one per file
│           └── reset_databases.py           #     `reset_databases`: what a test left behind, emptied after it
└── app/probe_context/tests/
    ├── conftest.py                          # (when needed) hooks or markers of the context's own
    ├── helpers/                             # (when needed) the context's own fakes, fixtures and factories
    └── applications/test_probe.py           #   the application over mocks of everything it calls
```

Everything a test leans on and that is not itself under test sits in a `helpers/` package, apart from the
directories that mirror the code. Three kinds of helper, in three directories:

- **`fakes/`** are the stand-ins that are not mocks: what the entrypoint puts behind the whole process, the
  databases, the feature flags and the network refusal. A context has one only for a test that needs state carried
  from one call to the next and cannot be split into steps.
- **`fixtures/`** are pytest fixtures and nothing else, each one justified by its teardown, such as
  `reset_databases`, the one `autouse` fixture: it hands the test nothing and empties what the test left behind.
- **`factories/`** build an object and hand it over: a function returning a fresh instance (`order()`,
  `payment()`) or a constant for an identity that never changes (`PROJECT_ID`). Nothing to set up, nothing to tear
  down.

Helpers live where the thing they fake or build lives. What `config` wires for everyone (the databases, the
feature flags, HTTP) is faked in `config/entrypoints/pytest/helpers/`, beside the entrypoint; so is anything with no
better home. A context's own objects are built in its `tests/helpers/`. One file per fake, fixture or factory, named
by what it fakes or builds.

How each kind reaches a test differs. A fake or a factory is imported by the test that uses it, like any module. A
pytest fixture has to be registered, and the two levels register differently: the global ones are listed in the
entrypoint's `pytest_plugins`; a context's ones are imported by name into the context's `tests/conftest.py`
(`from app.order_context.tests.helpers.fixtures.redis import redis  # noqa: F401`), which pytest reads for every test
under it. `pytest_plugins` is not an option there: pytest rejects it in any `conftest.py` below the root. So a
`conftest.py` holds wiring only, those imports plus hooks and markers when the context has any, and exists only
when there is something to wire. Fixtures themselves are never written in it.

### Factories over fixtures

A pytest fixture is an argument that appears out of nowhere: the test's signature grows, and what each name
brings and why has to be looked up elsewhere. So the default is a factory, a plain function or constant imported
and called in the test:

```python
from app.order_context.tests.helpers.factories.order import PROJECT_ID, order

service = PriceOrderService(project_id=PROJECT_ID, order=order(currency='EUR'))
```

A mock is handed over explicitly too, through the constructor of what is under test.
What every test needs the same way is not a fixture but wiring of the process: the entrypoint installs it once
(the databases, the feature flags, the network) and `reset_databases` empties it after each test. A pytest
fixture of a test's own is reserved for what reads better with pytest doing the teardown, typed in the signature
and never `autouse`.

A factory returns a new object on every call and takes keyword overrides when a test needs a variation; a
module-level constant is for an identity that never changes (`PROJECT_ID`). Both are named by what they are, not
by how they are used.

### Bottom-up, one layer at a time

Tests are written from the bottom of the layer contract (`docs/conventions/IMPORTS.md`) upwards, and each layer is
covered completely before the next one starts: value objects and entities, then services, then adapters and
repositories, then applications. Ports are not tested: an HTTP endpoint or a dramatiq task only hands the request
to an application and its answer back, and the logic is below it.

A layer's tests prove that it works, and the layer above takes that as given: it gets the layer below as a mock
through the constructor, the way `dddesign` applications take their dependencies, and tests only its own logic.
The mock is `dddesign.unittest.magic_mock.MagicMock(spec=...)`: the spec lets it through the type check of the
application's field, refuses a method the real class has not got, and makes the async methods `AsyncMock`. What
the code reads is set as a return value; what it writes and sends is asserted:

```python
class Stand(NamedTuple):
    app: CheckoutApp
    payments: MagicMock


def build() -> Stand:
    payments = MagicMock(spec=PaymentAdapter)
    orders = MagicMock(spec=OrderRepository)
    orders.get.return_value = order()
    return Stand(CheckoutApp(payment_adapter=payments, order_repository=orders), payments)


stand = build()
await stand.app.checkout(...)
stand.payments.charge.assert_awaited_once_with(...)
```

The `NamedTuple` keeps the mocks typed as mocks: read through the application, `stand.app.payment_adapter` is a
`PaymentAdapter` to the type checker, and `assert_awaited_once_with` on its method does not type-check.

This is what keeps the suite small: a rule that is proven at the service level is not proven again through every
application that calls the service, and an application test fails only when the application is wrong. A test of
layer N that re-asserts the logic of layer N-1 is a leak, delete the assertion.

An application test runs one step from a given state: the entity the step starts from is built by a factory and
handed over as what the repository returns, and the outcome is read off that entity and off what was written and
sent. A case of several steps, an order placed, then paid, then refunded, is several tests, each starting where the
one before leaves off; the state machine itself is proven on the entity. An in-memory fake that carries state from
one call to the next is the exception, for a test that cannot be split that way.

The infrastructure itself is not mocked globally: a fake Postgres session or ClickHouse client would replace SQL
semantics, and a test on it proves only what the mock was told to return. Repositories are the boundary: above it a
repository is mocked, and the repository itself is proven against a real database by integration tests; what a
repository filters, the test of the application above it does not check again. The exception is infrastructure
with a faithful in-memory implementation (`fakeredis` for Redis, ddkafka's in-memory producer for Kafka): that is
swapped in once by the test entrypoint, one seam for every component that uses it, so locks and caches run for real
on top of it. HTTP has no such stand-in: the adapter is the boundary, mocked above it, and its own test mocks the
answer.

What this means for a new feature: the value object first, with every branch of its validation; the service on
top, with every outcome; the adapter's request building; then the application with mocks for what it calls.

### Writing a test

- **One behaviour per test**, named by it: `test_refund_keeps_the_fee`, not `test_refund_2`. The name is the only
  line a reader gets in a failure report.
- **Arrange, act, assert**, separated by a blank line; a test that needs a comment to explain its arrangement
  wants a builder.
- **Mock what is called, assert what comes out.** What the code reads from a dependency is the mock's
  `return_value`, or its `side_effect` for a failure; what the code writes and sends is what the test asserts. A
  read is asserted only when whom it asks is the point: the profile whose ids fill a URL, the project an order is
  looked up in. Asserting every call pins the order the code happens to use, and the test breaks on a refactor
  that changes no behaviour. ty checks the code's calls against the real classes, so a mock opens no hole there.
  In an adapter's own test `unittest.mock` stands for the other side of the network, the httpx transport.
- **Deterministic inputs.** Time, ids and randomness enter through arguments and builders, not through patching
  the clock: a rule that reads `utc_now()` inside is a rule that is hard to test, pass the moment in.
- **Tables are `parametrize`.** The same assertion over several inputs is one parametrized test with ids, not a
  loop in the body: a failure then names the case.
- **Test the behaviour, not the plumbing.** What a component decides and what it sends out is the subject; how
  many connections it opened, what it cached and when it evicted, whether a lock let a second run through, how a
  consumer loop reads its topic, which tasks it put on the broker are not, however testable they are. A private
  helper is covered through the method that calls it.
- **The same linters as the code.** Tests are checked by ruff, ty, import-linter and complexipy like everything
  else; a test module that needs a special-case exception is a test module to rewrite.
- **Modules named `test_*.py` are tests.** A module that merely contains a `Test...` class (a DTO, a service) is
  collected by pytest and warned about; name it by what it is.
