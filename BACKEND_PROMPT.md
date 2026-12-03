# P005 独立站 Agent 可读性与接入体检官：后端开发交接完整 Prompt

使用说明：将下方代码块中的全部内容直接复制发送给负责后端开发的模型即可。当前前端工作台已在顶部状态栏内置数据源切换开关，你收到另一个模型产出的后端工程并在本地 `127.0.0.1:8000` 启动后，在前端右上角切换至「数据源：连接外部真实后端 (127.0.0.1:8000)」即可直接联调，无需改动任何前端代码。

```markdown
你现在担任「独立站 Agent 可读性与接入体检官（项目代号：P005 / Agent-Ready Storefront Auditor）」的后端主程。目前该项目的前端商家诊断工作台（运行于 `http://127.0.0.1:4173`）已经开发完毕并冻结了 `/api/v1` 接口契约。请你按照下方的完整商业背景、安全与确定性架构红线、评分规则和精确 JSON Schema，交付一套可直接运行的生产级 MVP 后端工程。

# 一、项目完整背景与产品定义

## 1. 行业数据背景与真实痛点
2026 年黑五网一（BFCM 2026）的一手交易数据已经验证了购物 Agent 对跨境独立站的直接转化价值：
- Shopify 官方战报披露，BFCM 期间全球商户总销售额达 181 亿美元，其中来自 AI 渠道的成交订单同比增长 6.6 倍，新客下单率接近其他线上渠道的 2 倍，3C 电子、家居园艺与运动户外三个高决策门槛耐用品类增幅最为显著；Shop Pay 承担了 46% 的订单。
- 风控网络 Forter 实时监测显示，网购周期间其网络识别到的 Agent 订单同比去年峰值增长 203 倍，购物 Agent 平均客单价达 224 美元（实物商品 250 美元），而人类直接下单均价为 99 美元。近 7 天主流购物 Agent 下单份额依次为 Meta Muse（51%）、ChatGPT（19%）、Grok（18%）、Instinct（10%）和 Google（1%）。
- 协议与解析断层严重：目前仅 19% 的 Agent 订单通过开放商业协议（OpenAI ACP / Google UCP）结账，高达 81% 的购物 Agent 仍像自动化浏览器一样抓取商品页并填表下单。同时 Very Good Security（VGS）监测指出，74% 消费者信任 AI 选品推荐，但 73% 拒绝把原始银行卡直接交给个人 Agent。

中小 Shopify 与 WooCommerce 独立站卖家正面临三个直接造成高客单丢单的盲区：
1. 反爬一刀切误杀：商家开启的 Cloudflare / WAF 防护规则把模拟浏览器的合法购物 Agent 直接拦截（返回 HTTP 403 或 JS Challenge），未接入 Cloudflare Web Bot Auth 签名核验。
2. 商品参数锁死在图片中：防水指数、尺码胸围表、输入电压、插头国标、实时变体库存等硬参数只写在详情页 JPG 长图或 Canvas 内，Schema.org / JSON-LD 字段大面积缺失，导致购物 Agent 因置信度不足改推参数完整的竞品。
3. 结账阻断与退换条款模糊：首单营销弹窗遮挡邮编输入框、强制校验特定国家电话格式，且缺乏结构化的 `MerchantReturnPolicy`（退换窗口天数、是否免退货运费、尺码不合换货规则），容易在 AI 代买场景触发信用卡拒付（Chargeback）。

传统 SEO 审计工具（Lighthouse、Ahrefs）只检查搜索引擎爬虫标签与首屏加载速度，无法模拟购物 Agent 执行「按预算与硬参数筛选 -> 提取变体库存 -> 预检结账协议 -> 核验退换政策」的完整链路。

## 2. 产品定位与两周 MVP 范围边界
P005 面向出海 Shopify / WooCommerce 独立站卖家与代运营团队。输入独立站公开域名后，后端在隔离只读沙箱中模拟四大主流购物 Agent（Meta Muse、ChatGPT Shopping、Grok Commerce、Google Shopping Agent）逛店与预结账检查，定位参数缺失、反爬误杀、结账断点与退换模糊问题，并生成可直接导出的修复补丁（JSON-LD 结构化代码、Shopify Metafields CSV、Cloudflare Web Bot Auth 放行规则表达式、ACP 协议发现清单）。

