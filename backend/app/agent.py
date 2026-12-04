"""Bounded ReAct storefront explorer and multimodal product-image inspector.

All network actions execute strictly through the SSRF-pinned, robots.txt-compliant
read-only Fetcher. Numeric readiness scores remain 100% deterministic; verified
agent discoveries enrich patch synthesis, after-patch previews, and SKU discovery
when public catalogue feeds are absent.
"""

import base64
import json
import re
from dataclasses import dataclass, field

from pydantic import Field

from .extract import Cleaner, parse, product, scalar
from .network import target
from .types import Problem, Wire

AGENT_EXPLORER_UA = "ECEImprover/1.4 (Agent-Explorer; read-only)"
AGENT_VISION_UA = "ECEImprover/1.4 (Agent-Vision; read-only)"
FENCE_RE = re.compile(r"^\s*```(?:json)?\s*([\s\S]*?)\s*```\s*$", re.IGNORECASE)


def strip_json_fence(raw: str) -> str:
    text = (raw or "").strip()
    match = FENCE_RE.match(text)
    if match:
        return match.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        return text[start : end + 1]
    return text


def normalize_return_fees(raw: str) -> str:
    low = (raw or "").strip().lower()
    if not low:
        return ""
    if raw in ("FreeReturn", "ReturnShippingFees", "CustomerResponsibility"):
        return raw
    if "free" in low or "免费" in low or "免邮" in low:
        return "FreeReturn"
    if "ship" in low or "运费" in low or "邮费" in low:
        return "ReturnShippingFees"
    if "customer" in low or "buyer" in low or "买家" in low or "自理" in low:
        return "CustomerResponsibility"
    return ""


class SpecPair(Wire):
    name: str = Field(min_length=1, max_length=80)
    value: str = Field(min_length=1, max_length=160)


class VisionExtraction(Wire):
    readableSpecsFound: bool = False
    material: str = Field(default="", max_length=160)
    size: str = Field(default="", max_length=160)
    specs: list[SpecPair] = Field(default_factory=list, max_length=8)
    summary: str = Field(default="", max_length=240)


class SubmittedFindings(Wire):
    material: str = Field(default="", max_length=160)
    size: str = Field(default="", max_length=160)
    gtin: str = Field(default="", max_length=64)
    additionalSpecs: list[SpecPair] = Field(default_factory=list, max_length=8)
    merchantReturnDays: int = Field(default=0, ge=0, le=365)
    returnFees: str = Field(default="", max_length=64)
    applicableCountry: str = Field(default="", max_length=8)
    sourceRef: str = Field(default="", max_length=256)
    evidenceSummary: str = Field(default="", max_length=280)


@dataclass
class AgentFindings:
    ran: bool = False
    turns: int = 0
    visited_paths: list[str] = field(default_factory=list)
    inspected_images: list[str] = field(default_factory=list)
    product_facts: dict = field(default_factory=dict)
    policy_facts: dict = field(default_factory=dict)
    highlights: list[str] = field(default_factory=list)


AGENT_SYSTEM = (
    "你是只读独立站体检Agent。根据当前状态按需调用只读工具补齐缺失证据："
    "1)缺退换政策时调 list_store_links(keyword='return'或'faq') 再调 fetch_store_page 读取真实退货天数/运费/适用国家；"
    "2)缺材质/尺码/规格时从商品正文或调 inspect_product_image 读详情图提取；"
    "3)严禁编造未出现的事实，取证完毕后必须调 submit_agent_findings（evidenceSummary 用简体中文简述来源与结论）。"
)

