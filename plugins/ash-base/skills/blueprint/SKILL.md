---
name: blueprint
description: Produce a reviewable build blueprint for a work item BEFORE any code is provisioned or run — the design and code structure, which subagents will run and how many, the sandbox, the env vars the user must supply, and the exact packages installed so the tests can run. Use at the start of a story (the Citizen portal's Analyze step) or whenever the user asks for a plan/blueprint of how the harness will build something.
allowed-tools: Read, Grep, Glob, Bash
---

# /sdlc blueprint — preview before provisioning

Emit a blueprint the user approves **before** anything is provisioned or run. Keep the provisioning facts **deterministic** (read them; never invent them); only the design narrative is yours to write.

## Steps

1. **Read the manifest** `ash.project.yaml` in the project root. Take `archetype`, `compliance_class`, `sop_pack`, `roles`, `edit_scope`, `sandbox`, and `provisioning` (`env_required`, `packages_from`).
2. **Read the lockfiles** named in `provisioning.packages_from` (e.g. `requirements.txt`, `pyproject.toml`, `pom.xml`). List the actual packages/versions that will be installed. **Do not guess** — if a file is missing, say so and stop.
3. **Resolve the subagents** for the active role from `roles` (e.g. `developer: [planner, spec-writer, test, build, evaluator, ai-reviewer, maintain]`). State which run and in what order (test before build).
4. **State the sandbox** from `sandbox:` (`native` = Claude Code's sandbox, synthetic data only; `hardened-fleet` = the enterprise ephemeral fleet).
5. **Design & code structure**: propose the modules/files for this item, grounded in the archetype and (for brownfield) the code map in `.ash/graph.json` (build it with `python <ash-base>/hooks/ash_core/codemap.py --repo . --write`). This is the one narrative part.

## Output (render this)

```
# Blueprint — <TRACE-ID>: <story summary>
## Design & code structure
<modules/files, 3–8 bullets>
## Subagents (role: <role>)
<ordered list, test before build, with the gate each hits>
## Sandbox
<native | hardened-fleet> — <one line on isolation + data>
## Env vars you must supply
<from provisioning.env_required — list, do not invent>
## Packages provisioned (to run the tests)
<from the lockfiles — list, do not invent>
## Acceptance criteria → tests
<each AC-ID and the test(s) that will prove it>
```

End by asking the user to approve the blueprint before build starts.
