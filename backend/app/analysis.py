"""Buyer-intent simulation and local patch drafts. Model outputs cannot alter scores."""

import asyncio
import csv
import hashlib
import io
import json
import os
from typing import Literal, Protocol

import httpx
from pydantic import Field

from .agent import VisionExtraction, strip_json_fence
from .extract import FIELDS
from .scanner import PROFILES
from .types import AgentResult, Comparison, Intent, Patch, Probability, View, Wire


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)


def _prepare_messages(messages: list[dict], base_url: str) -> list[dict]:
    """Split long string contents into <=600-char text blocks for OpenAI-Next Claude channels."""
    if "openai-next" not in base_url:
        return messages
    prepared = []
    for m in messages:
        c = m.get("content")
        if m.get("role") in ("system", "user") and isinstance(c, str) and len(c) > 600:
            prepared.append(
                {
                    **m,
                    "content": [
                        {"type": "text", "text": c[i : i + 600]}
                        for i in range(0, len(c), 600)
                    ],
                }
            )
        else:
            prepared.append(m)
    return prepared


def _parse_openai_chat(response: httpx.Response) -> dict:
    """Parse either standard JSON or SSE text/event-stream chat completion chunks."""
    ctype = response.headers.get("content-type", "").lower()
    raw = response.text
    if "text/event-stream" not in ctype and not raw.lstrip().startswith("data:"):
        return response.json()
    content_parts: list[str] = []
    calls_by_idx: dict[int, dict] = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        if not payload or payload == "[DONE]":
            continue
        try:
            chunk = json.loads(payload)
        except ValueError:
            continue
        choices = chunk.get("choices") or []
        if not choices:
            continue
        delta = choices[0].get("delta") or {}
        if delta.get("content"):
            content_parts.append(delta["content"])
        for tc in delta.get("tool_calls") or []:
            idx = int(tc.get("index", 0))
            slot = calls_by_idx.setdefault(
                idx,
                {"id": "", "type": "function", "function": {"name": "", "arguments": ""}},
            )
            if tc.get("id"):
                slot["id"] = tc["id"]
            fn = tc.get("function") or {}
            if fn.get("name"):
                slot["function"]["name"] += fn["name"]
            if fn.get("arguments"):
                slot["function"]["arguments"] += fn["arguments"]
    msg: dict = {"role": "assistant", "content": "".join(content_parts)}
    if calls_by_idx:
        msg["tool_calls"] = [calls_by_idx[k] for k in sorted(calls_by_idx)]
    return {"choices": [{"message": msg}]}


ROLE = """你是只读证据分析员，只返回合法JSON。保留约束顺序，置信度不超上限。"""
TASKS = {
    "intents": '改写两组采购条件为自然中文买方查询，格式: {"queries":["问句1","问句2"]}',
    "judgments": '逐项解释8组命中或缺失字段，格式: {"judgments":[{"outcome":"BLOCKED|SKIPPED|PARTIAL|PASSED","confidence":0.5,"detail":"简述"}]}',
    "patches": '逐张给出人工核对提示，格式: {"patches":[{"patchId":"PATCH-01","review":"简短核对建议","mappings":[]}]}',
}


class Questions(Wire):
    queries: list[str] = Field(min_length=2, max_length=2)


class Explanation(Wire):
    outcome: Literal["BLOCKED", "SKIPPED", "PARTIAL", "PASSED"]
    confidence: Probability
    detail: str = Field(min_length=1, max_length=600)


class Judgments(Wire):
    judgments: list[Explanation] = Field(min_length=8, max_length=8)


class Mapping(Wire):
    schemaField: Literal["material", "size", "gtin"]
    sourceLabel: str = Field(min_length=1, max_length=160)


class DraftNote(Wire):
    patchId: str
    review: str = Field(min_length=1, max_length=500)
    mappings: list[Mapping] = Field(default_factory=list, max_length=3)


class DraftNotes(Wire):
    patches: list[DraftNote] = Field(max_length=10)


