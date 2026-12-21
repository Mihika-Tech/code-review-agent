from typing import Literal
from pydantic import BaseModel, Field

class Finding(BaseModel):
    """One bug the agent found in the pull request."""

    file: str
    line: int = Field(ge=1)
    severity: Literal["high", "medium", "low"]
    category: Literal[
        "security", "concurrency", "performance", "error_handling", "correctness"
    ]
    message: str

class Submission(BaseModel):
    """Everything the agent sends when it calls submit_findings."""

    findings: list[Finding]

class ReviewResult(BaseModel):
    """The outcome of one review."""

    findings: list[Finding]
    status: Literal["completed", "forced", "incomplete"]
    rounds_used: int
    tokens_used: int = 0