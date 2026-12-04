<div align="center">

<img src="./docs/assets/hero-banner.jpg" alt="E-commercial experience improver 顶部主视觉" width="100%" />

<br />

<img src="./docs/assets/brand-mark.svg" alt="E-commercial experience improver" width="56" height="56" />

# E-commercial experience improver

**面向 Shopify 与 WooCommerce 独立站的只读 AI 购物智能体可读性评分、多轮自主寻路与多模态补丁工作台。**

[![Release](https://img.shields.io/badge/release-v1.0.0-C82219?style=flat-square)](https://github.com/2379268088-hue/e-commercial-experience-improver/releases)
[![Live Demo](https://img.shields.io/badge/live_demo-online-146C43?style=flat-square)](https://e-commercial-experience-improver.onrender.com)
[![CI](https://github.com/2379268088-hue/e-commercial-experience-improver/actions/workflows/ci.yml/badge.svg)](https://github.com/2379268088-hue/e-commercial-experience-improver/actions/workflows/ci.yml)
[![Ruleset](https://img.shields.io/badge/ruleset-ecei--rules--v1.4.0-18191C?style=flat-square)](./backend/app/types.py)
[![Zero Auto Write-Back](https://img.shields.io/badge/sandbox-read--only-9A5B00?style=flat-square)](#安全与隔离边界)
[![Python](https://img.shields.io/badge/python-3.12%2B-2563EB?style=flat-square)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?style=flat-square)](https://fastapi.tiangolo.com/)
[![License: MIT](https://img.shields.io/badge/license-MIT-4E535E?style=flat-square)](./LICENSE)

[English](./README.md) · **简体中文** · [在线体验](https://e-commercial-experience-improver.onrender.com) · [界面全景导览](#界面全景导览) · [系统架构](#系统架构与四阶段体检流水线) · [评分模型](#确定性评分引擎) · [快速启动](#快速启动与部署) · [API 文档](#rest-与-sse-接口说明)

</div>

---

## 目录

- [为什么独立站会在 AI 导购推荐中丢单](#为什么独立站会在-ai-导购推荐中丢单)
- [同类方案对比](#同类方案对比)
- [界面全景导览](#界面全景导览)
  - [01. 四维可读性总分与多智能体召回矩阵](#01-四维可读性总分与多智能体召回矩阵)
  - [02. 人类可见页面与智能体 JSON-LD 对照（修复前后预览）](#02-人类可见页面与智能体-json-ld-对照修复前后预览)
  - [03. 只读沙箱边界与人工审批补丁导出](#03-只读沙箱边界与人工审批补丁导出)
  - [04. 静默后台巡检、签名 Webhook 与请求审计链](#04-静默后台巡检签名-webhook-与请求审计链)
- [系统架构与四阶段体检流水线](#系统架构与四阶段体检流水线)
- [确定性评分引擎](#确定性评分引擎)
- [五类结构化补丁产物示例](#五类结构化补丁产物示例)
- [安全与隔离边界](#安全与隔离边界)
- [快速启动与部署](#快速启动与部署)
- [REST 与 SSE 接口说明](#rest-与-sse-接口说明)
- [目录结构与离线验证](#目录结构与离线验证)
- [演进路线与常见问题](#演进路线与常见问题)
- [参与贡献与开源协议](#参与贡献与开源协议)

---

## 为什么独立站会在 AI 导购推荐中丢单

越来越多海外消费者开始让 AI 购物助手（`Meta Muse`、`ChatGPT Shopping`、`Grok Commerce`、`Google Shopping Agent`）代为筛选商品。当买家提出“预算 300 美元以内、M 码有现货、支持 30 天免费退货的防水冲锋衣”时，购物智能体不会像人类那样浏览精美的视觉排版或解读长图海报，只会通过公开 HTTP 请求读取结构化字段与协议发现端点。

<p align="center">
  <img src="./docs/assets/blindspots-vs-ready.jpg" alt="受阻的无结构化独立站与通过校验的结构化独立站对比图" width="100%" />
</p>

许多在浏览器里视觉完整、转化成熟的独立站，往往因为以下三类具体的工程盲区在智能体筛选阶段直接出局：

1. **WAF 与反爬规则误伤合法购物身份**：CDN 默认的广谱防爬规则会对购物智能体 User-Agent 或缺少签名协商的请求直接返回 `HTTP 403` 验证页，导致商品目录在第一跳即被拦截。
2. **核心规格锁死在详情长图与自定义标签中**：尺码表、面料成分、防水指数、电压参数与变体库存散落在 PNG/JPEG 海报图或无语义 `<div>` 块中，缺少 `Schema.org`（`Product` / `ProductGroup`）`JSON-LD` 标注。智能体无法核验约束条件时会直接跳过该商品。
3. **缺少结账发现清单与结构化退换条款**：未配置 `/.well-known/acp.json` 或 `/.well-known/ucp` 协议发现文件，且退换货政策页缺少 `MerchantReturnPolicy` 字段，使智能体无法确认退货窗口期、运费承担方与快捷结账能力。

**E-commercial experience improver** 在严格只读沙箱内对公开 Shopify 与 WooCommerce 店铺执行礼貌抽检，模拟四大主流购物智能体的真实解析视角，输出可复现的 `0-100` 可读性评分，并生成待人工审核的结构化修复补丁包。

---

## 同类方案对比

| 能力维度 | 传统 SEO 检测工具 | 通用网页爬虫脚本 | 自动改站类插件 | E-commercial experience improver |
| :--- | :---: | :---: | :---: | :---: |
| **四大购物智能体身份与 `robots.txt` 探测** | 单一搜索引擎 UA | 自定义爬虫 UA | 不支持 | 覆盖 `Meta Muse`、`ChatGPT`、`Grok`、`Google` |
| **7 项商品核心字段 + 退换条款结构化核验** | 仅看基础 Meta 标签 | 导出原始 HTML | 仅生成局部 `JSON-LD` | 逐字段核验 + 多图缺规格表扣分项 |
| **智能体结账协议发现（`acp.json` / `ucp`）** | 不支持 | 不支持 | 不支持 | 内置协议清单探测与全屏弹窗遮挡检测 |
| **评分可复现性** | 规则计算 | 无评分 | 依赖提示词波动 | `100%` 确定性规则（`ecei-rules-v1.4.0`），模型不改分 |
| **生产店铺写权限要求** | 只读 | 只读 | 需授予后台写权限 | 零自动写回，仅导出本地 `.json` / `.csv` 补丁包 |
| **SSRF 逐跳公网 IP 绑定与隐藏提示词清洗** | 极少支持 | 不支持 | 不支持 | 逐跳锁定公网 IP + DOM 隐藏注入节点清洗 |

---

## 界面全景导览

### 01. 四维可读性总分与多智能体召回矩阵

在顶部输入任意公开的 Shopify 或 WooCommerce 域名即可发起四阶段实时扫描。**总览**视图集中展示 `0-100` 综合得分、四项加权维度进度条，以及按买方真实采购意图组织的智能体召回矩阵，直观呈现每个智能体身份的 HTTP 状态码、响应耗时与字段命中详情。

<p align="center">
  <img src="./docs/assets/overview-live.png" alt="ugmonk.com 线上实测总览：13 个公开 SKU 综合得分 68 分" width="100%" />
  <br />
  <sub><strong>公开独立站实测（<code>ugmonk.com</code>）：</strong>抽检 13 个公开 SKU 综合得分 <code>68 / 100</code>。四个模拟智能体身份均返回 <code>HTTP 200</code>，但因缺少结构化材质、退换天数与 <code>/.well-known/acp.json</code> 清单，多约束采购查询停留在“部分条件可核实”。</sub>
</p>

当店铺防火墙或 `robots.txt` 拦截特定智能体身份时，召回矩阵会直接标出触发 `HTTP 403` 拦截的身份与具体受阻环节：

<p align="center">
  <img src="./docs/assets/overview.png" alt="高风险 WAF 拦截场景：两个购物智能体身份触发 HTTP 403" width="100%" />
  <br />
  <sub><strong>WAF 误拦场景：</strong>广谱机器人防护规则向购物智能体返回 <code>HTTP 403</code> 质询页，访问放行维度跌至 <code>35 / 100</code>。</sub>
</p>

---

### 02. 人类可见页面与智能体 JSON-LD 对照（修复前后预览）

许多商户误以为详情页里写明的卖点天然能被 AI 读取。**页面对照**视图把人类肉眼看到的商品详情证据与智能体实际提取到的 `JSON-LD` 树并排展示，并支持一键切换“应用补丁预览”，在改动主题模板前直观核对字段置信度变化。

<table>
  <thead>
    <tr>
      <th width="50%">修复前（当前智能体读取结果 · 置信度 31%）</th>
      <th width="50%">应用补丁预览（映射可见规格后 · 置信度 96%）</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>
        <img src="./docs/assets/comparison-before.png" alt="修复前 JSON-LD 视图：材质、尺码变体与退货费用缺失" width="100%" />
      </td>
      <td>
        <img src="./docs/assets/comparison-after.png" alt="修复后 JSON-LD 预览：补齐 ProductGroup 与 MerchantReturnPolicy 字段" width="100%" />
      </td>
    </tr>
    <tr>
      <td>
        <sub>核心筛选字段（<code>material</code>、<code>waterproofRating</code>、<code>sizeOptions</code>、<code>returnFees</code>）全部为 <code>null</code>，因为规格说明仅存在于详情图片中。</sub>
      </td>
      <td>
        <sub>将页面可核实的规格映射为标准的 <code>ProductGroup</code>、<code>PropertyValue</code> 与 <code>MerchantReturnPolicy</code> 节点后，字段完整度升至 <code>96%</code>。</sub>
      </td>
    </tr>
  </tbody>
</table>

---

### 03. 只读沙箱边界与人工审批补丁导出

直接向生产店铺后台自动写回主题代码或防火墙规则，极易引发页面样式错乱、结账故障或未经核实的商品承诺风险。本项目严格执行**只读检测边界**：扫描器不索取任何店铺后台 API 密钥，所有修复方案均生成在本地补丁工作台内，交由运营或研发人员逐条编辑、签收并导出。

<p align="center">
  <img src="./docs/assets/sandbox-approval.jpg" alt="透明只读检测舱向人工审核台输出模块化补丁卡与签收印章" width="100%" />
</p>

操作员可在**补丁导出**页内直接修改生成的 `JSON-LD` 代码、Cloudflare WAF 规则表达式、协议清单草稿和 Shopify 元字段 `.csv` 表格，随时忽略不适用项或恢复默认草稿，并在填写审批备注后生成不可篡改的归档回执：

<table>
  <thead>
    <tr>
      <th width="50%">在线编辑结构化补丁卡</th>
      <th width="50%">人工签收归档并导出 JSON / CSV 补丁包</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>
        <img src="./docs/assets/patches.png" alt="带优先级标识与行内编辑能力的补丁工作台" width="100%" />
      </td>
      <td>
        <img src="./docs/assets/export-dialog.png" alt="人工签收弹窗：记录操作备注并下载 JSON 或 Shopify CSV 补丁包" width="100%" />
      </td>
    </tr>
  </tbody>
</table>

---

### 04. 静默后台巡检、签名 Webhook 与请求审计链

店铺更换主题、安装营销弹窗插件或调整 CDN 策略后，原本正常的智能体访问往往会在不知不觉中退化。**巡检设置**视图支持配置定时后台复测周期、经 HMAC 验签的 Shopify `products/update` Webhook 自动重扫、低分回归告警阈值，并可展开查看每一次 HTTP 抽检的完整审计记录（`runId`、`rulesetVersion`、`promptHash`、响应状态码与耗时）。

<p align="center">
  <img src="./docs/assets/governance.png" alt="静默巡检策略配置与展开的 ugmonk.com 真实 HTTP 请求审计记录" width="100%" />
</p>

---

## 系统架构与四阶段体检流水线

后端基于 FastAPI 构建，在同一进程内同时提供 `/api/v1` REST + SSE 实时流接口与零构建原生 ES Module 前端工作台（`public/`），无需打包工具链或外部消息队列即可单机运行或容器化部署。

<p align="center">
  <img src="./docs/assets/architecture.png" alt="E-commercial experience improver 系统架构图" width="100%" />
</p>

### 核心模块职责

- **商户工作台（`public/src/`）**：零第三方前端框架依赖的原生 ES Module 单页应用（`app.js`、`api/client.js`、`utils/exporters.js`），通过幂等 REST 请求与 `EventSource` 订阅四阶段体检进度。
- **FastAPI 网关（`backend/app/main.py`）**：统一校验写操作 `Idempotency-Key` 幂等锁，支持带 `Last-Event-ID` 断点重放的 SSE 事件流，验证 `X-Shopify-Hmac-Sha256` 签名 Webhook，并托管前端静态资源。
- **体检编排器（`backend/app/service.py`）**：以有界并发（`Semaphore(4)`、单次 `170s` 总时限）串联采集、确定性评分、采购模拟与补丁合成，持久化完整的请求追踪审计链。
- **自主寻路与多模态读图智能体（`backend/app/agent.py`）**：配置 `LLM_API_KEY`（如 `claude-sonnet-5-5`）后，自动开启最多 5 轮的有状态 ReAct 工具调用循环（`list_store_links`、`fetch_store_page`、`inspect_product_image`、`submit_agent_findings`），自主定位非标 FAQ/退换政策页、发现隐藏商品链接，并通过多模态视觉接口读取商品详情图中的材质与尺码参数填入补丁草稿，同时严格保持数值评分零漂移。
- **SSRF 防护与礼貌采集器（`backend/app/network.py`、`backend/app/scanner.py`）**：预先核验公网 DNS（本机开启 TUN 代理返回 `198.18.0.0/15` Fake-IP 时自动通过 `1.1.1.1` DoH 获取并校验真实公网 IP）、逐跳锁定已验证公网地址、按站点维持 `>= 0.5s` 请求间隔，遵循 `Protego` `robots.txt` 规则读取 `/products.json`（Shopify）或 `/wp-json/wc/store/v1/products`（WooCommerce），最多抽样 `50` 个公开 SKU。
- **JSON-LD 提取与注入清洗器（`backend/app/extract.py`）**：解析 `Product`、`ProductGroup`、`Offer` 与 `MerchantReturnPolicy` 图谱，同时剥离隐藏 DOM 节点并拦截间接提示词注入文本。
- **采购模拟与补丁合成器（`backend/app/analysis.py`）**：基于各智能体身份实际读到的页面证据判定召回结果，生成确定性补丁草稿；配置可选大模型时仅补充自然语言审阅提示，不改变任何分值。

### 四阶段只读抽检与人工签收流水线

<p align="center">
  <img src="./docs/assets/workflow.png" alt="四阶段独立站体检与人工审批补丁导出流水线" width="100%" />
</p>

1. **`01 WAF_PROBE`（WAF 与规则探测）**：校验目标域名公网 IP（私网或保留地址直接返回 `422 INVALID_TARGET_DOMAIN`），读取 `/robots.txt`，并按 `Meta Muse`、`ChatGPT Shopping`、`Grok Commerce`、`Google Shopping Agent` 四种身份探测商品路径；若中立首页已被拒绝访问，立即停止模拟，绝不轮换身份绕过封禁。
2. **`02 SCHEMA_EXTRACT`（结构化字段提取）**：在 `50s` 采样预算内抽取最多 `maxSkus`（`1-50`）个商品，对齐公开目录接口、页面 `JSON-LD`、可见规格表、快捷结账标识、全屏遮罩弹窗、`/.well-known/acp.json` 与退换货政策页。
3. **`03 AGENT_SIMULATION`（买方意图模拟）**：针对每个智能体各自取得的真实响应，执行两组带约束采购核验（预算现货核验 + 货号/材质/退换条款核验），输出 `PASSED`、`PARTIAL`、`SKIPPED` 或 `BLOCKED`。
4. **`04 PATCH_SYNTHESIS`（补丁草稿合成与审批归档）**：对所有未满 `100` 分的维度生成对应补丁卡，并在检出隐藏提示词注入时追加 `SECURITY_SANITIZER` 高优排查卡；人工确认后调用 `POST /api/v1/audits/{id}/approvals` 生成归档回执并下载 `.json` / `.csv` 文件。

---

## 确定性评分引擎

所有体检报告均按规则集 **`ecei-rules-v1.4.0`**（`backend/app/scanner.py`）执行确定性计算。可选大模型（`LLM_API_KEY`）仅用于润色采购问句和补丁人工核对提示，无法修改分项得分、总分或智能体放行判定。

$$\text{综合得分} = \text{round}\left(0.30 \cdot S_{\text{access}} + 0.30 \cdot S_{\text{data}} + 0.20 \cdot S_{\text{checkout}} + 0.20 \cdot S_{\text{returns}}\right)$$

| 评估维度 | 权重 | 精确计分公式（`0-100`） | 核验信号明细 |
| :--- | :---: | :--- | :--- |
| **访问放行**（`ACCESSIBILITY`） | `30%` | 四个智能体身份均值：`25 * robots允许 + 65 * HTTP正常未受阻 + 10 * Accept-Signature响应头` | 各智能体标识在 `robots.txt` 的许可状态、商品页 HTTP 可达性与 WAF 质询识别、Web Bot Auth 签名协商头。 |
| **结构化数据**（`STRUCTURED_DATA`） | `30%` | 抽样 SKU 均值：`max(0, 40 * 含JSON_LD + 60 * (命中核心字段数 / 7) - 15 * 多图无规格表)` | `JSON-LD` 覆盖率、7 个核心字段（`name`、`sku`、`price`、`priceCurrency`、`availability`、`material`、`size`）完整度，详情区多图但无文字规格表扣 `15` 分。 |
| **结账协议**（`CHECKOUT_PROTOCOL`） | `20%` | `50 * 协议清单有效 + 样本均值(30 * 快捷结账标识 + 20 * 无全屏弹窗遮挡)` | `/.well-known/acp.json` 或 `/.well-known/ucp` 有效清单、Shop Pay 等快捷结账标识、无遮挡主内容的模态弹窗。 |
| **退换政策**（`RETURN_POLICY`） | `20%` | `40 * 退换政策页可达 + 20 * 命中结构化退换字段数`（最多 3 项） | 公开退换货政策页可达性，以及 `MerchantReturnPolicy` 三项核心字段（`merchantReturnDays`、`returnFees`、`applicableCountry`）。 |

**风险等级划分**：
- **`HIGH`（`0 - 59` 分）**：存在直接阻断召回的障碍（如购物智能体遭遇 `HTTP 403` 拦截，或全站缺少商品 `JSON-LD`）。
- **`MEDIUM`（`60 - 79` 分）**：页面可正常访问，但缺少材质、尺码变体、结构化退换政策或 `acp.json`，导致多条件导购查询仅能部分核实。
- **`LOW`（`80 - 100` 分）**：四个智能体身份放行顺畅，核心商品规格、结账发现清单与退换条款均具备完善的结构化证据。

---

## 五类结构化补丁产物示例

系统会根据各维度的实际失分项，按需生成最多五类可直接审阅和导出的补丁草稿（`backend/app/analysis.py`）：

### 1. `WAF_EXPRESSION`（Cloudflare 自定义放行核对规则）
严格限定为通过平台验证的机器人身份，且仅匹配商品详情路径上的 `GET` / `HEAD` 只读请求：

```txt
(cf.bot_management.verified_bot and http.request.method in {"GET" "HEAD"} and (starts_with(http.request.uri.path, "/products/") or starts_with(http.request.uri.path, "/product/")))
```

### 2. `JSON_LD`（`Schema.org` 商品与退换货结构化标注）
仅映射公开目录接口与页面可见规格表中已有依据的属性值，绝不凭空编造未核实的商品参数：

```json
{
  "@context": "https://schema.org",
  "@type": "Product",
  "name": "Analog Wood Card Holder",
  "sku": "ANALOG-HOLDER-WALNUT",
  "material": "Solid American Walnut",
  "offers": {
    "@type": "Offer",
    "availability": "https://schema.org/InStock",
    "price": 59.0,
    "priceCurrency": "USD"
  },
  "additionalProperty": [
    { "@type": "PropertyValue", "name": "Finish", "value": "Natural Oil" }
  ]
}
```

### 3. `PROTOCOL_MANIFEST`（`/.well-known/acp.json` 结账协议发现草稿）
提供符合 Agentic Commerce Protocol（`ACP`）与 Universal Commerce Protocol（`UCP`）路径约定的核对模板：

```json
{
  "draft": true,
  "discoveryPaths": ["/.well-known/acp.json", "/.well-known/ucp"],
  "observedManifest": false,
  "review": [
    "核实受支持的协议和版本",
    "填写真实结账端点",
    "检查快捷结账与遮罩"
  ]
}
```

### 4. `SHOPIFY_CSV`（带公式注入转义的元字段导入表）
按商品 `Handle` 导出 `custom.material` 与 `custom.size` 元字段导入模板，并对 `=`、`+`、`-`、`@` 开头的单元格自动前置单引号转义：

```csv
Handle,Title,Material (product.metafields.custom.material),Size (product.metafields.custom.size)
analog-starter-kit,Analog Starter Kit,Solid American Walnut,Standard
```

### 5. `SECURITY_SANITIZER`（隐藏提示词注入隔离排查单）
当评论区或模板隐藏节点中检出覆盖指令（如 `ignore previous instructions`）时生成 `CRITICAL` 级排查卡，标明拦截次数供商户清理异常挂件或评论源。

---

## 安全与隔离边界

- **SSRF 与 DNS 重绑定防护（`backend/app/network.py`）**：仅允许 `http`/`https` 与标准端口（`80`/`443`），连接前解析全部 `A`/`AAAA` 记录，拒绝回环、内网、链路本地（`169.254.0.0/16`）、CGNAT、基准测试网段（`198.18.0.0/15`）及保留地址，并在每一次重定向跳数上逐跳绑定已校验的公网 IP，同时保留原始 `Host` 头与 TLS SNI。
- **礼貌只读抓取**：全程只发送 `GET` 请求，严格遵守 `robots.txt`，同一店铺全局限速间隔 `>= 0.5s`，不提交表单、不加购、不触发任何写接口。
- **间接提示词注入（`IPI`）清洗（`backend/app/extract.py`）**：解析前自动剥离 `<script>`、`<style>`、`<template>`、HTML 注释、`[hidden]`、`aria-hidden="true"` 以及 `display:none` / `visibility:hidden` / `opacity:0` / `font-size:0` 等不可见节点。
- **常量时间 Webhook 验签**：使用 `hmac.compare_digest` 校验 `X-Shopify-Hmac-Sha256` 签名及绑定店铺域名后才入队复测任务。
- **表格公式注入防护**：所有导出的 `.csv` 文件统一写入 UTF-8 BOM 头，并对以 `=`、`+`、`−`、`@`、制表符或换行符开头的单元格前置 `'` 转义。

> **本地 TUN 代理 / Fake-IP 自动兼容**：当本机开启 Clash / Surge 等代理软件的 Fake-IP 模式（域名被映射至 `198.18.0.0/15` 网段）时，`network.py` 会自动向 `1.1.1.1` DoH 查询并严格核验目标域名的真实公网 `A`/`AAAA` 记录后再建立绑定连接，无需手动关闭系统代理；指向内网或回环地址的域名仍会被严格拦截（`422 INVALID_TARGET_DOMAIN`）。

---

## 快速启动与部署

### 1. 使用 `uv` 一键启动（推荐）

需安装 Python `3.12+` 与 [`uv`](https://docs.astral.sh/uv/)：

```bash
git clone https://github.com/2379268088-hue/e-commercial-experience-improver.git
cd e-commercial-experience-improver/backend
./start.sh
```

启动后浏览器打开 `http://127.0.0.1:8000` 即可进入工作台，交互式接口文档位于 `http://127.0.0.1:8000/docs`。

### 2. 使用标准 `venv` + `pip`

```bash
git clone https://github.com/2379268088-hue/e-commercial-experience-improver.git
cd e-commercial-experience-improver
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
cd backend && mkdir -p data
uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

### 3. 使用 Docker 容器运行

```bash
docker build -t e-commercial-experience-improver .
docker run --rm -p 8000:8000 \
  -v "$(pwd)/backend/data:/app/backend/data" \
  e-commercial-experience-improver
```

### 4. Render 云端一键部署

仓库根目录已内置 [`render.yaml`](./render.yaml) 蓝图配置：

- **Build Command**：`pip install --upgrade pip && pip install -r backend/requirements.txt`
- **Start Command**：`cd backend && mkdir -p data && uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`
- **Health Check Path**：`/api/v1/health`

### 环境变量配置

可将 `backend/.env.example` 复制为 `backend/.env` 按需调整配置。默认无需填写任何大模型密钥即可完整运行确定性扫描与补丁导出：

| 变量名 | 默认值 | 用途说明 |
| :--- | :--- | :--- |
| `DATABASE_URL` | `sqlite:///./data/ece_improver.sqlite3` | SQLAlchemy 数据库连接串（生产多实例可切换为 `postgresql+psycopg://...`）。 |
| `LLM_PROVIDER` | `openai` | 可选审阅提示生成服务商（支持 `openai` 或 `anthropic`）。 |
| `LLM_API_KEY` | *（未设置）* | 配置后启用自然语言采购问句与审阅备注润色；未设置或超时自动回退至 `deterministic-template-v1`。 |
| `LLM_MODEL` | *（未设置）* | 启用 `LLM_API_KEY` 时必填的模型名称（如 `gpt-4o-mini` 或 `claude-3-5-haiku-latest`）。 |
| `LLM_BASE_URL` | 官方默认地址 | 自定义兼容接口地址。 |
| `SHOPIFY_WEBHOOK_SECRET` | *（未设置）* | 校验 Shopify `X-Shopify-Hmac-Sha256` 请求头签名的共享密钥。 |
| `SHOPIFY_WEBHOOK_SHOP_DOMAIN` | 单店铺自动绑定 | 允许接收 Webhook 的 `*.myshopify.com` 店铺域名。 |
| `SHOPIFY_STOREFRONT_DOMAIN` | 与店铺域名一致 | 收到合法 Webhook 后实际执行抽检的公开独立站域名。 |

---

## REST 与 SSE 接口说明

所有接口统一挂载在 `/api/v1` 前缀下。发起体检与审批归档接口须携带 `Idempotency-Key` 请求头（`1-128` 字符），防止网络重试引发重复抓取或重复归档。

| 请求方法与路径 | 功能说明 |
| :--- | :--- |
| `GET /api/v1/health` | 健康检查与当前生效规则集版本（`ecei-rules-v1.4.0`）。 |
| `POST /api/v1/audits` | 发起公开独立站只读体检（需传 `Idempotency-Key`）。 |
| `GET /api/v1/audits` | 分页查询历史实测报告列表（`page`、`pageSize`）。 |
| `GET /api/v1/audits/{id}` | 获取单次体检完整报告、商品解析对照、补丁列表与 HTTP 请求轨迹。 |
| `GET /api/v1/audits/{id}/events` | 订阅四阶段 SSE 实时进度流（支持 `Last-Event-ID` 断点续传）。 |
| `PATCH /api/v1/audits/{id}/patches/{patchId}` | 保存补丁文本修改、切换暂存/忽略状态或恢复默认内容。 |
| `POST /api/v1/audits/{id}/approvals` | 提交人工审批快照并生成不可变归档回执（需传 `Idempotency-Key`）。 |
| `GET /api/v1/audits/{id}/exports/{approvalId}.{json\|csv}` | 下载已审批归档的 `.json` 或 Shopify `.csv` 补丁包。 |
| `GET / PUT /api/v1/patrol-policies` | 读取或更新后台定时巡检频率与低分告警阈值。 |
| `GET /api/v1/patrol-alerts` | 查询近期因分数跌破阈值、单次下降 `>= 10` 分或新增 `403` 产生的巡检告警。 |
| `POST /api/v1/webhooks/shopify/products-update` | 接收经 HMAC-SHA256 验签的 Shopify 商品更新通知。 |

### 命令行调用示例

```bash
# 1. 对公开 Shopify 独立站发起一次幂等只读体检
curl -s -X POST http://127.0.0.1:8000/api/v1/audits \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: audit-ugmonk-20261203-01" \
  -d '{
    "domain": "ugmonk.com",
    "platform": "SHOPIFY",
    "maxSkus": 20
  }' | python3 -m json.tool

# 2. 订阅或重放四阶段 SSE 进度流
curl -N http://127.0.0.1:8000/api/v1/audits/audit_8f4c2b1e9a0d/events
```

---

## 目录结构与离线验证

```text
e-commercial-experience-improver/
├── .github/                  # GitHub Actions 自动化验证与 Issue/PR 模板
├── backend/                  # FastAPI 服务与确定性评分引擎
│   ├── app/
│   │   ├── main.py           # HTTP 路由、SSE 事件流、Webhook 验签与静态资源挂载
│   │   ├── network.py        # SSRF 公网 IP 锁定、重定向逐跳核验与限速器
│   │   ├── scanner.py        # Shopify/WooCommerce 与 robots.txt 采集及四维计分
│   │   ├── extract.py        # Schema.org JSON-LD 提取与隐藏注入节点清洗
│   │   ├── service.py        # 有界并发体检编排与审计链记录
│   │   ├── agent.py          # 有状态多轮 ReAct 寻路与多模态商品图规格提取智能体
│   │   ├── analysis.py       # 采购意图模拟、五类补丁合成与 CSV 转义
│   │   ├── patrol.py         # 后台定时巡检与退化告警任务
│   │   ├── store.py          # SQLite / PostgreSQL 持久化与幂等锁
│   │   └── types.py          # Pydantic v2 严格契约定义（ecei-rules-v1.4.0）
│   ├── tests/                # 40 项离线单元测试 + 前端 ES Module 联调契约检查
│   ├── pyproject.toml
│   ├── requirements.txt
│   └── start.sh
├── docs/assets/              # 定制视觉插画、系统架构图与 2x 高清实测界面截图
├── public/                   # 零构建原生 ES Module 商户工作台
│   ├── index.html
│   ├── styles/               # 语义化设计变量与响应式工作台样式
│   └── src/                  # 接口客户端、状态控制、预置样本与导出工具
├── DESIGN.md                 # 视觉与排版设计规范文档
├── PRODUCT.md                # 产品边界、评分依据与人工审批流程说明
├── Dockerfile                # 生产环境单容器镜像构建文件
├── render.yaml               # Render 云平台部署蓝图
├── CONTRIBUTING.md
├── SECURITY.md
├── CHANGELOG.md
└── LICENSE
```

### 运行离线测试套件

测试套件完全离线运行，覆盖私网/保留地址拦截、重定向跳数重绑检查、隐藏提示词剥离、四维计分精度、幂等锁并发冲突、Webhook 验签、CSV 公式注入转义，以及真实浏览器 ES Module 客户端契约回路：

```bash
cd backend
uv run --locked pytest -q
PYTHONPATH=. uv run --locked python tests/check_frontend.py
```

---

## 演进路线与常见问题

### 演进路线

- [x] 支持 Shopify 与 WooCommerce 公开店铺四维确定性评分（`ecei-rules-v1.4.0`）
- [x] 四大购物智能体身份召回矩阵（`Meta Muse`、`ChatGPT Shopping`、`Grok Commerce`、`Google Shopping Agent`）
- [x] 人工在线编辑与签收导出 `.json` 及防公式注入 Shopify `.csv` 补丁包
- [x] 静默定时巡检任务与 Shopify `products/update` 签名 Webhook 接入
- [ ] 新增 BigCommerce 与 Magento 2 只读目录适配器
- [ ] 提供可在 CI 中检查 Liquid / WooCommerce 主题模板结构化退化的 GitHub Action
- [ ] 页面对照视图支持多币种（`EUR`、`GBP`、`CAD`、`JPY`）报价直接展示

### 常见问题

<details>
<summary><strong>扫描店铺时需要提供 Shopify 后台 Token 或 WooCommerce 密钥吗？</strong></summary>
<br />
不需要。系统仅以 <code>&gt;= 0.5s</code> 的礼貌间隔向公开商品页、<code>/robots.txt</code>、<code>/.well-known/acp.json</code> 及公开目录端点发送只读 <code>GET</code> 请求，不接触任何店铺后台凭据。
</details>

<details>
<summary><strong>配置可选大模型后，模型幻觉会不会影响店铺得分？</strong></summary>
<br />
不会。四项维度得分、综合总分、风险等级与智能体放行状态全部在模型调用前由纯 Python 规则算出。启用 <code>LLM_API_KEY</code> 后，Pydantic 严格模式仅允许模型在已有页面证据上限内润色采购问句和审阅提示。
</details>

<details>
<summary><strong>为什么不直接自动修改我的店铺主题或 Cloudflare 配置？</strong></summary>
<br />
WAF 放行范围、退换货承诺天数与商品材质标注直接关系到店铺风控与合规责任。通过生成可编辑的 <code>JSON-LD</code>、WAF 规则表达式与 Shopify <code>.csv</code> 补丁包并保留人工签收记录，既能节省手工编写结构化代码的时间，又能确保每次上线变更可控可追溯。
</details>

---

## 参与贡献与开源协议

欢迎提交 Issue、Pull Request 或补充新的独立站模板边界测试样本。提交代码前请先阅读 [CONTRIBUTING.md](./CONTRIBUTING.md)，安全漏洞披露流程请参见 [SECURITY.md](./SECURITY.md)。

本项目基于 [MIT License](./LICENSE) 开源发布。