SCHEMAS = {"intents": Questions, "judgments": Judgments, "patches": DraftNotes}
PROMPT_HASH = (
    "sha256:"
    + hashlib.sha256(
        dump(
            [ROLE, TASKS, {k: v.model_json_schema() for k, v in SCHEMAS.items()}]
        ).encode()
    ).hexdigest()
)


class LLMProvider(Protocol):
    async def complete(self, task: str, evidence, fallback: Wire) -> Wire: ...


class DeterministicFallbackAnalyzer:
    version = "deterministic-template-v1"
    supports_agent = False

    async def complete(self, task, evidence, fallback):
        return fallback


class RemoteAnalyzer:
    supports_agent = True

    def __init__(self, provider, key, base, model):
        self.provider, self.key, self.base, self.model = (
            provider,
            key,
            base.rstrip("/"),
            model,
        )
        self.used, self.failed = False, False

    @property
    def version(self):
        if not self.used:
            return "deterministic-template-v1"
        return self.model + (" + deterministic-template-v1" if self.failed else "")

    async def _post_json(self, endpoint: str, headers: dict, body: dict, *, timeout: int = 35):
        if endpoint.endswith("/chat/completions") and "messages" in body:
            body = {**body, "messages": _prepare_messages(body["messages"], self.base)}
        async with httpx.AsyncClient(trust_env=False, timeout=timeout) as client:
            for attempt in range(2):
                response = await client.post(endpoint, headers=headers, json=body)
                if response.status_code in (429, 502, 503, 504) and attempt == 0:
                    await asyncio.sleep(1.0)
                    continue
                response.raise_for_status()
                if endpoint.endswith("/chat/completions"):
                    return _parse_openai_chat(response)
                return response.json()

    async def complete(self, task, evidence, fallback):
        schema = SCHEMAS[task]
        system = ROLE + "\n" + TASKS[task]
        compact_ev = json.dumps({"evidence": evidence}, ensure_ascii=False, allow_nan=False)[:1400]
        user = {"role": "user", "content": compact_ev}
        if self.provider == "anthropic":
            endpoint = self.base + "/messages"
            headers = {"x-api-key": self.key, "anthropic-version": "2023-06-01"}
            body = {
                "system": system,
                "model": self.model,
                "max_tokens": 2400,
                "messages": [user],
            }
        else:
            endpoint = self.base + "/chat/completions"
            headers = {"Authorization": "Bearer " + self.key}
            body = {
                "model": self.model,
                "messages": [{"role": "system", "content": system}, user],
                "response_format": {"type": "json_object"},
                "max_tokens": 2400,
                "stream": True,
            }
        try:
            data = await self._post_json(endpoint, headers, body, timeout=30)
            content = (
                data["content"][0]["text"]
                if self.provider == "anthropic"
                else data["choices"][0]["message"]["content"]
            )
            result = schema.model_validate_json(strip_json_fence(content))
            self.used = True
            return result
        except (httpx.HTTPError, ValueError, IndexError, KeyError, TypeError):
            self.failed = True
            return fallback

    async def agent_turn(self, messages: list[dict], tools: list[dict]):
        """Execute one tool-calling reasoning turn for the storefront explorer agent."""
        try:
            if self.provider == "anthropic":
                sys_text = "\n".join(
                    m["content"] for m in messages if m.get("role") == "system"
                )
                anth_msgs = []
                for m in messages:
                    role = m.get("role")
                    if role == "system":
                        continue
                    if role == "assistant" and m.get("tool_calls"):
                        blocks = []
                        if m.get("content"):
                            blocks.append({"type": "text", "text": m["content"]})
                        for tc in m["tool_calls"]:
                            blocks.append(
                                {
                                    "type": "tool_use",
                                    "id": tc["id"],
                                    "name": tc["function"]["name"],
                                    "input": json.loads(tc["function"].get("arguments") or "{}"),
                                }
                            )
                        anth_msgs.append({"role": "assistant", "content": blocks})
                    elif role == "tool":
                        block = {
                            "type": "tool_result",
                            "tool_use_id": m["tool_call_id"],
                            "content": m["content"],
                        }
                        if anth_msgs and anth_msgs[-1]["role"] == "user" and isinstance(anth_msgs[-1]["content"], list):
                            anth_msgs[-1]["content"].append(block)
                        else:
                            anth_msgs.append({"role": "user", "content": [block]})
                    else:
                        anth_msgs.append({"role": role, "content": m.get("content") or ""})
                anth_tools = [
                    {
                        "name": t["function"]["name"],
                        "description": t["function"]["description"],
                        "input_schema": t["function"]["parameters"],
                    }
                    for t in tools
                ]
                data = await self._post_json(
                    self.base + "/messages",
                    {"x-api-key": self.key, "anthropic-version": "2023-06-01"},
                    {
                        "system": sys_text,
                        "model": self.model,
                        "max_tokens": 1600,
                        "tools": anth_tools,
                        "messages": anth_msgs,
                    },
                    timeout=40,
                )
                self.used = True
                text_parts, raw_tcs, norm_calls = [], [], []
                for blk in data.get("content", []):
                    if blk.get("type") == "text":
                        text_parts.append(blk.get("text", ""))
                    elif blk.get("type") == "tool_use":
                        args_obj = blk.get("input") or {}
                        raw_tcs.append(
                            {
                                "id": blk["id"],
                                "type": "function",
                                "function": {
                                    "name": blk["name"],
                                    "arguments": json.dumps(args_obj, ensure_ascii=False),
                                },
                            }
                        )
                        norm_calls.append({"id": blk["id"], "name": blk["name"], "arguments": args_obj})
                return {"role": "assistant", "content": "\n".join(text_parts), "tool_calls": raw_tcs}, norm_calls

            data = await self._post_json(
                self.base + "/chat/completions",
                {"Authorization": "Bearer " + self.key},
                {
                    "model": self.model,
                    "messages": messages,
                    "tools": tools,
                    "max_tokens": 1600,
                    "stream": True,
                },
                timeout=45,
            )
            self.used = True
            msg = data["choices"][0]["message"]
            raw_tcs = msg.get("tool_calls") or []
            norm_calls = []
            for tc in raw_tcs:
                fn = tc.get("function") or {}
                try:
                    parsed_args = json.loads(fn.get("arguments") or "{}")
                    if not isinstance(parsed_args, dict):
                        parsed_args = {}
                except ValueError:
                    parsed_args = {}
                norm_calls.append(
                    {
                        "id": tc.get("id") or "call_0",
                        "name": fn.get("name") or "",
                        "arguments": parsed_args,
                    }
                )
            return {
                "role": "assistant",
                "content": msg.get("content") or "",
                "tool_calls": raw_tcs,
            }, norm_calls
        except (httpx.HTTPError, ValueError, IndexError, KeyError, TypeError):
            self.failed = True
            return {"role": "assistant", "content": ""}, []

    async def vision_extract(self, data_uri: str, focus: str, cleaner) -> VisionExtraction:
        """Inspect a storefront product/sizing image via multimodal vision."""
        prompt = (
            f"只读商品图片规格提取员。核实：{focus}。"
            "仅提取图中清晰可见的真实文字参数；若仅为外观实拍无文字规格设 readableSpecsFound=false。"
            '严格只返回JSON: {"readableSpecsFound":true,"material":"","size":"","specs":[{"name":"","value":""}],"summary":""}'
        )
        try:
            if self.provider == "anthropic":
                head, b64_data = data_uri.split(";base64,", 1)
                media_type = head.removeprefix("data:")
                data = await self._post_json(
                    self.base + "/messages",
                    {"x-api-key": self.key, "anthropic-version": "2023-06-01"},
                    {
                        "model": self.model,
                        "max_tokens": 900,
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {
                                        "type": "image",
                                        "source": {
                                            "type": "base64",
                                            "media_type": media_type,
                                            "data": b64_data,
                                        },
                                    },
                                    {"type": "text", "text": prompt},
                                ],
                            }
                        ],
                    },
                    timeout=40,
                )
                raw_text = data["content"][0]["text"]
            else:
                data = await self._post_json(
                    self.base + "/chat/completions",
                    {"Authorization": "Bearer " + self.key},
                    {
                        "model": self.model,
                        "max_tokens": 900,
                        "stream": True,
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {"type": "text", "text": prompt},
                                    {"type": "image_url", "image_url": {"url": data_uri}},
                                ],
                            }
                        ],
                    },
                    timeout=45,
                )
                raw_text = data["choices"][0]["message"]["content"]
            self.used = True
            parsed = VisionExtraction.model_validate_json(strip_json_fence(raw_text))
            parsed.material = cleaner.text(parsed.material)
            parsed.size = cleaner.text(parsed.size)
            parsed.summary = cleaner.text(parsed.summary)
            parsed.specs = [
                sp
                for sp in parsed.specs
                if cleaner.text(sp.name) and cleaner.text(sp.value)
            ]
            return parsed
        except (httpx.HTTPError, ValueError, IndexError, KeyError, TypeError):
            self.failed = True
            return VisionExtraction()


