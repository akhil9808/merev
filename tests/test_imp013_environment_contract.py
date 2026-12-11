from __future__ import annotations

import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

ENV_FILE = ROOT / ".env"
ENV_EXAMPLE = ROOT / ".env.example"
GITIGNORE = ROOT / ".gitignore"
SETTINGS = ROOT / "config" / "settings.py"


def _parse_environment_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}

    if not path.exists():
        return values

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()

        if not line or line.startswith("#") or "=" not in line:
            continue

        name, value = line.split("=", 1)
        values[name.strip()] = value.strip()

    return values


def _git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def test_environment_example_exists():
    assert ENV_EXAMPLE.is_file()


def test_environment_example_documents_canonical_variables():
    example = _parse_environment_file(ENV_EXAMPLE)

    assert set(example) == {
        "GITHUB_TOKEN",
        "NEXORA_DATA_DIR",
    }


def test_environment_example_contains_no_real_github_secret():
    real_environment = _parse_environment_file(ENV_FILE)
    example_text = ENV_EXAMPLE.read_text(encoding="utf-8")

    real_token = real_environment.get("GITHUB_TOKEN", "")

    if real_token:
        assert real_token not in example_text


def test_github_token_example_is_empty():
    example = _parse_environment_file(ENV_EXAMPLE)

    assert example["GITHUB_TOKEN"] == ""


def test_data_directory_example_matches_canonical_default():
    example = _parse_environment_file(ENV_EXAMPLE)

    assert example["NEXORA_DATA_DIR"] == "data"


def test_real_environment_file_is_git_ignored():
    result = subprocess.run(
        ["git", "check-ignore", ".env"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0


def test_environment_example_is_not_git_ignored():
    result = subprocess.run(
        ["git", "check-ignore", ".env.example"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )

    assert result.returncode != 0


def test_real_environment_file_is_not_tracked():
    tracked = _git("ls-files", "--", ".env")

    assert tracked == ""


def test_canonical_settings_owns_environment_reads():
    source = SETTINGS.read_text(encoding="utf-8")

    assert "GITHUB_TOKEN" in source
    assert "NEXORA_DATA_DIR" in source
    assert "os.getenv" in source


def test_environment_example_contains_no_secret_like_assignment():
    example = _parse_environment_file(ENV_EXAMPLE)

    sensitive_names = {
        name
        for name in example
        if any(
            marker in name.upper()
            for marker in (
                "TOKEN",
                "SECRET",
                "PASSWORD",
                "API_KEY",
                "PRIVATE_KEY",
            )
        )
    }

    for name in sensitive_names:
        assert example[name] == ""


def test_environment_example_is_utf8_without_bom():
    raw = ENV_EXAMPLE.read_bytes()

    assert not raw.startswith(b"\xef\xbb\xbf")

    raw.decode("utf-8")


def test_gitignore_explicitly_allows_environment_example():
    lines = {
        line.strip()
        for line in GITIGNORE.read_text(
            encoding="utf-8"
        ).splitlines()
    }

    assert ".env" in lines
    assert "!.env.example" in lines