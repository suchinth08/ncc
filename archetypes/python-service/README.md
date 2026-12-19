# python-service archetype — Payroll Validation (ASH pilot)

The `/sdlc init` scaffold for a Python service, shipped with a worked **PV-1** (ingest + schema-validate a payroll batch) built test-first. Non-GxP, synthetic data only.

- `src/payroll_validation/ingest.py` — PV-1 implementation (schema validation).
- `tests/test_ingest.py` — one test per acceptance criterion (AC-01..AC-04).
- `ash.project.yaml` — the ASH manifest (archetype, roles, edit-scope, provisioning, sandbox).
- `.claude/settings.json` — enables the ash-base / ash-subagents / ash-sop-nongxp plugins by id.

Copy this folder to start a new ASH-governed repo, then drive the lifecycle per Jira item.
