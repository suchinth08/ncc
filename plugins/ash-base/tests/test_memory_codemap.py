"""Phase memory, status summary, code map and the reload check (docs/PILOT-FINDINGS.md F-20)."""
import json
import os
import subprocess
import sys

import pytest

HOOKS = os.path.join(os.path.dirname(__file__), "..", "hooks")
sys.path.insert(0, HOOKS)

from ash_core import codemap as C, memory as M, status as S, reload_check as R  # noqa: E402
import sessionstart_loader as LOADER  # noqa: E402


def _run(script, payload):
    env = {k: v for k, v in os.environ.items() if k != "ASH_ROLE"}
    return subprocess.run([sys.executable, os.path.join(HOOKS, script)],
                          input=json.dumps(payload), capture_output=True, text=True, env=env)


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def project(tmp_path):
    """A governed project on branch ash/KAN-1/slug with a ledger, events and sources."""
    p = tmp_path / "proj"
    subprocess.run(["git", "init", "-q", str(p)], check=True)
    subprocess.run(["git", "checkout", "-q", "-b", "ash/KAN-1/slug"], cwd=p, check=True)
    _write(p / ".ash" / "project.json", "{}")
    _write(p / ".ash" / "ledger" / "KAN-1.json", json.dumps({
        "trace_id": "KAN-1", "summary": "Ingest a file", "status": "spec_approved",
        "acceptance_criteria": [{"id": "KAN-1.AC-01", "text": "valid file parses"},
                                {"id": "KAN-1.AC-02", "text": "bad row rejected"},
                                {"id": "KAN-1.AC-03", "text": "never tested"}]}))
    _write(p / "src" / "pkg" / "__init__.py", "")
    _write(p / "src" / "pkg" / "model.py", '"""Models."""\nclass Rec:\n    def total(self):\n        return 1\n')
    _write(p / "src" / "pkg" / "ingest.py",
           '"""Ingest."""\nfrom .model import Rec\nfrom pkg import model\n\n'
           'def ingest(x):\n    return Rec()\n\ndef _helper():\n    pass\n')
    _write(p / "tests" / "test_ingest.py",
           "from pkg.ingest import ingest\n\n"
           "def test_a():\n    # AC: KAN-1.AC-01.a, KAN-1.AC-01.b\n    assert ingest(1)\n\n"
           "# AC: KAN-1.AC-02.a\n"
           "def test_b():\n    assert ingest(2)\n\n"
           "def test_unmarked():\n    pass\n\n"
           "def test_extra():\n    # AC: KAN-1.DOD.a\n    pass\n")
    _write(p / "src" / "pkg" / "broken.py", "def (:\n")           # must be skipped, not crash
    _write(p / ".venv" / "lib" / "x.py", "def hidden(): pass\n")   # must be ignored
    _write(p / "spec" / "KAN-1.md", "# spec\n")
    _write(p / ".ash" / "baseline" / "KAN-1.json", "{}")
    events = [
        {"type": "trace_minted", "trace": "KAN-1", "ts": 1},
        {"type": "phase", "name": "plan", "status": "start", "ts": 2},
        {"type": "phase", "name": "plan", "status": "done", "ts": 3},
        {"type": "phase", "name": "build", "status": "start", "ts": 4},
        {"type": "spec_approved", "ts": 5},
        {"type": "test_run", "kind": "green", "passed": 250, "failed": 0, "total": 250, "ts": 6},
        {"type": "test_run", "kind": "red", "passed": 0, "failed": 2, "total": 2, "ts": 7},
    ]
    _write(p / ".ash" / "events" / "KAN-1.jsonl", "\n".join(json.dumps(e) for e in events) + "\n")
    return p


# ---- memory ----------------------------------------------------------------

