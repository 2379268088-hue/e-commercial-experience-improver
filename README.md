<div align="center">

<img src="./docs/assets/hero-banner.jpg" alt="E-commercial experience improver banner" width="100%" />

<br />

<img src="./docs/assets/brand-mark.svg" alt="E-commercial experience improver" width="56" height="56" />

# E-commercial experience improver

**Read-only AI shopping agent readiness scorer, autonomous storefront explorer, and multimodal patch workbench for Shopify and WooCommerce.**

[![Release](https://img.shields.io/badge/release-v1.0.0-C82219?style=flat-square)](https://github.com/2379268088-hue/e-commercial-experience-improver/releases)
[![Live Demo](https://img.shields.io/badge/live_demo-online-146C43?style=flat-square)](https://e-commercial-experience-improver.onrender.com)
[![CI](https://github.com/2379268088-hue/e-commercial-experience-improver/actions/workflows/ci.yml/badge.svg)](https://github.com/2379268088-hue/e-commercial-experience-improver/actions/workflows/ci.yml)
[![Ruleset](https://img.shields.io/badge/ruleset-ecei--rules--v1.4.0-18191C?style=flat-square)](./backend/app/types.py)
[![Zero Auto Write-Back](https://img.shields.io/badge/sandbox-read--only-9A5B00?style=flat-square)](#security--isolation-guardrails)
[![Python](https://img.shields.io/badge/python-3.12%2B-2563EB?style=flat-square)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?style=flat-square)](https://fastapi.tiangolo.com/)
[![License: MIT](https://img.shields.io/badge/license-MIT-4E535E?style=flat-square)](./LICENSE)

**English** · [简体中文](./README.zh-CN.md) · [Live Workbench](https://e-commercial-experience-improver.onrender.com) · [Interactive Tour](#interactive-workbench-tour) · [Architecture](#system-architecture--inspection-pipeline) · [Scoring Engine](#deterministic-scoring-engine) · [Quick Start](#quick-start--deployment) · [API Reference](#rest--sse-api-reference)

</div>

---

## Table of Contents

- [Why Storefronts Lose AI Shopping Agent Orders](#why-storefronts-lose-ai-shopping-agent-orders)
- [How It Compares](#how-it-compares)
- [Interactive Workbench Tour](#interactive-workbench-tour)
  - [01. Four-Dimension Score & Multi-Agent Recall Matrix](#01-four-dimension-score--multi-agent-recall-matrix)
  - [02. Visible Storefront vs. Agent JSON-LD Inspector (Before & After)](#02-visible-storefront-vs-agent-json-ld-inspector-before--after)
  - [03. Read-Only Sandbox & Human-Approved Patch Export](#03-read-only-sandbox--human-approved-patch-export)
  - [04. Silent Background Patrol, Signed Webhooks & HTTP Trace](#04-silent-background-patrol-signed-webhooks--http-trace)
- [System Architecture & Inspection Pipeline](#system-architecture--inspection-pipeline)
- [Deterministic Scoring Engine](#deterministic-scoring-engine)
- [Generated Patch Artifacts](#generated-patch-artifacts)
- [Security & Isolation Guardrails](#security--isolation-guardrails)
- [Quick Start & Deployment](#quick-start--deployment)
- [REST & SSE API Reference](#rest--sse-api-reference)
- [Repository Layout & Testing](#repository-layout--testing)
- [Roadmap & FAQ](#roadmap--faq)
- [Contributing & License](#contributing--license)

---

## Why Storefronts Lose AI Shopping Agent Orders

Consumers increasingly delegate product discovery and shortlisting to AI shopping assistants (`Meta Muse`, `ChatGPT Shopping`, `Grok Commerce`, and `Google Shopping Agent`). When a shopper asks for *"an in-stock waterproof shell jacket under $300 with free 30-day returns in size M"*, these agents do not browse visual layouts or interpret promotional lifestyle banners. Instead, they execute strict programmatic checks over public HTTP endpoints, `Schema.org` structured data, and protocol discovery manifests.

<p align="center">
  <img src="./docs/assets/blindspots-vs-ready.jpg" alt="Comparison between blocked unstructured storefronts and verified structured storefronts" width="100%" />
</p>

Storefronts that look polished to human buyers routinely drop out of AI shopping recommendations due to three concrete technical failures:

1. **Overbroad WAF & Bot Challenge Rules**: Default CDN and anti-bot configurations return `HTTP 403` challenges or JavaScript interstitials to legitimate shopping agent user-agents, cutting off catalog visibility before a single product attribute is read.
2. **Product Specs Trapped in Images & Unmarked HTML**: Sizing charts, fabric composition, waterproof ratings, voltage specs, and per-variant stock states sit inside raster PNG/JPEG graphics or custom theme `<div>` blocks without `Product` or `ProductGroup` `JSON-LD`. Rather than guessing missing specs, shopping agents skip the SKU.
3. **Missing Checkout Discovery & Return Schema**: Unmarked policy pages and absent `/.well-known/acp.json` or `/.well-known/ucp` manifests leave agents unable to verify return windows, restocking fees, or express checkout support.

**E-commercial experience improver** inspects public Shopify and WooCommerce stores through a strictly read-only sandbox, measures real recall across four shopping agent profiles, computes a repeatable `0-100` readiness score, and synthesizes copy-ready configuration and schema patches for merchant review.

---

## How It Compares

| Capability | Classic SEO Auditors | Generic Web Scrapers | Auto-Write Store Plugins | E-commercial experience improver |
| :--- | :---: | :---: | :---: | :---: |
| **4-Agent Identity & `robots.txt` Probe** | Single crawler UA | Custom scraper UA | None | `Meta Muse`, `ChatGPT`, `Grok`, `Google` |
| **7-Field `Product` + `MerchantReturnPolicy` Audit** | Basic meta tags | Raw HTML dump | Partial `JSON-LD` | Full field-level verification + image-gap penalty |
| **Agentic Checkout Discovery (`acp.json` / `ucp`)** | No | No | No | Built-in discovery & modal blocker check |
| **Scoring Determinism** | Rule-based | N/A | Prompt-dependent | `100%` deterministic (`ecei-rules-v1.4.0`); LLMs cannot alter scores |
| **Storefront Write Permissions** | Read-only | Read-only | Requires write OAuth token | Zero store write-back; exports local `.json` / `.csv` bundles |
| **SSRF IP Pinning & Hidden Prompt-Trap Stripping** | Rare | No | No | Per-hop public IP pinning + DOM `IPI` sanitizer |

---

## Interactive Workbench Tour

### 01. Four-Dimension Score & Multi-Agent Recall Matrix

Enter any public Shopify or WooCommerce domain to run a live 4-stage inspection. The **Overview** tab surfaces the composite `0-100` readiness score, per-dimension weighted progress bars, and an agent-by-agent buyer-intent recall matrix showing exact HTTP status codes, response latency, and field verification outcomes.

<p align="center">
  <img src="./docs/assets/overview-live.png" alt="Live production audit of ugmonk.com scoring 68 out of 100 across 13 SKUs" width="100%" />
  <br />
  <sub><strong>Live Storefront Audit (<code>ugmonk.com</code>):</strong> <code>68 / 100</code> across 13 public SKUs. All four agent profiles receive <code>HTTP 200</code>, while missing <code>material</code>, <code>merchantReturnDays</code>, and <code>/.well-known/acp.json</code> fields narrow buyer-intent recall to <code>PARTIAL</code>.</sub>
</p>

When CDN rules or `robots.txt` directives reject specific agent profiles, the recall matrix pinpoints which identities hit `HTTP 403` challenges versus which ones parse partial catalog data:

<p align="center">
  <img src="./docs/assets/overview.png" alt="High-risk WAF block scenario showing HTTP 403 challenges on shopping agent user-agents" width="100%" />
  <br />
  <sub><strong>WAF Block Scenario:</strong> Overbroad bot rules challenge unverified shopping agent user-agents with <code>HTTP 403</code>, dropping Accessibility to <code>35 / 100</code>.</sub>
</p>

---

### 02. Visible Storefront vs. Agent JSON-LD Inspector (Before & After)

Merchants often assume that text visible on a product page is automatically readable by AI agents. The **Page Comparison** tab places human-visible page evidence beside the exact structured `JSON-LD` payload extracted by agents, and lets operators preview how staged patches raise field confidence before touching theme templates.

<table>
  <thead>
    <tr>
      <th width="50%">Before Patch (Current Agent View · 31% Confidence)</th>
      <th width="50%">After Patch Preview (Projected View · 96% Confidence)</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>
        <img src="./docs/assets/comparison-before.png" alt="Before patch JSON-LD view showing missing material, size options, and return fees" width="100%" />
      </td>
      <td>
        <img src="./docs/assets/comparison-after.png" alt="After patch JSON-LD view showing complete ProductGroup and MerchantReturnPolicy fields" width="100%" />
      </td>
    </tr>
    <tr>
      <td>
        <sub>Core purchasing constraints (<code>material</code>, <code>waterproofRating</code>, <code>sizeOptions</code>, <code>returnFees</code>) resolve to <code>null</code> because specs sit inside detail images without structured markup.</sub>
      </td>
      <td>
        <sub>Verified page attributes map into <code>Schema.org</code> <code>ProductGroup</code>, <code>PropertyValue</code>, and <code>MerchantReturnPolicy</code> nodes, lifting field completeness from <code>31%</code> to <code>96%</code>.</sub>
      </td>
    </tr>
  </tbody>
</table>

---

### 03. Read-Only Sandbox & Human-Approved Patch Export

Direct automated writes to production storefronts risk theme regressions, broken checkout templates, or hallucinated product claims. E-commercial experience improver enforces a strict **read-only inspection boundary**: the scanner never requests Shopify/WooCommerce admin credentials, and every generated remediation artifact lands in a local workbench for operator editing and explicit sign-off.

<p align="center">
  <img src="./docs/assets/sandbox-approval.jpg" alt="Read-only inspection chamber feeding modular patch cards onto an operator approval desk" width="100%" />
</p>

Operators can edit every line of generated `JSON-LD`, Cloudflare WAF expressions, protocol manifests, and Shopify Metafields `.csv` rows inline, ignore irrelevant drafts, revert changes, and record an immutable approval receipt before downloading `.json` or `.csv` patch bundles:

<table>
  <thead>
    <tr>
      <th width="50%">Inline Editable Patch Cards</th>
      <th width="50%">Immutable Approval Receipt & Bundle Download</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>
        <img src="./docs/assets/patches.png" alt="Editable structured patch cards with severity badges and inline diff controls" width="100%" />
      </td>
      <td>
        <img src="./docs/assets/export-dialog.png" alt="Human-in-the-loop export dialog recording operator notes and downloading JSON/CSV bundles" width="100%" />
      </td>
    </tr>
  </tbody>
</table>

---

### 04. Silent Background Patrol, Signed Webhooks & HTTP Trace

Theme updates, new app embeds, and CDN rule edits can silently break agent access weeks after an initial fix. The **Patrol Settings** tab configures scheduled background re-audits, HMAC-verified Shopify `products/update` webhook triggers, score regression alert thresholds, and a full expandable HTTP request log (`runId`, `rulesetVersion`, `promptHash`, status codes, and per-request latency).

<p align="center">
  <img src="./docs/assets/governance.png" alt="Patrol settings and expanded HTTP request trace log for ugmonk.com" width="100%" />
</p>

---

## System Architecture & Inspection Pipeline

FastAPI serves both the `/api/v1` REST + Server-Sent Events (SSE) backend and the zero-build native ES module frontend (`public/`) from a single container or process. No Node.js build step, bundler, or external message broker is required to run locally or deploy in production.

<p align="center">
  <img src="./docs/assets/architecture.png" alt="E-commercial experience improver system architecture diagram" width="100%" />
</p>

### Core Runtime Modules

- **Merchant Workbench (`public/src/`)**: Dependency-free ES module single-page interface (`app.js`, `api/client.js`, `utils/exporters.js`) communicating over idempotent REST requests and `EventSource` SSE streams.
- **FastAPI Gateway (`backend/app/main.py`)**: Enforces `Idempotency-Key` locks on mutating routes, streams live audit events with `Last-Event-ID` cursor replay, validates `X-Shopify-Hmac-Sha256` webhooks, and mounts static assets.
- **Audit Orchestrator (`backend/app/service.py`)**: Coordinates bounded-concurrency (`Semaphore(4)`, `170s` hard timeout) inspections, computes weighted scores, and writes complete audit trails.
- **Autonomous ReAct & Vision Agent (`backend/app/agent.py`)**: When `LLM_API_KEY` is configured (for example `claude-sonnet-5-5`), runs a bounded 5-turn tool-calling loop (`list_store_links`, `fetch_store_page`, `inspect_product_image`, `submit_agent_findings`) to locate non-standard FAQ/return pages, discover unlisted product routes, and read material/sizing specs directly from product images into patch drafts without altering deterministic scores.
- **SSRF Guard & Polite Scanner (`backend/app/network.py`, `backend/app/scanner.py`)**: Validates public DNS targets (with automatic `1.1.1.1` DoH public-IP verification when local TUN proxies return `198.18.0.0/15` Fake-IPs), pins verified IP addresses per redirect hop, enforces `>= 0.5s` per-origin pacing, parses `robots.txt` via `Protego`, and samples up to `50` SKUs from `/products.json` (Shopify) or `/wp-json/wc/store/v1/products` (WooCommerce).
- **JSON-LD & IPI Cleaner (`backend/app/extract.py`)**: Extracts `Schema.org` `Product`, `ProductGroup`, `Offer`, and `MerchantReturnPolicy` graphs while stripping hidden DOM nodes and indirect prompt-injection payloads.
- **Intent & Patch Synthesizer (`backend/app/analysis.py`)**: Evaluates buyer-intent queries against observed per-agent evidence and builds deterministic patch drafts, optionally enriched with review notes from OpenAI or Anthropic models.

### Four-Stage Read-Only Inspection & Approval Workflow

<p align="center">
  <img src="./docs/assets/workflow.png" alt="Four-stage storefront inspection and human-approved patch export pipeline" width="100%" />
</p>

1. **`01 WAF_PROBE`**: Resolves DNS, rejects private/reserved IPs (`422 INVALID_TARGET_DOMAIN`), checks `/robots.txt`, and probes catalog reachability across `Meta Muse`, `ChatGPT Shopping`, `Grok Commerce`, and `Google Shopping Agent` user-agent profiles. If neutral homepage access is denied, the scanner halts rather than rotating identities to evade blocks.
2. **`02 SCHEMA_EXTRACT`**: Collects up to `maxSkus` (`1-50`) within a `50s` sampling budget, reconciling public catalog JSON with page-level `JSON-LD`, visible spec tables, express checkout markers, full-screen modal blockers, `/.well-known/acp.json`, and refund policy pages.
3. **`03 AGENT_SIMULATION`**: Runs two constrained buyer-intent scenarios (in-stock budget check + material/SKU/return-policy verification) against each agent's own observed HTTP response, classifying outcomes into `PASSED`, `PARTIAL`, `SKIPPED`, or `BLOCKED`.
4. **`04 PATCH_SYNTHESIS`**: Generates targeted patches for every dimension scoring below `100` plus `SECURITY_SANITIZER` alerts whenever hidden prompt-injection text is quarantined. Operators review, edit, and approve patches via `POST /api/v1/audits/{id}/approvals` to archive downloadable `.json` and `.csv` bundles.

---

## Deterministic Scoring Engine

Every audit calculates repeatable scores using ruleset **`ecei-rules-v1.4.0`** (`backend/app/scanner.py`). Optional LLM calls (`LLM_API_KEY`) only phrase natural-language buyer queries and operator review hints; model outputs cannot change dimension scores, overall scores, or `BLOCKED`/`PASSED` outcomes.

$$\text{Overall Score} = \text{round}\left(0.30 \cdot S_{\text{access}} + 0.30 \cdot S_{\text{data}} + 0.20 \cdot S_{\text{checkout}} + 0.20 \cdot S_{\text{returns}}\right)$$

| Dimension | Weight | Exact Scoring Formula (`0-100`) | Key Signals Inspected |
| :--- | :---: | :--- | :--- |
| **Accessibility** (`ACCESSIBILITY`) | `30%` | Mean across 4 agent profiles of: `25 * robots_allowed + 65 * http_2xx_unblocked + 10 * accept_signature_header` | `robots.txt` rules per agent token, HTTP status & WAF challenge detection, and Web Bot Auth `Accept-Signature` header support. |
| **Structured Data** (`STRUCTURED_DATA`) | `30%` | Mean across sampled SKUs of: `max(0, 40 * has_json_ld + 60 * (present_core_fields / 7) - 15 * image_spec_gap)` | `JSON-LD` source coverage, 7 core fields (`name`, `sku`, `price`, `priceCurrency`, `availability`, `material`, `size`), and `-15` penalty when multi-image descriptions lack readable spec tables. |
| **Checkout Protocol** (`CHECKOUT_PROTOCOL`) | `20%` | `50 * valid_protocol_manifest + mean(30 * express_checkout + 20 * no_modal_overlay)` | Valid JSON manifest at `/.well-known/acp.json` or `/.well-known/ucp`, express checkout markers (such as Shop Pay), and absence of full-screen popup overlays. |
| **Return Policy** (`RETURN_POLICY`) | `20%` | `40 * policy_page_reachable + 20 * present_policy_fields` (up to 3 fields) | Public refund/return page reachability plus structured `MerchantReturnPolicy` fields (`merchantReturnDays`, `returnFees`, `applicableCountry`). |

**Risk Band Classification**:
- **`HIGH` (`0 - 59`)**: Immediate agent recall blockers (such as `HTTP 403` WAF challenges or missing `JSON-LD` across product templates).
- **`MEDIUM` (`60 - 79`)**: Pages are reachable, but missing attributes (`material`, `size`, `MerchantReturnPolicy`, or `acp.json`) degrade multi-constraint shopping queries to `PARTIAL`.
- **`LOW` (`80 - 100`)**: Strong structured coverage across agent profiles, product variants, checkout discovery, and return terms.

---

## Generated Patch Artifacts

Depending on which dimensions lose points during an audit, the synthesizer produces up to five structured `artifactType` drafts ready for merchant inspection:

### 1. `WAF_EXPRESSION` (Cloudflare Custom Rules)
Scoped strictly to verified bots making read-only `GET` or `HEAD` requests against product routes:

```txt
(cf.bot_management.verified_bot and http.request.method in {"GET" "HEAD"} and (starts_with(http.request.uri.path, "/products/") or starts_with(http.request.uri.path, "/product/")))
```

### 2. `JSON_LD` (`Schema.org` Product & Return Policy)
Maps verified catalog and visible spec-table attributes into `Product` / `ProductGroup` and `MerchantReturnPolicy` templates without inventing unverified claims:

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

### 3. `PROTOCOL_MANIFEST` (`/.well-known/acp.json` Draft)
Provides a structured checklist and discovery scaffold for Agentic Commerce Protocol (`ACP`) and Universal Commerce Protocol (`UCP`) endpoints:

```json
{
  "draft": true,
  "discoveryPaths": ["/.well-known/acp.json", "/.well-known/ucp"],
  "observedManifest": false,
  "review": [
    "Verify supported protocol and version",
    "Populate live checkout session endpoint",
    "Confirm express checkout markers and modal behavior"
  ]
}
```

### 4. `SHOPIFY_CSV` (Formula-Escaped Metafields Import)
Exports per-handle `custom.material` and `custom.size` rows for Shopify admin import, automatically escaping spreadsheet formula prefixes (`=`, `+`, `-`, `@`):

```csv
Handle,Title,Material (product.metafields.custom.material),Size (product.metafields.custom.size)
analog-starter-kit,Analog Starter Kit,Solid American Walnut,Standard
```

### 5. `SECURITY_SANITIZER` (Quarantined Prompt-Injection Report)
Triggered at `CRITICAL` severity whenever hidden DOM elements or untrusted reviews contain prompt-override directives (such as `ignore previous instructions`), pinpointing the exact quarantined payload count so merchants can clean compromised review widgets or theme snippets.

---

## Security & Isolation Guardrails

- **SSRF & DNS Rebinding Defense (`backend/app/network.py`)**: Accepts only `http` and `https` URLs on standard ports (`80` and `443`), resolves all `A`/`AAAA` records upfront, blocks loopback, RFC1918 private, link-local (`169.254.0.0/16`), CGNAT, benchmark (`198.18.0.0/15`), multicast, and reserved ranges, and pins the verified public IP per redirect hop while preserving original `Host` headers and TLS SNI.
- **Polite Zero-Checkout Crawling**: Issues `GET` requests exclusively, enforces `Protego` `robots.txt` compliance for both `ECEImprover` and simulated agent tokens, spaces requests at `>= 0.5s` per store via `SitePacer`, and never submits carts, forms, or checkout mutations.
- **Indirect Prompt Injection (`IPI`) Sanitization (`backend/app/extract.py`)**: Removes `<script>`, `<style>`, `<noscript>`, `<template>`, HTML comments, `aria-hidden="true"`, `[hidden]`, and inline `display:none` / `visibility:hidden` / `opacity:0` / `font-size:0` elements prior to extraction and optional LLM calls.
- **Constant-Time Webhook Verification**: Validates `X-Shopify-Hmac-Sha256` digests with `hmac.compare_digest` and verifies enrolled shop domains before enqueueing background re-checks.
- **Spreadsheet Formula Escaping**: Prefixes exported CSV cells beginning with `=`, `+`, `-`, `@`, `\t`, `\r`, or `\n` with a leading single quote (`'`) and writes UTF-8 BOM headers for safe Excel/Numbers opening.

> **Local TUN Proxy / Fake-IP Compatibility**: When desktop proxy tools run in Fake-IP mode (mapping domains into `198.18.0.0/15`), `network.py` automatically queries `1.1.1.1` DNS-over-HTTPS to resolve and verify the storefront's true global public `A`/`AAAA` records before pinning connections, while still rejecting any domain that resolves to private or loopback networks (`422 INVALID_TARGET_DOMAIN`).

---

## Quick Start & Deployment

### 1. Local Development with `uv` (Recommended)

Requires Python `3.12+` and [`uv`](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/2379268088-hue/e-commercial-experience-improver.git
cd e-commercial-experience-improver/backend
./start.sh
```

Open `http://127.0.0.1:8000` to launch the workbench, or `http://127.0.0.1:8000/docs` for interactive OpenAPI documentation.

### 2. Standard `venv` + `pip`

```bash
git clone https://github.com/2379268088-hue/e-commercial-experience-improver.git
cd e-commercial-experience-improver
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
cd backend && mkdir -p data
uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

### 3. Docker Container

```bash
docker build -t e-commercial-experience-improver .
docker run --rm -p 8000:8000 \
  -v "$(pwd)/backend/data:/app/backend/data" \
  e-commercial-experience-improver
```

### 4. One-Click Cloud Deploy on Render

This repository includes [`render.yaml`](./render.yaml) for direct Render Blueprint deployment:

- **Build Command**: `pip install --upgrade pip && pip install -r backend/requirements.txt`
- **Start Command**: `cd backend && mkdir -p data && uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`
- **Health Check Path**: `/api/v1/health`

### Environment Variables

Copy `backend/.env.example` to `backend/.env` when customizing persistence, optional LLM review notes, or webhook secrets. Zero API keys are needed for full deterministic scanning and patch generation.

| Variable | Default | Description |
| :--- | :--- | :--- |
| `DATABASE_URL` | `sqlite:///./data/ece_improver.sqlite3` | SQLAlchemy connection string (supports `postgresql+psycopg://...` for multi-instance deployments). |
| `LLM_PROVIDER` | `openai` | Optional provider for review note phrasing (`openai` or `anthropic`). |
| `LLM_API_KEY` | *(unset)* | Enables optional LLM review notes; falls back to `deterministic-template-v1` when unset or unreachable. |
| `LLM_MODEL` | *(unset)* | Model name required when `LLM_API_KEY` is provided (for example `gpt-4o-mini` or `claude-3-5-haiku-latest`). |
| `LLM_BASE_URL` | Provider default | Custom OpenAI-compatible or Anthropic-compatible API endpoint. |
| `SHOPIFY_WEBHOOK_SECRET` | *(unset)* | Shared secret used to verify `X-Shopify-Hmac-Sha256` signatures on `products/update` webhooks. |
| `SHOPIFY_WEBHOOK_SHOP_DOMAIN` | Auto-bound if single store | Enrolled `*.myshopify.com` admin domain expected in `X-Shopify-Shop-Domain`. |
| `SHOPIFY_STOREFRONT_DOMAIN` | Same as shop domain | Public storefront domain audited when a verified Shopify webhook fires. |

---

## REST & SSE API Reference

All endpoints live under `/api/v1`. Mutating audit and approval endpoints require an `Idempotency-Key` header (`1-128` characters) so network retries never trigger duplicate crawls or duplicate export receipts.

| Method & Endpoint | Purpose |
| :--- | :--- |
| `GET /api/v1/health` | Service health check and active `rulesetVersion` (`ecei-rules-v1.4.0`). |
| `POST /api/v1/audits` | Start a read-only storefront audit (`domain`, `platform`, `maxSkus`); requires `Idempotency-Key`. |
| `GET /api/v1/audits` | List historical live audits (`page`, `pageSize`). |
| `GET /api/v1/audits/{id}` | Fetch complete audit report, dimension scores, SKU diff preview, patches, and HTTP trace. |
| `GET /api/v1/audits/{id}/events` | Subscribe to real-time 4-stage SSE progress events (`Last-Event-ID` supported). |
| `PATCH /api/v1/audits/{id}/patches/{patchId}` | Update patch `currentContent`, toggle `status` (`STAGED` / `IGNORED`), or `revertToDefault`. |
| `POST /api/v1/audits/{id}/approvals` | Persist human approval receipt and archive approved patches; requires `Idempotency-Key`. |
| `GET /api/v1/audits/{id}/exports/{approvalId}.{json\|csv}` | Download archived patch bundle as `.json` or UTF-8 BOM `.csv`. |
| `GET / PUT /api/v1/patrol-policies` | Read or configure scheduled patrol frequency and alert score threshold. |
| `GET /api/v1/patrol-alerts` | Retrieve patrol alerts triggered by score drops (`>= 10` points or below threshold) or new `HTTP 403` blocks. |
| `POST /api/v1/webhooks/shopify/products-update` | Ingest HMAC-SHA256 verified Shopify product update webhooks. |

### Example: Trigger a Live Audit & Stream SSE Progress

```bash
# 1. Run a read-only audit against a public Shopify storefront
curl -s -X POST http://127.0.0.1:8000/api/v1/audits \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: audit-ugmonk-20261203-01" \
  -d '{
    "domain": "ugmonk.com",
    "platform": "SHOPIFY",
    "maxSkus": 20
  }' | python3 -m json.tool

# 2. Replay or stream the 4-stage SSE event log
curl -N http://127.0.0.1:8000/api/v1/audits/audit_8f4c2b1e9a0d/events
```

Sample SSE stream output:

```text
id: 1
event: WAF_PROBE
data: {"stage": "WAF_PROBE", "status": "DONE", "timestamp": "2026-12-03T12:18:04Z"}

id: 2
event: SCHEMA_EXTRACT
data: {"stage": "SCHEMA_EXTRACT", "status": "DONE", "timestamp": "2026-12-03T12:18:11Z"}

id: 3
event: AGENT_SIMULATION
data: {"stage": "AGENT_SIMULATION", "status": "DONE", "timestamp": "2026-12-03T12:18:12Z"}

id: 4
event: PATCH_SYNTHESIS
data: {"stage": "PATCH_SYNTHESIS", "status": "DONE", "timestamp": "2026-12-03T12:18:12Z"}
```

---

## Repository Layout & Testing

```text
e-commercial-experience-improver/
├── .github/                  # GitHub Actions CI workflow & Issue/PR templates
├── backend/                  # FastAPI backend & deterministic scoring engine
│   ├── app/
│   │   ├── main.py           # REST endpoints, SSE event stream, webhooks & static mount
│   │   ├── network.py        # SSRF IP pinning, redirect validation & SitePacer
│   │   ├── scanner.py        # Read-only Shopify/WooCommerce & robots.txt collector + 4D scorer
│   │   ├── extract.py        # Schema.org JSON-LD parser & hidden IPI DOM cleaner
│   │   ├── service.py        # Bounded-concurrency audit orchestrator & trail recorder
│   │   ├── agent.py          # Stateful ReAct storefront explorer & multimodal image inspector
│   │   ├── analysis.py       # Buyer-intent simulator, 5 patch templates & CSV escaper
│   │   ├── patrol.py         # Background patrol scheduler & regression detector
│   │   ├── store.py          # SQLAlchemy persistence (SQLite / PostgreSQL) & idempotency locks
│   │   └── types.py          # Strict Pydantic v2 wire contracts (ecei-rules-v1.4.0)
│   ├── tests/                # 40 offline pytest cases + live ES module contract check
│   ├── pyproject.toml
│   ├── requirements.txt
│   └── start.sh
├── docs/assets/              # Editorial illustrations, architecture diagrams & 2x UI screenshots
├── public/                   # Zero-build native ES module merchant workbench
│   ├── index.html
│   ├── styles/               # Design tokens & responsive layout (DESIGN.md compliant)
│   └── src/                  # API client, state controller, preset fixtures & exporters
├── DESIGN.md                 # Visual & typographic design system specification
├── PRODUCT.md                # Product scope, scoring rationale & operator workflow spec
├── Dockerfile                # Single-service production container image
├── render.yaml               # Render cloud deployment blueprint
├── CONTRIBUTING.md
├── SECURITY.md
├── CHANGELOG.md
└── LICENSE
```

### Run the Offline Verification Suite

The test suite runs `100%` offline against deterministic mock storefronts, covering SSRF private-IP rejection, redirect hop re-pinning, IPI hidden-node stripping, scoring math, idempotency locks, HMAC webhooks, CSV formula escaping, and a real browser-client HTTP round-trip:

```bash
cd backend
uv run --locked pytest -q
PYTHONPATH=. uv run --locked python tests/check_frontend.py
```

---

## Roadmap & FAQ

### Roadmap

- [x] Deterministic 4-dimension scoring (`ecei-rules-v1.4.0`) across Shopify and WooCommerce
- [x] 4-agent identity recall matrix (`Meta Muse`, `ChatGPT Shopping`, `Grok Commerce`, `Google Shopping Agent`)
- [x] Human-approved `.json` and formula-escaped Shopify `.csv` bundle export
- [x] Silent patrol worker and HMAC-verified Shopify `products/update` webhooks
- [ ] BigCommerce & Magento 2 read-only catalog adapters
- [ ] CLI GitHub Action for pre-deploy Liquid / WooCommerce theme template regression checks
- [ ] Multi-currency (`EUR`, `GBP`, `CAD`, `JPY`) `Offer` price normalization in comparison previews

### Frequently Asked Questions

<details>
<summary><strong>Does scanning a store require Shopify Admin API tokens or WooCommerce keys?</strong></summary>
<br />
No. All inspections read public storefront pages, <code>/robots.txt</code>, <code>/.well-known/acp.json</code>, and public catalog endpoints (<code>/products.json</code> or <code>/wp-json/wc/store/v1/products</code>) using polite <code>GET</code> requests paced at <code>&gt;= 0.5s</code>.
</details>

<details>
<summary><strong>Can an optional LLM hallucinate higher or lower readiness scores?</strong></summary>
<br />
No. Dimension scores, overall scores, risk bands, and per-agent <code>BLOCKED</code> / <code>PARTIAL</code> / <code>PASSED</code> statuses are computed in pure Python before any model call. When <code>LLM_API_KEY</code> is configured, Pydantic schema validation constrains model output to phrasing buyer queries and review hints within observed evidence bounds.
</details>

<details>
<summary><strong>Why does the tool export patch bundles instead of editing my theme automatically?</strong></summary>
<br />
WAF rules, return terms, and material claims carry legal and operational risk if modified without human verification. Exporting reviewable <code>JSON-LD</code>, Cloudflare rules, and Shopify Metafields <code>.csv</code> files keeps merchants in full control of production changes while maintaining an auditable approval receipt.
</details>

---

## Contributing & License

Contributions, bug reports, and storefront edge-case fixtures are welcome! Please read [CONTRIBUTING.md](./CONTRIBUTING.md) before opening a pull request, and consult [SECURITY.md](./SECURITY.md) for responsible disclosure of security issues.

Released under the [MIT License](./LICENSE).
