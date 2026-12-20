#!/usr/bin/env python3
"""PostToolUse hook: turn completed tool calls into canonical lifecycle events
(see portal/EVENTS.md). This is the deterministic backbone of the live stream —
it fires on real tool activity, so a genuine Claude Code run populates the same
panels the demo does, with no reliance on the model remembering to log.

  - Task  finished  -> subagent + phase `done`
  - Bash  test run  -> `test_run` (+ `coverage` for AC ids in the output)
  - Bash  git commit -> `commit`

No payloads, no PII — counts, ids, and short messages only."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ash_core import events as E, trace as T, ledger as L, memory as M  # noqa: E402


def _response_text(data):
    """Collect printable text from a PostToolUse tool_response (str or dict)."""
    resp = data.get("tool_response")
    if isinstance(resp, str):
        return resp
    if isinstance(resp, dict):
        parts = []
        for k in ("stdout", "stderr", "output", "content", "result"):
            v = resp.get(k)
            if isinstance(v, str):
                parts.append(v)
        if parts:
            return "\n".join(parts)
    if isinstance(resp, (dict, list)):
        # Shapes vary by Claude Code build (e.g. content as a list of text
        # blocks): fall back to the whole response so substring checks still work.
        try:
            return json.dumps(resp)
        except (TypeError, ValueError):
            return str(resp)
    return ""


def _is_async_launch(data):
    """True when this PostToolUse is for a background agent that has only just
    been launched (so the agent has not finished)."""
    if (data.get("tool_input") or {}).get("run_in_background") is True:
        return True
    text = _response_text(data).lower()
    return "async agent launched" in text or "async_launched" in text


def _debug_dump(cwd, data):
    """If `.ash/hook-debug` exists, append the payload *shape* to
    `.ash/hook-debug.jsonl` so hook behaviour can be checked against what Claude
    Code really sends. No tool output is stored, only keys and short strings."""
    try:
        if not os.path.exists(os.path.join(cwd, ".ash", "hook-debug")):
            return
        resp = data.get("tool_response")
        rec = {
            "hook_event_name": data.get("hook_event_name"),
            "tool_name": data.get("tool_name"),
            "keys": sorted(data.keys()),
            "agent_type": data.get("agent_type"),
            "agent_id": data.get("agent_id"),
            "subagent_type": (data.get("tool_input") or {}).get("subagent_type"),
            "run_in_background": (data.get("tool_input") or {}).get("run_in_background"),
            "response_type": type(resp).__name__,
            "response_head": _response_text(data)[:120],
        }
        with open(os.path.join(cwd, ".ash", "hook-debug.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")
    except Exception:
        pass


def _emit_done(cwd, tid, agent):
    """Emit subagent+phase `done` once per dispatch (idempotent)."""
    phase = E.phase_for_agent(agent)
    if not phase or E.last_status(cwd, tid, "subagent", agent) == "done":
        return
    E.emit(cwd, tid, "subagent", agent=agent, status="done")
    E.emit(cwd, tid, "phase", name=phase, status="done")


def _handle_task(cwd, tid, tool_input, data=None):
    agent = E.agent_key(tool_input.get("subagent_type"))
    if not E.phase_for_agent(agent):
        return
    # A background agent's tool call returns the moment it is launched, not when
    # it finishes: "done" for those comes from the SubagentStop hook.
    if _is_async_launch(data or {}):
        E.register_agent(cwd, _launch_agent_id(data or {}), agent)
        return
    _emit_done(cwd, tid, agent)


def _launch_agent_id(data):
    """agentId from a background-launch response (dict or JSON/text)."""
    resp = data.get("tool_response")
    if isinstance(resp, dict) and resp.get("agentId"):
        return str(resp["agentId"])
    m = re.search(r'agentId["\s:=]+([A-Za-z0-9_-]+)', _response_text(data))
    return m.group(1) if m else ""


def _handle_subagent_stop(cwd, tid, data):
    agent = E.agent_key(data.get("agent_type")) or E.lookup_agent(cwd, data.get("agent_id"))
    _emit_done(cwd, tid, agent)
    phase = E.phase_for_agent(agent)
    if phase:
        # keep what the phase concluded, so a fresh session can pick up the story
        M.append_phase(cwd, tid, agent, phase, data.get("last_assistant_message"))


def _handle_bash(cwd, tid, tool_input, data):
    cmd = tool_input.get("command", "") or ""
    text = _response_text(data)

    if E.is_test_command(cmd):
        summary = E.parse_test_summary(text)
        if summary:
            role = os.environ.get("ASH_ROLE", "") or E.role_for_agent(
                data.get("agent_type"))
            kind = E.classify_kind(role, summary["failed"])
            E.emit(cwd, tid, "test_run", kind=kind, **summary)
            if summary["failed"] == 0:
                led = L.read_ledger(cwd, tid) if tid else None
                acs = (led or {}).get("acceptance_criteria") if led else None
                for ac_id in E.covered_acs(text, acs):
                    E.emit(cwd, tid, "coverage", ac_id=ac_id, covered=True)

    if E.is_commit_command(cmd):
        parsed = E.parse_commit(text)
        if parsed:
            sha, message = parsed
            E.emit(cwd, tid, "commit", sha=sha,
                   message=message or E.git_commit_message(cwd))


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    cwd = T.find_project_root(data.get("cwd") or os.getcwd())
    tid = T.trace_id_from_branch(T.current_branch(cwd))
    tool = data.get("tool_name", "") or ""
    tool_input = data.get("tool_input") or {}
    _debug_dump(cwd, data)
    try:
        if data.get("hook_event_name") == "SubagentStop":
            _handle_subagent_stop(cwd, tid, data)
        elif tool in E.DISPATCH_TOOLS:
            _handle_task(cwd, tid, tool_input, data)
        elif tool == "Bash":
            _handle_bash(cwd, tid, tool_input, data)
    except Exception:
        pass
    sys.exit(0)


if __name__ == "__main__":
    main()