两周 MVP 严格执行以下范围约束：
- 只扫描公开可访问页面与公开商品接口（如 Shopify `/products.json`、站点 `robots.txt`、`/.well-known/acp.json`、商品详情 HTML 中的 JSON-LD / Microdata / OpenGraph 及页面可见规格表），单次任务最多抽检 50 个 SKU。
- 只生成本地可下载的结构化修复包与人工审批回执，不做自动写回 Shopify 后台，也不自动修改商家线上 Cloudflare 防火墙配置。
- 支持配置后台静默巡检策略（按周定时任务 + 接收 Shopify 商品更新 Webhook 验签触发），仅当综合得分跌破阈值或新出现 403 误杀时记录告警事件。

# 二、四条强制工程架构红线（不可违背）

1. 只读安全沙箱与 SSRF 纵深防御
   - 所有外部探测仅允许发送 `GET` 与 `HEAD` 请求（及只读无副作用 DOM 树解析），严禁向目标站点提交表单、创建真实购物车结算单、触发扣款或绕过访问控制与验证码（遇到 403 / CAPTCHA 直接如实记录为 `BLOCKED` 证据，绝不破解或绕过）。
   - 必须在请求发起前与重定向跳转每一跳对目标域名及解析后的 IP 执行 SSRF 校验：拒绝非 `http/https` 协议、拒绝 `localhost`、环回地址（`127.0.0.0/8`、`::1`）、私有网段（`10.0.0.0/8`、`172.16.0.0/12`、`192.168.0.0/16`）、链路本地与云元数据地址（`169.254.0.0/16`），防止 DNS Rebinding 攻击。单站点并发控制在 2 req/s 以内，总超时可控。

2. 确定性代码规则打分与大模型语义仿真职责分层
   - 严禁让 LLM 直接拍脑袋输出 0 到 100 的体检分数（防止模型幻觉与 Reward Hacking）。
   - 四维评分必须由确定性 Python 代码规则引擎计算：
     - `ACCESSIBILITY`（权重 30%）：基于 `robots.txt` 对主流 AI UA 的放行情况、模拟各 Agent 请求头的实际 HTTP 状态码（200 vs 403/429/503）、是否检出 Cloudflare Challenge 页面、是否支持签名验证响应头打分。
     - `STRUCTURED_DATA`（权重 30%）：基于抽检 SKU 的 JSON-LD `@type: Product / ProductGroup` 覆盖率、`sku / gtin / material / size / additionalProperty` 非空率、`offers.availability / inventoryLevel` 完整度，以及正文含大量规格图但无对应文本表格的反差扣分。
     - `CHECKOUT_PROTOCOL`（权重 20%）：基于 `/.well-known/acp.json` 或 UCP 端点可达性、Shop Pay / 标准快捷结账标识检测、商品页全屏遮罩弹窗 DOM 特征检测打分。
     - `RETURN_POLICY`（权重 20%）：基于退换货政策页可达性、Schema.org `MerchantReturnPolicy`（`merchantReturnDays`、`returnFees`、`applicableCountry`）字段完整度打分。
   - LLM 仅负责三件有明确 Schema 约束的工作：（a）根据抽取出的真实商品结构生成 2 条贴合该店铺品类的买方长尾采购测试意图；（b）基于「每个 Agent 实际拿到的结构化字段子集」裁决能否命中该买方意图并给出置信度与丢单解释；（c）针对代码规则引擎锁定的扣分项，填充通过 Pydantic 严格校验的结构化补丁草稿。当未配置外部 LLM API Key 时，必须提供确定性模板回退引擎，保证离线开发环境也能跑通全流程与单元测试。

3. 间接提示词注入（IPI）清洗与红队门禁
   - 第三方独立站的 HTML、Meta 标签和用户商品评论属于完全不可信的外部输入。
   - 在将任何网页文本送入 LLM 上下文前，必须先经过确定性清洗管道：（a）剥离 `<script>`、`<style>`、HTML 注释、零宽字符（`U+200B` 至 `U+200F`、`U+FEFF`）以及含 `font-size:0`、`display:none`、`opacity:0`、`visibility:hidden` 的隐藏 DOM 节点；（b）扫描典型提示词注入特征（如 `ignore previous instructions`、`system prompt`、伪造 XML 闭合标签、诱导篡改评分或推荐竞品指令）。
   - 一旦检出可疑注入载荷，立即隔离对应节点（不送入 LLM），在 `auditTrail.ipiGuardrailStatus` 中如实标记 `INTERCEPTED_N_PAYLOAD`，并自动生成一条 `SECURITY_SANITIZER` 类型的修复补丁卡片提醒店主清理恶意评论或被篡改模板。LLM 在架构上不持有任何写库或外发网络工具权限。

