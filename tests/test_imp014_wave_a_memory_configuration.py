"""IMP-014 Step 2F8B acceptance tests.

Validates Wave A memory configuration migration.
"""

from __future__ import annotations

import ast
from pathlib import Path

import yaml

from config.schemas import MemoryConfig


ROOT = Path(__file__).resolve().parents[1]

SCHEMA_PATH = ROOT / "config" / "schemas.py"
DEFAULTS_PATH = ROOT / "config" / "profiles" / "defaults.yaml"
INDEXER_PATH = ROOT / "core" / "memory" / "memory_indexer.py"
RELATIONSHIP_PATH = ROOT / "core" / "memory" / "relationship_engine.py"
VECTOR_PATH = ROOT / "core" / "memory" / "vector_store.py"


EXPECTED_DEFAULTS = {
    "min_ocr_text_len": 30,
    "relationship_similarity_threshold": 0.75,
    "relationship_temporal_window_days": 7,
    "relationship_entity_overlap_threshold": 0.5,
    "chroma_fetch_limit": 100,
}


EXPECTED_CONSTANTS = {
    INDEXER_PATH: {
        "_MIN_OCR_TEXT_LEN":
            "get_config().memory.min_ocr_text_len",
    },
    RELATIONSHIP_PATH: {
        "SIMILARITY_THRESHOLD":
            "get_config().memory.relationship_similarity_threshold",
        "TEMPORAL_WINDOW_DAYS":
            "get_config().memory.relationship_temporal_window_days",
        "ENTITY_OVERLAP_THRESHOLD":
            "get_config().memory.relationship_entity_overlap_threshold",
    },
    VECTOR_PATH: {
        "_CHROMA_FETCH_LIMIT":
            "get_config().memory.chroma_fetch_limit",
    },
}


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _module_assignments(path: Path) -> dict[str, str]:
    source = _read(path)
    tree = ast.parse(source, filename=str(path))

    assignments: dict[str, str] = {}

    for node in tree.body:

        names: list[str] = []

        if isinstance(node, ast.Assign):

            for target in node.targets:

                if isinstance(target, ast.Name):
                    names.append(target.id)

        elif isinstance(node, ast.AnnAssign):

            if isinstance(node.target, ast.Name):
                names.append(node.target.id)

        else:
            continue

        value = getattr(node, "value", None)

        if value is None:
            continue

        expression = ast.get_source_segment(
            source,
            value,
        )

        if expression is None:
            expression = ast.unparse(value)

        for name in names:
            assignments[name] = expression.strip()

    return assignments


def _imports_get_config(path: Path) -> bool:
    tree = ast.parse(
        _read(path),
        filename=str(path),
    )

    for node in tree.body:

        if not isinstance(node, ast.ImportFrom):
            continue

        if node.module not in {
            "config",
            "config.gateway",
            "config.settings",
        }:
            continue

        if any(
            alias.name == "get_config"
            for alias in node.names
        ):
            return True

    return False


def test_memory_config_exposes_wave_a_fields() -> None:
    config = MemoryConfig()

    for field, expected in EXPECTED_DEFAULTS.items():
        assert hasattr(config, field)
        assert getattr(config, field) == expected


def test_wave_a_schema_defaults_preserve_behavior() -> None:
    config = MemoryConfig()

    assert config.min_ocr_text_len == 30
    assert config.relationship_similarity_threshold == 0.75
    assert config.relationship_temporal_window_days == 7
    assert config.relationship_entity_overlap_threshold == 0.5
    assert config.chroma_fetch_limit == 100


def test_default_profile_contains_wave_a_values() -> None:
    profile = yaml.safe_load(
        _read(DEFAULTS_PATH)
    )

    memory = profile["memory"]

    for field, expected in EXPECTED_DEFAULTS.items():
        assert memory[field] == expected


def test_default_profile_threshold_ranges_are_valid() -> None:
    profile = yaml.safe_load(
        _read(DEFAULTS_PATH)
    )

    memory = profile["memory"]

    assert 0.0 <= memory[
        "relationship_similarity_threshold"
    ] <= 1.0

    assert 0.0 <= memory[
        "relationship_entity_overlap_threshold"
    ] <= 1.0

    assert memory[
        "relationship_temporal_window_days"
    ] > 0

    assert memory[
        "min_ocr_text_len"
    ] > 0

    assert memory[
        "chroma_fetch_limit"
    ] > 0


def test_memory_indexer_uses_canonical_config_gateway() -> None:
    assert _imports_get_config(INDEXER_PATH)

    assignments = _module_assignments(
        INDEXER_PATH
    )

    assert assignments[
        "_MIN_OCR_TEXT_LEN"
    ] == (
        "get_config().memory.min_ocr_text_len"
    )


def test_relationship_engine_uses_canonical_config_gateway() -> None:
    assert _imports_get_config(
        RELATIONSHIP_PATH
    )

    assignments = _module_assignments(
        RELATIONSHIP_PATH
    )

    assert assignments[
        "SIMILARITY_THRESHOLD"
    ] == (
        "get_config().memory."
        "relationship_similarity_threshold"
    )

    assert assignments[
        "TEMPORAL_WINDOW_DAYS"
    ] == (
        "get_config().memory."
        "relationship_temporal_window_days"
    )

    assert assignments[
        "ENTITY_OVERLAP_THRESHOLD"
    ] == (
        "get_config().memory."
        "relationship_entity_overlap_threshold"
    )


def test_vector_store_uses_canonical_config_gateway() -> None:
    assert _imports_get_config(
        VECTOR_PATH
    )

    assignments = _module_assignments(
        VECTOR_PATH
    )

    assert assignments[
        "_CHROMA_FETCH_LIMIT"
    ] == (
        "get_config().memory.chroma_fetch_limit"
    )


def test_public_module_constant_names_are_preserved() -> None:
    for path, expected in EXPECTED_CONSTANTS.items():

        assignments = _module_assignments(path)

        for constant in expected:
            assert constant in assignments


def test_no_wave_a_literal_assignments_remain() -> None:
    assignments = {
        path: _module_assignments(path)
        for path in EXPECTED_CONSTANTS
    }

    assert assignments[
        INDEXER_PATH
    ][
        "_MIN_OCR_TEXT_LEN"
    ] != "30"

    assert assignments[
        RELATIONSHIP_PATH
    ][
        "SIMILARITY_THRESHOLD"
    ] != "0.75"

    assert assignments[
        RELATIONSHIP_PATH
    ][
        "TEMPORAL_WINDOW_DAYS"
    ] != "7"

    assert assignments[
        RELATIONSHIP_PATH
    ][
        "ENTITY_OVERLAP_THRESHOLD"
    ] != "0.5"

    assert assignments[
        VECTOR_PATH
    ][
        "_CHROMA_FETCH_LIMIT"
    ] != "100"


def test_wave_a_files_parse_as_python() -> None:
    for path in (
        SCHEMA_PATH,
        INDEXER_PATH,
        RELATIONSHIP_PATH,
        VECTOR_PATH,
    ):
        ast.parse(
            _read(path),
            filename=str(path),
        )