def provider():
    key = os.getenv("LLM_API_KEY")
    if not key:
        return DeterministicFallbackAnalyzer()
    kind = os.getenv("LLM_PROVIDER", "openai").lower()
    base = os.getenv("LLM_BASE_URL") or (
        "https://api.anthropic.com/v1"
        if kind == "anthropic"
        else "https://api.openai.com/v1"
    )
    model = os.getenv("LLM_MODEL")
    if kind not in ("openai", "anthropic") or not model:
        raise ValueError(
            "设置 LLM_API_KEY 时请同时指定有效的 LLM_PROVIDER 和 LLM_MODEL"
        )
    return RemoteAnalyzer(kind, key, base, model)


def schema_product(item):
    data = {
        k: v
        for k, v in item.items()
        if k in ("@type", "name", "sku", "material", "size", "category", "gtin")
    }
    if item.get("additionalProperty"):
        data["additionalProperty"] = [
            {"@type": "PropertyValue", "name": k, "value": v}
            for k, v in item["additionalProperty"].items()
        ]
    offers = {
        k: item[k]
        for k in ("availability", "price", "priceCurrency", "inventoryLevel")
        if k in item
    }
    if "inventoryLevel" in offers:
        offers["inventoryLevel"] = {
            "@type": "QuantitativeValue",
            "value": offers["inventoryLevel"],
        }
    if offers:
        data["offers"] = {"@type": "Offer", **offers}
    return data


