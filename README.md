<div align="center">

<img src="./docs/assets/brand-mark.svg" alt="E-commercial experience improver" width="56" height="56" />

# E-commercial experience improver

**Read-only AI shopping agent readiness scorer and structured patch generator for Shopify and WooCommerce storefronts.**

[![Release](https://img.shields.io/badge/release-v1.0.0-C82219?style=flat-square)](https://github.com/2379268088-hue/e-commercial-experience-improver/releases)
[![Live Demo](https://img.shields.io/badge/demo-online-146C43?style=flat-square)](https://e-commercial-experience-improver.onrender.com)
[![CI](https://github.com/2379268088-hue/e-commercial-experience-improver/actions/workflows/ci.yml/badge.svg)](https://github.com/2379268088-hue/e-commercial-experience-improver/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.12%2B-2563EB?style=flat-square)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?style=flat-square)](https://fastapi.tiangolo.com/)
[![License: MIT](https://img.shields.io/badge/license-MIT-4E535E?style=flat-square)](./LICENSE)

**English** · [简体中文](./README.zh-CN.md) · [Live Demo](https://e-commercial-experience-improver.onrender.com) · [Quick Start](#quick-start) · [Scoring Model](#scoring-model) · [API Docs](#api-reference) · [Contributing](./CONTRIBUTING.md)

</div>

---

<p align="center">
  <img src="./docs/assets/overview.png" alt="E-commercial experience improver overview workbench" width="100%" />
</p>

<details>
<summary><strong>More Interface Views (Page vs. Agent JSON-LD Comparison & Patch Workbench)</strong></summary>
<br />
<p align="center">
  <img src="./docs/assets/comparison.png" alt="Side-by-side visible product page vs parsed JSON-LD view" width="100%" />
</p>
<p align="center">
  <img src="./docs/assets/patches.png" alt="Editable structured patch workbench and export bar" width="100%" />
</p>
</details>

---

## Overview

AI shopping agents (`Meta Muse`, `ChatGPT Shopping`, `Grok Commerce`, `Google Shopping Agent`) evaluate online stores differently from human shoppers and classic search crawlers. A product page that looks visually complete in a browser frequently drops out of agent recommendations for three reasons:

1. **Overbroad WAF & Bot Rules**: Blanket anti-bot rules return `HTTP 403` challenges to legitimate shopping agent user-agents and unverified Web Bot Auth requests.
2. **Unstructured Product Specs**: Sizing charts, waterproof ratings, voltage specs, materials, and variant stock counts sit inside raster images or custom HTML blocks without `Schema.org` (`Product` / `ProductGroup`) `JSON-LD`.
3. **Missing Checkout & Return Metadata**: Absent `/.well-known/acp.json` manifests and unstructured return pages prevent agents from verifying free-return windows or shipping eligibility.

**E-commercial experience improver** runs a polite, strictly read-only inspection against public Shopify and WooCommerce storefronts, simulates how four major shopping agent profiles parse your catalog, computes a deterministic `0-100` readiness score, and generates copy-ready structured patches (`JSON-LD`, Cloudflare Web Bot Auth rules, ACP manifests, and Shopify Metafields `.csv` files) for human review.

## Key Capabilities

- **4-Agent Recall Simulation**: Probes public product pages across `Meta Muse`, `ChatGPT Shopping`, `Grok Commerce`, and `Google Shopping Agent`, reporting HTTP status codes, response latency, and extracted field ratios.
- **Deterministic 100-Point Scoring**: Calculates repeatable scores directly from observed HTTP headers, `robots.txt` rules, catalogue APIs, and `JSON-LD` coverage. Optional LLM providers only draft human-readable review notes and never alter numeric scores.
- **Side-by-Side Storefront vs. Agent Diff**: Contrasts visible product page evidence against the exact `JSON-LD` tree extracted by agents, with instant Before / After patch preview.
- **Human-in-the-Loop Patch Export**: Produces editable `JSON-LD` blocks, WAF allowlist expressions, protocol manifests, prompt-injection sanitizers, and formula-escaped Shopify `.csv` bundles. Zero changes write back to live stores automatically.
- **Silent Patrol & Signed Webhooks**: Supports scheduled re-scans and HMAC-verified Shopify `products/update` webhooks, recording alerts when scores drop below your threshold or new `HTTP 403` blocks appear.
- **Zero-Build Full-Stack Architecture**: FastAPI serves both the `/api/v1` REST + SSE streaming backend and a lightweight native ES module workbench (`public/`) from a single process.

## Quick Start

### 1. Run Locally with `uv` (Recommended)

Requires Python `3.12+` and [`uv`](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/2379268088-hue/e-commercial-experience-improver.git
cd e-commercial-experience-improver/backend
./start.sh
```

Open `http://127.0.0.1:8000` in your browser. Interactive Swagger docs are available at `http://127.0.0.1:8000/docs`.

### 2. Run with Standard `pip`

```bash
git clone https://github.com/2379268088-hue/e-commercial-experience-improver.git
cd e-commercial-experience-improver
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
cd backend && mkdir -p data
uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

### 3. Run with Docker

```bash
docker build -t e-commercial-experience-improver .
docker run --rm -p 8000:8000 e-commercial-experience-improver
```

### 4. Deploy to Render

This repository ships with [`render.yaml`](./render.yaml) for one-step Render Blueprint deployment:

- **Build Command**: `pip install --upgrade pip && pip install -r backend/requirements.txt`
- **Start Command**: `cd backend && mkdir -p data && uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`
- **Health Check Path**: `/api/v1/health`

## Scoring Model

Each audit samples up to `50` public SKUs within a bounded time budget and evaluates four weighted dimensions (`ecei-rules-v1.4.0`):

| Dimension | Weight | Evaluated Signals |
| :--- | :---: | :--- |
| **Accessibility** | `30%` | Per-agent `robots.txt` permission (`25%`), product page HTTP reachability without WAF challenge (`65%`), and Web Bot Auth signature negotiation headers (`10%`). |
| **Structured Data** | `30%` | `Product` / `ProductGroup` `JSON-LD` presence and 7-field completeness (`name`, `sku`, `price`, `priceCurrency`, `availability`, `material`/`size`, `gtin`), penalized when multi-image detail sections lack readable spec tables. |
| **Checkout Protocol** | `20%` | Valid `/.well-known/acp.json` discovery manifest (`50%`), express checkout signals such as Shop Pay (`30%`), and absence of full-screen modal blockers (`20%`). |
| **Return Policy** | `20%` | Public return policy reachability plus structured `MerchantReturnPolicy` fields (`merchantReturnDays`, `returnFees`, `applicableCountry`). |

## Safety & Isolation Guardrails

- **SSRF & DNS Rebinding Protection**: Validates `http`/`https` schemes and standard ports (`80`/`443`), resolves all DNS records prior to connection, rejects private/loopback/reserved CIDR blocks, and pins the verified public IP per hop while preserving `Host` and TLS SNI.
- **Polite Read-Only Crawling**: Sends `GET` requests only, honors `robots.txt`, paces requests at `>= 0.5s` per store across the process, and never submits forms, carts, or payments.
- **Indirect Prompt Injection (IPI) Filtering**: Strips hidden DOM nodes (`display:none`, `visibility:hidden`, `opacity:0`, comments, scripts) and flags prompt-override strings before optional model calls.
- **CSV Formula Injection Protection**: Prefixes cells starting with `=`, `+`, `-`, `@`, tab, or CR/LF with `'` in all exported `.csv` files.

> **Local Proxy / Fake-IP Note**: If your local machine runs a TUN proxy (such as Clash Fake-IP) that resolves domains into reserved `198.18.0.0/15` addresses, the SSRF guard will reject the target with `422 INVALID_TARGET_DOMAIN` (`NON_PUBLIC_DNS`). Use a direct public DNS environment, deploy on cloud hosting, or switch to **Offline Sandbox** under `Patrol Settings -> Advanced Data Source`.

## API Reference

All endpoints are prefixed with `/api/v1`. Mutating audit and approval endpoints require an `Idempotency-Key` header.

| Method & Path | Description |
| :--- | :--- |
| `GET /api/v1/health` | Service liveness and active `rulesetVersion`. |
| `POST /api/v1/audits` | Run a read-only storefront audit (`Idempotency-Key` required). |
| `GET /api/v1/audits` | Paginated list of completed real-world audits (`page`, `pageSize`). |
| `GET /api/v1/audits/{id}` | Retrieve full audit report, parsed SKU views, patches, and request trace. |
| `GET /api/v1/audits/{id}/events` | Server-Sent Events (SSE) 4-stage live progress stream with `Last-Event-ID` replay. |
| `PATCH /api/v1/audits/{id}/patches/{patchId}` | Save inline patch edits, stage/ignore state, or revert to default content. |
| `POST /api/v1/audits/{id}/approvals` | Record human approval snapshot and generate immutable export receipt (`Idempotency-Key` required). |
| `GET /api/v1/audits/{id}/exports/{approvalId}.{json\|csv}` | Download archived patch bundle in `.json` or Shopify `.csv` format. |
| `GET / PUT /api/v1/patrol-policies` | Read or update scheduled patrol cadence and score alert threshold. |
| `GET /api/v1/patrol-alerts` | List recent score regression or new `HTTP 403` patrol alerts. |
| `POST /api/v1/webhooks/shopify/products-update` | Receive HMAC-SHA256 verified Shopify product update webhooks. |

Quick CLI check:

```bash
curl -s http://127.0.0.1:8000/api/v1/health | python3 -m json.tool
```

## Configuration

Copy `backend/.env.example` to `backend/.env` to customize optional settings. No API keys are required for full deterministic operation.

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `DATABASE_URL` | `sqlite:///./data/ece_improver.sqlite3` | SQLAlchemy database URL (supports `postgresql+psycopg://...`). |
| `LLM_PROVIDER` | `openai` | Optional explanation model provider (`openai` or `anthropic`). |
| `LLM_API_KEY` | *(unset)* | API key for optional natural-language query & review note drafting. |
| `LLM_MODEL` | *(unset)* | Model identifier when `LLM_API_KEY` is enabled. |
| `LLM_BASE_URL` | Provider default | Custom OpenAI/Anthropic-compatible base URL. |
| `SHOPIFY_WEBHOOK_SECRET` | *(unset)* | Shared secret used to verify `X-Shopify-Hmac-Sha256` signatures. |
| `SHOPIFY_WEBHOOK_SHOP_DOMAIN` | Auto-bound if single store | Enrolled `*.myshopify.com` domain bound to webhook deliveries. |
| `SHOPIFY_STOREFRONT_DOMAIN` | Same as shop domain | Public custom domain mapped to the enrolled Shopify store. |

## Repository Layout

```text
e-commercial-experience-improver/
├── .github/                  # GitHub Actions CI & Issue/PR templates
├── backend/                  # FastAPI service & deterministic scoring engine
│   ├── app/
│   │   ├── main.py           # HTTP routes, SSE stream, webhooks & static mount
│   │   ├── network.py        # SSRF guard, DNS pinning & per-site rate limiter
│   │   ├── scanner.py        # Read-only Shopify/WooCommerce & robots.txt collector
│   │   ├── extract.py        # JSON-LD parser & IPI hidden-text sanitizer
│   │   ├── service.py        # 4-dimension deterministic scoring rules
│   │   ├── analysis.py       # Buyer intent simulation & structured patch templates
│   │   ├── patrol.py         # Scheduled background patrol worker
│   │   ├── store.py          # SQLite / PostgreSQL persistence & idempotency locks
│   │   └── types.py          # Strict Pydantic v2 wire schemas
│   ├── tests/                # 36 offline pytest cases + Node ES module contract test
│   ├── pyproject.toml
│   ├── requirements.txt
│   └── start.sh
├── docs/assets/              # Brand mark & product UI screenshots
├── public/                   # Zero-build ES module merchant workbench
│   ├── index.html
│   ├── styles/               # Semantic design tokens & responsive layout
│   └── src/                  # API client, state controller & CSV/JSON exporters
├── DESIGN.md                 # UI design system specification
├── Dockerfile                # Production container definition
├── render.yaml               # Render cloud deployment blueprint
├── CONTRIBUTING.md
├── SECURITY.md
├── CHANGELOG.md
└── LICENSE
```

## Testing

Run the complete offline test suite (36 backend unit/contract tests plus a real HTTP round-trip from the browser ES module client):

```bash
cd backend
uv run --locked pytest -q
PYTHONPATH=. uv run --locked python tests/check_frontend.py
```

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](./CONTRIBUTING.md) before submitting changes, and check [SECURITY.md](./SECURITY.md) for vulnerability reporting guidelines.

## License

Released under the [MIT License](./LICENSE).
