import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from code_review_agent.config import Settings
from code_review_agent.server import create_app

SECRET = "test-secret"


def make_client():
    settings = Settings(llm_api_key="fake-key", github_webhook_secret=SECRET)
    return TestClient(create_app(settings))


def post_webhook(client, event, payload, secret=SECRET):
    """Send a webhook signed the way GitHub signs it."""
    body = json.dumps(payload).encode()
    signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post(
        "/webhook",
        content=body,
        headers={
            "X-GitHub-Event": event,
            "X-Hub-Signature-256": signature,
            "Content-Type": "application/json",
        },
    )


def test_rejects_bad_signature():
    response = post_webhook(make_client(), "ping", {"zen": "hi"}, secret="wrong")
    assert response.status_code == 401


def test_answers_ping():
    response = post_webhook(make_client(), "ping", {"zen": "hi"})
    assert response.status_code == 200
    assert response.json() == {"status": "pong"}


def test_accepts_opened_pull_request():
    payload = {"action": "opened", "pull_request": {"number": 7, "title": "Add loader"}}
    response = post_webhook(make_client(), "pull_request", payload)
    assert response.json() == {"status": "accepted", "pull_request": 7}


def test_ignores_closed_pull_request():
    payload = {"action": "closed", "pull_request": {"number": 7, "title": "Add loader"}}
    response = post_webhook(make_client(), "pull_request", payload)
    assert response.json() == {"status": "ignored"}