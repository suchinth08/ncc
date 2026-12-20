"""Summarise a trace's lifecycle state from its event stream (.ash/events/<TRACE>.jsonl).

Used by the SessionStart loader so a fresh session sees where the story stands
without replaying the whole stream. Read-only; tolerant of a missing/garbled file."""
import json
import os

from ash_core import ledger as L

PHASE_ORDER = ["plan", "spec", "maintain", "test", "build", "evaluate", "review"]


def read_events(cwd, trace, limit=5000):
    path = os.path.join(L.ash_dir(cwd), "events", f"{trace or 'no-trace'}.jsonl")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.read().splitlines()[-limit:]
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def summarize(cwd, trace):
    events = sorted(read_events(cwd, trace), key=lambda e: e.get("ts", 0))
    phases, last_test, approved, commit, gate = {}, None, False, None, None
    runs = []
    for e in events:
        t = e.get("type")
        if t == "phase" and e.get("name"):
            phases[e["name"]] = "running" if e.get("status") == "start" else e.get("status", "")
        elif t == "test_run":
            runs.append({k: e.get(k) for k in ("passed", "failed", "total", "kind")})
        elif t == "spec_approved":
            approved = True
        elif t == "commit":
            commit = {"sha": e.get("sha"), "message": e.get("message")}
        elif t == "gate":
            gate = {"decision": e.get("decision"), "action": e.get("action")}
    # Targeted runs (a couple of tests, scratch copies) are logged like full ones.
    # Report the latest run that is close to the largest suite size seen.
    if runs:
        biggest = max(r.get("total") or 0 for r in runs)
        full = [r for r in runs if (r.get("total") or 0) >= 0.8 * biggest]
        last_test = (full or runs)[-1]
    ordered = [(p, phases[p]) for p in PHASE_ORDER if p in phases]
    ordered += [(p, s) for p, s in phases.items() if p not in PHASE_ORDER]
    return {"phases": ordered, "last_test_run": last_test, "spec_approved": approved,
            "commit": commit, "gate": gate, "events": len(events)}
