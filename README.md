# ncc — ASH marketplace

**ASH (Agentic SDLC Harness)** is a lean, governed Claude Code harness that runs the software lifecycle on a work item: plan → spec → **test-first** build → gated review → merge. This repository is the **marketplace** that ships and versions the ASH plugins.

> Generic, reusable tooling. No client data, no secrets, synthetic data only.

## Plugins

| Plugin | What it does |
|---|---|
| `ash-base` | Always-on base: governance + TDD gates (commit gate, edit-scope SoD), SessionStart context loader, lifecycle event emitter, and the `/sdlc blueprint` skill. Stdlib-only hooks. |
| `ash-subagents` | The seven SDLC subagents: planner, spec-writer, test, build, evaluator, ai-reviewer, maintain. |
| `ash-sop-nongxp` | Non-GxP SOP pack — the SOX/GDPR control baseline, delivered as path-scoped rules. |

## Install

```bash
# add this marketplace
claude plugin marketplace add suchinth08/ncc
# install the base + packs (project scope commits to .claude/settings.json)
claude plugin install ash-base@ncc --scope project
claude plugin install ash-subagents@ncc --scope project
claude plugin install ash-sop-nongxp@ncc --scope project
```

For governed (force-enable + fetch) rollout, deploy `managed-settings/managed-settings.json` (see that folder).

## Layout

```
.claude-plugin/marketplace.json   # this marketplace
plugins/ash-base/                 # base plugin (hooks, skills)
plugins/ash-subagents/            # subagent pack
plugins/ash-sop-nongxp/           # SOP pack
archetypes/python-service/        # /sdlc init scaffold (payroll-validation pilot)
automation/trace-mint.yml         # GitHub Action: mint Trace/AC IDs, branch, signed token
managed-settings/                 # governed enablement example
```

## Pilot

Validated on a non-GxP **Payroll Validation** service (synthetic data). See `docs/` and `archetypes/python-service/`.
