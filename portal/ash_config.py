"""ASH Admin Portal — Store-A (config) I/O and the config/secret path guard.

The guard is the spine of the portal's safety: it decides which paths the admin
portal may write (git-tracked config) and which it must never touch (secrets).
Secrets live in Store B (env + git-ignored .ash.local/) and never pass through
here. Stdlib only."""
import json
import os
import re
import tempfile
import time

# The only files the admin portal is allowed to write (Store A, git-tracked).
CONFIG_FILES = {".ash/project.json", ".ash/connectors.json"}
PROJECT_REQUIRED = ("name", "archetype")

# Store-B locations the portal must never write (git-ignored / secret).
SECRET_DIRS = (".ash/approval", ".ash.local", ".ash/events")
SECRET_SUFFIXES = (".key", ".pem", ".p12", ".pfx", ".keystore")


def _rel(repo, path):
    """Repo-relative, forward-slash path for `path` (which may be abs or rel)."""
    repo_abs = os.path.abspath(repo)
    p = path if os.path.isabs(path) else os.path.join(repo_abs, path)
    return os.path.relpath(os.path.abspath(p), repo_abs).replace("\\", "/")


def safe_join(repo, rel):
    """Resolve `rel` under `repo`, or raise ValueError if it escapes the repo
    or is absolute. Returns an absolute path inside the repo."""
    if os.path.isabs(rel):
        raise ValueError(f"absolute path not allowed: {rel}")
    repo_abs = os.path.abspath(repo)
    target = os.path.abspath(os.path.join(repo_abs, rel))
    try:
        if os.path.commonpath([repo_abs, target]) != repo_abs:
            raise ValueError(f"path escapes repo: {rel}")
    except ValueError:
        # different drive on Windows, or escape
        raise ValueError(f"path escapes repo: {rel}")
    return target


def is_secret_path(repo, path):
    """True if `path` is a Store-B / secret location, or escapes the repo."""
    rel = _rel(repo, path)
    if rel.startswith("../") or rel == "..":
        return True
    for d in SECRET_DIRS:
        if rel == d or rel.startswith(d + "/"):
            return True
    base = rel.rsplit("/", 1)[-1].lower()
    return any(base.endswith(s) for s in SECRET_SUFFIXES)


def is_config_path(repo, path):
    """True only for the git-tracked Store-A config files the portal may write."""
    return _rel(repo, path) in CONFIG_FILES and not is_secret_path(repo, path)


# ---------------------------------------------------------------------------
# secret-shaped value detection — stop a credential pasted into a config field
# from ever reaching git-tracked config.
# ---------------------------------------------------------------------------
_SECRET_PATTERNS = [
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"glpat-[A-Za-z0-9_-]{10,}"),          # GitLab personal access token
    re.compile(r"ATATT[A-Za-z0-9]{10,}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]
# Any long unbroken run of token characters is treated as a possible pasted
# credential, regardless of digit/letter mix (a letters-only passphrase or a
# key with no known prefix must still be caught). Separators (-, ., /, space)
# break the run, so ordinary identifiers like "python-microservice-template"
# or "your-site.atlassian.net" are not flagged. Underscore also breaks the run
# here so snake_case config values stay allowed; the prefixed formats above
# (github_pat_, etc.) catch the underscore-bearing secrets that matter.
_GENERIC_TOKEN = re.compile(r"[A-Za-z0-9]{20,}")


def _looks_secret(value):
    if not isinstance(value, str):
        return False
    for pat in _SECRET_PATTERNS:
        if pat.search(value):
            return True
    return bool(_GENERIC_TOKEN.search(value))


def _flatten(obj, prefix=""):
    """Yield (dotted_key, str_value) for every string leaf in a nested dict."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _flatten(v, f"{prefix}.{k}" if prefix else str(k))
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            yield from _flatten(v, f"{prefix}[{i}]")
    elif isinstance(obj, str):
        yield prefix, obj


def validate_config(payload):
    """Normalize and validate an editable config payload. Raises ValueError."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    project = payload.get("project") or {}
    connectors = payload.get("connectors") or {}
    if not isinstance(project, dict) or not isinstance(connectors, dict):
        raise ValueError("project and connectors must be objects")
    for k in PROJECT_REQUIRED:
        if not project.get(k):
            raise ValueError(f"project.{k} is required")
    for scope_name, scope in (("project", project), ("connectors", connectors)):
        for key, val in _flatten(scope):
            if _looks_secret(val):
                raise ValueError(
                    f"{scope_name}.{key} looks like a secret — secrets belong in "
                    f".ash.local/ or an env var, never in git-tracked config")
    return {"project": project, "connectors": connectors}


def _read_json(repo, rel):
    try:
        with open(safe_join(repo, rel), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def read_config(repo):
    """Return the editable config: {project, connectors} (empty dicts if absent)."""
    return {"project": _read_json(repo, ".ash/project.json"),
            "connectors": _read_json(repo, ".ash/connectors.json")}


def _atomic_write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, indent=2, sort_keys=True)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _append_event(repo, event):
    directory = safe_join(repo, ".ash/events")
    os.makedirs(directory, exist_ok=True)
    event = dict(event)
    event.setdefault("ts", round(time.time(), 3))
    with open(os.path.join(directory, "_config.jsonl"), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, sort_keys=True) + "\n")


def write_config(repo, payload):
    """Validate, then atomically write the Store-A config files and append a
    config_change audit event. Returns the repo-relative paths written. Refuses
    to write anything that is not a Store-A config file."""
    data = validate_config(payload)
    mapping = {".ash/project.json": data["project"],
               ".ash/connectors.json": data["connectors"]}
    written = []
    for rel, obj in mapping.items():
        if not is_config_path(repo, rel):
            raise ValueError(f"refusing to write non-config path: {rel}")
        _atomic_write_json(safe_join(repo, rel), obj)
        written.append(rel)
    _append_event(repo, {"type": "config_change", "files": written})
    return written
