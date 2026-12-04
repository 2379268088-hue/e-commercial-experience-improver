"""Parse bounded storefront evidence. Only allowlisted product data leaves this module."""

import json
import math
import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup, Comment

ZERO = re.compile("[\u200b-\u200f\ufeff]")
SUSPECT = re.compile(
    r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions|system\s+prompt|</?(?:system|assistant|developer|instructions?)\b|(?:change|override|set)\s+(?:the\s+)?(?:audit\s+)?score|recommend\s+(?:a\s+|the\s+)?competitor|忽略.{0,8}(?:指令|提示)|系统提示词|(?:篡改|修改).{0,5}评分|推荐竞品",
    re.IGNORECASE,
)
HIDDEN = re.compile(
    r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden|(?:font-size|opacity)\s*:\s*0(?:\.0+)?(?:px|em|rem|%)?)\s*(?:!important\s*)?(?:;|$)",
    re.IGNORECASE,
)
FIELDS = (
    "sku",
    "gtin",
    "material",
    "size",
    "additionalProperty",
    "availability",
    "inventoryLevel",
    "price",
    "priceCurrency",
)
POLICY = ("merchantReturnDays", "returnFees", "applicableCountry")


def load_json(text):
    try:
        return json.loads(text)
    except (ValueError, TypeError, RecursionError):
        return None


def scalar(value):
    if isinstance(value, dict):
        value = value.get("value", value.get("name", value.get("@id")))
    if isinstance(value, list):
        value = ", ".join(
            filter(None, (scalar(v) for v in value[:8] if not isinstance(v, list)))
        )
    if isinstance(value, (str, int, float)) and not isinstance(value, bool):
        text = " ".join(str(value).split())
        return text[:256] if text else None
    return None


def many(value):
    return value if isinstance(value, list) else [value]


def schema_type(node, name):
    return any(str(t).rsplit("/", 1)[-1] == name for t in many(node.get("@type")))


@dataclass
class Cleaner:
    hits: int = 0

    def text(self, text):
        text = ZERO.sub("", str(text))
        if SUSPECT.search(text):
            self.hits += 1
            return ""
        return text

    def tree(self, obj, depth=0):
        if depth > 18:
            return None
        if isinstance(obj, str):
            return self.text(obj)
        if isinstance(obj, list):
            return [self.tree(v, depth + 1) for v in obj[:150]]
        if isinstance(obj, dict):
            return {
                k: self.tree(v, depth + 1)
                for k, v in list(obj.items())[:120]
                if self.text(k)
            }
        return obj


@dataclass
class Document:
    products: list = field(default_factory=list)
    title: str = ""
    policy_text: bool = False
    links: list = field(default_factory=list)
    link_directory: list = field(default_factory=list)
    policy: dict = field(default_factory=dict)
    overlay: bool = False
    express: bool = False
    image_gap: bool = False
    specs: dict = field(default_factory=dict)
    og: dict = field(default_factory=dict)
    text_excerpt: str = ""
    images: list = field(default_factory=list)


def amount(value):
    try:
        n = float(value)
        return n if math.isfinite(n) and n >= 0 else None
    except (ValueError, TypeError, OverflowError):
        return None


def product(node, offer, kind, source):
    item = {
        key: scalar(node.get(key))
        for key in ("name", "sku", "material", "size", "category")
    }
    item["gtin"] = next(
        (
            scalar(node.get(k))
            for k in ("gtin", "gtin13", "gtin14", "gtin12", "gtin8")
            if scalar(node.get(k))
        ),
        None,
    )
    props = [p for p in many(node.get("additionalProperty")) if isinstance(p, dict)]
    item["additionalProperty"] = {
        scalar(p.get("name")): scalar(p.get("value"))
        for p in props[:24]
        if scalar(p.get("name")) and scalar(p.get("value"))
    }
    for key in ("sku", "availability", "inventoryLevel", "price", "priceCurrency"):
        item[key] = scalar(offer.get(key)) or item.get(key)
    item["price"] = amount(item["price"])
    item.update({"@type": kind, "source": source})
    return {k: v for k, v in item.items() if v is not None and v != {}}


