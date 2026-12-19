import json
import os

from ash_core import ledger as L


def test_write_then_read_ledger(tmp_path):
    cwd = str(tmp_path)
    data = {"summary": "Ingest payroll batch", "status": "ready",
            "acceptance_criteria": [{"id": "KAN-12.AC-01", "text": "valid file parses"}]}
    L.write_ledger(cwd, "KAN-12", data)
    got = L.read_ledger(cwd, "KAN-12")
    assert got["summary"] == "Ingest payroll batch"
    assert got["acceptance_criteria"][0]["id"] == "KAN-12.AC-01"


def test_read_missing_ledger_returns_none(tmp_path):
    assert L.read_ledger(str(tmp_path), "KAN-99") is None


def test_append_event_writes_jsonl(tmp_path):
    cwd = str(tmp_path)
    L.append_event(cwd, "KAN-12", {"type": "gate_pass"})
    L.append_event(cwd, "KAN-12", {"type": "tool_use", "tool": "Bash"})
    path = os.path.join(cwd, ".ash", "events", "KAN-12.jsonl")
    with open(path, "r", encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh]
    assert len(rows) == 2
    assert rows[0]["type"] == "gate_pass"
    assert "ts" in rows[0]
