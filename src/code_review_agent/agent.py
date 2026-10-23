import json
from pathlib import Path
from openai import OpenAI

from code_review_agent.models import Finding
from code_review_agent.tools import TOOL_DEFINITIONS, run_tool

MAX_ROUNDS = 8

SYSTEM_PROMPT = """You are a senior software engineer reviewing a pull request. 

Find real bugs: security issues, race conditions, slow database queries, missing error handling, and logic errors. Do not report style issues.

The diff only shows the changed lines. Use read_file and grep_repo to look at the surrounding code before deciding something is a bug.

When you are confident, call submit_findings exactly once. If there are no real bugs, submit an empty list."""

def review(client: OpenAI, model: str, repo_root: Path, diff: str) -> list[Finding]:
    """Run the ReAct loop on a diff and return the bugs found."""

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Review this diff:\n\n{diff}"},
    ]

    for round_number in range(1, MAX_ROUNDS + 1):
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=TOOL_DEFINITIONS,
        )
        message = response.choices[0].message
        messages.append(message.model_dump(exclude_none=True))

        for call in message.tool_calls or []:
            arguments = json.loads(call.function.arguments)
            print(f"Round {round_number}: {call.function.name} {arguments}")

            if call.function.name == "submit_findings":
                return [Finding.model_validate(raw) for raw in arguments["findings"]]

            result = run_tool(repo_root, call.function.name, arguments)
            messages.append(
                {"role": "tool", "tool_call_id": call.id, "content": result}
            )

    return []