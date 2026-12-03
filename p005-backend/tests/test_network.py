import asyncio

import httpx
import pytest

from app.network import Fetcher, Problem, target


@pytest.mark.parametrize(
    "name",
    [
        "localhost",
        "http://127.1.2.3",
        "[::1]",
        "192.168.3.4",
        "169.254.169.254",
        "10.1.2.3",
        "172.20.1.1",
        "file:///tmp",
        "ftp://example.org",
        "https://user@example.org",
        "[64:ff9b::7f00:1]",
    ],
)
def test_local_rejected(name):
    with pytest.raises(Problem):
        target(name, input_domain=True)


def test_pin_host_tls_and_block_redirect():
    class Pace:
        async def wait(self, host):
            pass

    async def dns(url):
        return "1.1.1.1"

    def endpoint(req):
        assert req.url.host == "1.1.1.1"
        assert req.headers["host"] == req.extensions["sni_hostname"] == "store.example"
        return httpx.Response(302, headers={"Location": "http://127.0.0.1"})

    fetch = Fetcher(
        "https://store.example",
        Pace(),
        transport=httpx.MockTransport(endpoint),
        resolver=dns,
    )
    with pytest.raises(Problem):
        asyncio.run(fetch.get("/"))
    assert [c.status for c in fetch.calls] == [302]
