# ASH canonical lifecycle event stream

One stream, two renderers. Every ASH control and subagent appends a **lifecycle
event** to `.ash/events/<TRACE-ID>.jsonl` (one JSON object per line). Both the
**Citizen Portal** (web) and the **Claude Code mod** (status line / pane) render
the *same* events — there is no second source of truth.

This is the pilot's git-based evidence stream. In the enterprise profile the same
events are mirrored to WORM storage + a telemetry pipeline; the schema is unchanged.

## Envelope

```json
{ "ts": 1766000000.12, "trace": "KAN-12", "type": "<event-type>", "...": "type-specific fields" }
```

- `ts` — unix seconds (float). Ordering key.
- `trace` — Jira key / Trace ID (added by the writer if omitted).
- `type` — one of the vocabulary below.

## Vocabulary

| `type` | Fields | Meaning (where it comes from) |
|---|---|---|
| `trace_minted` | `summary`, `acs: [{id,text}]` | Jira *Ready* → Trace Action seeds the ledger. |
| `spec_approved` | — | PO approved the spec → signed token minted. |
| `session_start` | `source` | Claude Code SessionStart hydrated the trace. |
| `phase` | `name`, `status` | Lifecycle phase boundary. `name` ∈ plan·spec·test·build·evaluate·review; `status` ∈ start·done. |
| `subagent` | `agent`, `status`, `note?` | A subagent started/finished. `agent` ∈ planner·spec-writer·test·build·evaluator·ai-reviewer·maintain. |
| `test_run` | `kind`, `passed`, `failed`, `total`, `duration_s` | Sandbox test execution. `kind` ∈ red·green·regression·mutation. This is the "sandbox results" panel. |
| `coverage` | `ac_id`, `covered` | An acceptance criterion gained a passing test. |
| `gate` | `action`, `decision`, `reason?` | Commit/push gate verdict. `decision` ∈ pass·deny. |
| `commit` | `sha`, `message` | A governed commit landed. |
| `note` | `text` | Free-form annotation (rulings, warnings). |

## Who writes what (pilot)

All of these are **deterministic** — they fire on real git/tool activity, so a
genuine Claude Code run fills the stream with no reliance on the model logging
by hand. See `plugins/ash-base/hooks/` and `ash_core/events.py`.

| Event | Writer | Trigger |
|---|---|---|
| `trace_minted`, `spec_approved` | Trace Action (`automation/trace_mint.py`) | Jira *Ready* / PO approval |
| `session_start` | `sessionstart_loader.py` | Claude Code SessionStart on an `ash/<TRACE>/…` branch |
| `phase`, `subagent` (start) | `subagent_pre.py` | PreToolUse on a `Task` dispatch of an ASH subagent |
| `phase`, `subagent` (done) | `event_emitter.py` | PostToolUse on that `Task` finishing |
| `test_run`, `coverage` | `event_emitter.py` | PostToolUse on a test Bash run (parses the summary + AC ids) |
| `gate` | `gate_pretooluse.py` | PreToolUse commit/push gate — `pass` or `deny` |
| `commit` | `event_emitter.py` | PostToolUse on a successful `git commit` |

The `/sdlc` skill (ash-base) drives the subagents in order; the events above
emit themselves as it runs. The portal renders whatever is present and degrades
gracefully when a run is partial (e.g. a story stopped at the approval gate).