def sample_preview(ev):
    s = next(
        (
            s
            for s in ev.samples
            if s.item.get("priceCurrency") == "USD" and "price" in s.item
        ),
        next(iter(ev.samples), None),
    )
    item = s.item if s else {}
    parsed = schema_product(item)
    projected = dict(parsed)
    af = ev.agent_findings
    merged_specs = dict(s.doc.specs) if s and s.doc.specs else {}
    for k, v in af.product_facts.get("specs", {}).items():
        if k not in merged_specs:
            merged_specs[k] = v
    if merged_specs and not projected.get("additionalProperty"):
        projected["additionalProperty"] = [
            {"@type": "PropertyValue", "name": k, "value": v}
            for k, v in list(merged_specs.items())[:12]
        ]
    for field_key in ("material", "size", "gtin"):
        if field_key not in projected and af.product_facts.get(field_key):
            projected[field_key] = af.product_facts[field_key]
    valid_usd = "price" in item and item.get("priceCurrency") == "USD"
    notes = []
    if not valid_usd:
        notes.append("没有可核实的美元报价。工作台固定显示的 $0.00 是缺失值占位。")
    if s and s.doc.image_gap:
        notes.append("详情区有多张图片，未发现可读规格表。")
    if s and s.doc.specs:
        notes.append("可见规格表：" + "、".join(s.doc.specs.keys()))
    notes.extend(af.highlights[:3])
    before = sum(k in item for k in FIELDS) / len(FIELDS)
    projected_fields = set(k for k in FIELDS if k in item)
    for k in ("material", "size", "gtin", "additionalProperty"):
        if projected.get(k):
            projected_fields.add(k)
    after = min(1.0, max(before, len(projected_fields) / len(FIELDS)))
    return Comparison(
        skuId=item.get("sku") or ("sample_01" if s else "no_sample"),
        title=item.get("name") or ("抽检商品" if s else "本次未取得商品样本"),
        urlPath=s.path if s else "/",
        priceUsd=item["price"] if valid_usd else 0.0,
        categoryLabel=(item.get("category") or "未提供分类")
        + ("" if valid_usd else " · 美元报价未知"),
        humanHighlights=notes or ["详情页已读取，可核对下方结构化字段。"],
        agentBefore=View(
            confidence=before,
            decision="当前可读字段",
            reason="置信度按已取得的核心字段比例计算。",
            parsedJson=parsed,
        ),
        agentAfter=View(
            confidence=after,
            decision="补丁草稿预览",
            reason="只映射可核实的规格。应用效果需上线后复测。",
            parsedJson=projected,
        ),
    )


