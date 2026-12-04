import asyncio
import json

import httpx
from conftest import BASE, REQ, create
from fastapi.testclient import TestClient

from app.agent import strip_json_fence
from app.analysis import RemoteAnalyzer
from app.main import create_app
from app.network import Call, Fetcher, Page, SitePacer, now

TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


class NonStandardStoreFetcher:
    """Storefront with disabled /products.json, non-standard FAQ returns page, and spec-in-image."""

    def __init__(self, origin, pacer):
        self.origin = origin
        self.calls = []

    async def get(self, path, ua="ECEImprover/1.4", *, allow_redirect=None):
        status, text = 200, ""
        if path == "/robots.txt":
            text = "User-agent: *\nAllow: /\n"
        elif path == "/":
            text = (
                '<h1>Craft Studio</h1>'
                '<a href="/products/walnut-tray">Walnut Desk Tray</a>'
                '<a href="/pages/customer-care-faq">Customer Care &amp; Returns FAQ</a>'
            )
        elif path.startswith("/products.json") or path == "/policies/refund-policy":
            status = 404
        elif path == "/products/walnut-tray":
            ld = {
                "@context": "https://schema.org",
                "@type": "Product",
                "name": "Walnut Desk Tray",
                "sku": "TRAY-01",
                "offers": {
                    "@type": "Offer",
                    "price": "79.00",
                    "priceCurrency": "USD",
                    "availability": "https://schema.org/InStock",
                },
            }
            text = (
                f'<script type="application/ld+json">{json.dumps(ld)}</script>'
                "<main>"
                "<h1>Walnut Desk Tray</h1>"
                '<img src="https://cdn.shopify.com/s/files/1/tray-hero.png" alt="Walnut tray front">'
                '<img src="https://cdn.shopify.com/s/files/1/tray-angle.png" alt="Walnut tray side">'
                '<img src="https://cdn.shopify.com/s/files/1/tray-size-spec.png" alt="Size and material chart">'
                "</main>"
            )
        elif path == "/pages/customer-care-faq":
            text = (
                "<main><h1>Customer Care &amp; Returns</h1>"
                "<p>We offer a 60-day free return policy with prepaid US return shipping labels.</p>"
                "</main>"
            )
        else:
            status = 404
        url = str(self.origin.join(path))
        self.calls.append(
            Call(ts=now(), method="GET", target=url, ua=ua, status=status, durationMs=2)
        )
        return Page(url, status, text, {}, 2)

    async def get_bytes(self, raw_url, ua="ECEImprover/1.4", *, max_bytes=1_500_000):
        if "cdn.shopify.com" not in raw_url:
            return None, "", "跨站图片未跟随"
        self.calls.append(
            Call(ts=now(), method="GET", target=raw_url, ua=ua, status=200, durationMs=3)
        )
        return TINY_PNG, "image/png", ""


def test_strip_json_fence_variants():
    assert strip_json_fence('```json\n{"ok": true}\n```') == '{"ok": true}'
    assert strip_json_fence('Here is JSON:\n{"a": 1}\nThanks!') == '{"a": 1}'


