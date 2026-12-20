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


# ---- F-10 / F-19: hooks must find the project and report real completion -----

@pytest.fixture
def parent_with_project(tmp_path):
    """Session started in a parent folder; the ASH project is one level down."""
    proj = tmp_path / "payroll"
    (proj / ".ash").mkdir(parents=True)
    (proj / ".ash" / "project.json").write_text("{}")
    subprocess.run(["git", "init", "-q"], cwd=proj, check=True)
    subprocess.run(["git", "checkout", "-q", "-b", "ash/KAN-1/slug"], cwd=proj, check=True)
    return tmp_path, proj


def _proj_events(proj):
    path = proj / ".ash" / "events" / "KAN-1.jsonl"
    return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


def test_events_land_in_project_when_session_started_in_parent(parent_with_project):
    parent, proj = parent_with_project
    _run("subagent_pre.py", {"cwd": str(parent), "tool_name": "Agent",
                              "tool_input": {"subagent_type": "ash-subagents:test"}})
    evs = _proj_events(proj)
    assert [(e["type"], e["status"]) for e in evs] == [("subagent", "start"), ("phase", "start")]
    assert not (parent / ".ash").exists(), "must not create a stray .ash in the parent"


def test_find_project_root_rules(tmp_path):
    import importlib
    T = importlib.import_module("ash_core.trace")
    a = tmp_path / "a"
    (a / ".ash").mkdir(parents=True)
    (a / ".ash" / "project.json").write_text("{}")
    assert T.find_project_root(str(tmp_path)) == str(a)            # one level down
    assert T.find_project_root(str(a / "src")) == str(a)           # nonexistent child -> ancestor
    (a / "src").mkdir()
    assert T.find_project_root(str(a / "src")) == str(a)           # ancestor
    b = tmp_path / "b"
    (b / ".ash").mkdir(parents=True)
    (b / ".ash" / "project.json").write_text("{}")
    assert T.find_project_root(str(tmp_path)) == str(tmp_path)     # ambiguous -> unchanged


def test_background_launch_does_not_emit_done(repo):
    _run("event_emitter.py", {
        "cwd": str(repo), "tool_name": "Agent",
        "tool_input": {"subagent_type": "ash-subagents:planner"},
        "tool_response": "Async agent launched successfully. agentId: abc",
    })
    assert _events(repo) == []


def test_subagent_stop_emits_done_once(repo):
    stop = {"cwd": str(repo), "hook_event_name": "SubagentStop",
            "agent_type": "ash-subagents:build"}
    _run("event_emitter.py", stop)
    _run("event_emitter.py", stop)                      # idempotent
    evs = _events(repo)
    assert [(e["type"], e["status"]) for e in evs] == [("subagent", "done"), ("phase", "done")]
    assert evs[1]["name"] == "build"


def test_foreground_done_then_stop_is_not_duplicated(repo):
    _run("event_emitter.py", {"cwd": str(repo), "tool_name": "Agent",
                              "tool_input": {"subagent_type": "ash-subagents:planner"},
                              "tool_response": "plan complete"})
    _run("event_emitter.py", {"cwd": str(repo), "hook_event_name": "SubagentStop",
                              "agent_type": "ash-subagents:planner"})
    assert len([e for e in _events(repo) if e["type"] == "phase"]) == 1


def test_hooks_json_registers_subagent_stop():
    cfg = json.load(open(os.path.join(HOOKS, "hooks.json")))
    cmds = [h["args"][0] for m in cfg["hooks"]["SubagentStop"] for h in m["hooks"]]
    assert any(c.endswith("event_emitter.py") for c in cmds)


@pytest.mark.parametrize("response", [
    "Async agent launched successfully. agentId: x",
    {"content": [{"type": "text", "text": "Async agent launched successfully."}]},
    [{"type": "text", "text": "Async agent launched successfully."}],
    {"status": "async_launched", "agentId": "x"},
])
def test_background_launch_detected_in_any_response_shape(repo, response):
    _run("event_emitter.py", {"cwd": str(repo), "tool_name": "Agent",
                              "tool_input": {"subagent_type": "ash-subagents:planner"},
                              "tool_response": response})
    assert _events(repo) == []


def test_run_in_background_flag_skips_done(repo):
    _run("event_emitter.py", {"cwd": str(repo), "tool_name": "Agent",
                              "tool_input": {"subagent_type": "ash-subagents:planner",
                                             "run_in_background": True},
                              "tool_response": "ok"})
    assert _events(repo) == []


def test_hook_debug_only_when_marker_exists(repo):
    payload = {"cwd": str(repo), "tool_name": "Agent",
               "tool_input": {"subagent_type": "ash-subagents:planner"},
               "tool_response": "done"}
    _run("event_emitter.py", payload)
    assert not (repo / ".ash" / "hook-debug.jsonl").exists()
    (repo / ".ash" / "hook-debug").write_text("")
    _run("event_emitter.py", payload)
    rec = json.loads((repo / ".ash" / "hook-debug.jsonl").read_text().splitlines()[0])
    assert rec["tool_name"] == "Agent" and rec["response_type"] == "str"


# ---- payload shapes observed from a live Claude Code run (hook-debug) -------
LAUNCH = {"isAsync": True, "status": "async_launched", "agentId": "a974a8b7d120164ee",
          "description": "Evaluate"}


def _launch(repo, agent="ash-subagents:evaluator", agent_id="a974a8b7d120164ee"):
    _run("event_emitter.py", {"cwd": str(repo), "tool_name": "Agent",
                              "tool_input": {"subagent_type": agent},
                              "tool_response": dict(LAUNCH, agentId=agent_id)})


def test_launch_registers_agent_id_and_emits_no_done(repo):
    _launch(repo)
    assert _events(repo) == []
    reg = json.load(open(repo / ".ash" / "agents.json"))
    assert reg == {"a974a8b7d120164ee": "evaluator"}


def test_subagent_stop_with_empty_agent_type_resolved_by_agent_id(repo):
    _launch(repo)
    _run("event_emitter.py", {"cwd": str(repo), "hook_event_name": "SubagentStop",
                              "agent_type": "", "agent_id": "a974a8b7d120164ee"})
    evs = _events(repo)
    assert [(e["type"], e["status"]) for e in evs] == [("subagent", "done"), ("phase", "done")]
    assert evs[1]["name"] == "evaluate"


def test_subagent_stop_for_unknown_agent_is_ignored(repo):
    _run("event_emitter.py", {"cwd": str(repo), "hook_event_name": "SubagentStop",
                              "agent_type": "", "agent_id": "someone-else"})
    assert _events(repo) == []


def test_guard_identifies_test_agent_by_agent_id(repo):
    _launch(repo, "ash-subagents:test", "t1")
    payload = {"cwd": str(repo), "tool_name": "Write", "agent_type": "", "agent_id": "t1",
               "tool_input": {"file_path": str(repo / "src" / "m.py")}}
    assert _run("tdd_guard.py", payload).returncode == 2
    payload["tool_input"]["file_path"] = str(repo / "tests" / "t.py")
    assert _run("tdd_guard.py", payload).returncode == 0


def test_guard_ignores_unregistered_agent_id(repo):
    payload = {"cwd": str(repo), "tool_name": "Write", "agent_type": "", "agent_id": "zzz",
               "tool_input": {"file_path": str(repo / "src" / "m.py")}}
    assert _run("tdd_guard.py", payload).returncode == 0
