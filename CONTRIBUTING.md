# Contributing to E-commercial experience improver

Thank you for your interest in improving storefront readiness for AI shopping agents.

## Development Setup

### Prerequisites
- Python `3.12+` and [`uv`](https://docs.astral.sh/uv/)
- Node.js `22+` (used only for frontend integration verification; the web UI has zero npm build dependencies)

### Run Locally

```bash
cd backend
./start.sh
```

Open `http://127.0.0.1:8000` in your browser. Interactive OpenAPI documentation is served at `http://127.0.0.1:8000/docs`.

### Run the Test Suite

```bash
cd backend
uv run --locked pytest -q
PYTHONPATH=. uv run --locked python tests/check_frontend.py
```

## Architecture Boundaries

Please keep the following project invariants intact when submitting changes:

1. **Read-only inspection**: Never add outbound `POST`, `PUT`, `PATCH`, or `DELETE` calls against target storefronts, and never bypass `robots.txt` or WAF challenges.
2. **Deterministic scoring**: Dimension weights and numeric scores must remain reproducible from extracted HTTP/DOM evidence alone. Optional LLM calls may only populate human-reviewed text explanations.
3. **Zero build-step frontend**: `public/` uses native ES modules and CSS custom properties (`tokens.css`, `workbench.css`) mounted directly by FastAPI.
4. **No silent write-back**: Generated patches must always require explicit user selection before local `.json` / `.csv` bundle export.

## Pull Request Checklist

- [ ] Backend unit and contract tests pass (`uv run --locked pytest -q`).
- [ ] Frontend-to-backend ES module check passes (`tests/check_frontend.py`).
- [ ] Static asset version query string in `public/index.html` is incremented when editing CSS or JS files.
- [ ] New API fields are covered by strict Pydantic models in `backend/app/types.py`.