def test_agent_react_loop_discovers_faq_and_reads_spec_image(tmp_path, monkeypatch):
    agent_step = {"turn": 0}

    class MockLLMHttpClient:
        def __init__(self, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, headers, json):
            # 1) Tool-calling ReAct turns
            if "tools" in json:
                agent_step["turn"] += 1
                t = agent_step["turn"]
                if t == 1:
                    tcs = [
                        {
                            "id": "call_links",
                            "type": "function",
                            "function": {
                                "name": "list_store_links",
                                "arguments": '{"keyword": "return"}',
                            },
                        },
                        {
                            "id": "call_evil",
                            "type": "function",
                            "function": {
                                "name": "fetch_store_page",
                                "arguments": '{"path": "https://evil.example/secret"}',
                            },
                        },
                        {
                            "id": "call_checkout",
                            "type": "function",
                            "function": {
                                "name": "fetch_store_page",
                                "arguments": '{"path": "/checkout/information"}',
                            },
                        },
                    ]
                elif t == 2:
                    tcs = [
                        {
                            "id": "call_faq",
                            "type": "function",
                            "function": {
                                "name": "fetch_store_page",
                                "arguments": '{"path": "/pages/customer-care-faq"}',
                            },
                        },
                        {
                            "id": "call_img",
                            "type": "function",
                            "function": {
                                "name": "inspect_product_image",
                                "arguments": '{"image_url": "https://cdn.shopify.com/s/files/1/tray-size-spec.png", "focus": "material and size"}',
                            },
                        },
                    ]
                else:
                    tcs = [
                        {
                            "id": "call_submit",
                            "type": "function",
                            "function": {
                                "name": "submit_agent_findings",
                                "arguments": (
                                    '{"material": "Solid American Walnut", '
                                    '"size": "Large 30x20cm", '
                                    '"additionalSpecs": [{"name": "Finish", "value": "Natural Matte Oil"}], '
                                    '"merchantReturnDays": 60, '
                                    '"returnFees": "FreeReturn", '
                                    '"applicableCountry": "US", '
                                    '"sourceRef": "/pages/customer-care-faq & tray-size-spec.png", '
                                    '"evidenceSummary": "从尺码图提取胡桃木材质与尺寸，从客服 FAQ 提取 60 天美国免费退货"}'
                                ),
                            },
                        }
                    ]
                body = {"choices": [{"message": {"role": "assistant", "content": "", "tool_calls": tcs}}]}
                return httpx.Response(200, json=body, request=httpx.Request("POST", url))

            # 2) Multimodal vision call (content is a list with image_url)
            msgs = json.get("messages", [])
            if msgs and isinstance(msgs[0].get("content"), list):
                fenced = (
                    "```json\n"
                    '{"readableSpecsFound": true, "material": "Solid American Walnut", '
                    '"size": "Large 30x20cm", "specs": [{"name": "Finish", "value": "Natural Matte Oil"}], '
                    '"summary": "图中规格表标明美国黑胡桃实木与 30x20cm 尺寸"}\n'
                    "```"
                )
                body = {"choices": [{"message": {"content": fenced}}]}
                return httpx.Response(200, json=body, request=httpx.Request("POST", url))

            # 3) Structured JSON tasks (intents, judgments, patches) wrapped in markdown fences
            sys_prompt = msgs[0].get("content", "") if msgs else ""
            if "采购条件" in sys_prompt:
                out = '```json\n{"queries": ["预算 79 美元内有哪些现货托盘？", "请核实胡桃木托盘货号、材质与退货天数。"]}\n```'
            elif "命中或缺失字段" in sys_prompt:
                items = [
                    {"outcome": "PARTIAL", "confidence": 0.5, "detail": "已核实价格与库存，待补结构化退换条款。"}
                    for _ in range(8)
                ]
                out = "```json\n" + __import__("json").dumps({"judgments": items}, ensure_ascii=False) + "\n```"
            else:
                out = '```json\n{"patches": [{"patchId": "PATCH-01", "review": "请核对胡桃木材质与尺寸无误后发布", "mappings": []}]}\n```'
            body = {"choices": [{"message": {"content": out}}]}
            return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "AsyncClient", MockLLMHttpClient)
    db = "sqlite:///" + str(tmp_path / "agent.sqlite3")
    app = create_app(
        db,
        fetch_factory=NonStandardStoreFetcher,
        model_factory=lambda: RemoteAnalyzer(
            "openai", "sk-fixture", "https://mock.example/v1", "claude-sonnet-5-5"
        ),
        start_worker=False,
    )
    with TestClient(app) as client:
        res = create(client, "agent-run-1", {**REQ, "maxSkus": 5})
        assert res.status_code == 201, res.text
        report = res.json()["data"]

    assert report["scannedSkuCount"] == 1
    assert report["auditTrail"]["sandboxMode"] == "READ_ONLY_AGENTIC_ZERO_CHECKOUT"
    assert report["auditTrail"]["modelVersion"] == "claude-sonnet-5-5"

    uas = [c["ua"] for c in report["auditTrail"]["toolCalls"]]
    assert any("Agent-Explorer" in u for u in uas)
    assert any("Agent-Vision" in u for u in uas)
    # Cross-origin and /checkout paths must never reach network calls
    targets = [c["target"] for c in report["auditTrail"]["toolCalls"]]
    assert not any("evil.example" in t or "/checkout" in t for t in targets)

    comp = report["comparisonSkus"][0]
    assert "material" not in comp["agentBefore"]["parsedJson"]
    assert comp["agentAfter"]["parsedJson"]["material"] == "Solid American Walnut"
    assert comp["agentAfter"]["parsedJson"]["size"] == "Large 30x20cm"
    assert comp["agentAfter"]["confidence"] > comp["agentBefore"]["confidence"]
    assert any("Agent 取证" in h for h in comp["humanHighlights"])

    by_type = {(p["dimensionKey"], p["artifactType"]): p for p in report["patches"]}
    assert "Solid American Walnut" in by_type[("STRUCTURED_DATA", "SHOPIFY_CSV")]["currentContent"]
    return_ld = json.loads(by_type[("RETURN_POLICY", "JSON_LD")]["currentContent"])
    assert return_ld["merchantReturnDays"] == 60
    assert return_ld["returnFees"] == "FreeReturn"
    assert return_ld["applicableCountry"] == "US"


