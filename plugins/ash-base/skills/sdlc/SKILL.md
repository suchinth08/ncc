---
name: sdlc
description: Run the governed SDLC lifecycle for the current story end to end — dispatch the ASH subagents in order (plan, spec, test-RED, build-GREEN, evaluate, review) under the edit-scope and commit gates, so the lifecycle event stream fills live for the Citizen Portal and the Claude Code pane. Use to execute a spec-approved story, or when the user asks to "run the SDLC / build this story through the harness".
allowed-tools: Task, Bash, Read, Grep, Glob
---

# /sdlc — run the governed lifecycle

Execute the current story through the ASH subagents in order. The lifecycle
**event stream writes itself**: the ash-base hooks emit `phase` / `subagent`
start+done on every `Task` dispatch, `test_run` + `coverage` from each test
Bash run, `gate` on the commit gate, and `commit` on a governed commit. Your
job is to dispatch the right subagent, in the right order, with the right
`ASH_ROLE` — not to hand-log events.

## Preconditions (read, do not invent)

1. **Branch** is `ash/<TRACE-ID>/<slug>` — `git branch --show-current`. If not,
   stop: there is no trace to govern.
2. **Ledger** `.ash/ledger/<TRACE-ID>.json` exists with `acceptance_criteria`.
   If missing, run `/sdlc blueprint` first.
3. **Spec approval**: `.ash/approval/<TRACE-ID>.json` must exist before build or
   commit (the commit gate fails closed without it). If absent, the story is
   not PO-approved yet — do plan/spec only, then stop at the approval gate.

## Order of dispatch

Run each as a subagent via the `Task` tool (this is what fires the phase /
subagent events). Keep **test before build**, and set `ASH_ROLE` so the
edit-scope guard enforces separation of duties.

1. **planner** — scope the work: ACs → one task, test-first. (phase `plan`)
2. **spec-writer** — pin each AC to concrete assertions. (phase `spec`)
   → **Approval gate.** If no signed token yet, stop and tell the user the spec
   must be approved in Jira (the Trace Action writes the token + `spec_approved`).
3. **test** — with `ASH_ROLE=test`, write the failing tests and prove RED.
   Run them; the red `test_run` is emitted from the output. (phase `test`)
4. **build** — with `ASH_ROLE=build`, write the minimum source to go GREEN.
   Run the tests; the green `test_run` + per-AC `coverage` are emitted. (phase `build`)
5. **evaluator** — regression + mutation on the changed lines. (phase `evaluate`)
6. **ai-reviewer** — assist the human review; it does not satisfy it. (phase `review`)
7. **Commit.** `git commit` on the branch. The commit gate verifies the signed
   token (emits `gate`), then the commit is recorded (`commit`). Never bypass
   the gate; GitHub branch protection is the gate of record.

## Setting ASH_ROLE for a dispatch

The edit-scope guard reads `ASH_ROLE`. Export it before the test/build Task so
the right scope is enforced for that subagent, e.g. on Windows PowerShell
`$env:ASH_ROLE = "build"`, on bash `export ASH_ROLE=build`. Clear it after.

## Rulings & notes (optional)

For a decision worth recording on the stream (a deviation, a waiver), emit a
note — it shows in the portal timeline:

```
python <ash-base>/hooks/ash_core/events.py --type note --text "ruling: <what and why>"
```

`<ash-base>` is the installed ash-base plugin root. Trace resolves from the
branch. This is only for human-made rulings; the phase/test/commit events are
already emitted deterministically by the hooks.

## When you finish

Report: which phases ran, RED→GREEN proof, coverage per AC, the gate verdict,
and the commit SHA. Point the user at the Citizen Portal (`python
portal/server.py --repo <this repo> --port 8787`) — it rendered all of it live
from `.ash/events/<TRACE-ID>.jsonl`.
