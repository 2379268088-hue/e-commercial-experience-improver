"""Collect observations and calculate deterministic scores from the sampled pages."""

import re
import time
from dataclasses import dataclass, field
from statistics import mean

import httpx
from protego import Protego

from .agent import AgentFindings, run_storefront_agent
from .extract import FIELDS, POLICY, Cleaner, Document, load_json, parse, product
from .network import AUDITOR, Fetcher, Page, target
from .types import Dimension, Problem

# Tokens identify simulation profiles; the full UA always identifies this auditor.
PROFILES = (
    ("meta_muse", "Meta Muse", "Meta-ExternalAgent"),
    ("chatgpt_shop", "ChatGPT Shopping", "ChatGPT-User"),
    ("grok_commerce", "Grok Commerce", "GrokBot"),
    ("google_ucp", "Google Shopping Agent", "Googlebot"),
)
PRODUCT_PATH = re.compile(
    r"^/(?:[a-z]{2}(?:-[A-Za-z]{2})?/)?(?:collections/[^/]+/)?(?:products?|shop)/[^/?#]+/?$"
)
META = (
    ("ACCESSIBILITY", "可访问性与防误杀", 30),
    ("STRUCTURED_DATA", "商品结构化完整度", 30),
    ("CHECKOUT_PROTOCOL", "结账与协议就绪度", 20),
    ("RETURN_POLICY", "售后与防误买条款清晰度", 20),
)


@dataclass
class Sample:
    path: str
    item: dict
    doc: Document


@dataclass
class Observation:
    page: Page
    doc: Document
    allowed: bool


@dataclass
class Evidence:
    samples: list[Sample] = field(default_factory=list)
    profiles: dict[str, Observation] = field(default_factory=dict)
    protocol: bool = False
    policy_page: bool = False
    policy: dict = field(default_factory=dict)
    cleaner: Cleaner = field(default_factory=Cleaner)
    notes: list[str] = field(default_factory=list)
    agent_findings: AgentFindings = field(default_factory=AgentFindings)


def same_path(origin, href, pattern):
    try:
        url = target(str(origin.join(href)))
    except (ValueError, TypeError, httpx.InvalidURL, Problem):
        return None
    if url.host.removeprefix("www.") == origin.host.removeprefix(
        "www."
    ) and pattern.fullmatch(url.path):
        return url.raw_path.split(b"?")[0].decode("ascii")
    return None


def catalog_variants(row, shopify, limit):
    """Catalogue prices have a currency only when the feed explicitly supplies it."""
    if shopify:
        variants = row.get("variants")
        variants = variants if isinstance(variants, list) and variants else [{}]
        for variant in variants[:limit]:
            if not isinstance(variant, dict):
                continue
            fields = {
                "name": row.get("title"),
                "category": row.get("product_type"),
                "sku": variant.get("sku"),
                "gtin": variant.get("barcode"),
            }
            offer = {
                "price": variant.get("price"),
                "priceCurrency": variant.get("price_currency"),
                "inventoryLevel": variant.get("inventory_quantity"),
            }
            if type(variant.get("available")) is bool:
                offer["availability"] = (
                    "InStock" if variant["available"] else "OutOfStock"
                )
            value = product(fields, offer, "Product", "Shopify catalogue")
            value["catalogId"] = str(
                variant.get("id") or row.get("id") or row.get("handle") or ""
            )
            yield value
    else:
        prices = row.get("prices")
        offer = {}
        if isinstance(prices, dict):
            try:
                digits = int(prices["currency_minor_unit"])
                if 0 <= digits <= 6:
                    offer.update(
                        price=int(prices["price"]) / 10**digits,
                        priceCurrency=prices["currency_code"],
                    )
            except (ValueError, TypeError, KeyError, OverflowError):
                pass
        if type(row.get("is_in_stock")) is bool:
            offer["availability"] = "InStock" if row["is_in_stock"] else "OutOfStock"
        value = product(
            {"name": row.get("name"), "sku": row.get("sku")},
            offer,
            "Product",
            "WooCommerce catalogue",
        )
        value["catalogId"] = str(row.get("id") or "")
        yield value


