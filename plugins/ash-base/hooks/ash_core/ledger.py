"""Story/Trace ledger + lifecycle event stream, as JSON/JSONL files under
.ash/ in the project repo. Lean: structured facts only, no transcripts, no PII."""
import json
import os
import time


def ash_dir(cwd):
    return os.path.join(cwd or os.getcwd(), ".ash")


def ledger_path(cwd, trace):
    return os.path.join(ash_dir(cwd), "ledger", f"{trace}.json")


def read_ledger(cwd, trace):
    """Return the ledger dict for a trace, or None."""
    path = ledger_path(cwd, trace)
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def write_ledger(cwd, trace, data):
    path = ledger_path(cwd, trace)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)


def append_event(cwd, trace, event):
    """Append one lifecycle event to .ash/events/<trace>.jsonl."""
    directory = os.path.join(ash_dir(cwd), "events")
    os.makedirs(directory, exist_ok=True)
    event = dict(event)
    event.setdefault("ts", round(time.time(), 3))
    name = f"{trace or 'no-trace'}.jsonl"
    with open(os.path.join(directory, name), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, sort_keys=True) + "\n")
