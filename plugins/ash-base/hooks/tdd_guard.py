#!/usr/bin/env python3
"""PreToolUse (Write|Edit|MultiEdit) edit-scope guard — separation of duties.
When a scoped role is active (env ASH_ROLE=test|build), the 'build' agent may
not edit tests and the 'test' agent may not edit source. This stops the author
of the code from also writing (or weakening) the test that judges it.
Scope comes from .ash/project.json (edit_scope), else sensible defaults.
No-op when no scoped role is active. Blocks via exit 2 + stderr."""
import fnmatch
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ash_core import events as E, trace as T  # noqa: E402


def _debug(project, data, role):
    """Opt-in (.ash/hook-debug): log which identity fields an edit carried."""
    try:
        if not os.path.exists(os.path.join(project, ".ash", "hook-debug")):
            return
        rec = {"hook": "tdd_guard", "agent_id": data.get("agent_id"),
               "agent_type": data.get("agent_type"), "resolved_role": role,
               "tool_name": data.get("tool_name"),
               "file": (data.get("tool_input") or {}).get("file_path")}
        with open(os.path.join(project, ".ash", "hook-debug.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")
    except Exception:
        pass

DEFAULT_SCOPE = {
    "test": ["test/**", "tests/**", "spec/**"],
    "build": ["src/**"],
}


def load_scope(cwd):
    path = os.path.join(cwd or os.getcwd(), ".ash", "project.json")
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return (json.load(fh) or {}).get("edit_scope", DEFAULT_SCOPE)
        except Exception:
            pass
    return DEFAULT_SCOPE


def relpath(cwd, path):
    try:
        return os.path.relpath(path, cwd).replace("\\", "/")
    except Exception:
        return (path or "").replace("\\", "/")


def matches(globs, rel):
    for g in globs:
        base = g[:-3] if g.endswith("/**") else g
        if fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(rel, base + "/*") or rel == base:
            return True
    return False


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    # Role comes from the identity of the agent making the edit (agent_type in
    # the hook payload, e.g. "ash-subagents:test"). The ASH_ROLE env var is only
    # a fallback: a hook runs in the Claude Code process, so an `export` made in
    # a Bash tool call never reaches it.
    # agent_type can be empty for plugin agents; agent_id (registered when the
    # agent was launched) is the reliable identity.
    project = T.find_project_root(data.get("cwd") or os.getcwd())
    role = E.role_for_agent(data.get("agent_type")) or \
        E.role_for_agent(E.lookup_agent(project, data.get("agent_id"))) or \
        os.environ.get("ASH_ROLE", "").strip().lower()
    _debug(project, data, role)
    if role not in ("test", "build"):
        sys.exit(0)
    tool_input = data.get("tool_input") or {}
    target = tool_input.get("file_path") or tool_input.get("path") or ""
    if not target:
        sys.exit(0)
    cwd = data.get("cwd") or os.getcwd()
    scope = load_scope(cwd)
    rel = relpath(cwd, target)

    violates = (
        (role == "build" and matches(scope.get("test", []), rel)) or
        (role == "test" and matches(scope.get("build", []), rel))
    )
    if violates:
        other = "tests" if role == "build" else "source code"
        sys.stderr.write(
            f"⛔ ASH edit-scope (SoD): the '{role}' agent may not edit {other} "
            f"({rel}). The author of the code is not the author of its test.\n"
        )
        sys.exit(2)
    sys.exit(0)


if __name__ == "__main__":
    main()