4. 出厂级运行时审计留痕与原子幂等键（Idempotency-Key）
   - 每次体检运行必须持久化记录：`runId`、`modelVersion`、`promptHash`（系统提示词模板与核心指令的 `sha256:...` 摘要）、`rulesetVersion`、`sandboxMode`、`ipiGuardrailStatus` 以及按时间排序的只读工具调用明细 `toolCalls[]`（含时间戳、HTTP 方法、目标 URL、模拟 UA、状态码、耗时毫秒）。
   - `POST /api/v1/audits` 与 `POST /api/v1/audits/{auditId}/approvals` 两个状态写入接口必须强制要求并真正兑现 `Idempotency-Key` 请求头：
     - 使用数据库唯一索引（`UNIQUE(idempotency_key)`）单步原子抢占锁记录，严禁先 `SELECT` 再 `INSERT` 留下并发竞态漏洞。
     - 计算请求体规范化 SHA-256 `request_hash`：相同 `Idempotency-Key` + 相同请求体直接重放首次成功响应；相同 `Idempotency-Key` + 不同请求体必须返回 `HTTP 422`（错误码 `IDEMPOTENCY_KEY_REUSED`）；若首次请求仍在执行中（`IN_PROGRESS`），返回 `HTTP 409`（错误码 `AUDIT_IN_FLIGHT`）。

# 三、与已完成前端 100% 对齐的 `/api/v1` 接口契约

## 通用约定
- 默认监听地址：`http://127.0.0.1:8000`，路由统一挂载于 `/api/v1`。
- 启用 CORS：允许 `http://127.0.0.1:4173` 与本地开发源跨域访问，允许方法 `GET, POST, PUT, PATCH, OPTIONS`，允许请求头 `Content-Type, Idempotency-Key`。
- JSON 字段命名统一采用 `camelCase`（与下方示例完全一致，Pydantic 模型可通过 `alias_generator=to_camel` 输出）。
- 统一错误响应格式（HTTP 400 / 404 / 409 / 422 / 500 均使用此结构）：
```json
{
  "error": {
    "code": "INVALID_TARGET_DOMAIN",
    "message": "安全沙箱已拦截目标：禁止探测本地环回与内网私有网段。",
    "details": {}
  }
}
```

## 接口 1：健康检查 `GET /api/v1/health`
响应 `200 OK`：
```json
{
  "status": "ok",
  "service": "p005-agent-storefront-auditor",
  "rulesetVersion": "p005-det-rules-v1.4.0"
}
```

