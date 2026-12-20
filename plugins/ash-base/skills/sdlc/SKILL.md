---
name: sdlc
description: Run the governed SDLC lifecycle for the current story end to end — dispatch the ASH subagents in order (plan, spec, test-RED, build-GREEN, evaluate, review) under the edit-scope and commit gates, so the lifecycle event stream fills live for the Citizen Portal and the Claude Code pane. Use to execute a spec-approved story, or when the user asks to "run the SDLC / build this story through the harness".
allowed-tools: Task, Agent, Bash, Read, Grep, Glob
---

# /sdlc — run the governed lifecycle

Execute the current story through the ASH subagents in order. The lifecycle
**event stream writes itself**: the ash-base hooks emit `phase` / `subagent`
start+done on every `Task` dispatch, `test_run` + `coverage` from each test
Bash run, `gate` on the commit gate, and `commit` on a governed commit. Your
job is to dispatch the right subagent, in the right order, with the right
`ASH_ROLE` — not to hand-log events.

## Preconditions (read, do not invent)

0. **Find the project root.** The session may have started in a parent folder.
   Use the nearest directory (here, then one level down) that holds
   `ash.project.yaml` or `.ash/project.json`, and `cd` there for every command.
   If there are several, ask which; say which one you are using.
1. **Branch** is `ash/<TRACE-ID>/<slug>` — `git branch --show-current`. If not,
   stop: there is no trace to govern.
2. **Ledger** `.ash/ledger/<TRACE-ID>.json` exists with `acceptance_criteria`.
   If missing, run `/sdlc blueprint` first, then mint it from the real Jira
   issue: `python automation/trace_mint.py --jira-key <KEY> --from-jira`
   (needs `JIRA_URL`, `JIRA_EMAIL`, `JIRA_TOKEN`). It fails if the issue does
   not exist or has no `AC-nn — ...` lines. Never hand-write acceptance
   criteria for a story key you have not seen in Jira.
3. **Spec approval**: `.ash/approval/<TRACE-ID>.json` must exist before build or
   commit (the commit gate fails closed without it). If absent, the story is
   not PO-approved yet — do plan/spec only, then stop at the approval gate.

## Order of dispatch

Run each as a subagent via the `Task` / `Agent` tool (this is what fires the
phase / subagent events). Keep **test before build**. The edit-scope guard
identifies the `test` and `build` agents by their own identity, so
separation of duties is enforced without any environment variable.

**Brownfield (existing code):** run the `maintain` baseline *before*
spec-writer, and hand its characterization results to spec-writer, so each
spec statement is labelled "already true" or "currently failing" from a real
run and not from reading the code. Before planning, build the code map:
`python <ash-base>/hooks/ash_core/codemap.py --repo . --write` (modules,
symbols, tests, and the AC → test → module links in `.ash/graph.json`).

**Memory.** Each finished phase's summary is appended automatically to
`.ash/memory/<TRACE>.md` (scrubbed, capped, *not* PO-approved) and a fresh
session is given the story, phase status, last full test run and recent notes
at start. To prove a session can be resumed, run
`python <ash-base>/hooks/ash_core/reload_check.py --repo .` — it fails if
anything recorded on disk would not reach a new session. Record rulings that
matter (a deviation, a waiver, a PO answer) with the `note` event below so
they survive too.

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

## Edit-scope roles

The edit-scope guard takes the role from the identity of the agent making the
edit (`ash-subagents:test` may write `tests/**` and `spec/**`;
`ash-subagents:build` may write `src/**`). Do **not** rely on exporting
`ASH_ROLE` in a Bash call: a hook runs in the Claude Code process, so that
export never reaches it. `ASH_ROLE` is only a fallback for runs launched with
it already set in the environment (e.g. `ASH_ROLE=build claude`).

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
