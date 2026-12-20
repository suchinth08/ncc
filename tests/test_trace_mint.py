"""Tests for the Trace Action script (archetypes/python-service/automation/trace_mint.py).

Covers docs/PILOT-FINDINGS.md F-04 (approve must not wipe the ledger) and
F-05 (take acceptance criteria from Jira; fail on a nonexistent issue)."""
import importlib.util
import io
import json
import os
import subprocess
import sys
import urllib.error

import pytest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "archetypes", "python-service",
                      "automation", "trace_mint.py")
spec = importlib.util.spec_from_file_location("trace_mint", SCRIPT)
tm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tm)


def run(args, tmp_path, env_extra=None):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("JIRA_", "ASH_GATE_KEY", "GITHUB_OUTPUT"))}
    env.update(env_extra or {})
    return subprocess.run([sys.executable, SCRIPT, "--repo-root", str(tmp_path), *args],
                          capture_output=True, text=True, env=env)


def ledger(tmp_path, key="KAN-1"):
    return json.load(open(tmp_path / ".ash" / "ledger" / f"{key}.json"))


# ---- F-04 ------------------------------------------------------------------

def test_approve_preserves_minted_ledger(tmp_path):
    run(["--jira-key", "KAN-1", "--summary", "Ingest a file", "--acceptance",
         json.dumps(["first", "second"])], tmp_path)
    before = ledger(tmp_path)
    # a bare approve (no --summary / --acceptance) used to wipe the ACs
    r = run(["--jira-key", "KAN-1", "--action", "approve"], tmp_path, {"ASH_GATE_KEY": "k"})
    assert r.returncode == 0, r.stdout
    after = ledger(tmp_path)
    assert after["status"] == "spec_approved"
    for field in ("summary", "acceptance_criteria", "branch", "decisions"):
        assert after[field] == before[field]
    assert len(after["acceptance_criteria"]) == 2
    token = json.load(open(tmp_path / ".ash" / "approval" / "KAN-1.json"))
    assert token["signature"]


def test_approve_without_ledger_or_acs_is_refused(tmp_path):
    r = run(["--jira-key", "KAN-9", "--action", "approve"], tmp_path, {"ASH_GATE_KEY": "k"})
    assert r.returncode == 2 and "refusing" in r.stdout
    assert not (tmp_path / ".ash" / "approval").exists()
    assert not (tmp_path / ".ash" / "ledger").exists()


def test_approve_with_supplied_acs_and_no_ledger_still_works_for_ci(tmp_path):
    # the GitHub workflow runs on a fresh checkout and passes everything inline
    r = run(["--jira-key", "KAN-2", "--summary", "s", "--acceptance", json.dumps(["a"]),
             "--action", "approve"], tmp_path, {"ASH_GATE_KEY": "k"})
    assert r.returncode == 0
    assert ledger(tmp_path, "KAN-2")["status"] == "spec_approved"


# ---- F-05 ------------------------------------------------------------------

ADF = {"type": "doc", "version": 1, "content": [
    {"type": "paragraph", "content": [{"type": "text", "text": "As an analyst, I want ..."}]},
    {"type": "heading", "content": [{"type": "text", "text": "Acceptance criteria"}]},
    {"type": "paragraph", "content": [
        {"type": "text", "text": "AC-01 — Valid file parses: returns N typed records."}]},
    {"type": "paragraph", "content": [
        {"type": "text", "text": "AC-02 — Malformed row rejected: with row number."}]},
    {"type": "paragraph", "content": [{"type": "text", "text": "Definition of done"}]},
]}


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


ENV = {"JIRA_URL": "https://x.atlassian.net/jira/software/projects/KAN/boards/1?filter=",
       "JIRA_EMAIL": "a@example.com", "JIRA_TOKEN": "t"}


def test_jira_base_strips_board_urls():
    assert tm.jira_base(ENV["JIRA_URL"]) == "https://x.atlassian.net"
    with pytest.raises(tm.JiraError):
        tm.jira_base("")


def test_parse_acs_takes_only_ac_lines():
    acs = tm.parse_acs(tm.adf_text(ADF))
    assert acs == ["Valid file parses: returns N typed records.",
                   "Malformed row rejected: with row number."]


def test_fetch_jira_success_and_request_shape():
    seen = {}

    def opener(req, timeout):
        seen["url"], seen["auth"] = req.full_url, req.get_header("Authorization")
        return FakeResp(json.dumps({"fields": {"summary": "S", "description": ADF}}).encode())

    out = tm.fetch_jira("KAN-1", ENV, opener)
    assert out["summary"] == "S" and len(out["acceptance"]) == 2
    assert seen["url"].startswith("https://x.atlassian.net/rest/api/3/issue/KAN-1")
    assert seen["auth"].startswith("Basic ")


def test_fetch_jira_nonexistent_issue_fails_loudly():
    def opener(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 404, "nf", {}, None)

    with pytest.raises(tm.JiraError, match="does not exist"):
        tm.fetch_jira("KAN-12", ENV, opener)


def test_fetch_jira_without_acceptance_criteria_fails():
    def opener(req, timeout):
        return FakeResp(json.dumps({"fields": {"summary": "S", "description": None}}).encode())

    with pytest.raises(tm.JiraError, match="no acceptance criteria"):
        tm.fetch_jira("KAN-3", ENV, opener)


def test_from_jira_needs_credentials_and_writes_nothing(tmp_path):
    r = run(["--jira-key", "KAN-1", "--from-jira"], tmp_path)
    assert r.returncode == 2 and "JIRA" in r.stdout
    assert not (tmp_path / ".ash").exists()
