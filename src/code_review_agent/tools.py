from pathlib import Path

MAX_FILE_CHARS = 20_000

def read_file(repo_root: Path, path: str) -> str:
    """Return the contents of a file inside the repository.

    Problems are returned as error text (not raised) so the LLM can read the message and try something else.
    """
    root = repo_root.resolve()
    target = (root / path).resolve()

    # Safety check 1: the real location must be inside the repo root
    if not target.is_relative_to(root):
        return f"Error: '{path}' is outside the repository."

    #Safety check 2: never let any agent read secret files.
    if target.name.startswith(".env"):
        return f"Error: '{path}' may contain secrets and cannot be read."

    if not target.is_file():
        return f"Error: '{path}' does not exist or is not a file."

    text = target.read_text(encoding="utf-8", errors="replace")
    if len(text) > MAX_FILE_CHARS:
        text = text[:MAX_FILE_CHARS] + "\n\n[File truncated: only the first 20,000 characters are shown.]"
    return text

SKIP_DIRS = {".git", ".venv", "__pycache__", "node_modules"}
MAX_GREP_MATCHES = 50

def grep_repo(repo_root: Path, pattern: str) -> str:
    """
    Search every text file in the repository for a piece of text.
    Returns matching lines formatted as 'path:line_number: line'.
    """

    if not pattern.strip():
        return "Error: search pattern cannot be empty."

    root = repo_root.resolve()
    matches: list[str] = []

    for file in sorted(root.rglob("*")):
        if not file.is_file():
            continue

        relative = file.relative_to(root)
        if any(part in SKIP_DIRS for part in relative.parts):
            continue
        if not file.resolve().is_relative_to(root):
            continue  # symlink pointing outside the repo
        if file.name.startswith(".env"):
            continue

        try:
            lines = file.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue

        for line_number, line in enumerate(lines, start=1):
            if pattern in line:
                matches.append(f"{relative.as_posix()}:{line_number}: {line.strip()}")
                if len(matches) >= MAX_GREP_MATCHES:
                    matches.append(f"[Stopped after {MAX_GREP_MATCHES} matches. Try a more specific search.]")
                    return "\n".join(matches)

    if not matches:
        return f"No matches found for '{pattern}'."
    return "\n".join(matches)

def run_tool(repo_root: Path, name: str, arguments: dict) -> str:
    """Run the tool the LLM asked for and return the result as text.

    submit_findings is NOT handled here: it ends the review,
    so the agent loop handles it directly.
    """
    if name == "read_file":
        return read_file(repo_root, arguments.get("path", ""))
    if name == "grep_repo":
        return grep_repo(repo_root, arguments.get("pattern", ""))
    return f"Error: unknown tool '{name}'."

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": (
                "Read the full contents of one file in the repository. "
                "Use this when you know which file you need, for example to see "
                "how a function used in the diff is defined."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "File path relative to the repository root, e.g. 'src/app/views.py'.",
                    },
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "grep_repo",
            "description": (
                "Search every file in the repository for an exact piece of text "
                "(case-sensitive). Returns matching lines as 'path:line: text'. "
                "Use this to find where something is defined or used when you "
                "don't know which file it is in."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {
                        "type": "string",
                        "description": "The exact text to search for, e.g. 'def calculate_discount'.",
                    },
                },
                "required": ["pattern"],
            },
        },
    },
        {
        "type": "function",
        "function": {
            "name": "submit_findings",
            "description": (
                "Submit your final list of bugs and end the review. Call this exactly "
                "once, when you are confident. Only report real bugs (security, "
                "concurrency, performance, error handling, correctness), never style "
                "issues. If you found no bugs, submit an empty list."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "findings": {
                        "type": "array",
                        "description": "The bugs found. Use an empty list if there are none.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "file": {"type": "string"},
                                "line": {"type": "integer", "minimum": 1},
                                "severity": {
                                    "type": "string",
                                    "enum": ["high", "medium", "low"],
                                },
                                "category": {
                                    "type": "string",
                                    "enum": [
                                        "security",
                                        "concurrency",
                                        "performance",
                                        "error_handling",
                                        "correctness",
                                    ],
                                },
                                "message": {
                                    "type": "string",
                                    "description": "What the bug is and why it matters.",
                                },
                            },
                            "required": ["file", "line", "severity", "category", "message"],
                        },
                    },
                },
                "required": ["findings"],
            },
        },
    },
]