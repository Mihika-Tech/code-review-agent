import json
from types import SimpleNamespace

from openai.types.chat import ChatCompletionMessage

from code_review_agent.agent import review

# ---------- Part 1: helpers that build fake LLM replies ----------


def tool_call(name, arguments, call_id="call_1"):
    """One tool order, in the same shape Gemini sends."""
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(arguments)},
    }


def reply(*tool_calls, content=None):
    """One full LLM reply: optional text plus any tool orders."""
    return ChatCompletionMessage.model_validate(
        {"role": "assistant", "content": content, "tool_calls": list(tool_calls) or None}
    )


# ---------- Part 2: the fake client ----------


class FakeClient:
    """Stands in for the real LLM client and returns scripted replies in order."""

    def __init__(self, replies, tokens_per_call=0):
        self.replies = list(replies)
        self.tokens_per_call = tokens_per_call
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
        message = self.replies.pop(0)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=message)],
            usage=SimpleNamespace(total_tokens=self.tokens_per_call),
        )


# ---------- Part 3: the tests ----------

VALID_FINDING = {
    "file": "app.py",
    "line": 1,
    "severity": "medium",
    "category": "error_handling",
    "message": "open() is never closed.",
}


def test_review_runs_a_tool_then_returns_findings(tmp_path):
    (tmp_path / "app.py").write_text("def load_config(path):\n    return open(path).read()\n")
    client = FakeClient(
        [
            reply(tool_call("grep_repo", {"pattern": "def load_config"})),
            reply(tool_call("submit_findings", {"findings": [VALID_FINDING]})),
        ]
    )

    result = review(client, "fake-model", tmp_path, "some diff")

    assert result.status == "completed"
    assert result.rounds_used == 2
    assert len(result.findings) == 1

    # In round 2, the last message sent to the LLM was the grep result.
    last_message = client.calls[1]["messages"][-1]
    assert last_message["role"] == "tool"
    assert "app.py:1" in last_message["content"]


def test_review_sends_validation_errors_back(tmp_path):
    bad_finding = {**VALID_FINDING, "line": 0}
    client = FakeClient(
        [
            reply(tool_call("submit_findings", {"findings": [bad_finding]})),
            reply(tool_call("submit_findings", {"findings": [VALID_FINDING]})),
        ]
    )

    result = review(client, "fake-model", tmp_path, "some diff")

    assert result.status == "completed"
    assert result.rounds_used == 2

    # In round 2, the LLM was shown pydantic's error about the bad line number.
    error_message = client.calls[1]["messages"][-1]["content"]
    assert "findings.0.line" in error_message

def test_review_nudges_when_no_tool_is_called(tmp_path):
    (tmp_path / "app.py").write_text("def load_config(path):\n    return open(path).read()\n")
    client = FakeClient(
        [
            reply(content="I think there is a bug on line 1."),
            reply(tool_call("submit_findings", {"findings": [VALID_FINDING]})),
        ]
    )

    result = review(client, "fake-model", tmp_path, "some diff")

    reminder = client.calls[1]["messages"][-1]
    assert reminder["role"] == "user"
    assert "submit_findings" in reminder["content"]
    assert result.status == "completed"
    assert result.rounds_used == 2

def test_review_forces_final_answer_when_out_of_rounds(tmp_path):
    (tmp_path / "app.py").write_text("def load_config(path):\n    return open(path).read()\n")
    client = FakeClient(
        [reply(tool_call("grep_repo", {"pattern": "x"}))] * 8
        + [reply(tool_call("submit_findings", {"findings": [VALID_FINDING]}))]
    )

    result = review(client, "fake-model", tmp_path, "some diff")

    assert result.status == "forced"
    assert result.rounds_used == 9
    last_message = client.calls[8]["messages"][-1]
    assert "run out of rounds" in last_message["content"]

def test_review_stops_when_token_budget_runs_out(tmp_path):
    client = FakeClient(
        [
            reply(tool_call("grep_repo", {"pattern": "first"})),
            reply(tool_call("grep_repo", {"pattern": "second"})),
            reply(tool_call("submit_findings", {"findings": [VALID_FINDING]})),
        ],
        tokens_per_call=60_000,
    )

    result = review(client, "fake-model", tmp_path, "some diff")

    assert result.status == "forced"
    assert result.rounds_used == 3
    assert result.tokens_used == 180_000
    final_call = client.calls[2]
    last_message = final_call["messages"][-1]
    assert "token budget" in last_message["content"]
