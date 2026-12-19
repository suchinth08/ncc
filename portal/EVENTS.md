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

- **Trace Action** (`automation/trace_mint.py`) → `trace_minted`, `spec_approved`.
- **ash-base hooks** → `session_start` (SessionStart), `gate` (PreToolUse commit gate),
  `tool_use`/events (PostToolUse). See `plugins/ash-base/hooks/`.
- **Subagents** (`ash-subagents`) → `phase`, `subagent`, `test_run`, `coverage`, `commit`
  via the shared `ash_core.ledger.append_event` helper.

> The hooks already emit `gate_pass` + tool events today. The richer vocabulary above
> is what the subagents emit as they are wired; the portal renders whatever is present
> and degrades gracefully when a field is missing.