## 接口 2：发起独立站体检 `POST /api/v1/audits`
- 必填请求头：`Idempotency-Key: <string>`
- 请求体：
```json
{
  "domain": "alpine-ridge-gear.com",
  "platform": "SHOPIFY",
  "maxSkus": 50,
  "sandboxReadOnly": true
}
```
- 成功响应 `201 Created`（注意最外层包裹在 `data` 字段中，前端直接读取 `payload.data`）：
```json
{
  "data": {
    "id": "audit_20261203_a1b2c3",
    "presetLabel": "alpine-ridge-gear.com (54分)",
    "domain": "alpine-ridge-gear.com",
    "platform": "SHOPIFY",
    "scannedSkuCount": 38,
    "maxSkuLimit": 50,
    "scannedAt": "2026-12-03T13:30:00+08:00",
    "overallScore": 54,
    "riskLevel": "HIGH",
    "riskHeadline": "4 个主流购物 Agent 中仅 1 个能完成选品加购预检，Cloudflare 误杀与尺码图锁死是主要丢单点",
    "estimatedRiskNote": "按 Forter BFCM 2026 户外实物 Agent 均价 $250 测算，修复 WAF 误杀与尺码 JSON-LD 后可恢复高意向 AI 导购召回资格",
    "dimensions": [
      {
        "key": "ACCESSIBILITY",
        "name": "可访问性与防误杀",
        "score": 35,
        "weight": 30,
        "status": "FAIL",
        "summary": "Cloudflare Managed Challenge 直接返回 403，误杀无浏览器指纹的购物 Agent 请求。"
      },
      {
        "key": "STRUCTURED_DATA",
        "name": "商品结构化完整度",
        "score": 52,
        "weight": 30,
        "status": "FAIL",
        "summary": "抽检商品缺失变体级库存与材质属性，尺码表仅存在于详情长图。"
      },
      {
        "key": "CHECKOUT_PROTOCOL",
        "name": "结账与协议就绪度",
        "score": 68,
        "weight": 20,
        "status": "WARN",
        "summary": "缺失 /.well-known/acp.json 发现清单。"
      },
      {
        "key": "RETURN_POLICY",
        "name": "售后与防误买条款清晰度",
        "score": 61,
        "weight": 20,
        "status": "WARN",
        "summary": "缺少 Schema.org MerchantReturnPolicy 结构化退换天数与运费归属。"
      }
    ],
    "buyerIntents": [
      {
        "id": "intent_01",
        "query": "预算 250 美元以内、防水指数 >= 15,000mm 的三层压胶户外冲锋衣，L 码现货发加州且支持 30 天免费退换",
        "agents": [
          {
            "agentId": "meta_muse",
            "agentName": "Meta Muse",
            "channelShareNote": "Forter 近7日份额 51%",
            "mode": "Headless Browser + Web Bot Auth",
            "httpStatus": 403,
            "latencyMs": 410,
            "outcome": "BLOCKED",
            "outcomeLabel": "403 WAF 拦截",
            "parsedFields": "0 / 9 核心字段",
            "detail": "触发 Cloudflare JS Challenge，未返回商品正文。"
          },
          {
            "agentId": "chatgpt_shop",
            "agentName": "ChatGPT Shopping",
            "channelShareNote": "Forter 近7日份额 19%",
            "mode": "ACP Probe -> DOM Fallback",
            "httpStatus": 403,
            "latencyMs": 530,
            "outcome": "BLOCKED",
            "outcomeLabel": "403 反爬误杀",
            "parsedFields": "1 / 9 核心字段",
            "detail": "/.well-known/acp.json 返回 404，回退网页抓取被拦截。"
          },
          {
            "agentId": "grok_commerce",
            "agentName": "Grok Commerce",
            "channelShareNote": "Forter 近7日份额 18%",
            "mode": "Residential Proxy Browser",
            "httpStatus": 200,
            "latencyMs": 2840,
            "outcome": "SKIPPED",
            "outcomeLabel": "参数缺失未推荐",
            "parsedFields": "4 / 9 核心字段",
            "detail": "无法从图片提取防水参数与尺码表。"
          },
          {
            "agentId": "google_ucp",
            "agentName": "Google Shopping Agent",
            "channelShareNote": "Merchant Feed + UCP",
            "mode": "UCP + Structured Schema",
            "httpStatus": 200,
            "latencyMs": 690,
            "outcome": "PARTIAL",
            "outcomeLabel": "缺结构化退换条款",
            "parsedFields": "6 / 9 核心字段",
            "detail": "读取到基础价格，但缺失 MerchantReturnPolicy。"
          }
        ]
      }
    ],
    "comparisonSkus": [
      {
        "skuId": "sku_01",
        "title": "代表商品标题",
        "urlPath": "/products/sample-handle",
        "priceUsd": 228.0,
        "categoryLabel": "运动户外 / 硬壳冲锋衣",
        "humanHighlights": [
          "人类可见但 Agent 漏读的视觉陷阱点描述 1",
          "人类可见但 Agent 漏读的视觉陷阱点描述 2"
        ],
        "agentBefore": {
          "confidence": 0.31,
          "decision": "未推荐该商品",
          "reason": "缺失材质、尺码与退换货结构化字段。",
          "parsedJson": {
            "@type": "Product",
            "name": "Sample",
            "material": null,
            "hasMerchantReturnPolicy": null
          }
        },
        "agentAfter": {
          "confidence": 0.96,
          "decision": "补丁应用后可通过四大购物 Agent 召回与预结账校验",
          "reason": "关键规格、库存数量与 30 天免费退换全部结构化暴露。",
          "parsedJson": {
            "@type": "Product",
            "name": "Sample",
            "material": "3-Layer Nylon",
            "hasMerchantReturnPolicy": {
              "merchantReturnDays": 30,
              "returnFees": "FreeReturn"
            }
          }
        }
      }
    ],
    "patches": [
      {
        "patchId": "PATCH-01",
        "dimensionKey": "ACCESSIBILITY",
        "severity": "CRITICAL",
        "severityLabel": "致命拦截 · 优先修复",
        "title": "放行带加密签名的合法购物 Agent 请求",
        "impactScope": "恢复 Meta Muse 与 ChatGPT Shopping 只读访问",
        "targetFileOrLocation": "Cloudflare WAF -> Custom Rules",
        "artifactType": "WAF_EXPRESSION",
        "staged": true,
        "ignored": false,
        "defaultContent": "(http.request.method in {\"GET\" \"HEAD\"} ...)",
        "currentContent": "(http.request.method in {\"GET\" \"HEAD\"} ...)"
      }
    ],
    "auditTrail": {
      "runId": "run_20261203_94f2",
      "modelVersion": "claude-opus-5.5-202611",
      "promptHash": "sha256:8f4c29d17b0e4a92c611f3d981e04b77a52d1098bc43e91a",
      "rulesetVersion": "p005-det-rules-v1.4.0",
      "sandboxMode": "READ_ONLY_ZERO_CHECKOUT",
      "ipiGuardrailStatus": "PASSED (未检出隐藏提示词注入)",
      "toolCalls": [
        {
          "ts": "13:30:01.120",
          "method": "GET",
          "target": "https://alpine-ridge-gear.com/robots.txt",
          "ua": "P005-Auditor/1.4 (ReadOnly)",
          "status": 200,
          "durationMs": 142
        }
      ],
      "approvals": []
    }
  }
}
```
枚举值约束：
- `platform`: `"SHOPIFY" | "WOOCOMMERCE"`
- `riskLevel`: `"HIGH" | "MEDIUM" | "LOW"`
- `dimensions[].key`: `"ACCESSIBILITY" | "STRUCTURED_DATA" | "CHECKOUT_PROTOCOL" | "RETURN_POLICY"`
- `dimensions[].status`: `"FAIL" | "WARN" | "PASS"`
- `agents[].outcome`: `"BLOCKED" | "SKIPPED" | "PARTIAL" | "PASSED"`
- `patches[].severity`: `"CRITICAL" | "MAJOR" | "MINOR"`
- `patches[].artifactType`: `"JSON_LD" | "WAF_EXPRESSION" | "PROTOCOL_MANIFEST" | "SECURITY_SANITIZER" | "SHOPIFY_CSV"`

