# Payroll Validation Service — ASH pilot

Non-GxP validation service built **test-first** through the ASH harness. **Synthetic data only — no real PII.**

## Rules
- Every change is tied to a Jira item on an `ash/<TRACE-ID>/<slug>` branch.
- Test-first: a failing test (proven RED) for each acceptance criterion before any source.
- Edit-scope (separation of duties): the `test` agent writes `tests/**`; the `build` agent writes `src/**`. Enforced by the ash-base `tdd_guard` hook via `ASH_ROLE`.
- No commit/push without a signed, spec-approved token (ash-base commit gate). GitHub branch protection is the gate of record.

## Layout
- `src/payroll_validation/` — the service (PV-1: ingest + schema validation).
- `tests/` — one test per acceptance criterion.
- `data/gen_synthetic.py` — synthetic fixtures.
- `ash.project.yaml` — the ASH manifest.

## Run
```bash
pip install -r requirements.txt
pytest -q
python data/gen_synthetic.py
```
