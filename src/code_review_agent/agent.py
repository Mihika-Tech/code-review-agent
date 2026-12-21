import json
from pathlib import Path

from openai import OpenAI
from pydantic import ValidationError

from code_review_agent.models import ReviewResult, Submission
from code_review_agent.tools import TOOL_DEFINITIONS, run_tool

MAX_ROUNDS = 8
MAX_TOTAL_TOKENS = 100_000

SYSTEM_PROMPT = """You are a senior software engineer reviewing a pull request.

Find real bugs: security issues, race conditions, slow database queries,
missing error handling, and logic errors. Do not report style issues.

The diff only shows the changed lines. Use read_file and grep_repo to look
at the surrounding code before deciding something is a bug.

When you are confident, call submit_findings exactly once. If there are no
real bugs, submit an empty list."""


def count_tokens(response) -> int:
    """Total tokens one LLM call used, or 0 if the provider didn't report it."""
    usage = getattr(response, "usage", None)
    return usage.total_tokens if usage else 0


def review(client: OpenAI, model: str, repo_root: Path, diff: str) -> ReviewResult:
    """Run the ReAct loop on a diff and return the result."""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Review this diff:\n\n{diff}"},
    ]
    rounds_used = 0
    tokens_used = 0

    for round_number in range(1, MAX_ROUNDS + 1):
        if tokens_used >= MAX_TOTAL_TOKENS:
            break

        response = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=TOOL_DEFINITIONS,
        )
        rounds_used = round_number
        tokens_used += count_tokens(response)
        message = response.choices[0].message
        messages.append(message.model_dump(exclude_none=True))

        if not message.tool_calls:
            print(f"Round {round_number}: (no tool call) {message.content}")
            messages.append(
                {
                    "role": "user",
                    "content": "Please continue using the tools. When you are done, "
                    "call submit_findings with your findings.",
                }
            )
            continue

        for call in message.tool_calls:
            name = call.function.name

            try:
                arguments = json.loads(call.function.arguments)
            except json.JSONDecodeError:
                arguments = None

            print(f"Round {round_number}: {name} {arguments}")

            if arguments is None:
                result = "Error: your tool arguments were not valid JSON. Try again."
            elif name == "submit_findings":
                try:
                    submission = Submission.model_validate(arguments)
                    return ReviewResult(
                        findings=submission.findings,
                        status="completed",
                        rounds_used=rounds_used,
                        tokens_used=tokens_used,
                    )
                except ValidationError as error:
                    result = (
                        "Your findings were invalid. Fix these problems and call "
                        f"submit_findings again:\n{error}"
                    )
            else:
                result = run_tool(repo_root, name, arguments)

            messages.append(
                {"role": "tool", "tool_call_id": call.id, "content": result}
            )

    # Out of rounds or out of token budget: ask for a final answer once.
    reason = "token budget" if tokens_used >= MAX_TOTAL_TOKENS else "rounds"
    print(f"Out of {reason}. Asking for a final answer.")
    messages.append(
        {
            "role": "user",
            "content": f"You have run out of {reason}. Call submit_findings now "
            "with the bugs you have found so far.",
        }
    )
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        tools=TOOL_DEFINITIONS,
    )
    rounds_used += 1
    tokens_used += count_tokens(response)
    message = response.choices[0].message

    for call in message.tool_calls or []:
        if call.function.name != "submit_findings":
            continue
        try:
            submission = Submission.model_validate_json(call.function.arguments)
        except ValidationError:
            break
        return ReviewResult(
            findings=submission.findings,
            status="forced",
            rounds_used=rounds_used,
            tokens_used=tokens_used,
        )

    return ReviewResult(
        findings=[], status="incomplete", rounds_used=rounds_used, tokens_used=tokens_used
    )