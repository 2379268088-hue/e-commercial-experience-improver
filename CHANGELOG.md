# Changelog

All notable changes to **E-commercial experience improver** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-03

### Added
- **Read-Only Storefront Scanner**: Public URL validation, per-hop DNS pinning, `robots.txt` compliance, Shopify `/products.json` and WooCommerce Store API discovery, and `JSON-LD` (`Product`, `ProductGroup`, `MerchantReturnPolicy`) extraction.
- **4-Agent Recall Matrix**: Simulated readiness checks across `Meta Muse`, `ChatGPT Shopping`, `Grok Commerce`, and `Google Shopping Agent` with HTTP status, latency, and field coverage reporting.
- **Deterministic 100-Point Scoring Engine**: Weighted evaluation across Accessibility (`30%`), Structured Data (`30%`), Checkout Protocol (`20%`), and Return Policy (`20%`).
- **Distilled 4-Tab Merchant Workbench**: Clean top navigation (`Overview`, `Comparison`, `Patches`, `Patrol & Logs`), side-by-side visible page vs. parsed `JSON-LD` inspector, inline patch editor with debounced server persistence, and local `.json` + Shopify `.csv` bundle export.
- **Background Patrol & Signed Webhooks**: Configurable scheduled re-audits, HMAC-verified Shopify `products/update` webhook queue, and threshold/403 regression alerts.
- **Deployment & CI**: Unified single-service FastAPI static hosting, `Dockerfile`, Render `render.yaml` Blueprint, and automated GitHub Actions test workflow.
