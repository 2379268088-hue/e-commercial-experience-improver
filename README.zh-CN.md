<div align="center">

<img src="./docs/assets/brand-mark.svg" alt="E-commercial experience improver" width="56" height="56" />

# E-commercial experience improver

**面向 Shopify 与 WooCommerce 独立站的只读 AI 购物 Agent 就绪度评分与结构化补丁生成工具。**

[![Release](https://img.shields.io/badge/release-v1.0.0-C82219?style=flat-square)](https://github.com/2379268088-hue/e-commercial-experience-improver/releases)
[![Live Demo](https://img.shields.io/badge/demo-在线体验-146C43?style=flat-square)](https://e-commercial-experience-improver.onrender.com)
[![CI](https://github.com/2379268088-hue/e-commercial-experience-improver/actions/workflows/ci.yml/badge.svg)](https://github.com/2379268088-hue/e-commercial-experience-improver/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.12%2B-2563EB?style=flat-square)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?style=flat-square)](https://fastapi.tiangolo.com/)
[![License: MIT](https://img.shields.io/badge/license-MIT-4E535E?style=flat-square)](./LICENSE)

[English](./README.md) · **简体中文** · [在线体验](https://e-commercial-experience-improver.onrender.com) · [快速启动](#快速启动) · [评分体系](#评分体系) · [接口说明](#接口说明) · [参与贡献](./CONTRIBUTING.md)

</div>

---

<p align="center">
  <img src="./docs/assets/overview.png" alt="E-commercial experience improver 诊断总览工作台" width="100%" />
</p>

<details>
<summary><strong>展开更多界面截图（页面与 Agent 解析对比 / 结构化修复补丁）</strong></summary>
<br />
<p align="center">
  <img src="./docs/assets/comparison.png" alt="商品页可见信息与 Agent JSON-LD 解析对比" width="100%" />
</p>
<p align="center">
  <img src="./docs/assets/patches.png" alt="结构化修复补丁编辑与导出工作台" width="100%" />
</p>
</details>

---

## 项目简介

主流购物 Agent（`Meta Muse`、`ChatGPT Shopping`、`Grok Commerce`、`Google Shopping Agent`）依靠公开商品目录、`Schema.org` 结构化标记、退换货元数据与机器人身份签名来筛选和推荐商品。许多在浏览器中视觉排版完整的独立站，在 AI 导购链路中常常因为三类问题丢单：

1. **WAF 与反爬一刀切误杀**：过宽的防火墙挑战规则对合法购物 Agent 请求直接返回 `HTTP 403`，未区分带签名的只读目录访问。
2. **关键商品规格锁死在图片内**：尺码表、防水透湿数值、电压插头制式、材质与变体库存只写在详情长图里，缺少机器可读的 `Product` / `ProductGroup` `JSON-LD`。
3. **结账与退换政策缺少结构化声明**：缺失 `/.well-known/acp.json` 清单或 `MerchantReturnPolicy` 字段，导致 Agent 无法确认退换期限与免邮条件。

**E-commercial experience improver** 在隔离只读模式下采样公开 Shopify 与 WooCommerce 店铺，模拟四大购物 Agent 的真实解析路径，输出 `0-100` 确定性评分，并生成可在线微调的结构化补丁包（`JSON-LD` 代码块、Cloudflare Web Bot Auth 规则表达式、ACP 清单与 Shopify Metafields `.csv`），供运营确认后导出使用。

## 核心特性

- **四大购物 Agent 召回仿真**：按 `Meta Muse`、`ChatGPT Shopping`、`Grok Commerce` 与 `Google Shopping Agent` 四类身份实测 HTTP 状态码、响应耗时与核心字段提取完整度。
- **100 分确定性规则引擎**：所有分值完全由采集到的 HTTP 响应头、`robots.txt`、商品目录接口与 `JSON-LD` 证据计算得出；可选大模型仅用于润色可读提示，无法篡改任何分数。
- **页面可见信息与 Agent 解析对照**：左右对照展示抽样商品页可见规格与 Agent 实际提取的 `JSON-LD` 结构，支持一键预览补丁生效后的字段变化。
- **人工复核后本地导出**：支持在线修改补丁草稿、服务端自动保存草稿与一键重置，确认后导出 `.json` 归档与防公式注入的 Shopify `.csv` 文件，全程零自动写回线上店铺。
- **自动巡检与验签 Webhook**：内置周期巡检调度器与 `HMAC-SHA256` 验签的 Shopify `products/update` Webhook 接口，分数跌破阈值或新增 `403` 时自动记录告警。
- **零构建单进程全栈架构**：FastAPI 同时承载 `/api/v1` REST + SSE 实时阶段流与原生 ES Module 前端工作台（`public/`），无需打包即可本地或云端一键启动。

## 快速启动

### 1. 使用 `uv` 本地启动（推荐）

需安装 Python `3.12+` 与 [`uv`](https://docs.astral.sh/uv/)：

```bash
git clone https://github.com/2379268088-hue/e-commercial-experience-improver.git
cd e-commercial-experience-improver/backend
./start.sh
```

浏览器访问 `http://127.0.0.1:8000` 即可打开工作台，交互式接口文档位于 `http://127.0.0.1:8000/docs`。

### 2. 使用标准 `pip` 启动

```bash
git clone https://github.com/2379268088-hue/e-commercial-experience-improver.git
cd e-commercial-experience-improver
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
cd backend && mkdir -p data
uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

### 3. 使用 Docker 启动

```bash
docker build -t e-commercial-experience-improver .
docker run --rm -p 8000:8000 e-commercial-experience-improver
```

### 4. 部署到 Render

仓库根目录已内置 [`render.yaml`](./render.yaml) Blueprint 配置：

- **Build Command**: `pip install --upgrade pip && pip install -r backend/requirements.txt`
- **Start Command**: `cd backend && mkdir -p data && uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`
- **Health Check Path**: `/api/v1/health`

## 评分体系

单次诊断最多采样 `50` 个公开 SKU，按以下四个维度加权计算综合分（规则集 `ecei-rules-v1.4.0`）：

| 维度 | 权重 | 评分依据 |
| :--- | :---: | :--- |
| **可访问性 (Accessibility)** | `30%` | 四个模拟身份的 `robots.txt` 许可（`25%`）、商品页无拦截可读性（`65%`）以及 Web Bot Auth 签名协商响应头（`10%`）。 |
| **商品结构化 (Structured Data)** | `30%` | 样本商品的 `Product` / `ProductGroup` `JSON-LD` 覆盖率与 7 项核心字段完整度；多图详情区缺少可读规格表时按比例扣分。 |
| **结账协议 (Checkout Protocol)** | `20%` | `/.well-known/acp.json` 有效清单（`50%`）、Shop Pay 等快捷结账信号（`30%`）以及无全屏弹窗遮挡（`20%`）。 |
| **退换政策 (Return Policy)** | `20%` | 公开退换政策页可达性，以及 `MerchantReturnPolicy` 的退货天数、费用承担与适用地区三项结构化字段。 |

## 安全与隔离边界

- **防 SSRF 与 DNS 重绑定**：逐跳校验 `http`/`https` 协议与 `80`/`443` 端口，连接前解析全部 DNS 记录并拒绝私网、环回与保留网段，直连已验证公网 IP 并保留原始 `Host` 与 TLS SNI。
- **礼貌只读抓取**：仅发送 `GET` 请求，严格遵守 `robots.txt`，同站点请求间隔不少于 `0.5s`，单页上限 `2 MB`，绝不触发真实加购、填表或扣款。
- **间接提示词注入（IPI）清洗**：提取阶段自动剥离隐藏 DOM 文本（`display:none`、`visibility:hidden`、零透明度节点、注释与脚本）并拦截覆写指令。
- **表格公式注入转义**：导出的 `.csv` 自动对以 `=`、`+`、`-`、`@`、制表符或换行开头的单元格补加单引号前缀。

> **本地代理 / Fake-IP 提示**：若本机开启了 Clash TUN / Fake-IP 等透明代理，将域名解析为 `198.18.0.0/15` 保留网段，后端安全校验会返回 `422 INVALID_TARGET_DOMAIN`（`NON_PUBLIC_DNS`）。请使用公网直连 DNS、访问在线部署版，或在「巡检设置 -> 高级数据源设置」切换离线演示沙箱。

## 接口说明

所有接口统一挂载在 `/api/v1` 下，新建诊断与提交导出归档均需携带 `Idempotency-Key` 请求头：

| 方法与路径 | 说明 |
| :--- | :--- |
| `GET /api/v1/health` | 健康检查与当前生效规则集版本。 |
| `POST /api/v1/audits` | 发起独立站只读诊断（需 `Idempotency-Key`）。 |
| `GET /api/v1/audits` | 分页查询历史实测记录（`page`、`pageSize`）。 |
| `GET /api/v1/audits/{id}` | 获取单份完整报告、对比样本、补丁草稿与请求日志。 |
| `GET /api/v1/audits/{id}/events` | 订阅四阶段 SSE 实时进度流（支持 `Last-Event-ID` 续读）。 |
| `PATCH /api/v1/audits/{id}/patches/{patchId}` | 更新补丁草稿文本、勾选导出状态或重置默认内容。 |
| `POST /api/v1/audits/{id}/approvals` | 提交人工确认快照并生成归档回执（需 `Idempotency-Key`）。 |
| `GET /api/v1/audits/{id}/exports/{approvalId}.{json\|csv}` | 下载已归档的 `.json` 或 Shopify `.csv` 补丁包。 |
| `GET / PUT /api/v1/patrol-policies` | 读取或保存自动巡检频率与告警分值阈值。 |
| `GET /api/v1/patrol-alerts` | 查询近期跌分或新增 `HTTP 403` 巡检告警。 |
| `POST /api/v1/webhooks/shopify/products-update` | 接收 `HMAC-SHA256` 验签的 Shopify 商品更新通知。 |

## 回归测试

运行全量离线回归测试（含 36 项后端单元/契约测试，以及前端原生 ES Module 客户端对临时 FastAPI 服务的真实联调测试）：

```bash
cd backend
uv run --locked pytest -q
PYTHONPATH=. uv run --locked python tests/check_frontend.py
```

## 开源协议

本项目基于 [MIT License](./LICENSE) 开源发布。
