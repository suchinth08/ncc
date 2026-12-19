import json
import os

from ash_core import events as E


def test_phase_for_agent_maps_each_subagent():
    assert E.PHASE_FOR_AGENT["planner"] == "plan"
    assert E.PHASE_FOR_AGENT["build"] == "build"
    assert E.PHASE_FOR_AGENT["ai-reviewer"] == "review"
    assert "unknown-agent" not in E.PHASE_FOR_AGENT


def test_parse_pytest_green():
    out = "===== 7 passed in 0.14s ====="
    s = E.parse_test_summary(out)
    assert s == {"passed": 7, "failed": 0, "total": 7, "duration_s": 0.14}


def test_parse_pytest_red_mixed():
    out = "===== 1 failed, 6 passed in 0.33s ====="
    s = E.parse_test_summary(out)
    assert s["passed"] == 6 and s["failed"] == 1 and s["total"] == 7
    assert s["duration_s"] == 0.33


def test_parse_pytest_with_errors_and_skips():
    out = "2 failed, 5 passed, 1 skipped, 1 error in 0.5s"
    s = E.parse_test_summary(out)
    # skipped excluded from total; errors count as failures
    assert s["passed"] == 5 and s["failed"] == 3 and s["total"] == 8


def test_parse_test_summary_none_when_no_counts():
    assert E.parse_test_summary("hello world") is None
    assert E.parse_test_summary("") is None


def test_classify_kind():
    assert E.classify_kind("test", 1) == "red"
    assert E.classify_kind("test", 0) == "green"
    assert E.classify_kind("build", 0) == "green"
    assert E.classify_kind("evaluator", 0) == "regression"
    assert E.classify_kind("", 2) == "red"


def test_covered_acs_intersects_ledger():
    out = "tests/test_pv.py::test_net_pay[KAN-12.AC-01] PASSED\n... KAN-12.AC-02 PASSED"
    acs = [{"id": "KAN-12.AC-01"}, {"id": "KAN-12.AC-02"}, {"id": "KAN-12.AC-03"}]
    assert E.covered_acs(out, acs) == ["KAN-12.AC-01", "KAN-12.AC-02"]


def test_covered_acs_trusts_output_when_no_ledger():
    out = "KAN-9.AC-01 PASSED"
    assert E.covered_acs(out, None) == ["KAN-9.AC-01"]


def test_parse_commit_from_git_output():
    out = "[ash/KAN-12/pv-2-net-pay 492b51d] feat(PV-2): reject net_pay mismatch"
    sha, msg = E.parse_commit(out)
    assert sha == "492b51d"
    assert msg == "feat(PV-2): reject net_pay mismatch"


def test_parse_commit_none_when_not_a_commit():
    assert E.parse_commit("nothing to commit, working tree clean") is None


def test_is_test_command():
    assert E.is_test_command("pytest -q tests/")
    assert E.is_test_command("python -m pytest -v")
    assert E.is_test_command("npm test")
    assert not E.is_test_command("ls -la")


def test_is_commit_command():
    assert E.is_commit_command("git commit -m 'x'")
    assert not E.is_commit_command("git status")


def test_emit_writes_canonical_event(tmp_path):
    cwd = str(tmp_path)
    E.emit(cwd, "KAN-12", "phase", name="build", status="start")
    path = os.path.join(cwd, ".ash", "events", "KAN-12.jsonl")
    with open(path, "r", encoding="utf-8") as fh:
        row = json.loads(fh.readline())
    assert row["type"] == "phase" and row["name"] == "build"
    assert row["status"] == "start" and row["trace"] == "KAN-12"
    assert "ts" in row


def test_emit_drops_none_fields(tmp_path):
    cwd = str(tmp_path)
    E.emit(cwd, "KAN-12", "commit", sha="abc1234", message=None)
    path = os.path.join(cwd, ".ash", "events", "KAN-12.jsonl")
    with open(path, "r", encoding="utf-8") as fh:
        row = json.loads(fh.readline())
    assert row["sha"] == "abc1234" and "message" not in row
