import contextlib
import http.client
import json
import os
import threading

import admin_server


@contextlib.contextmanager
def running(repo):
    httpd = admin_server.make_server(repo, port=0)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        yield httpd.server_address[1]
    finally:
        httpd.shutdown()
        httpd.server_close()


def _req(port, method, path, body=None, cookie=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if cookie:
        headers["Cookie"] = cookie
    c.request(method, path, json.dumps(body) if body is not None else None, headers)
    r = c.getresponse()
    data = r.read().decode()
    set_cookie = r.getheader("Set-Cookie")
    c.close()
    return r.status, data, set_cookie


def test_bind_is_localhost(tmp_path):
    httpd = admin_server.make_server(str(tmp_path), port=0)
    assert httpd.server_address[0] == "127.0.0.1"
    httpd.server_close()


def test_healthz_needs_no_auth(tmp_path):
    with running(str(tmp_path)) as port:
        status, _, _ = _req(port, "GET", "/healthz")
        assert status == 200


def test_status_requires_auth(tmp_path, monkeypatch):
    monkeypatch.setenv("ASH_ADMIN_TOKEN", "pw")
    with running(str(tmp_path)) as port:
        status, _, _ = _req(port, "GET", "/api/status")
        assert status == 401


def test_login_then_authed_access(tmp_path, monkeypatch):
    monkeypatch.setenv("ASH_ADMIN_TOKEN", "pw")
    with running(str(tmp_path)) as port:
        assert _req(port, "POST", "/login", {"password": "wrong"})[0] == 401
        status, _, set_cookie = _req(port, "POST", "/login", {"password": "pw"})
        assert status == 200 and set_cookie and "ash_admin=" in set_cookie
        cookie = set_cookie.split(";")[0]
        s, data, _ = _req(port, "GET", "/api/status", cookie=cookie)
        assert s == 200 and "gate_key_present" in json.loads(data)
        s, data, _ = _req(port, "GET", "/api/config", cookie=cookie)
        assert s == 200 and "project" in json.loads(data)


def test_config_post_writes_and_rejects_secret(tmp_path, monkeypatch):
    monkeypatch.setenv("ASH_ADMIN_TOKEN", "pw")
    repo = str(tmp_path)
    payload = {"project": {"name": "X", "archetype": "python-service@0.1.0"},
               "connectors": {"jira": {"site": "a.atlassian.net", "project": "KAN"}}}
    with running(repo) as port:
        cookie = _req(port, "POST", "/login", {"password": "pw"})[2].split(";")[0]
        s, data, _ = _req(port, "POST", "/api/config", payload, cookie=cookie)
        assert s == 200 and ".ash/project.json" in json.loads(data)["written"]
        bad = json.loads(json.dumps(payload))
        bad["connectors"]["jira"]["token"] = "ghp_" + "A1b2C3d4" * 5
        s, _, _ = _req(port, "POST", "/api/config", bad, cookie=cookie)
        assert s == 400
    with open(os.path.join(repo, ".ash", "project.json"), encoding="utf-8") as fh:
        assert json.load(fh)["name"] == "X"


def test_config_post_requires_auth(tmp_path, monkeypatch):
    monkeypatch.setenv("ASH_ADMIN_TOKEN", "pw")
    with running(str(tmp_path)) as port:
        assert _req(port, "POST", "/api/config", {"project": {}})[0] == 401


def test_static_rejects_sibling_prefix_dir(tmp_path, monkeypatch):
    """A sibling dir whose name starts with 'static' must not be served via
    /static/.. — the prefix check needs a trailing separator."""
    static = tmp_path / "static"
    static.mkdir()
    (static / "admin.html").write_text("<html></html>", encoding="utf-8")
    evil = tmp_path / "static_evil"
    evil.mkdir()
    (evil / "leak.txt").write_text("SECRET", encoding="utf-8")
    monkeypatch.setattr(admin_server, "STATIC", str(static))
    with running(str(tmp_path)) as port:
        status, data, _ = _req(port, "GET", "/static/../static_evil/leak.txt")
        assert status == 404
        assert "SECRET" not in data
