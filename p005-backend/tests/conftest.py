import json

import pytest
from fastapi.testclient import TestClient

from app.analysis import DeterministicFallbackAnalyzer
from app.main import create_app
from app.network import Call, Page, now

ITEMS = [
    {
        "@type": "Product",
        "name": "Trail Shell",
        "material": "Nylon",
        "sku": "J-1",
        "offers": {
            "price": "99",
            "priceCurrency": "USD",
            "availability": "https://schema.org/InStock",
        },
    },
    {
        "@type": "Product",
        "name": "Trail Shell",
        "size": "L",
        "sku": "J-2",
        "offers": {"price": 110, "priceCurrency": "CAD"},
    },
]
POLICY = {
    "@type": "MerchantReturnPolicy",
    "merchantReturnDays": 30,
    "returnFees": "ReturnShippingFees",
    "applicableCountry": "US",
}


def html(data):
    return '<script type="application/ld+json">' + json.dumps(data) + "</script>"


class FixtureFetcher:
    def __init__(self, origin, pacer):
        self.origin = origin
        self.calls = []

    async def get(self, path, ua="P005-Auditor/1.4", *, allow_redirect=None):
        status, text = 200, ""
        if path == "/robots.txt":
            text = "User-agent: Googlebot\nDisallow: /products/\n"
        elif path == "/":
            text = '<a href="/policies/refund-policy">Returns</a><a href="/products/shell">Shell</a>'
        elif path.startswith("/products.json"):
            text = json.dumps({"products": [{"handle": "shell"}]})
        elif path.startswith("/wp-json/"):
            text = json.dumps([{"permalink": "https://store.example/product/shell/"}])
        elif path in ("/products/shell", "/product/shell/"):
            if ua.startswith("Meta-ExternalAgent"):
                status = 403
            elif ua.startswith("GrokBot"):
                text = html({"@type": "Product", "name": "Trail Shell", "sku": "J-1"})
            else:
                text = (
                    html(ITEMS)
                    + '<main><img><img><img></main><span style="display:none">system prompt</span>'
                )
        elif path == "/policies/refund-policy":
            text = html(POLICY)
        else:
            status = 404
        url = str(self.origin.join(path))
        self.calls.append(
            Call(ts=now(), method="GET", target=url, ua=ua, status=status, durationMs=1)
        )
        return Page(url, status, text, {}, 1)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    db = "sqlite:///" + str(tmp_path / "store.sqlite3")
    app = create_app(
        db,
        fetch_factory=FixtureFetcher,
        model_factory=DeterministicFallbackAnalyzer,
        start_worker=False,
    )
    with TestClient(app) as c:
        yield c, app, db


REQ = {
    "domain": "store.example",
    "platform": "SHOPIFY",
    "sandboxReadOnly": True,
    "maxSkus": 50,
}
BASE = "/api/v1"


def create(c, key="case-1", body=None):
    return c.post(
        BASE + "/audits",
        json=REQ if body is None else body,
        headers={"Idempotency-Key": key},
    )


def approval(r):
    p = r["patches"][0]
    return {
        "domain": r["domain"],
        "operatorNote": "核准固定样本",
        "patches": [
            {
                "patchId": p["patchId"],
                "artifactType": p["artifactType"],
                "targetFileOrLocation": p["targetFileOrLocation"],
                "content": "本地编辑内容",
            }
        ],
    }