def spreadsheet_row(values):
    return [
        "'" + v
        if v.lstrip().startswith(("=", "+", "-", "@"))
        or v.startswith(("\t", "\r", "\n"))
        else v
        for v in values
    ]


def csv_text(rows):
    out = io.StringIO(newline="")
    csv.writer(out).writerows(spreadsheet_row(row) for row in rows)
    return out.getvalue()


def patches(ev, dims, preview, platform):
    result = []

    def add(key, kind, title, where, impact, content, severity="MAJOR"):
        result.append(
            Patch(
                patchId=f"PATCH-{len(result) + 1:02}",
                dimensionKey=key,
                artifactType=kind,
                severity=severity,
                severityLabel={
                    "MAJOR": "需修复",
                    "CRITICAL": "优先排查",
                    "MINOR": "建议完善",
                }[severity],
                title=title,
                targetFileOrLocation=where,
                impactScope=impact,
                defaultContent=content,
                currentContent=content,
            )
        )

    if dims[0].score < 100:
        add(
            "ACCESSIBILITY",
            "WAF_EXPRESSION",
            "核对已验证机器人的只读商品访问",
            "Cloudflare WAF / Custom Rules",
            "在日志中核对匹配范围与商户允许的机器人身份；该表达式本身不授予权限。",
            '(cf.bot_management.verified_bot and http.request.method in {"GET" "HEAD"} and (starts_with(http.request.uri.path, "/products/") or starts_with(http.request.uri.path, "/product/")))',
            "MAJOR",
        )
    if dims[1].score < 100:
        add(
            "STRUCTURED_DATA",
            "JSON_LD",
            "补齐商品页结构化规格",
            "商品模板 / JSON-LD",
            "草稿仅含样本中有依据的值，发布前补录缺失属性。",
            dump(
                {
                    "@context": "https://schema.org",
                    "@type": "Product",
                    **preview.agentAfter.parsedJson,
                }
            ),
        )
        if platform == "SHOPIFY":
            rows = [
                [
                    "Handle",
                    "Title",
                    "Material (product.metafields.custom.material)",
                    "Size (product.metafields.custom.size)",
                ]
            ]
            used = set()
            af_prod = ev.agent_findings.product_facts
            for idx, s in enumerate(ev.samples):
                handle = s.path.rstrip("/").rsplit("/", 1)[-1]
                if handle and handle not in used:
                    rows.append(
                        [
                            handle,
                            s.item.get("name", ""),
                            s.item.get("material")
                            or (af_prod.get("material", "") if idx == 0 else ""),
                            s.item.get("size")
                            or (af_prod.get("size", "") if idx == 0 else ""),
                        ]
                    )
                    used.add(handle)
            add(
                "STRUCTURED_DATA",
                "SHOPIFY_CSV",
                "核对并导入商品元字段",
                "Shopify / 商品 CSV",
                "按商品句柄核对字段定义与现有值。",
                csv_text(rows),
            )
    if dims[2].score < 100:
        add(
            "CHECKOUT_PROTOCOL",
            "PROTOCOL_MANIFEST",
            "核对结账协议发现清单",
            "店铺协议发现端点及商品详情模板",
            "填入真实服务端点并复测，记录结账标识与遮罩。",
            dump(
                {
                    "draft": True,
                    "discoveryPaths": ["/.well-known/acp.json", "/.well-known/ucp"],
                    "observedManifest": ev.protocol,
                    "review": [
                        "核实受支持的协议和版本",
                        "填写真实结账端点",
                        "检查快捷结账与遮罩",
                    ],
                }
            ),
        )
    if dims[3].score < 100:
        merged_policy = {**ev.agent_findings.policy_facts, **ev.policy}
        if str(merged_policy.get("merchantReturnDays", "")).isdigit():
            merged_policy["merchantReturnDays"] = int(merged_policy["merchantReturnDays"])
        add(
            "RETURN_POLICY",
            "JSON_LD",
            "补录结构化退换条款",
            "退换政策页 / JSON-LD",
            "请依据已公布的政策补齐天数、费用与适用地区。"
            + ("（已预填 Agent 从页面正文核实的条款草稿）" if ev.agent_findings.policy_facts else ""),
            dump(
                {
                    "@context": "https://schema.org",
                    "@type": "MerchantReturnPolicy",
                    **merged_policy,
                }
            ),
        )
    if ev.cleaner.hits:
        add(
            "STRUCTURED_DATA",
            "SECURITY_SANITIZER",
            "检查被隔离的网页内容",
            "商品评论、模板与元数据",
            "定位隐藏指令，清理来源后重新体检。",
            dump({"action": "REVIEW_QUARANTINED_NODES", "detections": ev.cleaner.hits}),
            "CRITICAL",
        )
    return result


