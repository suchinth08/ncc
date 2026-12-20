"""Canonical lifecycle-event emission + the deterministic parsers the hooks use
to turn tool activity into the ASH event vocabulary (see portal/EVENTS.md).

One stream, two renderers: everything here appends to .ash/events/<trace>.jsonl
via ledger.append_event. Stdlib only; never raises into a hook."""
import argparse
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ash_core import ledger as L, trace as T  # noqa: E402

# subagent name -> lifecycle phase
PHASE_FOR_AGENT = {
    "planner": "plan",
    "spec-writer": "spec",
    "test": "test",
    "build": "build",
    "evaluator": "evaluate",
    "ai-reviewer": "review",
    "maintain": "maintain",
}

# Tool names under which Claude Code dispatches a subagent. Older builds call it
# "Task"; current builds call it "Agent". Hooks must treat both the same.
DISPATCH_TOOLS = ("Task", "Agent")


def agent_key(name):
    """Normalise a subagent_type to its bare name.

    Plugin-provided agents arrive namespaced ("ash-subagents:planner"); the
    lookup tables are keyed by the bare name ("planner")."""
    return (name or "").strip().rsplit(":", 1)[-1].strip()


def phase_for_agent(name):
    return PHASE_FOR_AGENT.get(agent_key(name))


def role_for_agent(name):
    """Edit-scope role ('test' | 'build') for a subagent, or '' if unscoped."""
    key = agent_key(name).lower()
    return key if key in ("test", "build") else ""

# pytest/unittest/jest-style summary tokens
_COUNT_RE = re.compile(r"(\d+)\s+(passed|failed|errors?|skipped|xfailed|xpassed)", re.I)
_DURATION_RE = re.compile(r"\bin\s+([\d.]+)s\b", re.I)
_TEST_CMD_RE = re.compile(
    r"\bpytest\b|\bpy\.test\b|python\s+-m\s+(unittest|pytest)|"
    r"\bnpm\s+(run\s+)?test\b|\bjest\b|\bgo\s+test\b|\bmvn\b.*\b(test|verify)\b",
    re.I,
)
_COMMIT_CMD_RE = re.compile(r"\bgit\s+commit\b")
# "[ash/KAN-12/slug 492b51d] feat(PV-2): ..."
_COMMIT_OUT_RE = re.compile(r"\[[^\]\n]*?\s([0-9a-f]{7,40})\]\s*(.*)")
_AC_RE = re.compile(r"[A-Z][A-Z0-9]+-\d+\.AC-\d+")


def resolve_trace(cwd):
    return T.trace_id_from_branch(T.current_branch(cwd))


def emit(cwd, trace, etype, **fields):
    """Append one canonical event. Swallows all errors (hook-safe)."""
    try:
        ev = {"type": etype}
        if trace:
            ev["trace"] = trace
        for k, v in fields.items():
            if v is not None:
                ev[k] = v
        L.append_event(cwd, trace, ev)
    except Exception:
        pass


def _registry_path(cwd):
    return os.path.join(L.ash_dir(cwd), "agents.json")


def register_agent(cwd, agent_id, agent):
    """Remember which ASH subagent an `agentId` belongs to.

    Claude Code identifies a running subagent by agent_id (SubagentStop and
    in-subagent tool hooks carry it; `agent_type` can be empty), and tells us
    the id only in the launch response, so record the pairing there."""
    if not agent_id or not agent:
        return
    import json
    try:
        try:
            with open(_registry_path(cwd), "r", encoding="utf-8") as fh:
                reg = json.load(fh)
        except (OSError, ValueError):
            reg = {}
        reg[str(agent_id)] = agent
        os.makedirs(L.ash_dir(cwd), exist_ok=True)
        with open(_registry_path(cwd), "w", encoding="utf-8") as fh:
            json.dump(reg, fh, sort_keys=True)
    except Exception:
        pass


def lookup_agent(cwd, agent_id):
    """Bare agent name registered for `agent_id`, or ''."""
    if not agent_id:
        return ""
    import json
    try:
        with open(_registry_path(cwd), "r", encoding="utf-8") as fh:
            return (json.load(fh) or {}).get(str(agent_id), "")
    except (OSError, ValueError):
        return ""


