---
name: context-budget
description: Report the session's standing-token footprint (advertised skills and subagents) and advise when to compact. Explicit-only utility — invoke by name.
disable-model-invocation: true
allowed-tools: Bash, Read
---

# context-budget

A deterministic check of what this session is paying in **standing tokens** — the descriptions of advertised skills and subagents that load at start (not their bodies).

## What to report

1. **Advertised set**: count the active subagents and the skills whose descriptions load at start. Flag any pack that is enabled but unused for this archetype.
2. **Budget**: compare against the targets — base ≤ ~3K standing tokens; combined subagent descriptions well under the ~15K startup-warning threshold.
3. **Levers** (only if over budget): `disable-model-invocation: true` on utility skills; path-scope `.claude/rules/`; keep the project `CLAUDE.md` lean; narrow the enabled packs for this project.
4. **Compaction**: advise compaction only at safe points — after research / a milestone / debugging / a failed approach — never mid-implementation; keep full context at governance gates.

Report the numbers and one recommendation. Do not change settings automatically.
