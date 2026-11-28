"""HTTP in a test process: nothing reaches the network.

Every httpx client sends through its transport, and the transport is swapped once by the test entrypoint
(`install_fake_http`), so an HTTP call is refused, as a database connection is, with a message saying what to do
instead. Above an HTTP adapter the adapter is mocked. The adapter's own test mocks the response where the refusal
sits, and reads what was sent from the mock:

    response = httpx.Response(200, json={...})
    with mock.patch.object(httpx.AsyncHTTPTransport, 'handle_async_request', return_value=response) as send:
        ...
    request = send.call_args.args[0]
"""

import httpx


async def _refuse(_transport: httpx.AsyncHTTPTransport, request: httpx.Request) -> httpx.Response:
    # A coroutine, like the method it replaces: `mock.patch.object` then makes the test's mock an AsyncMock.
    raise RuntimeError(
        f'No network in a test process ({request.method} {request.url}): mock the adapter that sends it, or, in '
        "the adapter's own test, mock the response - "
        "mock.patch.object(httpx.AsyncHTTPTransport, 'handle_async_request', return_value=httpx.Response(...))"
    )


def install_fake_http() -> None:
    """Run once, before the modules under test are imported."""
    httpx.AsyncHTTPTransport.handle_async_request = _refuse  # type: ignore[method-assign]