def reconcile(catalog, doc):
    """Pair only unambiguous variants. A page without markup still contributes to the denominator."""
    if not catalog:
        return doc.products
    available = list(doc.products)
    result = []
    for original in catalog:
        match = next(
            (
                p
                for p in available
                if any(
                    original.get(k) and original[k] == p.get(k) for k in ("sku", "gtin")
                )
            ),
            None,
        )
        if match is None and len(catalog) == 1 and len(doc.products) == 1:
            match = doc.products[0]
        if match is not None:
            available.remove(match)
            result.append({**original, **match})
        elif not original.get("sku") and not original.get("catalogId") and available:
            continue
        elif len(catalog) == 1 and not original.get("sku") and len(available) > 1:
            continue  # Parent listing; the page exposes its individual variants.
        else:
            result.append(original)
    return result + available


async def collect(fetch: Fetcher, request, phase, *, model=None):
    origin = fetch.origin
    ev = Evidence()
    await phase("WAF_PROBE")
    robots = await fetch.get("/robots.txt")
    unavailable = not (robots.ok or robots.status in (404, 410))
    rules = Protego.parse(robots.text if robots.ok else "")
    if unavailable:
        ev.notes.append("robots.txt 不可读，已停止抓取")

    async def read(path, token=None, *, ua=None):
        header_ua = ua or (token + " (ECEImprover/1.4; simulation)" if token else AUDITOR)
        allowed = lambda url: (
            not unavailable
            and rules.can_fetch(url, token or "ECEImprover")
            and rules.can_fetch(url, "ECEImprover")
        )
        if not allowed(str(origin.join(path))):
            return Page(str(origin.join(path)), note="robots.txt 限制或不可达")
        return await fetch.get(path, header_ua, allow_redirect=allowed)

    home = await read("/")
    home_doc = parse(home.text, ev.cleaner) if home.ok else Document()
    links = list(home_doc.links)
    paths = []
    catalog_rows = {}
    if PRODUCT_PATH.fullmatch(origin.path):
        paths.append(origin.raw_path.split(b"?")[0].decode())
    # The catalogue supplies page locations only. Per-agent fields come from that agent's own response.
    if home.ok:
        shopify = request.platform == "SHOPIFY"
        catalog = (
            "/products.json?limit="
            if shopify
            else "/wp-json/wc/store/v1/products?per_page="
        )
        page = await read(catalog + str(request.maxSkus))
        data = ev.cleaner.tree(load_json(page.text)) if page.ok else None
        items = data.get("products", []) if isinstance(data, dict) and shopify else data
        if isinstance(items, list):
            for row in items[: request.maxSkus]:
                if not isinstance(row, dict):
                    continue
                href = (
                    "/products/" + str(row.get("handle", ""))
                    if shopify
                    else row.get("permalink")
                )
                if isinstance(href, str):
                    path = same_path(origin, href, PRODUCT_PATH)
                    if path:
                        paths.append(path)
                        catalog_rows[path] = list(
                            catalog_variants(row, shopify, request.maxSkus)
                        )
    paths.extend(
        path for link in links if (path := same_path(origin, link, PRODUCT_PATH))
    )
    paths = list(dict.fromkeys(paths))
    probe_path = paths[0] if paths else "/"
    for key, _, token in PROFILES:
        ua_allowed = (
            not unavailable
            and rules.can_fetch(str(origin.join(probe_path)), token)
            and rules.can_fetch(str(origin.join(probe_path)), "ECEImprover")
        )
        # A denied neutral request ends collection; never rotate identity to get around a block.
        page = (
            Page(home.url, note="首页受限，未发送此模拟请求")
            if home.blocked
            else await read(probe_path, token)
        )
        ev.profiles[key] = Observation(
            page, parse(page.text, ev.cleaner) if page.ok else Document(), ua_allowed
        )

    await phase("SCHEMA_EXTRACT")
    seen = set()
    sample_deadline = time.monotonic() + 50
    if home.ok:
        for path in paths[: request.maxSkus] or (["/"] if home_doc.products else []):
            if time.monotonic() > sample_deadline:
                ev.notes.append("采样时间预算已用完")
                break
            page = home if path == "/" else await read(path)
            doc = (
                home_doc
                if path == "/"
                else parse(page.text, ev.cleaner)
                if page.ok
                else Document()
            )
            ev.policy.update(doc.policy)
            candidates = reconcile(catalog_rows.get(path, []), doc)
            if not candidates and page.ok:
                candidates = [{"name": doc.title or path, "source": "商品链接"}]
            for item in candidates:
                identity = (
                    item.get("sku")
                    or item.get("gtin")
                    or (path, item.get("catalogId"), item.get("name"), item.get("size"))
                )
                if identity not in seen and len(ev.samples) < request.maxSkus:
                    seen.add(identity)
                    ev.samples.append(Sample(path, item, doc))
            if len(ev.samples) >= request.maxSkus:
                break
        ev.policy.update(home_doc.policy)
        for path in ("/.well-known/acp.json", "/.well-known/ucp"):
            reply = await read(path)
            manifest = load_json(reply.text) if reply.ok else None
            if isinstance(manifest, dict) and any(
                manifest.get(k)
                for k in (
                    "ucp",
                    "acp",
                    "capabilities",
                    "endpoints",
                    "services",
                    "checkout",
                )
            ):
                ev.protocol = True
                break
        policy_path = next(
            (
                p
                for link in links
                if (
                    p := same_path(
                        origin,
                        link,
                        re.compile(
                            r"/(?:[a-z]{2}/)?(?:policies/|pages/)?(?:refund|returns?|return-policy|refund-policy|returns-and-exchanges)/?",
                            re.IGNORECASE,
                        ),
                    )
                )
            ),
            None,
        )
        reply = await read(
            policy_path
            or (
                "/policies/refund-policy"
                if request.platform == "SHOPIFY"
                else "/refund_returns/"
            )
        )
        if reply.ok:
            doc = parse(reply.text, ev.cleaner)
            ev.policy_page = bool(doc.policy or doc.policy_text)
            ev.policy.update(doc.policy)
        if model is not None:
            ev.agent_findings = await run_storefront_agent(
                ev, fetch, read, home_doc, request.maxSkus, Sample, model
            )
            ev.notes.extend(ev.agent_findings.highlights[:2])
    return ev