async def simulate(ev, model):
    seed = ev.samples[0].item if ev.samples else {}
    title = seed.get("name") or seed.get("category") or "该店商品"
    # Both scenarios refer to a single product; evidence must match the same variant.
    required = [
        ("price", "priceCurrency", "availability"),
        ("sku", "material", "merchantReturnDays", "returnFees"),
    ]
    queries = [
        f"我想买{title}，请列出有现货且能确认价格和币种的选项。",
        f"购买{title}前，请核实货号、材质、退货期限和退货费用。",
    ]
    budget, currency = seed.get("price"), seed.get("priceCurrency")
    material = seed.get("material")
    if budget is not None and currency:
        queries[0] = (
            f"预算 {budget:g} {currency}，店里有哪些现货的{title}符合这个上限？"
        )
    if material:
        queries[1] = (
            f"想买材质为 {material} 的{title}，能核对货号、退货期限和退货费用吗？"
        )
    qs = await model.complete(
        "intents",
        {"product": title, "constraints": required, "queries": queries},
        Questions(queries=queries),
    )
    labels = {
        "BLOCKED": "访问受限",
        "SKIPPED": "证据不足",
        "PARTIAL": "部分条件可核实",
        "PASSED": "满足本次条件",
    }
    cases, initial, results = [], [], []
    for i, keys in enumerate(required):
        agents = []
        for aid, name, token in PROFILES:
            obs = ev.profiles[aid]
            doc = obs.doc
            rows = [
                {**p, **doc.policy}
                for p in doc.products
                if not seed.get("name") or p.get("name") == seed["name"]
            ]

            def matches(row, k):
                if k == "availability":
                    return str(row.get(k, "")).lower().rsplit("/", 1)[-1] in (
                        "instock",
                        "limitedavailability",
                    )
                if k == "price" and budget is not None and currency:
                    return k in row and row[k] <= budget
                if k == "priceCurrency" and currency:
                    return row.get(k) == currency
                if k == "material" and material:
                    return row.get(k) == material
                return k in row

            best = (
                max(
                    rows, key=lambda row: sum(matches(row, k) for k in keys), default={}
                )
                if obs.page.ok
                else {}
            )
            hit = [k for k in keys if matches(best, k)]
            blocked = obs.page.blocked or not obs.allowed or "受限" in obs.page.note
            outcome = (
                "BLOCKED"
                if blocked
                else "PASSED"
                if len(hit) == len(keys)
                else "PARTIAL"
                if hit
                else "SKIPPED"
            )
            missing = [k for k in keys if k not in hit]
            detail = (
                (obs.page.note or f"HTTP {obs.page.status}，访问受限")
                if blocked
                else (
                    "待核实：" + "、".join(missing)
                    if missing
                    else "本次所需字段均有页面证据。"
                )
            )
            grade = Explanation(
                outcome=outcome, confidence=len(hit) / len(keys), detail=detail
            )
            initial.append(grade)
            cases.append(
                {
                    "query": queries[i],
                    "required": keys,
                    "available": {k: best[k] for k in keys if k in best},
                    "ceiling": grade.model_dump(),
                }
            )
            agents.append(
                AgentResult(
                    agentId=aid,
                    agentName=name,
                    mode="公开商品页只读 UA 模拟",
                    channelShareNote="模拟身份 · " + token,
                    httpStatus=obs.page.status,
                    latencyMs=obs.page.ms,
                    outcomeLabel=labels[outcome],
                    parsedFields=f"{len(hit)} / {len(keys)} 意图字段",
                    **grade.model_dump(),
                )
            )
        query = qs.queries[i].strip()[:360] or queries[i]
        # Preserve the evidence contract even if a model paraphrase omits a constraint.
        results.append(
            Intent(
                id=f"intent_0{i + 1}",
                query=query
                if query == queries[i]
                else query + "（核验条件：" + ", ".join(keys) + "）",
                agents=agents,
            )
        )
    judged = await model.complete("judgments", cases, Judgments(judgments=initial))
    for agent, judgment in zip(
        [a for r in results for a in r.agents], judged.judgments
    ):
        supported = {
            "BLOCKED": {"BLOCKED"},
            "SKIPPED": {"SKIPPED"},
            "PARTIAL": {"PARTIAL", "SKIPPED"},
            "PASSED": {"PASSED", "PARTIAL", "SKIPPED"},
        }
        if (
            judgment.outcome in supported[agent.outcome]
            and judgment.confidence <= agent.confidence
        ):
            agent.outcome = judgment.outcome
            agent.outcomeLabel = labels[judgment.outcome]
            agent.confidence, agent.detail = judgment.confidence, judgment.detail
    return results


