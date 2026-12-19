# ASH Citizen Portal

A product-grade live view of the Agentic SDLC. It renders the **canonical ASH
lifecycle event stream** (`.ash/events/<trace>.jsonl` + `.ash/ledger/*.json`) in
real time: the trace and story, the lifecycle stepper, acceptance-criteria
coverage, a **sandbox panel** (RED/GREEN/regression/mutation runs, shown like the
Claude desktop app), subagent lanes, and the commit-gate verdict.

One stream, **two renderers**: this web portal (for stakeholders) and the
`ash-harness` Claude Code mod (for the developer, see `../plugins/ash-mod`).

## Run

```powershell
# live demo (seeds + replays a PV-2 lifecycle so you can see it move)
python portal/server.py --demo --port 8787

# against a real project repo's evidence
python portal/server.py --repo C:\path\to\project --port 8787
```

Open http://127.0.0.1:8787. Stdlib only — no database, no cloud service. The
git-based event stream *is* the backend (pilot profile).

## Routes

| Route | Purpose |
|---|---|
| `GET /` | the portal UI |
| `GET /api/state` | JSON snapshot of every trace + its events |
| `GET /events` | Server-Sent Events: a `snapshot`, then `append` per new event |
| `GET /healthz` | liveness |

## Files

- `server.py` — stdlib HTTP + SSE server.
- `demo_feed.py` — replays a realistic lifecycle into `.ash/` for `--demo`.
- `static/` — `index.html`, `styles.css`, `app.js` (the UI; no build step).
- `EVENTS.md` — the canonical event vocabulary both renderers consume.

## Pilot → Enterprise

Pilot serves locally from git evidence. Enterprise swaps the backend for the
telemetry pipeline + WORM mirror and puts the portal behind SSO — the event
schema and the UI are unchanged.