def dimensions(ev):
    observations = list(ev.profiles.values())
    access = mean(
        (
            25 * o.allowed
            + 65 * o.page.ok
            + 10 * (o.page.ok and bool(o.page.headers.get("accept-signature")))
        )
        for o in observations
    )

    def structured(s):
        coverage = s.item.get("source") == "JSON-LD"
        present = sum(k in s.item for k in FIELDS[:7])
        return max(0, 40 * coverage + 60 * present / 7 - 15 * s.doc.image_gap)

    data = mean(map(structured, ev.samples)) if ev.samples else 0
    checkout = 50 * ev.protocol
    if ev.samples:
        checkout += mean(
            30 * s.doc.express + 20 * (not s.doc.overlay) for s in ev.samples
        )
    returns = 40 * ev.policy_page + 20 * sum(k in ev.policy for k in POLICY)
    scores = [round(n) for n in (access, data, checkout, returns)]
    summaries = [
        f"{sum(o.page.ok for o in observations)}/4 个模拟身份取得可读响应；robots 允许 {sum(o.allowed for o in observations)}/4。",
        f"识别 {len(ev.samples)} 个商品或变体，含 JSON-LD 的样本为 {sum(s.item.get('source') == 'JSON-LD' for s in ev.samples)} 个。",
        f"协议发现清单{'可读' if ev.protocol else '未检出'}，含快捷结账标识的样本为 {sum(s.doc.express for s in ev.samples)} 个。",
        f"政策页{'可读' if ev.policy_page else '未检出'}，已取得 {len(ev.policy)}/3 个结构化退换字段。",
    ]
    return [
        Dimension(
            key=k,
            name=name,
            weight=w,
            score=v,
            status="FAIL" if v < 60 else "WARN" if v < 80 else "PASS",
            summary=summary,
        )
        for (k, name, w), v, summary in zip(META, scores, summaries)
    ]
