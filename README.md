# AI Code Review Agent

An LLM code reviewer that looks past the diff. Before it flags a bug, it opens the files around the change and searches the repo for how the code is used, then returns structured findings: file, line, severity, category and a message.

> **Status:** works as a command-line tool. Next: a GitHub App that comments on pull requests, and a labelled eval set to measure precision and recall.

![Example run](docs/demo.png)

## Why

Most AI review comments are about style, because the model only sees the lines that changed. The bugs that hurt usually depend on code the diff doesn't show: a function that can return `None`, a resource that's never closed, a lock taken somewhere else. This agent is allowed to go and look before it says anything.

## How it works

The agent runs a **ReAct loop**. In each round the model can call one or more tools, see the result and decide what to do next:

| Tool | What it does |
|---|---|
| `read_file(path)` | Read a file in the repo, to see how something in the diff is defined |
| `grep_repo(text)` | Find every line in the repo containing some text, to see where it's used |
| `submit_findings(findings)` | Hand in the review. This ends the loop |

```
diff ──► model ──► tool call? ──yes──► run tool ──► result back to model ──┐
           ▲                                                               │
           └───────────────────────────────────────────────────────────────┘
                     │ submit_findings
                     ▼
          validate with Pydantic ──ok──► ReviewResult (JSON)
                     │ invalid
                     └──► send the exact errors back, model tries again
```

**Every finding must match a schema** (`models.py`):

```python
class Finding(BaseModel):
    file: str
    line: int = Field(ge=1)
    severity: Literal["high", "medium", "low"]
    category: Literal["security", "concurrency", "performance", "error_handling", "correctness"]
    message: str
```

### Design decisions

- **Reviews end with a tool call, not free text.** A strict schema means the answer is structured or it's rejected, so there's no fragile parsing of prose.
- **Errors go back to the model instead of crashing.** Malformed JSON or a finding that fails validation (say, `line: 0`) is returned as the tool result with the exact field errors, and the model fixes it on the next turn. Tool problems such as a missing file come back as text for the same reason.
- - **Hard limits on rounds and tokens.** The loop stops after **8 rounds** or once the review has used **100,000 tokens**, whichever comes first. The token budget matters because every round re-sends the growing history, so a few large files can get expensive well before the round limit. Either way, the model gets one last "submit what you have" request. Every result records its `status` (`completed`, `forced` or `incomplete`), `rounds_used` and `tokens_used`.
- **Sandboxed tools.** Paths are resolved and must stay inside the repo root, which blocks `../` and symlinks that point outside. `.env` files are never read. Files are cut off at 20,000 characters, searches stop at 50 matches, and `.git`, `.venv`, `node_modules` and `__pycache__` are skipped.
- **One client for any provider.** The agent uses the OpenAI-compatible chat API, so the provider and model are settings in `.env`, not code. It defaults to Gemini's OpenAI-compatible endpoint.
- **Tests without a real model.** The agent takes the LLM client as a parameter, so tests pass in a fake client that replays scripted responses: fast, free and the same every run.

## Run it

Needs Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Mihika-Tech/code-review-agent.git
cd code-review-agent
uv sync
cp .env.example .env      # then put your API key in .env
```

> **Windows:** use `Copy-Item .env.example .env` in PowerShell. If Smart App Control blocks uv's Python or launcher (os error 4551), install Python from python.org, rebuild with `uv venv --python 3.11 --python-preference only-system`, and run with `uv run python -m code_review_agent ...` and `uv run python -m pytest`.

`.env`:
```
LLM_API_KEY=your-key-here
LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
LLM_MODEL=gemini-3.5-flash
```

Review the included example, a new file that opens a file and never closes it:

```bash
uv run code-review-agent fixtures/loader_leak.diff --repo fixtures/sample_repo
```

The agent prints each round's tool call, then the result as JSON:

```
Round 1: grep_repo {'pattern': 'load_config'}
Round 2: read_file {'path': 'app/main.py'}
Round 3: grep_repo {'pattern': 'def '}
Round 4: submit_findings {...}
{
  "findings": [ ... ],
  "status": "completed",
  "rounds_used": 4,
  "tokens_used": 4666
}

(The exact rounds and wording depend on the model.)

Review your own change:

```bash
git diff --output=my_change.diff
uv run code-review-agent my_change.diff --repo .
```

## Tests

```bash
uv run pytest
```

10 tests: 5 for the tools (reading files, blocking paths outside the repo, blocking `.env`, searching, skipping `.env` in search) and 5 for the agent loop, one per way a review can end: findings after a tool call, validation errors sent back and fixed, a nudge when the model replies without a tool, a forced answer after the round limit, and a forced answer when the token budget runs out. They run in about a second and never call a real model.

## Project layout

```
src/code_review_agent/
  agent.py    the ReAct loop, round limit and system prompt
  tools.py    read_file and grep_repo, with the sandbox rules
  models.py   Finding, Submission and ReviewResult (Pydantic)
  llm.py      builds the OpenAI-compatible client
  config.py   settings loaded from .env
  cli.py      the command-line entry point
tests/        pytest tests with a fake LLM client
fixtures/     an example diff and the small repo it belongs to
```

## Limitations and next steps

- `grep_repo` matches exact text only (no regex).
- Not measured yet. Next is a labelled set of real diffs with known bugs, scored by precision and recall per category.
- Then a GitHub App that runs on each pull request and posts the findings as inline comments.