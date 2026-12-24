from fastapi import FastAPI, HTTPException, Request

from code_review_agent.config import Settings
from code_review_agent.webhooks import verify_signature

REVIEW_ACTIONS = {"opened", "synchronize", "reopened"}


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the web server. Tests pass in their own settings."""
    settings = settings or Settings()
    if settings.github_webhook_secret is None:
        raise RuntimeError("GITHUB_WEBHOOK_SECRET must be set to run the server.")
    secret = settings.github_webhook_secret.get_secret_value()

    app = FastAPI(title="Code Review Agent")

    @app.get("/")
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/webhook")
    async def webhook(request: Request) -> dict:
        body = await request.body()
        signature = request.headers.get("X-Hub-Signature-256")
        if not verify_signature(secret, body, signature):
            raise HTTPException(status_code=401, detail="Invalid signature")

        event = request.headers.get("X-GitHub-Event")
        payload = await request.json()

        if event == "ping":
            return {"status": "pong"}

        if event == "pull_request" and payload.get("action") in REVIEW_ACTIONS:
            pr = payload["pull_request"]
            print(f"Would review PR #{pr['number']}: {pr['title']}")
            return {"status": "accepted", "pull_request": pr["number"]}

        return {"status": "ignored"}

    return app