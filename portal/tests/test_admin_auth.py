import admin_auth as A


def test_fails_closed_without_admin_token(tmp_path, monkeypatch):
    monkeypatch.delenv("ASH_ADMIN_TOKEN", raising=False)
    repo = str(tmp_path)
    assert A.admin_configured(repo) is False
    assert A.check_credential(repo, "anything") is False
    assert A.verify_session(repo, "any.cookie") is False


def test_check_credential(tmp_path, monkeypatch):
    repo = str(tmp_path)
    monkeypatch.setenv("ASH_ADMIN_TOKEN", "letmein")
    assert A.admin_configured(repo) is True
    assert A.check_credential(repo, "letmein") is True
    assert A.check_credential(repo, "wrong") is False
    assert A.check_credential(repo, "") is False


def test_session_round_trip(tmp_path, monkeypatch):
    repo = str(tmp_path)
    monkeypatch.setenv("ASH_ADMIN_TOKEN", "letmein")
    cookie = A.issue_session(repo)
    assert A.verify_session(repo, cookie) is True


def test_tampered_cookie_rejected(tmp_path, monkeypatch):
    repo = str(tmp_path)
    monkeypatch.setenv("ASH_ADMIN_TOKEN", "letmein")
    cookie = A.issue_session(repo)
    body, _, sig = cookie.partition(".")
    forged = body + "x." + sig
    assert A.verify_session(repo, forged) is False
    assert A.verify_session(repo, body + "." + sig[:-1] + ("A" if sig[-1] != "A" else "B")) is False


def test_expired_cookie_rejected(tmp_path, monkeypatch):
    repo = str(tmp_path)
    monkeypatch.setenv("ASH_ADMIN_TOKEN", "letmein")
    cookie = A.issue_session(repo, ttl=-10)
    assert A.verify_session(repo, cookie) is False


def test_cookie_holds_no_plaintext_secret(tmp_path, monkeypatch):
    repo = str(tmp_path)
    monkeypatch.setenv("ASH_ADMIN_TOKEN", "super-secret-admin")
    cookie = A.issue_session(repo)
    assert "super-secret-admin" not in cookie


def test_non_ascii_credential_round_trip(tmp_path, monkeypatch):
    """A non-ASCII admin token must authenticate, not lock the admin out."""
    repo = str(tmp_path)
    pw = "p\u00e4ssw\u00f6rd-\u0440\u0443"  # non-ASCII token (umlauts + cyrillic)
    monkeypatch.setenv("ASH_ADMIN_TOKEN", pw)
    assert A.check_credential(repo, pw) is True       # must not raise TypeError
    assert A.check_credential(repo, "wrong") is False  # must not raise


def test_non_ascii_attempt_against_ascii_admin(tmp_path, monkeypatch):
    """A non-ASCII login attempt returns a clean False, never a 500/TypeError."""
    repo = str(tmp_path)
    monkeypatch.setenv("ASH_ADMIN_TOKEN", "letmein")
    assert A.check_credential(repo, "l\u00e9tmein") is False