def test_memory_scrubs_tokens_emails_and_ids(tmp_path):
    ok = M.append_phase(str(tmp_path), "KAN-1", "evaluator", "evaluate",
                        "token ghp_abcDEF123456 mail a.b@example.com id 123-45-6789 ATATTabcdefgh1234")
    assert ok
    body = M.read_entries(str(tmp_path), "KAN-1")[0][1]
    assert "ghp_" not in body and "@example" not in body and "123-45" not in body and "ATAT" not in body


def test_memory_caps_entries_and_ignores_empty(tmp_path):
    assert not M.append_phase(str(tmp_path), "KAN-1", "x", "plan", "   ")
    M.append_phase(str(tmp_path), "KAN-1", "x", "plan", "y" * 10000)
    assert len(M.read_entries(str(tmp_path), "KAN-1")[0][1]) <= 1600


def test_memory_tail_returns_newest_entries(tmp_path):
    for i in range(6):
        M.append_phase(str(tmp_path), "KAN-1", "a", f"p{i}", f"note {i} " + "z" * 300)
    tail = M.tail(str(tmp_path), "KAN-1", n=3, max_chars=5000)
    assert len(tail) == 3
    assert "p5" in tail[-1][0] and "p3" in tail[0][0]


def test_subagent_stop_hook_writes_phase_memory(project):
    r = _run("event_emitter.py", {"cwd": str(project), "hook_event_name": "SubagentStop",
                                  "agent_type": "ash-subagents:evaluator", "agent_id": "a1",
                                  "last_assistant_message": "Gate 3 passed 169/190 for jane@corp.example"})
    assert r.returncode == 0
    entries = M.read_entries(str(project), "KAN-1")
    assert len(entries) == 1 and "evaluate" in entries[0][0] and "evaluator" in entries[0][0]
    assert "169/190" in entries[0][1] and "@corp" not in entries[0][1]


def test_subagent_stop_resolves_agent_by_id_for_memory(project):
    from ash_core import events as E
    E.register_agent(str(project), "agent-77", "planner")
    _run("event_emitter.py", {"cwd": str(project), "hook_event_name": "SubagentStop",
                              "agent_type": "", "agent_id": "agent-77",
                              "last_assistant_message": "plan: one task per AC"})
    entries = M.read_entries(str(project), "KAN-1")
    assert len(entries) == 1 and "plan" in entries[0][0]


def test_non_ash_agent_stop_writes_no_memory(project):
    _run("event_emitter.py", {"cwd": str(project), "hook_event_name": "SubagentStop",
                              "agent_type": "Explore", "last_assistant_message": "hello"})
    assert M.read_entries(str(project), "KAN-1") == []


# ---- status ----------------------------------------------------------------

def test_status_summary_phases_and_full_run(project):
    st = S.summarize(str(project), "KAN-1")
    assert st["phases"] == [("plan", "done"), ("build", "running")]
    assert st["spec_approved"] is True
    # the 2-test targeted run is newer, but the full-size run is what we report
    assert st["last_test_run"]["total"] == 250


def test_status_missing_stream_is_empty(tmp_path):
    st = S.summarize(str(tmp_path), "KAN-9")
    assert st["phases"] == [] and st["last_test_run"] is None and st["spec_approved"] is False


# ---- code map --------------------------------------------------------------

def test_codemap_modules_symbols_and_imports(project):
    g = C.build(str(project))
    mods = g["modules"]
    names = set(mods)
    assert any(n.endswith("ingest") for n in names) and any(n.endswith("model") for n in names)
    assert not any("broken" in n or "hidden" in n or "x" == n for n in names)
    ing = next(m for n, m in mods.items() if n.endswith("ingest"))
    sym = json.dumps(ing["symbols"])
    assert "ingest" in sym and "_helper" in sym


def test_codemap_ac_to_test_links(project):
    g = C.build(str(project))
    ac1 = g["acs"]["KAN-1.AC-01"]
    assert any("test_a" in t for t in ac1["tests"])
    # a marker on the comment line directly above the def counts for that test
    assert any("test_b" in t for t in g["acs"]["KAN-1.AC-02"]["tests"])
    assert not g["acs"]["KAN-1.AC-03"]["tests"]