def last_status(cwd, trace, etype, agent):
    """Status of the most recent `etype` event for `agent` in this trace's
    stream ('' if none). Lets the done-emitters be idempotent."""
    path = os.path.join(L.ash_dir(cwd), "events", f"{trace or 'no-trace'}.jsonl")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return ""
    import json
    for line in reversed(lines):
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == etype and ev.get("agent") == agent:
            return ev.get("status", "")
    return ""


def classify_kind(role, failed):
    """Best-effort test-run kind from the active role and the result."""
    role = (role or "").strip().lower()
    if role in ("evaluator", "evaluate"):
        return "regression"
    if role == "build":
        return "green"
    if role == "test":
        return "red" if failed else "green"
    return "red" if failed else "green"


def parse_test_summary(text):
    """Return {passed, failed, total, duration_s} from test output, or None."""
    if not text:
        return None
    passed = failed = 0
    seen = False
    for m in _COUNT_RE.finditer(text):
        n, word = int(m.group(1)), m.group(2).lower()
        if word == "passed":
            passed += n; seen = True
        elif word.startswith("fail") or word.startswith("error"):
            failed += n; seen = True
    if not seen:
        return None
    dur = None
    md = _DURATION_RE.search(text)
    if md:
        try:
            dur = float(md.group(1))
        except ValueError:
            dur = None
    return {"passed": passed, "failed": failed, "total": passed + failed, "duration_s": dur}


def covered_acs(text, ledger_acs):
    """AC ids that appear in passing test output (deterministic coverage)."""
    if not text:
        return []
    present = set(_AC_RE.findall(text))
    known = {ac.get("id") for ac in (ledger_acs or []) if ac.get("id")}
    # if the ledger is known, intersect; else trust the ids in the output
    return sorted(present & known) if known else sorted(present)


def parse_commit(output):
    """Return (sha, message) for a successful git commit, else None."""
    if not output:
        return None
    m = _COMMIT_OUT_RE.search(output)
    if not m:
        return None
    return m.group(1), (m.group(2) or "").strip() or None


def is_test_command(cmd):
    return bool(cmd) and bool(_TEST_CMD_RE.search(cmd))


def is_commit_command(cmd):
    return bool(cmd) and bool(_COMMIT_CMD_RE.search(cmd))


def git_commit_message(cwd):
    try:
        out = subprocess.run(["git", "log", "-1", "--pretty=%s"], cwd=cwd,
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip() or None
    except Exception:
        return None


# ---------------------------------------------------------------------------
# CLI — lets a skill / subagent / automation emit a canonical event by hand.
#   python events.py --type coverage --ac KAN-12.AC-01 --covered
#   python events.py --type note --text "ruling: ..."
# Trace resolves from the branch unless --trace is given.
# ---------------------------------------------------------------------------
def _cli(argv=None):
    ap = argparse.ArgumentParser(description="Emit a canonical ASH lifecycle event.")
    ap.add_argument("--cwd", default=".")
    ap.add_argument("--trace", default=None)
    ap.add_argument("--type", required=True)
    ap.add_argument("--name"); ap.add_argument("--status"); ap.add_argument("--agent")
    ap.add_argument("--note"); ap.add_argument("--text"); ap.add_argument("--reason")
    ap.add_argument("--action"); ap.add_argument("--decision"); ap.add_argument("--source")
    ap.add_argument("--summary"); ap.add_argument("--kind"); ap.add_argument("--sha")
    ap.add_argument("--message"); ap.add_argument("--ac")
    ap.add_argument("--passed", type=int); ap.add_argument("--failed", type=int)
    ap.add_argument("--total", type=int); ap.add_argument("--duration", type=float)
    ap.add_argument("--covered", action="store_true")
    a = ap.parse_args(argv)
    cwd = os.path.abspath(a.cwd)
    trace = a.trace or resolve_trace(cwd)
    fields = {
        "name": a.name, "status": a.status, "agent": a.agent, "note": a.note,
        "text": a.text, "reason": a.reason, "action": a.action, "decision": a.decision,
        "source": a.source, "summary": a.summary, "kind": a.kind, "sha": a.sha,
        "message": a.message, "ac_id": a.ac, "passed": a.passed, "failed": a.failed,
        "total": a.total, "duration_s": a.duration,
    }
    if a.type == "coverage":
        fields["covered"] = True if a.covered else False
    emit(cwd, trace, a.type, **fields)
    print(f"emitted {a.type} for {trace or '(no-trace)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