async def review_patches(model, drafts):
    if drafts:
        evidence = [
            {
                "patchId": p.patchId,
                "artifactType": p.artifactType,
                "finding": p.title,
                "draftExcerpt": p.currentContent[:180]
                + (" ...(仅展示前180字预览，完整补丁未截断)" if len(p.currentContent) > 180 else ""),
            }
            for p in drafts
        ]
        notes = await model.complete("patches", evidence, DraftNotes(patches=[]))
        by_id = {n.patchId: n for n in notes.patches}
        labels = {
            "material": {"material", "fabric", "材质", "面料"},
            "size": {"size", "尺码", "尺寸"},
            "gtin": {"gtin", "gtin13", "商品条码"},
        }
        for patch in drafts:
            note = by_id.get(patch.patchId)
            if not note:
                continue
            patch.impactScope += " 审核提示：" + note.review
            if (
                patch.dimensionKey == "STRUCTURED_DATA"
                and patch.artifactType == "JSON_LD"
            ):
                product = json.loads(patch.defaultContent)
                specs = {
                    p["name"]: p["value"] for p in product.get("additionalProperty", [])
                }
                for mapping in note.mappings:
                    key, label = mapping.schemaField, mapping.sourceLabel
                    if (
                        key not in product
                        and label in specs
                        and label.casefold() in labels[key]
                    ):
                        product[key] = specs[label]
                patch.currentContent = patch.defaultContent = dump(product)
    return drafts
