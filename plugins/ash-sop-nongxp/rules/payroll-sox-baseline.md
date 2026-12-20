# SOP — Non-GxP SOX/GDPR control baseline (payroll)

Applies when `compliance_class: non-gxp` and `control_baseline: sox-gdpr`. "Non-GxP" is **not** "light governance": payroll is SOX-relevant and PII/GDPR, so these controls are **not deferred**. GxP-specific controls (Part 11 e-signature, formal CSV) are the only things deferred — and designed-for, not designed-out.

## Enforcement points

| # | Control | Where enforced |
|---|---|---|
| S1 | **Separation of duties** — the author of code is not the author of its test; the merge approver is not the requester | `tdd_guard` edit-scope (ASH_ROLE) + GitHub branch protection + CODEOWNERS |
| S2 | **Approved spec before commit** — no commit/push without a signed, spec-approved token | `gate_pretooluse` (fail-closed) + GitHub gate of record |
| S3 | **Test-first evidence** — every AC proven RED before GREEN | `test`/`build` agents + evaluator; captured in the ledger |
| S4 | **Story coverage** — every AC has a passing test | `evaluator` gate |
| S5 | **Regression safety** — full suite green at merge | `evaluator` gate |
| S6 | **No PII** — synthetic/masked data only; no personal data in prompts, tests, fixtures, or the phase memory (`.ash/memory/`) | the memory writer scrubs tokens, e-mail addresses and ID-like numbers and caps each entry; synthetic fixtures only |
| S7 | **Attributable audit** — every gate decision and agent action recorded, time-stamped, attributed to the supervising human | event stream + ledger (pilot: git; enterprise: WORM) |
| S8 | **Qualified approver for deploy** — a competent human, never the requesting citizen, approves release | portal deploy gate + CI/CD |

Each control has an owner and a version; changes go through PR review. This rule loads on demand (path-scoped), not at every launch.
