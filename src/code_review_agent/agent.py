import json
from pathlib import Path
from openai import OpenAI
from pydantic import ValidationError

from code_review_agent.models import Finding, Submission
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

        for call in message.tool_calls or []:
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
                    return Submission.model_validate(arguments).findings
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

    return []