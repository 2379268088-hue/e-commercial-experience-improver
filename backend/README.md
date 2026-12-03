# E-commercial experience improver — Backend Service

在本目录运行 `./start.sh`，然后打开 [本地工作台](http://127.0.0.1:4173)，在右上角选择「连接外部真实后端」。FastAPI 的[交互式接口文档](http://127.0.0.1:8000/docs)可以直接调用历史、巡检策略、补丁编辑和下载接口。现有工作台已对接体检和审批请求。其补丁编辑器和巡检开关只更新浏览器状态，审批失败时还能生成浏览器本地回执。核对正式审批记录请查报告里的 `auditTrail.approvals`。

## 启动与测试

需要 Python 3.12 或以上版本及 uv。首次启动会按 `uv.lock` 安装依赖，创建 `data/ece_improver.sqlite3`。无模型密钥时，买方意图、裁决和补丁由本地模板生成。真实店铺扫描需要网络。回归测试使用独立的临时 SQLite 和站点样本，可以离线运行。

```sh
./start.sh
```

```sh
uv run --locked pytest -q
# 使用原项目前端客户端和临时数据库做一次本地 HTTP 联调（需要 Node）
PYTHONPATH=. uv run --locked python tests/check_frontend.py
curl http://127.0.0.1:8000/api/v1/health
```

如需单独启动现有前端，在上一级目录执行 `node server.mjs`。默认服务绑定本机回环地址。按单个 Uvicorn worker 运行，全部任务共享同一个每站请求节流器。巡检只在进程运行期间执行，重启后会补领到期任务。

## 去哪里看结果

| 操作 | 方法与路径（前缀均为 `/api/v1`） |
| --- | --- |
| 新建、分页列出体检 | `POST /audits`、`GET /audits?page=1&pageSize=20` |
| 报告、实时进度 | `GET /audits/{id}`、`GET /audits/{id}/events` |
| 保存草稿或恢复默认内容 | `PATCH /audits/{id}/patches/{patchId}` |
| 人工审批 | `POST /audits/{id}/approvals` |
| 下载审批时的快照 | `GET /audits/{id}/exports/{approvalId}.json` 或 `.csv` |
| 读写巡检策略，查看告警 | `GET /patrol-policies`、`PUT /patrol-policies`、`GET /patrol-alerts` |
| 商品更新通知 | `POST /webhooks/shopify/products-update` |

新建体检和提交审批时均须传入 `Idempotency-Key`。首次成功返回 201。同键同请求重放首份响应，同键不同请求返回 422，首个请求执行期间重复提交返回 409。数据库通过唯一键抢占，并在同一事务中保存结果与重放快照。失败可用原键重试。进程意外退出后，未完成的键在 240 秒租约到期后可重新领取。

新建体检按前端契约在报告完成后响应。长任务的订阅方可以从并发重试得到的 409 响应中取 `error.details.eventsUrl`，也可自行计算 ID（`audit_` 加上 UTF-8 字符串 `audit:<Idempotency-Key>` 的 SHA-256 十六进制前 32 位）。提交入库后即可订阅。SSE 留存四个阶段事件，支持 `Last-Event-ID` 断点续读。已完成的任务可重放事件。

## 报告口径

- **可访问性占 30%。** 对四个模拟身份分别检查 robots 许可、商品页可读性与签名协商响应头，维度内权重分别是 25、65、10。请求头明确标记 ECEImprover。HTTP 状态、耗时和取得的字段来自该身份的实际请求。robots 禁行或首页拦截导致跳过请求时，矩阵中状态码 0 表示没有收到该身份的 HTTP 响应。签名协商响应头只能说明站点发出了相关信号。
- **结构化数据占 30%。** 按样本计算 Product 或 ProductGroup 的 JSON-LD 覆盖和七项字段完整度，再对有多张详情图但缺少可读规格表的样本扣分。Shopify 商品和 WooCommerce Store API 提供采样线索。即便商品详情缺少结构化标记，已识别的目录变体也计入样本。每次最多 50 项，另有 50 秒商品页采样预算。
- **结账协议占 20%。** 发现有效清单、识别快捷结账和无可见遮罩分别贡献 50、30、20 分。采集器只读公开资源，停止于预检。退换政策的 **20%** 来自政策页可读性以及退货天数、费用、适用地区三个字段。
- 两条采购意图按每个身份读到的同一商品证据进行裁决。模型的置信度受实际取得的字段约束。报告中的修复后视图是基于当前证据的草稿预览。当前工作台要求比较卡一定有数值美元价格；无可核实的美元价格时，卡片注明「美元报价未知」，用 0 占位并在解析字段中保留观察到的原币种。没有样本时显示单张说明卡，`scannedSkuCount` 为 0。
- 规则得分和交易损失金额没有换算关系。缺失的材质、价格、库存与政策需要商户补录。WAF 卡提供商品路径上的只读匹配条件，商户须核对身份、套餐、规则范围和动作。Cloudflare 的 verified bot 字段表示提供商已认可的机器人身份。[Cloudflare 字段定义](https://developers.cloudflare.com/ruleset-engine/rules-language/fields/reference/cf.bot_management.verified_bot/)

## 采集与网络排错

每一跳先校验 HTTP(S) 目标和全部 DNS 结果，连接只使用本次已校验的 IP。Host、TLS SNI 和证书验证保留原店铺名。采集器只发 GET，在同店铺及其 www 别名范围内采集，每站请求起始间隔至少 0.5 秒，不继承系统 HTTP 代理。单跳上限 8 秒，单页 2 MB，整次累计 24 MiB，整项体检 170 秒。命中挑战页面会记录证据。全量 HTML、原始评论和可执行脚本不进入模型上下文。

若接口返回 `INVALID_TARGET_DOMAIN`，且 `error.details.reason` 为 `NON_PUBLIC_DNS`，请查看操作系统对店铺域名的解析结果。本机验收时，`example.com` 返回了保留地址 `198.18.0.40`。使用真实公网 DNS 结果的网络环境可继续联调；地址校验会持续拒绝私网、环回及保留网段。

## 可选配置

复制 `.env.example` 为 `.env` 后按需填写，重启生效。

| 配置 | 用途 |
| --- | --- |
| `DATABASE_URL` | 默认 SQLite。使用 PostgreSQL 时执行 `uv sync --locked --extra postgres`，将连接串设为 `postgresql+psycopg://…`，再用 `uv run --locked --extra postgres uvicorn app.main:app --host 127.0.0.1 --port 8000` 启动。 |
| `LLM_API_KEY`、`LLM_MODEL` | 同时填写以启用模型。每次按严格 Schema 验证返回结果，失败的环节使用本地模板。 |
| `LLM_PROVIDER`、`LLM_BASE_URL` | `openai` 或 `anthropic`。兼容服务填 API 根路径（一般以 `/v1` 结尾）。 |
| `SHOPIFY_WEBHOOK_SECRET` | 验证原始请求体的 HMAC-SHA256。缺失或不匹配会返回 401。 |
| `SHOPIFY_WEBHOOK_SHOP_DOMAIN` | 绑定签名所对应的 Shopify 店铺域名。仅登记一家 Shopify 店铺时可省略，默认绑定该店铺。 |
| `SHOPIFY_STOREFRONT_DOMAIN` | 使用自定义店铺域名时，填入已手动体检过的店面域名。 |

先手动完成一次体检，再通过 `PUT /api/v1/patrol-policies` 提交例如 `{"enabled":true,"cadence":"WEEKLY_AND_WEBHOOK","alertThreshold":75}`。默认关闭巡检。每周或每天按上次完成的体检安排下次执行，`WEBHOOK_ONLY` 只响应已验签的商品更新。相同商品和更新时刻只入队一次。分数从阈值以上跌破阈值（含起点恰为阈值），或新增某个 UA 的 403 时，会记入告警表。
