import json
import os

import pytest

import ash_config as C


def _payload():
    return {
        "project": {"name": "Payroll Validation Service", "archetype": "python-service@0.1.0",
                    "compliance_class": "non-gxp"},
        "connectors": {"jira": {"site": "your-site.atlassian.net", "project": "KAN"},
                       "github": {"owner_repo": "suchinth08/ncc"}},
    }


def test_write_then_read_round_trip(tmp_path):
    repo = str(tmp_path)
    C.write_config(repo, _payload())
    got = C.read_config(repo)
    assert got["project"]["name"] == "Payroll Validation Service"
    assert got["connectors"]["jira"]["project"] == "KAN"


def test_read_missing_returns_empty(tmp_path):
    got = C.read_config(str(tmp_path))
    assert got == {"project": {}, "connectors": {}}


def test_validate_rejects_missing_required(tmp_path):
    bad = _payload(); bad["project"].pop("name")
    with pytest.raises(ValueError):
        C.validate_config(bad)


def test_validate_rejects_secret_shaped_value(tmp_path):
    bad = _payload()
    bad["connectors"]["github"]["token"] = "ghp_" + "A1b2C3d4" * 5
    with pytest.raises(ValueError):
        C.validate_config(bad)


def test_write_only_touches_config_files(tmp_path):
    repo = str(tmp_path)
    C.write_config(repo, _payload())
    ash = os.path.join(repo, ".ash")
    assert set(os.listdir(ash)) <= {"project.json", "connectors.json", "events"}
    assert not os.path.exists(os.path.join(repo, ".ash", "approval"))
    assert not os.path.exists(os.path.join(repo, ".ash.local"))


def test_write_is_atomic_on_failure(tmp_path, monkeypatch):
    repo = str(tmp_path)
    C.write_config(repo, _payload())  # v1 on disk
    v2 = _payload(); v2["project"]["name"] = "CHANGED"

    def boom(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(C.os, "replace", boom)
    with pytest.raises(OSError):
        C.write_config(repo, v2)
    # the original file is intact and no .tmp litter remains
    with open(os.path.join(repo, ".ash", "project.json"), encoding="utf-8") as fh:
        assert json.load(fh)["name"] == "Payroll Validation Service"
    assert not any(n.endswith(".tmp") for n in os.listdir(os.path.join(repo, ".ash")))


def test_write_appends_audit_event_without_secrets(tmp_path):
    repo = str(tmp_path)
    C.write_config(repo, _payload())
    log = os.path.join(repo, ".ash", "events", "_config.jsonl")
    with open(log, encoding="utf-8") as fh:
        ev = json.loads(fh.readline())
    assert ev["type"] == "config_change"
    assert set(ev["files"]) == {".ash/project.json", ".ash/connectors.json"}
    assert "token" not in json.dumps(ev)
