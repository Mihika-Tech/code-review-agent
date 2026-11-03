from code_review_agent.tools import grep_repo, read_file


def test_read_file_returns_contents(tmp_path):
    (tmp_path / "hello.py").write_text("print('hi')\n")

    assert read_file(tmp_path, "hello.py") == "print('hi')\n"


def test_read_file_blocks_path_outside_repo(tmp_path):
    result = read_file(tmp_path, "../secret.txt")

    assert result.startswith("Error")
    assert "outside" in result


def test_read_file_blocks_env_file(tmp_path):
    (tmp_path / ".env").write_text("LLM_API_KEY=abc123")

    result = read_file(tmp_path, ".env")

    assert "abc123" not in result


def test_grep_repo_finds_matching_line(tmp_path):
    (tmp_path / "app.py").write_text("x = 1\ndef load_config():\n    pass\n")

    assert grep_repo(tmp_path, "def load_config") == "app.py:2: def load_config():"


def test_grep_repo_skips_env_files(tmp_path):
    (tmp_path / ".env").write_text("LLM_API_KEY=abc123")
    (tmp_path / "app.py").write_text("x = 1\n")

    assert "abc123" not in grep_repo(tmp_path, "LLM_API_KEY")