def test_fetcher_get_bytes_enforces_cdn_allowlist_and_mime():
    async def dns(url):
        return "1.1.1.1"

    def respond(req):
        if req.headers["host"] == "cdn.shopify.com":
            return httpx.Response(
                200,
                headers={"content-type": "image/png"},
                stream=httpx.ByteStream(TINY_PNG),
            )
        return httpx.Response(
            200,
            headers={"content-type": "text/html"},
            stream=httpx.ByteStream(b"<html>not an image</html>"),
        )

    fetch = Fetcher(
        "https://store.example",
        SitePacer(),
        transport=httpx.MockTransport(respond),
        resolver=dns,
    )
    blocked_bytes, _, blocked_note = asyncio.run(
        fetch.get_bytes("https://untrusted.example/spec.png")
    )
    assert blocked_bytes is None and "跨站" in blocked_note

    html_bytes, _, html_note = asyncio.run(fetch.get_bytes("/not-image"))
    assert html_bytes is None and "非支持图片类型" in html_note

    ok_bytes, media, ok_note = asyncio.run(
        fetch.get_bytes("https://cdn.shopify.com/s/files/1/spec.png")
    )
    assert ok_bytes == TINY_PNG and media == "image/png" and ok_note == ""


def test_fake_ip_doh_fallback_verifies_public_ip(monkeypatch):
    import socket as sock_mod
    from app.network import Problem, resolve, target

    async def scenario():
        async def fake_ip(*args, **kwargs):
            return [(sock_mod.AF_INET, sock_mod.SOCK_STREAM, 6, "", ("198.18.0.42", 443))]

        class MockDoH:
            def __init__(self, **kw):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                pass

            async def get(self, url, params=None, headers=None):
                ip = "10.0.0.1" if params["name"] == "internal.example" else "23.227.38.32"
                return httpx.Response(
                    200,
                    json={"Status": 0, "Answer": [{"type": 1, "data": ip}]},
                    request=httpx.Request("GET", url),
                )

        monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", fake_ip)
        monkeypatch.setattr(httpx, "AsyncClient", MockDoH)
        assert await resolve(target("https://ugmonk.com")) == "23.227.38.32"
        try:
            await resolve(target("https://internal.example"))
        except Problem as exc:
            assert exc.status == 422
        else:
            raise AssertionError("Expected Problem for private DoH answer")

    asyncio.run(scenario())

