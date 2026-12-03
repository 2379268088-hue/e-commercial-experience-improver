## Summary

Briefly describe what this pull request changes and why.

## Verification

- [ ] `cd backend && uv run --locked pytest -q` passes
- [ ] `cd backend && PYTHONPATH=. uv run --locked python tests/check_frontend.py` passes
- [ ] Preserves read-only storefront safety and deterministic scoring rules
