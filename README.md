# P005 独立站 Agent 可读性与接入体检官 (Agent-Ready Storefront Auditor)

面向出海 Shopify 与 WooCommerce 独立站卖家的购物 Agent 可读性诊断与结构化补丁审批工作台。前端采用京东零售/京麦商家工作台红白秩序风格，后端基于 FastAPI + SQLAlchemy 实现只读公开页面采样、SSRF 纵深防护、间接提示词注入（IPI）清洗、四维确定性评分、实时 SSE 阶段推送与原子幂等审批归档。

## 一、核心能力

1. **只读真实采样与四维确定性评分**：按每站 `0.5s` 节流间隔只读检查目标独立站 `robots.txt`、`/.well-known/acp.json`、公开商品目录（Shopify `/products.json` 或 WooCommerce Store API）、商品页 JSON-LD 与退换政策页，从「可访问性与防误杀（30%）」「商品结构化完整度（30%）」「结账与协议就绪度（20%）」「售后与防误买条款清晰度（20%）」四个硬维度计算得分。
2. **多购物 Agent 意图召回仿真与双栏对照**：对比抽样商品页可见证据与 Meta Muse、ChatGPT Shopping、Grok Commerce、Google Shopping Agent 实际解析到的结构化字段，直观定位图片锁死参数、403 WAF 拦截与退换政策缺失，并支持一键预览应用结构化补丁后的草稿效果。
3. **间接提示词注入（IPI）清洗门禁**：剥离隐藏样式节点、零宽字符、脚本与注释，拦截页面或评论中的提示词注入载荷并生成安全修复卡，全量原始 HTML 不进入模型上下文。
4. **可编辑补丁草稿与确定性人工审批归档**：支持在线微调补丁并实时同步后端数据库（`PATCH /api/v1/audits/{id}/patches/{pid}`），底部确定性审批条签收后生成不可篡改的服务端归档快照（`.json` / `.csv`）及 Shopify 商品 Metafields CSV。
5. **后台静默巡检与告警记录**：支持配置按周/按日定时巡检及验签接收 Shopify `products/update` Webhook，跌破分数阈值或新增 403 拦截时记入巡检告警表。

## 二、本地全栈一键试运行

环境要求：Python `>= 3.12` 与 `uv`。

```bash
./p005-backend/start.sh
```

启动后直接访问 `http://127.0.0.1:8000`（单进程同时托管前端工作台与 `/api/v1` 接口，FastAPI 交互文档位于 `http://127.0.0.1:8000/docs`）。

运行后端回归与前后端契约测试：

```bash
cd p005-backend
uv run --locked pytest -q
PYTHONPATH=. uv run --locked python tests/check_frontend.py
```

## 三、Render 云端一键部署

仓库根目录已内置 [render.yaml](./render.yaml) Blueprint 与 [Dockerfile](./Dockerfile)：

1. 登录 Render Dashboard，点击 **New -> Blueprint**（或 **New -> Web Service**），连接本 GitHub 仓库。
2. Render 将自动识别根目录 `render.yaml`：
   - **Runtime**: `Python 3` (`PYTHON_VERSION=3.12.8`)
   - **Build Command**: `pip install --upgrade pip && pip install -r p005-backend/requirements.txt`
   - **Start Command**: `cd p005-backend && mkdir -p data && uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`
   - **Health Check Path**: `/api/v1/health`
3. 可选环境变量（不填默认使用内置确定性模板引擎与本地 SQLite）：
   - `DATABASE_URL`：如需持久化数据库可绑定 Render PostgreSQL（`postgresql+psycopg://...`，需在依赖中包含 `psycopg[binary]`）
   - `LLM_PROVIDER` / `LLM_API_KEY` / `LLM_MODEL` / `LLM_BASE_URL`：启用外部大模型语义裁决与补丁润色
   - `SHOPIFY_WEBHOOK_SECRET` / `SHOPIFY_WEBHOOK_SHOP_DOMAIN`：启用 Shopify 商品更新 Webhook 验签触发

## 四、目录结构

- `public/`：京东红白风格前端商家诊断工作台（原生 ES Modules，零前端打包依赖）
- `p005-backend/`：FastAPI 后端服务、只读采集器、确定性评分器、SQLite/PostgreSQL 存储与 `pytest` 回归测试集
- `render.yaml` / `Dockerfile`：Render 云端部署配置
- `DESIGN.md` / `PRODUCT.md`：语义设计系统与产品规范文档
