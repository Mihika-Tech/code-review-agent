import hashlib
import hmac

from code_review_agent.webhooks import verify_signature

SECRET = "test-secret"
BODY = b'{"action": "opened"}'


def sign(secret, body):
    """Make a signature the same way GitHub does."""
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def test_accepts_valid_signature():
    assert verify_signature(SECRET, BODY, sign(SECRET, BODY))


def test_rejects_tampered_body():
    signature = sign(SECRET, BODY)
    assert not verify_signature(SECRET, b'{"action": "closed"}', signature)


def test_rejects_wrong_secret():
    assert not verify_signature(SECRET, BODY, sign("attacker-guess", BODY))


def test_rejects_missing_header():
    assert not verify_signature(SECRET, BODY, None)