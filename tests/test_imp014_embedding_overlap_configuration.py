"""IMP-014 Step 2F8A acceptance tests.

Validates migration of embedding chunk overlap configuration
behind the canonical ConfigurationSystem gateway.
"""

from __future__ import annotations

import ast
from pathlib import Path

import yaml

from config.schemas import MemoryConfig


ROOT = Path(__file__).resolve().parents[1]

SCHEMA_FILE = ROOT / "config" / "schemas.py"

DEFAULT_PROFILE = (
    ROOT
    / "config"
    / "profiles"
    / "defaults.yaml"
)

EMBEDDING_ENGINE = (
    ROOT
    / "core"
    / "memory"
    / "embedding_engine.py"
)


def _source(path: Path) -> str:
    return path.read_text(
        encoding="utf-8-sig"
    )


def _module_assignment(
    path: Path,
    name: str,
) -> ast.Assign:

    tree = ast.parse(
        _source(path),
        filename=str(path),
    )

    matches: list[ast.Assign] = []

    for node in tree.body:

        if not isinstance(
            node,
            ast.Assign,
        ):
            continue

        for target in node.targets:

            if (
                isinstance(
                    target,
                    ast.Name,
                )
                and target.id == name
            ):

                matches.append(
                    node
                )

    assert len(matches) == 1

    return matches[0]


def test_memory_config_exposes_chunk_overlap_chars():
    config = MemoryConfig()

    assert (
        config.chunk_overlap_chars
        == 100
    )


def test_chunk_overlap_default_is_positive():
    config = MemoryConfig()

    assert (
        config.chunk_overlap_chars
        > 0
    )


def test_default_profile_contains_chunk_overlap_chars():
    data = yaml.safe_load(
        _source(
            DEFAULT_PROFILE
        )
    )

    assert (
        data["memory"]
        ["chunk_overlap_chars"]
        == 100
    )


def test_chunk_overlap_does_not_exceed_chunk_size():
    data = yaml.safe_load(
        _source(
            DEFAULT_PROFILE
        )
    )

    memory = data["memory"]

    assert (
        memory["chunk_overlap_chars"]
        < memory["chunk_size_chars"]
    )


def test_embedding_engine_preserves_public_constant():
    node = _module_assignment(
        EMBEDDING_ENGINE,
        "CHUNK_OVERLAP_CHARS",
    )

    assert isinstance(
        node.targets[0],
        ast.Name,
    )

    assert (
        node.targets[0].id
        == "CHUNK_OVERLAP_CHARS"
    )


def test_embedding_engine_uses_canonical_config_gateway():
    source = _source(
        EMBEDDING_ENGINE
    )

    assert "get_config" in source
    assert "chunk_overlap_chars" in source


def test_embedding_engine_has_no_literal_overlap_assignment():
    node = _module_assignment(
        EMBEDDING_ENGINE,
        "CHUNK_OVERLAP_CHARS",
    )

    assert not isinstance(
        node.value,
        ast.Constant,
    )


def test_schema_contains_single_overlap_field():
    source = _source(
        SCHEMA_FILE
    )

    assert (
        source.count(
            "chunk_overlap_chars"
        )
        == 1
    )


def test_default_profile_contains_single_overlap_entry():
    source = _source(
        DEFAULT_PROFILE
    )

    assert (
        source.count(
            "chunk_overlap_chars:"
        )
        == 1
    )


def test_embedding_engine_compiles():
    source = _source(
        EMBEDDING_ENGINE
    )

    compile(
        source,
        str(
            EMBEDDING_ENGINE
        ),
        "exec",
    )