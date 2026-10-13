from pathlib import Path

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

    return target.read_text(encoding="utf-8", errors="replace")