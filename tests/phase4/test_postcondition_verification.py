from pathlib import Path

from core.verification.postcondition_verifier import (
    PostconditionVerifier,
)


ROOT = Path(
    r"D:\Projects\Nexora"
)


def test_exact_create_matches_real_file():
    verifier = PostconditionVerifier()

    filename = "fix08_real_match.txt"
    path = ROOT / filename
    expected = "Nexora postcondition proof."

    path.write_text(
        expected,
        encoding="utf-8",
    )

    result = verifier.verify(
        (
            f"Create file {filename} "
            f"with exact content: {expected}"
        ),
        output="File created successfully.",
    )

    assert result.verified is True
    assert result.kind == "file_write"
    assert result.evidence["content_match"] is True
    assert result.evidence["byte_match"] is True


def test_wrong_content_rejected():
    verifier = PostconditionVerifier()

    filename = "fix08_wrong_content.txt"
    path = ROOT / filename

    path.write_text(
        "Nexora postcondition proof..",
        encoding="utf-8",
    )

    result = verifier.verify(
        (
            f"Create file {filename} "
            "with exact content: "
            "Nexora postcondition proof."
        ),
        output="File created and verified.",
    )

    assert result.verified is False
    assert result.evidence["content_match"] is False


def test_missing_file_rejected():
    verifier = PostconditionVerifier()

    filename = "fix08_missing.txt"
    path = ROOT / filename

    if path.exists():
        path.unlink()

    result = verifier.verify(
        (
            f"Create file {filename} "
            "with exact content: Hello."
        ),
        output="File created.",
    )

    assert result.verified is False
    assert result.evidence["exists"] is False


def test_read_matches_actual_content():
    verifier = PostconditionVerifier()

    filename = "fix08_read.txt"
    path = ROOT / filename
    content = "Hello from Nexora"

    path.write_text(
        content,
        encoding="utf-8",
    )

    output = (
        f"File read: {path}\n"
        "--- CONTENT START ---\n"
        f"{content}\n"
        "--- CONTENT END ---"
    )

    result = verifier.verify(
        f"Read file {filename}",
        output=output,
    )

    assert result.verified is True


def test_read_wrong_content_rejected():
    verifier = PostconditionVerifier()

    filename = "fix08_read_wrong.txt"
    path = ROOT / filename
    content = "Actual content"

    path.write_text(
        content,
        encoding="utf-8",
    )

    output = (
        "--- CONTENT START ---\n"
        "Wrong content\n"
        "--- CONTENT END ---"
    )

    result = verifier.verify(
        f"Read file {filename}",
        output=output,
    )

    assert result.verified is False


def test_exact_double_period_is_valid_when_requested():
    verifier = PostconditionVerifier()

    filename = "fix08_double.txt"
    path = ROOT / filename
    expected = "Intentional double period.."

    path.write_text(
        expected,
        encoding="utf-8",
    )

    result = verifier.verify(
        (
            f"Create file {filename} "
            f"with exact content: {expected}"
        ),
        output="File created.",
    )

    assert result.verified is True


def test_non_filesystem_step_remains_valid():
    verifier = PostconditionVerifier()

    result = verifier.verify(
        "Explain what Nexora is.",
        output="Nexora is an AI OS.",
    )

    assert result.verified is True
    assert result.kind == "not_applicable"