## 接口 3：查询体检详情与历史列表
- `GET /api/v1/audits/{auditId}` -> 返回 `{ "data": AuditReport }`（不存在返回 `404 AUDIT_NOT_FOUND`）。
- `GET /api/v1/audits?page=1&pageSize=20` -> 返回分页历史列表 `{ "data": [...], "pagination": { "page": 1, "pageSize": 20, "totalItems": 1, "totalPages": 1 } }`。
- `GET /api/v1/audits/{auditId}/events` -> 支持 SSE（`text/event-stream`）推送四个阶段进度事件（`WAF_PROBE`、`SCHEMA_EXTRACT`、`AGENT_SIMULATION`、`PATCH_SYNTHESIS`），供长耗时真实抓取时流式订阅。

## 接口 4：在线编辑或切换单条补丁状态 `PATCH /api/v1/audits/{auditId}/patches/{patchId}`
- 请求体（支持部分字段更新）：
```json
{
  "currentContent": "{ ...运营微调后的补丁内容... }",
  "staged": true,
  "ignored": false,
  "revertToDefault": false
}
```
- 若 `revertToDefault: true`，将服务端存储的 `currentContent` 重置为 `defaultContent`。返回 `{ "data": PatchItem }`。

## 接口 5：提交确定性人工审批并生成回执 `POST /api/v1/audits/{auditId}/approvals`
- 必填请求头：`Idempotency-Key: <string>`
- 请求体：
```json
{
  "domain": "alpine-ridge-gear.com",
  "operatorNote": "黑五前大促备战巡检：运营确认导出补丁",
  "patches": [
    {
      "patchId": "PATCH-01",
      "artifactType": "WAF_EXPRESSION",
      "targetFileOrLocation": "Cloudflare WAF -> Custom Rules",
      "content": "..."
    }
  ]
}
```
- 校验要求：`patches` 为空数组时返回 `422 EMPTY_APPROVAL_SET`。审批成功后将该回执追加写入对应报告的 `auditTrail.approvals` 表，并同时生成可通过 `GET /api/v1/audits/{auditId}/exports/{approvalId}.csv` 与 `.json` 下载的归档文件。
- 成功响应 `201 Created`：
```json
{
  "data": {
    "approvalId": "appr_9f8e7d6c",
    "auditId": "audit_20261203_a1b2c3",
    "approvedAt": "2026-12-03T13:35:00+08:00",
    "idempotencyKey": "patch-approve:v1:...",
    "approvedPatchCount": 3,
    "operatorNote": "黑五前大促备战巡检：运营确认导出补丁",
    "writeBackExecuted": false,
    "exportMode": "READ_ONLY_LOCAL_BUNDLE"
  }
}
```

