from ash_core import signing as S

KEY = "pilot-test-key"
PAYLOAD = {"trace_id": "KAN-12", "spec_approved": True, "ts": 1}


def test_sign_verify_roundtrip():
    sig = S.sign(PAYLOAD, key=KEY)
    assert S.verify(PAYLOAD, sig, key=KEY) is True


def test_tampered_payload_fails():
    sig = S.sign(PAYLOAD, key=KEY)
    tampered = dict(PAYLOAD, spec_approved=False)
    assert S.verify(tampered, sig, key=KEY) is False


def test_wrong_key_fails():
    sig = S.sign(PAYLOAD, key=KEY)
    assert S.verify(PAYLOAD, sig, key="other-key") is False


def test_empty_key_fails_closed():
    sig = S.sign(PAYLOAD, key=KEY)
    assert S.verify(PAYLOAD, sig, key="") is False


def test_canonical_is_order_independent():
    a = S.canonical({"a": 1, "b": 2})
    b = S.canonical({"b": 2, "a": 1})
    assert a == b
