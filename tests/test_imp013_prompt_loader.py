from __future__ import annotations

import ast
from pathlib import Path

import pytest

import prompts.loader as prompt_loader
from config import get_system_prompt_path
from prompts import PromptLoadError, clear_prompt_cache, load_system_prompt


ROOT = Path(__file__).resolve().parents[1]


def test_prompt_package_exports_canonical_public_api():
    import prompts

    assert prompts.__all__ == (
        "PromptLoadError",
        "clear_prompt_cache",
        "load_system_prompt",
    )


def test_system_prompt_is_loaded_from_canonical_config():
    clear_prompt_cache()

    expected = get_system_prompt_path().read_text(encoding="utf-8")
    actual = load_system_prompt()

    assert actual == expected
    assert actual.strip()


def test_system_prompt_loader_is_cached(monkeypatch, tmp_path):
    prompt_file = tmp_path / "system_prompt.txt"
    prompt_file.write_text("first version", encoding="utf-8")

    monkeypatch.setattr(
        prompt_loader,
        "get_system_prompt_path",
        lambda: prompt_file,
    )

    clear_prompt_cache()

    assert load_system_prompt() == "first version"

    prompt_file.write_text("second version", encoding="utf-8")

    assert load_system_prompt() == "first version"

    clear_prompt_cache()

    assert load_system_prompt() == "second version"


def test_missing_system_prompt_raises_prompt_load_error(
    monkeypatch,
    tmp_path,
):
    missing = tmp_path / "missing.txt"

    monkeypatch.setattr(
        prompt_loader,
        "get_system_prompt_path",
        lambda: missing,
    )

    clear_prompt_cache()

    with pytest.raises(PromptLoadError, match="does not exist"):
        load_system_prompt()

    clear_prompt_cache()


def test_empty_system_prompt_raises_prompt_load_error(
    monkeypatch,
    tmp_path,
):
    empty = tmp_path / "empty.txt"
    empty.write_text("   \n\t", encoding="utf-8")

    monkeypatch.setattr(
        prompt_loader,
        "get_system_prompt_path",
        lambda: empty,
    )

    clear_prompt_cache()

    with pytest.raises(PromptLoadError, match="is empty"):
        load_system_prompt()

    clear_prompt_cache()


def test_prompt_loader_uses_canonical_config_accessor():
    source = (ROOT / "prompts" / "loader.py").read_text(
        encoding="utf-8"
    )

    tree = ast.parse(source)

    imports = [
        node
        for node in tree.body
        if isinstance(node, ast.ImportFrom)
        and node.module == "config"
    ]

    assert imports

    imported_names = {
        alias.name
        for node in imports
        for alias in node.names
    }

    assert "get_system_prompt_path" in imported_names


def test_prompt_loader_contains_no_hard_coded_system_prompt_path():
    source = (ROOT / "prompts" / "loader.py").read_text(
        encoding="utf-8"
    )

    assert "prompts/system_prompt.txt" not in source
    assert "prompts\\system_prompt.txt" not in source


def test_existing_system_prompt_content_remains_nonempty():
    prompt_path = ROOT / "prompts" / "system_prompt.txt"

    assert prompt_path.is_file()

    content = prompt_path.read_text(encoding="utf-8")

    assert content.strip()


def test_llm_wrapper_uses_canonical_prompt_loader():
    source = (ROOT / "core" / "llm_wrapper.py").read_text(
        encoding="utf-8"
    )

    tree = ast.parse(source)

    imported = False

    for node in tree.body:
        if (
            isinstance(node, ast.ImportFrom)
            and node.module == "prompts"
        ):
            if any(
                alias.name == "load_system_prompt"
                for alias in node.names
            ):
                imported = True

    assert imported
    assert "load_system_prompt()" in source


def test_llm_wrapper_does_not_directly_open_system_prompt_file():
    source = (ROOT / "core" / "llm_wrapper.py").read_text(
        encoding="utf-8"
    )

    assert "system_prompt.txt" not in source
    assert "SYSTEM_PROMPT_PATH" not in source