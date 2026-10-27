import argparse
from pathlib import Path

from code_review_agent.agent import review
from code_review_agent.config import Settings
from code_review_agent.llm import make_client


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="code-review-agent",
        description="Review a diff for real bugs using an LLM agent.",
    )
    parser.add_argument(
        "diff_file",
        type=Path,
        help="Path to a file containing the diff to review.",
    )
    parser.add_argument(
        "--repo",
        type=Path,
        default=Path("."),
        help="Repository folder the agent may read (default: current folder).",
    )
    args = parser.parse_args()

    if not args.diff_file.is_file():
        parser.error(f"diff file not found: {args.diff_file}")

    diff = args.diff_file.read_text(encoding="utf-8")
    settings = Settings()
    client = make_client(settings)

    result = review(client, settings.llm_model, args.repo, diff)
    print(result.model_dump_json(indent=2))