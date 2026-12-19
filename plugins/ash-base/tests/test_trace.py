from ash_core import trace as T


def test_trace_id_from_ash_branch():
    assert T.trace_id_from_branch("ash/KAN-12/pv-1-ingest") == "KAN-12"


def test_trace_id_from_feature_branch():
    assert T.trace_id_from_branch("feature/ABC-999-foo") == "ABC-999"


def test_no_trace_on_main():
    assert T.trace_id_from_branch("main") == ""


def test_empty_branch():
    assert T.trace_id_from_branch("") == ""


def test_lowercase_key_not_matched():
    # Trace IDs are upper-case Jira keys; a slug like 'kan-12' is not one.
    assert T.trace_id_from_branch("ash/kan-12/x") == ""