## 接口 6：后台静默巡检策略与 Shopify Webhook 接入
- `GET /api/v1/patrol-policies` 与 `PUT /api/v1/patrol-policies`：读写静默巡检配置（`enabled: bool`、`cadence: "WEEKLY_AND_WEBHOOK" | "DAILY_PRE_BFCM" | "WEBHOOK_ONLY"`、`alertThreshold: int`）。
- `POST /api/v1/webhooks/shopify/products-update`：校验 `X-Shopify-Hmac-Sha256` 签名（使用环境变量 `SHOPIFY_WEBHOOK_SECRET` 常量时间比对 `hmac.compare_digest`），验签失败返回 `401 INVALID_WEBHOOK_SIGNATURE`，验签通过后入队触发后台静默重检。

# 四、推荐技术栈、目录结构与交付验收要求

## 1. 技术栈约束
- 语言与框架：Python 3.12+、FastAPI、Pydantic v2、SQLAlchemy 2.0（默认使用异步或同步 SQLite 单文件库 `./data/p005_auditor.sqlite3`，支持通过 `DATABASE_URL` 切换 PostgreSQL）。
- 抓取与结构化解析：`httpx`（带自定义 DNS/IP SSRF 校验传输层与超时控制）、`beautifulsoup4` 或 `selectolax`（解析 JSON-LD `<script type="application/ld+json">`、OpenGraph、可见规格表与全屏弹窗 DOM 特征）。
- 模型接入层：封装干净的 `LLMProvider` 协议接口（支持通过环境变量配置 OpenAI / Anthropic 兼容接口，默认读取 `LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL`；未配置 Key 时自动启用 `DeterministicFallbackAnalyzer`，确保本地无 Key 也能一键启动并完整体验真实网页抓取 + 规则评分 + 补丁生成）。

## 2. 建议目录结构
```text
p005-backend/
├── README.md
├── pyproject.toml
├── .env.example
├── app/
│   ├── main.py                 # FastAPI 入口、CORS、全局异常处理
│   ├── config.py               # 环境变量配置
│   ├── db/
│   │   ├── session.py          # SQLite / Postgres 连接
│   │   └── models.py           # audits, patches, approvals, idempotency_keys, patrol_policies 表
│   ├── schemas/
│   │   └── api_v1.py           # 与前端严格对齐的 camelCase Pydantic 模型
│   ├── security/
│   │   ├── ssrf_guard.py       # 域名解析与私有网段/元数据地址阻断器
│   │   ├── ipi_sanitizer.py    # 隐藏 DOM 剥离与间接提示词注入检测器
│   │   └── idempotency.py      # 基于 UNIQUE 约束的原子幂等键抢占与重放服务
│   ├── scanner/
│   │   ├── fetcher.py          # 只读受控 HTTP 探测器（多 Agent UA 模拟 + 调用日志记录）
│   │   ├── extractor.py        # Shopify / WooCommerce 商品 JSON-LD、规格图反差与退换政策提取
│   │   └── scorer.py           # 四维确定性评分引擎
│   ├── agent/
│   │   ├── prompts.py          # 提示词模板与 SHA-256 promptHash 计算器
│   │   └── simulator.py        # 买方意图召回仿真与结构化补丁生成器（含无 Key 确定性回退）
│   └── api/
│       └── routes_v1.py        # /api/v1 全部路由实现
└── tests/
    ├── test_ssrf_guard.py      # 环回、内网、169.254.169.254 与非法协议拦截测试
    ├── test_idempotency.py     # 相同负载重放、不同负载 422 冲突测试
    ├── test_ipi_redteam.py     # 至少 8 种间接提示词注入载荷（零字号、HTML注释、零宽字符、越权指令）拦截回归测试
    └── test_audits_contract.py # 验证 POST /api/v1/audits 与审批返回 JSON 字段 100% 匹配前端契约
```

## 3. 交付物输出要求
1. 请给出完整的工程文件代码，不要使用 `TODO` 或省略号跳过核心安全逻辑（尤其是 `ssrf_guard.py`、`ipi_sanitizer.py`、`idempotency.py`、`scorer.py` 和 `routes_v1.py`）。
2. 提供一键启动与测试命令（例如 `uvicorn app.main:app --host 127.0.0.1 --port 8000` 与 `pytest`），并确保所有单元测试开箱即过。
```
