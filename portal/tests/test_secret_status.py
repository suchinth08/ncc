import json
import os

import secret_status as S


def _write_token(repo, trace, payload, key):
    d = os.path.join(repo, ".ash", "approval")
    os.makedirs(d, exist_ok=True)
    token = {"payload": payload, "signature": S._sign(payload, key)}
    with open(os.path.join(d, f"{trace}.json"), "w", encoding="utf-8") as fh:
        json.dump(token, fh)


def test_gate_key_present_reflects_env(monkeypatch):
    monkeypatch.delenv("ASH_GATE_KEY", raising=False)
    assert S.gate_key_present() is False
    monkeypatch.setenv("ASH_GATE_KEY", "k")
    assert S.gate_key_present() is True


def test_credential_present_env_and_local_file(tmp_path, monkeypatch):
    repo = str(tmp_path)
    monkeypatch.delenv("JIRA_API_TOKEN", raising=False)
    assert S.credential_present(repo, "JIRA_API_TOKEN") is False
    monkeypatch.setenv("JIRA_API_TOKEN", "x")
    assert S.credential_present(repo, "JIRA_API_TOKEN") is True
    monkeypatch.delenv("JIRA_API_TOKEN", raising=False)
    os.makedirs(os.path.join(repo, ".ash.local"), exist_ok=True)
    with open(os.path.join(repo, ".ash.local", "credentials.json"), "w", encoding="utf-8") as fh:
        json.dump({"JIRA_API_TOKEN": "sekret"}, fh)
    assert S.credential_present(repo, "JIRA_API_TOKEN") is True


def test_token_status_valid_signature(tmp_path, monkeypatch):
    repo = str(tmp_path)
    key = b"the-shared-key"
    monkeypatch.setenv("ASH_GATE_KEY", key.decode())
    payload = {"trace_id": "KAN-12", "spec_approved": True, "ts": 1}
    _write_token(repo, "KAN-12", payload, key)
    st = S.token_status(repo, "KAN-12")
    assert st == {"present": True, "spec_approved": True, "signature_valid": True}


def test_token_status_tampered_signature(tmp_path, monkeypatch):
    repo = str(tmp_path)
    key = b"the-shared-key"
    monkeypatch.setenv("ASH_GATE_KEY", key.decode())
    payload = {"trace_id": "KAN-12", "spec_approved": True, "ts": 1}
    _write_token(repo, "KAN-12", payload, key)
    # tamper the payload on disk after signing
    p = os.path.join(repo, ".ash", "approval", "KAN-12.json")
    tok = json.load(open(p, encoding="utf-8"))
    tok["payload"]["spec_approved"] = True
    tok["payload"]["trace_id"] = "KAN-99"
    json.dump(tok, open(p, "w", encoding="utf-8"))
    st = S.token_status(repo, "KAN-12")
    assert st["present"] is True
    assert st["signature_valid"] is False


def test_token_status_no_key_leaves_validity_unknown(tmp_path, monkeypatch):
    repo = str(tmp_path)
    monkeypatch.delenv("ASH_GATE_KEY", raising=False)
    payload = {"trace_id": "KAN-12", "spec_approved": True, "ts": 1}
    _write_token(repo, "KAN-12", payload, b"whatever")
    st = S.token_status(repo, "KAN-12")
    assert st["present"] is True and st["spec_approved"] is True
    assert st["signature_valid"] is None


def test_token_status_missing(tmp_path, monkeypatch):
    st = S.token_status(str(tmp_path), "KAN-77")
    assert st == {"present": False, "spec_approved": False, "signature_valid": None}


def test_status_never_returns_a_secret_value(tmp_path, monkeypatch):
    repo = str(tmp_path)
    key = b"super-secret-key-value"
    monkeypatch.setenv("ASH_GATE_KEY", key.decode())
    payload = {"trace_id": "KAN-12", "spec_approved": True, "ts": 1}
    _write_token(repo, "KAN-12", payload, key)
    blob = json.dumps(S.token_status(repo, "KAN-12"))
    assert key.decode() not in blob
    assert S._sign(payload, key) not in blob
