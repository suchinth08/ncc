"""End-to-end tests for the subagent-dispatch hooks and the edit-scope guard.

They run the real hook scripts with realistic stdin payloads, because the bug
they guard against (hooks matching tool "Task" while Claude Code dispatches via
"Agent", and bare-vs-namespaced agent names) is invisible to unit tests of the
helpers alone. See docs/PILOT-FINDINGS.md F-01 / F-02."""
import json
import os
import subprocess
import sys

import pytest

HOOKS = os.path.join(os.path.dirname(__file__), "..", "hooks")


def _run(script, payload, env_extra=None):
    env = {k: v for k, v in os.environ.items() if k != "ASH_ROLE"}
    env.update(env_extra or {})
    return subprocess.run(
        [sys.executable, os.path.join(HOOKS, script)],
        input=json.dumps(payload), capture_output=True, text=True, env=env,
    )


@pytest.fixture
def repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "checkout", "-q", "-b", "ash/KAN-1/slug"], cwd=tmp_path, check=True)
    return tmp_path


def _events(repo):
    path = repo / ".ash" / "events" / "KAN-1.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines()]


# ---- F-01: dispatch events ------------------------------------------------

@pytest.mark.parametrize("tool", ["Task", "Agent"])
@pytest.mark.parametrize("agent", ["planner", "ash-subagents:planner"])
def test_post_dispatch_emits_done_events(repo, tool, agent):
    r = _run("event_emitter.py", {
        "cwd": str(repo), "tool_name": tool,
        "tool_input": {"subagent_type": agent},
    })
    assert r.returncode == 0
    evs = _events(repo)
    assert {"type": "subagent", "agent": "planner", "status": "done"}.items() <= evs[0].items()
    assert evs[1]["type"] == "phase" and evs[1]["name"] == "plan" and evs[1]["status"] == "done"


@pytest.mark.parametrize("tool", ["Task", "Agent"])
def test_pre_dispatch_emits_start_events(repo, tool):
    r = _run("subagent_pre.py", {
        "cwd": str(repo), "tool_name": tool,
        "tool_input": {"subagent_type": "ash-subagents:spec-writer"},
    })
    assert r.returncode == 0
    evs = _events(repo)
    assert [(e["type"], e.get("status")) for e in evs] == [("subagent", "start"), ("phase", "start")]
    assert evs[1]["name"] == "spec"


def test_non_ash_agent_emits_nothing(repo):
    _run("subagent_pre.py", {"cwd": str(repo), "tool_name": "Agent",
                              "tool_input": {"subagent_type": "Explore"}})
    _run("event_emitter.py", {"cwd": str(repo), "tool_name": "Agent",
                               "tool_input": {"subagent_type": "ecc:planner-ish"}})
    assert _events(repo) == []


def test_hooks_json_matches_both_dispatch_tool_names():
    cfg = json.load(open(os.path.join(HOOKS, "hooks.json")))
    matchers = [m["matcher"] for m in cfg["hooks"]["PreToolUse"]
                if any("subagent_pre" in h["args"][0] for h in m["hooks"])]
    assert matchers, "subagent_pre hook not registered"
    for name in ("Task", "Agent"):
        assert name in matchers[0].split("|")


# ---- F-02: edit-scope guard keyed on agent identity ------------------------

def _edit(repo, rel, agent_type=None, env=None):
    payload = {"cwd": str(repo), "tool_name": "Write",
               "tool_input": {"file_path": str(repo / rel)}}
    if agent_type:
        payload["agent_type"] = agent_type
    return _run("tdd_guard.py", payload, env)


def test_test_agent_cannot_edit_src(repo):
    assert _edit(repo, "src/pkg/mod.py", "ash-subagents:test").returncode == 2


def test_test_agent_can_edit_tests_and_spec(repo):
    assert _edit(repo, "tests/test_x.py", "ash-subagents:test").returncode == 0
    assert _edit(repo, "spec/KAN-1.md", "ash-subagents:test").returncode == 0


def test_build_agent_cannot_edit_tests(repo):
    assert _edit(repo, "tests/test_x.py", "ash-subagents:build").returncode == 2


def test_build_agent_can_edit_src(repo):
    assert _edit(repo, "src/pkg/mod.py", "ash-subagents:build").returncode == 0


def test_unscoped_agents_and_main_session_are_unrestricted(repo):
    assert _edit(repo, "src/a.py", "ash-subagents:evaluator").returncode == 0
    assert _edit(repo, "src/a.py").returncode == 0


def test_env_role_still_works_as_fallback(repo):
    assert _edit(repo, "src/a.py", env={"ASH_ROLE": "test"}).returncode == 2


def test_agent_identity_wins_over_env(repo):
    # an exported ASH_ROLE=build must not let the *test* agent edit src
    assert _edit(repo, "src/a.py", "ash-subagents:test", {"ASH_ROLE": "build"}).returncode == 2
