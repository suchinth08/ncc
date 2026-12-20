import pytest

import ash_config as C


def test_config_files_are_the_two_json_stores():
    assert C.CONFIG_FILES == {".ash/project.json", ".ash/connectors.json"}


def test_safe_join_allows_a_config_file(tmp_path):
    repo = str(tmp_path)
    got = C.safe_join(repo, ".ash/project.json")
    assert got.endswith("project.json")
    assert got.startswith(str(tmp_path))


def test_safe_join_rejects_traversal(tmp_path):
    with pytest.raises(ValueError):
        C.safe_join(str(tmp_path), "../outside.json")


def test_safe_join_rejects_absolute(tmp_path):
    with pytest.raises(ValueError):
        C.safe_join(str(tmp_path), "C:/Windows/system32/x")


def test_is_secret_path_true_for_approval_and_local_and_keys(tmp_path):
    repo = str(tmp_path)
    assert C.is_secret_path(repo, ".ash/approval/KAN-12.json")
    assert C.is_secret_path(repo, ".ash.local/credentials.json")
    assert C.is_secret_path(repo, ".ash/events/KAN-12.jsonl")
    assert C.is_secret_path(repo, "gate.key")
    assert C.is_secret_path(repo, "certs/server.pem")


def test_is_secret_path_false_for_config(tmp_path):
    repo = str(tmp_path)
    assert not C.is_secret_path(repo, ".ash/project.json")
    assert not C.is_secret_path(repo, ".ash/connectors.json")


def test_is_secret_path_true_for_escape(tmp_path):
    # anything resolving outside the repo is treated as forbidden
    assert C.is_secret_path(str(tmp_path), "../../etc/passwd")


def test_is_config_path_only_for_config_files(tmp_path):
    repo = str(tmp_path)
    assert C.is_config_path(repo, ".ash/project.json")
    assert C.is_config_path(repo, ".ash/connectors.json")
    assert not C.is_config_path(repo, ".ash/approval/KAN-12.json")
    assert not C.is_config_path(repo, "README.md")