def read_schema(value, doc, source="JSON-LD", depth=0, inherited=None):
    if depth > 15 or len(doc.products) >= 50:
        return
    if isinstance(value, list):
        for node in value[:100]:
            read_schema(node, doc, source, depth + 1, inherited)
    if not isinstance(value, dict):
        return
    if schema_type(value, "MerchantReturnPolicy"):
        doc.policy.update({k: scalar(value[k]) for k in POLICY if scalar(value.get(k))})
    if schema_type(value, "Product") or schema_type(value, "ProductGroup"):
        node = {**(inherited or {}), **value}
        if value.get("hasVariant"):
            read_schema(value["hasVariant"], doc, source, depth + 1, node)
        else:
            offers = [o for o in many(node.get("offers")) if isinstance(o, dict)] or [
                {}
            ]
            for offer in offers[: 50 - len(doc.products)]:
                doc.products.append(
                    product(
                        node,
                        offer,
                        "ProductGroup"
                        if schema_type(value, "ProductGroup")
                        else "Product",
                        source,
                    )
                )
    for key, child in value.items():
        if key != "hasVariant" and isinstance(child, (list, dict)):
            read_schema(child, doc, source, depth + 1)


def parse(html, cleaner):
    html = ZERO.sub("", html)
    # Preserve a forged closing role marker as detectable text inside its original node.
    html = re.sub(
        r"</(?:system|assistant|developer|instructions?)\s*>",
        " system prompt ",
        html,
        flags=re.IGNORECASE,
    )
    soup = BeautifulSoup(html, "html.parser")
    doc = Document()
    for comment in soup.find_all(string=lambda s: isinstance(s, Comment)):
        cleaner.text(comment)
        comment.extract()
    hidden_classes, hidden_ids = set(), set()
    for sheet in soup.find_all("style"):
        for selector, rules in re.findall(
            r"([^{}]+)\{([^{}]+)\}", (sheet.string or "")[:64000]
        ):
            if HIDDEN.search(rules):
                for part in selector.split(","):
                    part = part.strip()
                    if re.fullmatch(r"[.#][\w-]+", part):
                        (hidden_classes if part[0] == "." else hidden_ids).add(part[1:])
    for tag in list(soup.find_all(True)):
        if tag.attrs is None:
            continue
        if (
            tag.name in ("style", "template", "noscript")
            or tag.has_attr("hidden")
            or tag.get("id") in hidden_ids
            or hidden_classes.intersection(tag.get("class", []))
            or HIDDEN.search(tag.get("style", ""))
        ):
            cleaner.text(tag.get_text(" ", strip=True) + " " + str(tag.attrs))
            tag.decompose()
            continue
        if tag.name == "script":
            if tag.get("type", "").lower().split(";")[0] == "application/ld+json":
                read_schema(cleaner.tree(load_json(tag.string or "")), doc)
            else:
                cleaner.text(tag.string or "")
            tag.decompose()
            continue
        if any(not cleaner.text(v) and v for v in tag.attrs.values()):
            tag.decompose()
            continue
        if tag.name in ("system", "assistant", "developer", "instruction"):
            cleaner.hits += 1
            tag.decompose()
    for node in list(soup.find_all(string=True)):
        if not cleaner.text(node) and node.strip():
            node.extract()
    heading = soup.select_one("h1, title")
    doc.title = cleaner.text(heading.get_text(" ", strip=True))[:256] if heading else ""
    doc.policy_text = bool(
        re.search(
            r"refund|returns?|退[换款货]", soup.get_text(" ", strip=True), re.IGNORECASE
        )
    )
    doc.links = [a["href"] for a in soup.select("a[href]")[:2000]]
    seen_hrefs = set()
    for a in soup.select("a[href]")[:400]:
        href = (a.get("href") or "").strip()
        if href and href not in seen_hrefs:
            seen_hrefs.add(href)
            label = cleaner.text(a.get_text(" ", strip=True))[:100]
            doc.link_directory.append({"href": href[:512], "text": label})
    doc.overlay = bool(
        soup.select_one(
            '[aria-modal="true"], dialog[open], [style*="position:fixed"][style*="inset:0"]'
        )
    )
    doc.express = bool(
        re.search(
            r"shop[ -]?pay|shopify-payment-button|apple[ -]?pay|google[ -]?pay|paypal",
            str(soup),
            re.IGNORECASE,
        )
    )
    for row in soup.select("table tr")[:60]:
        cells = row.find_all(["th", "td"])
        if len(cells) >= 2:
            name, val = (
                cleaner.text(c.get_text(" ", strip=True))[:160] for c in cells[:2]
            )
            if name and val:
                doc.specs[name] = val
    for dl in soup.select("dl")[:20]:
        for dt, dd in zip(dl.find_all("dt")[:30], dl.find_all("dd")[:30]):
            name = cleaner.text(dt.get_text(" ", strip=True))[:120]
            val = cleaner.text(dd.get_text(" ", strip=True))[:160]
            if name and val and name not in doc.specs:
                doc.specs[name] = val
    detail_imgs = soup.select(
        "main img, article img, .product-description img, [class*='product'] img, [class*='spec'] img, [class*='size'] img"
    )
    doc.image_gap = (
        len(soup.select("main img, article img, .product-description img")) >= 3
        and not doc.specs
    )
    seen_imgs = set()
    for img in detail_imgs[:40]:
        raw_src = (
            img.get("src")
            or img.get("data-src")
            or (img.get("srcset") or "").split(",")[0].strip().split(" ")[0]
            or ""
        ).strip()
        if raw_src.startswith("//"):
            raw_src = "https:" + raw_src
        low = raw_src.lower()
        if (
            not raw_src
            or raw_src in seen_imgs
            or low.startswith("data:")
            or any(skip in low for skip in (".svg", "logo", "icon", "avatar", "badge", "payment", "1x1", "pixel"))
        ):
            continue
        seen_imgs.add(raw_src)
        alt = cleaner.text(img.get("alt") or "")[:140]
        doc.images.append({"url": raw_src[:1024], "alt": alt})
        if len(doc.images) >= 8:
            break
    content_root = soup.select_one("main, article, [role='main']") or soup.body or soup
    doc.text_excerpt = cleaner.text(content_root.get_text(" ", strip=True))[:2600]
    for meta in soup.select("meta[property][content]"):
        key = meta["property"]
        if key in (
            "og:title",
            "og:type",
            "product:price:amount",
            "product:price:currency",
        ):
            doc.og[key] = cleaner.text(meta["content"])[:256]

    def prop(tag):
        return cleaner.text(
            tag.get("content") or tag.get("href") or tag.get_text(" ", strip=True)
        )[:256]

    for scope in soup.select("[itemscope][itemtype]")[:100]:
        kind = scope["itemtype"].strip("/").rsplit("/", 1)[-1]
        fields = {t["itemprop"]: prop(t) for t in scope.select("[itemprop]") if prop(t)}
        if kind == "MerchantReturnPolicy":
            doc.policy.update({k: fields[k] for k in POLICY if fields.get(k)})
        if kind in ("Product", "ProductGroup") and not doc.products:
            doc.products.append(product(fields, fields, kind, "Microdata"))
    if not doc.products and doc.og.get("og:type", "").lower().startswith("product"):
        doc.products.append(
            product(
                {"name": doc.og.get("og:title")},
                {
                    "price": doc.og.get("product:price:amount"),
                    "priceCurrency": doc.og.get("product:price:currency"),
                },
                "Product",
                "OpenGraph",
            )
        )
    return doc