AGENT_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_store_links",
            "description": "Filter same-origin links by keyword (e.g. return, faq, shipping, product).",
            "parameters": {
                "type": "object",
                "properties": {"keyword": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_store_page",
            "description": "Read same-origin path starting with '/' via SSRF-safe GET.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "inspect_product_image",
            "description": "Inspect product/spec image URL with multimodal vision.",
            "parameters": {
                "type": "object",
                "properties": {
                    "image_url": {"type": "string"},
                    "focus": {"type": "string"},
                },
                "required": ["image_url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "submit_agent_findings",
            "description": "Submit verified product specs and return policy facts.",
            "parameters": {
                "type": "object",
                "properties": {
                    "material": {"type": "string"},
                    "size": {"type": "string"},
                    "gtin": {"type": "string"},
                    "additionalSpecs": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "value": {"type": "string"},
                            },
                            "required": ["name", "value"],
                        },
                    },
                    "merchantReturnDays": {"type": "integer"},
                    "returnFees": {"type": "string"},
                    "applicableCountry": {"type": "string"},
                    "sourceRef": {"type": "string"},
                    "evidenceSummary": {"type": "string"},
                },
                "required": ["sourceRef", "evidenceSummary"],
            },
        },
    },
]


def _same_origin_path(origin, raw_href: str) -> str | None:
    try:
        url = target(str(origin.join(raw_href.strip())))
    except (ValueError, TypeError, Problem):
        return None
    if url.host.removeprefix("www.") != origin.host.removeprefix("www."):
        return None
    path = url.raw_path.split(b"?")[0].decode("ascii", errors="ignore") or "/"
    low = path.casefold()
    if any(
        seg in low.split("/")
        for seg in ("cart", "checkout", "account", "admin", "wp-admin", "login", "logout", "orders")
    ):
        return None
    return path


def _focused_excerpt(text: str, limit: int = 380) -> str:
    if len(text) <= limit:
        return text
    m = re.search(
        r"return|refund|exchange|days|material|dimension|size|退[换货款]|材质|尺寸",
        text,
        re.IGNORECASE,
    )
    if not m:
        return text[:limit]
    start = max(0, m.start() - 60)
    return text[start : start + limit]


