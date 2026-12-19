# ash-harness — ASH live lifecycle mod (Claude Code)

The **second renderer** for ASH. It reads the *same* canonical event stream the
Citizen Portal reads — `.ash/events/<trace>.jsonl` + `.ash/ledger/*.json` — and
draws the live SDLC lifecycle inside Claude Code, so a developer never leaves the
editor to see where a story is.

## What it shows

- **Status line:** `◆ ASH KAN-12 · spec_approved · AC 2/2 · green ✓ · gate ✓` — a
  one-glance read of the active trace, status, coverage, last sandbox run and the
  commit-gate verdict.
- **Pane** (`/ash`, or opened at session start): the lifecycle stepper
  (plan → spec → test → build → evaluate → review → gate → ship), the latest
  **sandbox** run (RED/GREEN/regression/mutation with pass/fail/duration), AC
  coverage, the subagent lanes, the gate decision, and a recent-events tail.

It polls the event stream every 1.5 s via `$.clock.every` and redraws.

## Data source

In a real project the mod reads the project's own `./.ash`. For the pilot demo it
falls back to the portal's demo repo (`ncc/portal/.demo-repo`) so it animates next
to the web portal — edit `DEMO_ROOT` in `hooks/register.tsx` to retarget.

## Load it

This is a Claude Code **mod** (a hooks module), not one of the marketplace's
Python-hook plugins. Load it by pointing Claude Code at the folder:

```
claude --plugin-dir <path-to>/ash-harness
```

or set `CLAUDE_CODE_PLUGIN_DIRS`, or publish it to your org's plugin library. One
stream, two renderers — the portal for stakeholders, this pane for the developer.
