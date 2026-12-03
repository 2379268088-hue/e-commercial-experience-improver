import asyncio
import socket

import httpx
import pytest
from conftest import BASE, FixtureFetcher, approval, create

from app.analysis import Questions, RemoteAnalyzer, sample_preview
from app.extract import Cleaner, parse
from app.network import Fetcher, Problem, SitePacer, resolve, target
from app.scanner import Evidence, Sample, catalog_variants, reconcile


def test_reject_mixed_dns_before_connect(monkeypatch):
    async def scenario():
        async def mixed(*args, **kwargs):
            return [
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443))
                for ip in ("1.1.1.1", "192.168.1.1")
            ]

        monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", mixed)
        with pytest.raises(Problem):
            await resolve(target("https://store.example"))

    asyncio.run(scenario())


def test_redirect_resolves_again_and_uses_new_pin():
    seen = []
    addresses = iter(["1.1.1.1", "8.8.8.8"])

    async def dns(url):
        return next(addresses)

    def respond(req):
        seen.append((req.method, req.url.host, req.headers["host"]))
        if len(seen) == 1:
            return httpx.Response(302, headers={"location": "/products/shirt"})
        return httpx.Response(200, stream=httpx.ByteStream(b"product"))

    fetch = Fetcher(
        "https://store.example",
        SitePacer(),
        transport=httpx.MockTransport(respond),
        resolver=dns,
    )
    page = asyncio.run(fetch.get("/"))
    assert page.ok and page.text == "product"
    assert seen == [
        ("GET", "1.1.1.1", "store.example"),
        ("GET", "8.8.8.8", "store.example"),
    ]
    assert fetch.calls[-1].durationMs >= 450


def test_headless_block_and_non_usd_are_honest(setup):
    c, app, _ = setup

    class Blocked(FixtureFetcher):
        async def get(self, path, ua="P005-Auditor", **kw):
            page = await super().get(path, ua, **kw)
            if path == "/":
                page.headers = {"cf-mitigated": "challenge"}
            return page

    app.state.auditor.fetch_factory = Blocked
    r = create(c).json()["data"]
    assert r["scannedSkuCount"] == 0 and len(r["auditTrail"]["toolCalls"]) == 2
    assert all(
        a["outcome"] == "BLOCKED"
        for intent in r["buyerIntents"]
        for a in intent["agents"]
    )
    assert r["comparisonSkus"][0]["skuId"] == "no_sample"
    item = {"name": "bag", "price": 10, "priceCurrency": "EUR"}
    view = sample_preview(
        Evidence(samples=[Sample("/product/bag", item, parse("", Cleaner()))])
    )
    assert (
        view.priceUsd == 0
        and "未知" in view.categoryLabel
        and view.agentBefore.parsedJson["offers"]["priceCurrency"] == "EUR"
    )


def test_catalog_counts_unmarked_variants_and_minor_units():
    row = {
        "title": "shirt",
        "handle": "shirt",
        "variants": [{"id": 1, "sku": "S"}, {"id": 2, "sku": "M"}],
    }
    catalog = list(catalog_variants(row, True, 2))
    doc = parse(
        '<script type="application/ld+json">{"@type":"Product","sku":"M","size":"M"}</script>',
        Cleaner(),
    )
    samples = reconcile(catalog, doc)
    assert [(s["sku"], s["source"]) for s in samples] == [
        ("S", "Shopify catalogue"),
        ("M", "JSON-LD"),
    ]
    woo = list(
        catalog_variants(
            {
                "id": 10,
                "prices": {
                    "price": "1234",
                    "currency_code": "EUR",
                    "currency_minor_unit": 2,
                },
            },
            False,
            1,
        )
    )
    assert woo[0]["price"] == 12.34


@pytest.mark.parametrize("kind", ["openai", "anthropic"])
def test_model_envelopes_and_schema_fallback(monkeypatch, kind):
    seen = []

    class Client:
        def __init__(self, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, headers, json):
            seen.append((url, headers, json))
            out = (
                '{"queries":["预算采购","材质与退货"]}'
                if len(seen) == 1
                else '{"score":100}'
            )
            data = (
                {"content": [{"text": out}]}
                if kind == "anthropic"
                else {"choices": [{"message": {"content": out}}]}
            )
            return httpx.Response(200, json=data, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "AsyncClient", Client)
    model = RemoteAnalyzer(kind, "fixture", "https://mock.example/v1", "fixture-model")
    fallback = Questions(queries=["本地甲", "本地乙"])
    assert asyncio.run(model.complete("intents", {}, fallback)).queries[0] == "预算采购"
    assert asyncio.run(model.complete("intents", {}, fallback)) == fallback
    assert model.version == "fixture-model + deterministic-template-v1"
    assert seen[0][0].endswith(
        "/messages" if kind == "anthropic" else "/chat/completions"
    )
    assert "tools" not in seen[0][2]


def test_approval_claim_inflight_and_failure_retry(setup):
    c, app, _ = setup
    report = create(c).json()["data"]
    aid = report["id"]
    body = approval(report)
    key = "inflight-approval"
    store = app.state.store
    owner, _ = store.claim(key, "approve:" + aid, body, aid, "approval")
    url = BASE + "/audits/" + aid + "/approvals"
    assert (
        c.post(url, json=body, headers={"Idempotency-Key": key}).json()["error"]["code"]
        == "AUDIT_IN_FLIGHT"
    )
    store.fail(key, owner)
    assert c.post(url, json=body, headers={"Idempotency-Key": key}).status_code == 201