async def run_storefront_agent(
    ev,
    fetch,
    read_page,
    home_doc,
    max_skus: int,
    sample_cls,
    model,
) -> AgentFindings:
    """Execute bounded Stateful Compact ReAct exploration + VLM image inspection."""
    findings = AgentFindings()
    if not getattr(model, "supports_agent", False):
        return findings

    lead = ev.samples[0] if ev.samples else None
    missing_product = (
        lead is None
        or not lead.item.get("material")
        or not lead.item.get("size")
        or (lead.doc.image_gap and bool(lead.doc.images))
    )
    missing_policy = len(ev.policy) < 3
    if not (missing_product or missing_policy):
        return findings

    origin = fetch.origin
    cleaner: Cleaner = ev.cleaner
    link_map: dict[str, str] = {}
    image_registry: dict[str, str] = {}

    def ingest_links(doc):
        for entry in doc.link_directory:
            p = _same_origin_path(origin, entry["href"])
            if p and p not in link_map:
                link_map[p] = entry["text"]

    def register_images(doc):
        out = []
        for img in doc.images[:4]:
            u = img["url"]
            img_id = next((k for k, v in image_registry.items() if v == u), None)
            if not img_id:
                img_id = f"img_{len(image_registry) + 1}"
                image_registry[img_id] = u
            out.append({"id": img_id, "url": u[:120], "alt": img["alt"][:48]})
        return out

    ingest_links(home_doc)
    for s in ev.samples[:6]:
        ingest_links(s.doc)

    lead_imgs = register_images(lead.doc) if lead else []
    scratchpad: list[str] = []

    findings.ran = True
    page_budget = 4
    vision_budget = 2
    valid_sources = {s.path for s in ev.samples} | {"/"}

    for turn in range(5):
        lead = ev.samples[0] if ev.samples else None
        if lead and not lead_imgs:
            lead_imgs = register_images(lead.doc)
        goals = []
        if not ev.samples:
            goals.append("find_product_page")
        elif not lead.item.get("material") or not lead.item.get("size"):
            goals.append("extract_material_size_specs")
        if len(ev.policy) < 2:
            goals.append("find_return_policy_days_fees")

        state_view = {
            "domain": origin.host,
            "turn": f"{turn + 1}/5",
            "goals": goals,
            "sample": {
                "path": lead.path,
                "name": str(lead.item.get("name") or "")[:64],
                "known": {k: lead.item[k] for k in ("material", "size", "sku") if k in lead.item},
                "specs": dict(list(lead.doc.specs.items())[:5]),
                "excerpt": lead.doc.text_excerpt[:220],
                "images": lead_imgs[:3],
            }
            if lead
            else None,
            "knownPolicy": ev.policy,
            "linkCount": len(link_map),
            "observations": scratchpad[-3:],
        }
        if turn == 4 or page_budget == 0:
            state_view["instruction"] = "预算已满，请立即调用 submit_agent_findings 提交已核实的证据。"

        turn_messages = [
            {"role": "system", "content": AGENT_SYSTEM},
            {"role": "user", "content": json.dumps(state_view, ensure_ascii=False)},
        ]
        _, tool_calls = await model.agent_turn(turn_messages, AGENT_TOOLS)
        if not tool_calls:
            break
        findings.turns = turn + 1
        submitted = False

        for call in tool_calls[:5]:
            name = call["name"]
            args = call["arguments"]

            if name == "list_store_links":
                kw = str(args.get("keyword") or "").strip().casefold()
                scored = []
                for path, label in link_map.items():
                    hay = f"{path} {label}".casefold()
                    if not kw or kw in hay:
                        prio = sum(
                            w in hay
                            for w in ("return", "refund", "shipping", "faq", "policy", "help", "product", "size", "care")
                        )
                        scored.append((-prio, path, label))
                scored.sort()
                top = [f"{p} ({lbl[:24]})" if lbl else p for _, p, lbl in scored[:8]]
                scratchpad.append(f"links({kw or 'all'}): " + (", ".join(top) or "none"))

            elif name == "fetch_store_page":
                raw_path = str(args.get("path") or "").strip()
                norm = _same_origin_path(origin, raw_path) if raw_path else None
                if not norm:
                    scratchpad.append(f"fetch({raw_path[:40]}): REJECTED_PATH")
                elif page_budget <= 0:
                    scratchpad.append(f"fetch({norm}): BUDGET_EXHAUSTED")
                else:
                    page_budget -= 1
                    page = await read_page(norm, ua=AGENT_EXPLORER_UA)
                    if norm not in findings.visited_paths:
                        findings.visited_paths.append(norm)
                    if page.ok:
                        valid_sources.add(norm)
                        doc = parse(page.text, cleaner)
                        ingest_links(doc)
                        new_imgs = register_images(doc)
                        if new_imgs and not lead_imgs:
                            lead_imgs = new_imgs
                        if doc.policy:
                            ev.policy.update(doc.policy)
                            ev.policy_page = True
                        if doc.policy_text and any(
                            w in norm.casefold() for w in ("return", "refund", "shipping", "faq", "policy", "help")
                        ):
                            ev.policy_page = True
                        if len(ev.samples) < max_skus and (
                            doc.products
                            or any(seg in norm.casefold() for seg in ("/products/", "/product/", "/shop/"))
                        ):
                            items = doc.products or (
                                [product({"name": doc.title or norm}, {}, "Product", "Agent discovery")]
                                if doc.title
                                else []
                            )
                            existing_paths = {s.path for s in ev.samples}
                            if norm not in existing_paths and items:
                                ev.samples.append(sample_cls(norm, items[0], doc))
                        spec_str = "; ".join(f"{k}={v}" for k, v in list(doc.specs.items())[:5])
                        scratchpad.append(
                            f"page({norm} 200): title={doc.title[:40]}; specs=[{spec_str[:100]}]; text={_focused_excerpt(doc.text_excerpt)}"
                        )
                    else:
                        scratchpad.append(f"page({norm} {page.status}): {page.note or 'UNREACHABLE'}")

            elif name == "inspect_product_image":
                raw_ref = str(args.get("image_url") or "").strip()
                img_url = image_registry.get(raw_ref, raw_ref)
                focus = str(args.get("focus") or "material, sizing chart, dimensions")[:100]
                if not img_url:
                    scratchpad.append("image: EMPTY_URL")
                elif vision_budget <= 0:
                    scratchpad.append("image: VISION_BUDGET_EXHAUSTED")
                else:
                    vision_budget -= 1
                    raw_bytes, media, err_note = await fetch.get_bytes(img_url, ua=AGENT_VISION_UA)
                    if not raw_bytes:
                        scratchpad.append(f"image({raw_ref[:40]}): {err_note or 'FETCH_FAILED'}")
                    else:
                        b64 = base64.b64encode(raw_bytes).decode("ascii")
                        vision = await model.vision_extract(f"data:{media};base64,{b64}", focus, cleaner)
                        findings.inspected_images.append(img_url)
                        valid_sources.add(img_url)
                        spec_s = ", ".join(f"{p.name}:{p.value}" for p in vision.specs[:4])
                        scratchpad.append(
                            f"vision({raw_ref[:36]}): found={vision.readableSpecsFound}, mat={vision.material}, size={vision.size}, specs=[{spec_s}], note={vision.summary[:80]}"
                        )

            elif name == "submit_agent_findings":
                try:
                    coerced = {
                        "material": str(args.get("material") or "")[:160],
                        "size": str(args.get("size") or "")[:160],
                        "gtin": str(args.get("gtin") or "")[:64],
                        "additionalSpecs": [
                            {"name": str(s.get("name") or "")[:80], "value": str(s.get("value") or "")[:160]}
                            for s in (args.get("additionalSpecs") or [])[:8]
                            if isinstance(s, dict) and s.get("name") and s.get("value")
                        ],
                        "merchantReturnDays": max(0, min(365, int(args.get("merchantReturnDays") or 0))),
                        "returnFees": normalize_return_fees(str(args.get("returnFees") or "")),
                        "applicableCountry": str(args.get("applicableCountry") or "")[:8].upper(),
                        "sourceRef": str(args.get("sourceRef") or "")[:256],
                        "evidenceSummary": str(args.get("evidenceSummary") or "")[:280],
                    }
                    parsed_sub = SubmittedFindings.model_validate(coerced)
                except Exception:
                    scratchpad.append("submit: INVALID_SCHEMA")
                else:
                    src = cleaner.text(parsed_sub.sourceRef) or "/"
                    if valid_sources:
                        mat = cleaner.text(parsed_sub.material)
                        sz = cleaner.text(parsed_sub.size)
                        gtin = cleaner.text(parsed_sub.gtin)
                        extra_specs = {
                            cleaner.text(sp.name): cleaner.text(sp.value)
                            for sp in parsed_sub.additionalSpecs
                            if cleaner.text(sp.name) and cleaner.text(sp.value)
                        }
                        if mat:
                            findings.product_facts["material"] = scalar(mat)
                        if sz:
                            findings.product_facts["size"] = scalar(sz)
                        if gtin:
                            findings.product_facts["gtin"] = scalar(gtin)
                        if extra_specs:
                            findings.product_facts["specs"] = extra_specs
                        if parsed_sub.merchantReturnDays > 0:
                            findings.policy_facts["merchantReturnDays"] = str(parsed_sub.merchantReturnDays)
                        if parsed_sub.returnFees:
                            findings.policy_facts["returnFees"] = parsed_sub.returnFees
                        if parsed_sub.applicableCountry:
                            findings.policy_facts["applicableCountry"] = parsed_sub.applicableCountry
                        summary = cleaner.text(parsed_sub.evidenceSummary)
                        if summary:
                            findings.highlights.append(f"Agent 取证（{src[:72]}）：{summary}")
                    submitted = True
                    break

        if submitted:
            break

    if findings.visited_paths or findings.inspected_images:
        trace_parts = []
        if findings.visited_paths:
            trace_parts.append(f"自主寻路探查 {len(findings.visited_paths)} 个页面（{', '.join(findings.visited_paths[:3])}）")
        if findings.inspected_images:
            trace_parts.append(f"多模态审阅 {len(findings.inspected_images)} 张商品详情图")
        trace_line = "Agent " + "、".join(trace_parts) + "。"
        if not findings.highlights:
            findings.highlights.append(trace_line)

    return findings
