"""IMP-014 Step 2F5 embedding configuration acceptance."""

from __future__ import annotations

import ast
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]

SCHEMA_PATH = ROOT / "config" / "schemas.py"

DEFAULTS_PATH = (
    ROOT
    / "config"
    / "profiles"
    / "defaults.yaml"
)

ENGINE_PATH = (
    ROOT
    / "core"
    / "memory"
    / "embedding_engine.py"
)


def _read(
    path: Path,
) -> str:

    return path.read_text(
        encoding="utf-8-sig",
    )


def _module_assignments(
    path: Path,
):
    source = _read(path)

    tree = ast.parse(
        source,
        filename=str(path),
    )

    assignments = {}

    for node in tree.body:

        name = None

        if isinstance(
            node,
            ast.Assign,
        ):

            if len(node.targets) == 1:

                target = node.targets[0]

                if isinstance(
                    target,
                    ast.Name,
                ):
                    name = target.id

        elif isinstance(
            node,
            ast.AnnAssign,
        ):

            if isinstance(
                node.target,
                ast.Name,
            ):
                name = node.target.id

        if name:

            assignments[name] = (
                ast.get_source_segment(
                    source,
                    node,
                )
            )

    return assignments


def test_memory_schema_contains_embedding_fields():

    source = _read(
        SCHEMA_PATH
    )

    assert (
        "text_embedding_model"
        in source
    )

    assert (
        "image_embedding_model"
        in source
    )

    assert (
        "chunk_size_chars"
        in source
    )


def test_memory_schema_defaults_preserve_behavior():

    from config.schemas import MemoryConfig

    config = MemoryConfig()

    assert (
        config.text_embedding_model
        == "all-MiniLM-L6-v2"
    )

    assert (
        config.image_embedding_model
        == "clip-ViT-B-32"
    )

    assert (
        config.chunk_size_chars
        == 1000
    )


def test_defaults_profile_contains_embedding_settings():

    profile = yaml.safe_load(
        _read(
            DEFAULTS_PATH
        )
    )

    memory = profile["memory"]

    assert (
        memory["text_embedding_model"]
        == "all-MiniLM-L6-v2"
    )

    assert (
        memory["image_embedding_model"]
        == "clip-ViT-B-32"
    )

    assert (
        memory["chunk_size_chars"]
        == 1000
    )


def test_text_model_uses_configuration_gateway():

    assignments = (
        _module_assignments(
            ENGINE_PATH
        )
    )

    definition = assignments[
        "TEXT_MODEL_NAME"
    ]

    assert "get_config" in definition

    assert (
        "memory.text_embedding_model"
        in definition
    )


def test_image_model_uses_configuration_gateway():

    assignments = (
        _module_assignments(
            ENGINE_PATH
        )
    )

    definition = assignments[
        "IMAGE_MODEL_NAME"
    ]

    assert "get_config" in definition

    assert (
        "memory.image_embedding_model"
        in definition
    )


def test_chunk_size_uses_configuration_gateway():

    assignments = (
        _module_assignments(
            ENGINE_PATH
        )
    )

    definition = assignments[
        "CHUNK_SIZE_CHARS"
    ]

    assert "get_config" in definition

    assert (
        "memory.chunk_size_chars"
        in definition
    )


def test_previous_constant_names_are_preserved():

    assignments = (
        _module_assignments(
            ENGINE_PATH
        )
    )

    assert (
        "TEXT_MODEL_NAME"
        in assignments
    )

    assert (
        "IMAGE_MODEL_NAME"
        in assignments
    )

    assert (
        "CHUNK_SIZE_CHARS"
        in assignments
    )


def test_embedding_engine_imports_configuration_gateway():

    source = _read(
        ENGINE_PATH
    )

    tree = ast.parse(
        source,
        filename=str(
            ENGINE_PATH
        ),
    )

    found = False

    for node in tree.body:

        if not isinstance(
            node,
            ast.ImportFrom,
        ):
            continue

        if node.module not in {
            "config",
            "config.gateway",
            "config.settings",
        }:
            continue

        if any(
            alias.name
            == "get_config"
            for alias in node.names
        ):
            found = True

    assert found


def test_configuration_package_has_no_core_import():

    config_dir = (
        ROOT
        / "config"
    )

    violations = []

    for path in config_dir.rglob(
        "*.py"
    ):

        tree = ast.parse(
            path.read_text(
                encoding="utf-8-sig",
            ),
            filename=str(path),
        )

        for node in ast.walk(
            tree
        ):

            if isinstance(
                node,
                ast.Import,
            ):

                for alias in node.names:

                    if (
                        alias.name
                        == "core"
                        or alias.name.startswith(
                            "core."
                        )
                    ):

                        violations.append(
                            (
                                str(path),
                                node.lineno,
                                alias.name,
                            )
                        )

            elif isinstance(
                node,
                ast.ImportFrom,
            ):

                module = (
                    node.module
                    or ""
                )

                if (
                    module == "core"
                    or module.startswith(
                        "core."
                    )
                ):

                    violations.append(
                        (
                            str(path),
                            node.lineno,
                            module,
                        )
                    )

    assert violations == []


def test_core_has_no_direct_os_getenv():

    violations = []

    for path in (
        ROOT
        / "core"
    ).rglob(
        "*.py"
    ):

        tree = ast.parse(
            path.read_text(
                encoding="utf-8-sig",
            ),
            filename=str(path),
        )

        for node in ast.walk(
            tree
        ):

            if not isinstance(
                node,
                ast.Call,
            ):
                continue

            func = node.func

            if (
                isinstance(
                    func,
                    ast.Attribute,
                )
                and isinstance(
                    func.value,
                    ast.Name,
                )
                and func.value.id
                == "os"
                and func.attr
                == "getenv"
            ):

                violations.append(
                    (
                        str(path),
                        node.lineno,
                    )
                )

    assert violations == []


def test_core_has_no_direct_os_environ_access():

    violations = []

    for path in (
        ROOT
        / "core"
    ).rglob(
        "*.py"
    ):

        tree = ast.parse(
            path.read_text(
                encoding="utf-8-sig",
            ),
            filename=str(path),
        )

        for node in ast.walk(
            tree
        ):

            if isinstance(
                node,
                ast.Attribute,
            ):

                if (
                    isinstance(
                        node.value,
                        ast.Name,
                    )
                    and node.value.id
                    == "os"
                    and node.attr
                    == "environ"
                ):

                    violations.append(
                        (
                            str(path),
                            node.lineno,
                        )
                    )

    assert violations == []