def test_codemap_cli_writes_graph_and_summary_roundtrips(project):
    out = subprocess.run([sys.executable, os.path.join(HOOKS, "ash_core", "codemap.py"),
                          "--repo", str(project), "--write"], capture_output=True, text=True)
    assert out.returncode == 0
    assert (project / ".ash" / "graph.json").exists()
    assert "KAN-1.AC-03" in out.stdout            # reported as an AC without tests
    assert C.read_summary(str(project)) is not None


# ---- loader context + reload check -----------------------------------------

def test_context_carries_phase_status_notes_and_pointers(project):
    M.append_phase(str(project), "KAN-1", "evaluator", "evaluate", "coverage 97%, mutation 88.9%")
    subprocess.run([sys.executable, os.path.join(HOOKS, "ash_core", "codemap.py"),
                    "--repo", str(project), "--write"], check=True, capture_output=True)
    ctx = LOADER.build_context(str(project))
    assert "- phases: plan done, build running" in ctx
    assert "last test run: 250 passed, 0 failed" in ctx
    assert "spec approval token: present" in ctx
    assert "recent phase notes" in ctx and "mutation 88.9%" in ctx
    assert "spec: spec/KAN-1.md" in ctx and "baseline: .ash/baseline/KAN-1.json" in ctx
    assert "code map: .ash/graph.json" in ctx
    for ac in ("KAN-1.AC-01", "KAN-1.AC-02", "KAN-1.AC-03"):
        assert ac in ctx


def test_context_is_bounded(project):
    for i in range(30):
        M.append_phase(str(project), "KAN-1", "a", f"p{i}", "w" * 1400)
    assert len(LOADER.build_context(str(project))) <= LOADER.MAX_CONTEXT_CHARS


def test_context_without_trace_says_so(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    assert "no item context loaded" in LOADER.build_context(str(tmp_path))


def test_reload_check_passes_and_works_from_parent_folder(project):
    M.append_phase(str(project), "KAN-1", "evaluator", "evaluate", "all gates green")
    ok, missing, ctx, tid = R.check(str(project))
    assert ok and not missing and tid == "KAN-1"
    ok2, missing2, _, tid2 = R.check(str(project.parent))      # session started one level up
    assert ok2 and tid2 == "KAN-1", missing2


def test_reload_check_fails_when_recorded_state_would_be_lost(project, monkeypatch):
    M.append_phase(str(project), "KAN-1", "evaluator", "evaluate", "all gates green")
    real = LOADER.build_context

    def lossy(cwd, branch=None):          # a loader that forgets phase status and the notes
        return "\n".join(l for l in real(cwd, branch).splitlines()
                         if "phases:" not in l and "phase notes" not in l and "all gates green" not in l)

    monkeypatch.setattr(LOADER, "build_context", lossy)
    ok, missing, _, _ = R.check(str(project))
    assert not ok
    assert any("recent phase notes" in m for m in missing)


def test_reload_check_on_branch_without_trace_fails(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    ok, missing, _, tid = R.check(str(tmp_path))
    assert not ok and tid == "" and "no Trace ID" in missing[0]


def test_reload_check_cli_exit_codes(project, tmp_path):
    cli = os.path.join(HOOKS, "ash_core", "reload_check.py")
    good = subprocess.run([sys.executable, cli, "--repo", str(project)], capture_output=True, text=True)
    assert good.returncode == 0 and "PASS" in good.stdout
    empty = tmp_path / "empty"
    empty.mkdir()
    subprocess.run(["git", "init", "-q", str(empty)], check=True)
    bad = subprocess.run([sys.executable, cli, "--repo", str(empty)], capture_output=True, text=True)
    assert bad.returncode == 1 and "FAIL" in bad.stdout
