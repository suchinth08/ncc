"""ASH Admin Portal — Store-A (config) I/O and the config/secret path guard.

The guard is the spine of the portal's safety: it decides which paths the admin
portal may write (git-tracked config) and which it must never touch (secrets).
Secrets live in Store B (env + git-ignored .ash.local/) and never pass through
here. Stdlib only."""
import os

# The only files the admin portal is allowed to write (Store A, git-tracked).
CONFIG_FILES = {".ash/project.json", ".ash/connectors.json"}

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
