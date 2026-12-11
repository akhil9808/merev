"""
IMP-014 Step 2E runtime hot-reload integration acceptance.

This acceptance suite validates the runtime configuration reload
boundary established by IMP-014.

The ConfigurationSystem remains the canonical source of configuration.
The ConfigurationReloadController coordinates runtime reload requests
and notifies already-running consumers only after successful reload.

The tests intentionally avoid modifying production runtime consumers.
A long-lived probe represents an already-running task-loop consumer.
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path
from unittest.mock import Mock

import pytest

from config.reload_controller import ConfigurationReloadController


ROOT = Path(__file__).resolve().parents[1]


class RunningTaskLoopProbe:
    """
    Minimal long-lived runtime consumer used to validate hot reload.

    The probe represents an existing running consumer whose identity
    must remain unchanged while configuration reload notifications
    are delivered.
    """

    def __init__(self) -> None:
        self.running = True
        self.identity = id(self)
        self.notifications = []

    def on_configuration_reload(
        self,
        *args,
        **kwargs,
    ) -> None:

        self.notifications.append(
            {
                "args": args,
                "kwargs": kwargs,
            }
        )


def _build_controller(manager):
    """
    Build ConfigurationReloadController against the actual constructor.

    IMP-014 acceptance should not duplicate ConfigurationSystem logic.
    The manager dependency is injected into the reload controller.
    """

    signature = inspect.signature(
        ConfigurationReloadController
    )

    parameters = [
        parameter
        for parameter
        in signature.parameters.values()
        if parameter.name != "self"
        and parameter.kind
        not in {
            inspect.Parameter.VAR_POSITIONAL,
            inspect.Parameter.VAR_KEYWORD,
        }
    ]

    required_parameters = [
        parameter
        for parameter
        in parameters
        if parameter.default
        is inspect.Parameter.empty
    ]

    if len(required_parameters) == 0:

        controller = (
            ConfigurationReloadController()
        )

        possible_attributes = (
            "configuration_system",
            "config_system",
            "manager",
            "_configuration_system",
            "_config_system",
            "_manager",
        )

        for attribute in possible_attributes:

            if hasattr(
                controller,
                attribute,
            ):

                setattr(
                    controller,
                    attribute,
                    manager,
                )

                return controller

        return controller


    if len(required_parameters) == 1:

        parameter = required_parameters[0]

        try:

            return ConfigurationReloadController(
                **{
                    parameter.name: manager,
                }
            )

        except TypeError:

            return ConfigurationReloadController(
                manager
            )


    raise AssertionError(
        "Unsupported ConfigurationReloadController "
        f"constructor contract: {signature}"
    )


def _register_listener(
    controller,
    listener,
):
    """
    Register a running consumer using the canonical listener boundary.
    """

    return controller.add_reload_listener(
        listener
    )


def _request_reload(
    controller,
):
    """
    Trigger reload using the canonical runtime reload boundary.
    """

    return controller.request_reload()


def test_reload_controller_exposes_runtime_reload_boundary():

    assert hasattr(
        ConfigurationReloadController,
        "request_reload",
    )

    assert callable(
        getattr(
            ConfigurationReloadController,
            "request_reload",
        )
    )

    assert hasattr(
        ConfigurationReloadController,
        "add_reload_listener",
    )

    assert callable(
        getattr(
            ConfigurationReloadController,
            "add_reload_listener",
        )
    )


def test_running_consumer_remains_same_instance_during_reload():

    manager = Mock()

    manager.reload_configuration.return_value = True

    controller = _build_controller(
        manager
    )

    consumer = RunningTaskLoopProbe()

    original_identity = (
        consumer.identity
    )

    _register_listener(
        controller,
        consumer.on_configuration_reload,
    )

    _request_reload(
        controller
    )

    assert consumer.running is True

    assert (
        consumer.identity
        == original_identity
    )


def test_successful_reload_notifies_existing_runtime_consumer():

    manager = Mock()

    manager.reload_configuration.return_value = True

    controller = _build_controller(
        manager
    )

    consumer = RunningTaskLoopProbe()

    _register_listener(
        controller,
        consumer.on_configuration_reload,
    )

    _request_reload(
        controller
    )

    assert len(
        consumer.notifications
    ) == 1


def test_reload_delegates_to_configuration_system():

    manager = Mock()

    manager.reload_configuration.return_value = True

    controller = _build_controller(
        manager
    )

    consumer = RunningTaskLoopProbe()

    _register_listener(
        controller,
        consumer.on_configuration_reload,
    )

    _request_reload(
        controller
    )

    manager.reload_configuration.assert_called_once_with()


def test_failed_reload_does_not_notify_runtime_consumer():

    manager = Mock()

    manager.reload_configuration.side_effect = (
        RuntimeError(
            "reload failed"
        )
    )

    controller = _build_controller(
        manager
    )

    consumer = RunningTaskLoopProbe()

    _register_listener(
        controller,
        consumer.on_configuration_reload,
    )

    with pytest.raises(
        RuntimeError,
        match="reload failed",
    ):

        _request_reload(
            controller
        )

    assert (
        consumer.notifications
        == []
    )


def test_repeated_successful_reloads_reach_same_consumer():

    manager = Mock()

    manager.reload_configuration.return_value = True

    controller = _build_controller(
        manager
    )

    consumer = RunningTaskLoopProbe()

    original_identity = (
        consumer.identity
    )

    _register_listener(
        controller,
        consumer.on_configuration_reload,
    )

    _request_reload(
        controller
    )

    _request_reload(
        controller
    )

    assert (
        consumer.identity
        == original_identity
    )

    assert consumer.running is True

    assert len(
        consumer.notifications
    ) == 2

    assert (
        manager.reload_configuration.call_count
        == 2
    )


def test_multiple_running_consumers_receive_successful_reload():

    manager = Mock()

    manager.reload_configuration.return_value = True

    controller = _build_controller(
        manager
    )

    first_consumer = (
        RunningTaskLoopProbe()
    )

    second_consumer = (
        RunningTaskLoopProbe()
    )

    _register_listener(
        controller,
        first_consumer.on_configuration_reload,
    )

    _register_listener(
        controller,
        second_consumer.on_configuration_reload,
    )

    _request_reload(
        controller
    )

    assert len(
        first_consumer.notifications
    ) == 1

    assert len(
        second_consumer.notifications
    ) == 1

    assert first_consumer.running is True

    assert second_consumer.running is True


def test_runtime_reload_does_not_modify_profile_files():

    profile_directory = (
        ROOT
        / "config"
        / "profiles"
    )

    profile_paths = sorted(
        profile_directory.glob(
            "*.yaml"
        )
    )

    assert profile_paths

    before = {
        path: path.read_bytes()
        for path
        in profile_paths
    }

    manager = Mock()

    manager.reload_configuration.return_value = True

    controller = _build_controller(
        manager
    )

    consumer = RunningTaskLoopProbe()

    _register_listener(
        controller,
        consumer.on_configuration_reload,
    )

    _request_reload(
        controller
    )

    after = {
        path: path.read_bytes()
        for path
        in profile_paths
    }

    assert before == after


def test_configuration_system_four_method_public_api_preserved():

    path = (
        ROOT
        / "config"
        / "manager.py"
    )

    tree = ast.parse(
        path.read_text(
            encoding="utf-8-sig",
        ),
        filename=str(path),
    )

    configuration_system = next(
        node
        for node
        in tree.body
        if isinstance(
            node,
            ast.ClassDef,
        )
        and node.name
        == "ConfigurationSystem"
    )

    public_methods = {
        node.name
        for node
        in configuration_system.body
        if isinstance(
            node,
            (
                ast.FunctionDef,
                ast.AsyncFunctionDef,
            ),
        )
        and not node.name.startswith(
            "_"
        )
    }

    assert public_methods == {
        "load_configuration",
        "get_value",
        "get_sub_config",
        "reload_configuration",
    }


def test_config_package_preserves_dependency_boundary():

    config_directory = (
        ROOT
        / "config"
    )

    forbidden_roots = {
        "core",
        "providers",
        "tools",
        "runtime",
        "memory",
    }

    violations = []

    for path in config_directory.rglob(
        "*.py"
    ):

        if "__pycache__" in path.parts:
            continue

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

                    root = (
                        alias.name
                        .split(".")[0]
                    )

                    if (
                        root
                        in forbidden_roots
                    ):

                        violations.append(
                            f"{path}: "
                            f"import {alias.name}"
                        )


            elif isinstance(
                node,
                ast.ImportFrom,
            ):

                if node.module is None:
                    continue

                root = (
                    node.module
                    .split(".")[0]
                )

                if (
                    root
                    in forbidden_roots
                ):

                    violations.append(
                        f"{path}: "
                        f"from {node.module} "
                        "import ..."
                    )


    assert violations == []


def test_reload_controller_does_not_duplicate_configuration_resolution():

    path = (
        ROOT
        / "config"
        / "reload_controller.py"
    )

    source = path.read_text(
        encoding="utf-8-sig"
    )

    forbidden_resolution_methods = {
        "_resolve_precedence",
        "_load_profile_file",
        "_bind_env_vars",
        "_cast_environment_value",
        "_validate_configuration",
        "_deep_merge",
    }

    tree = ast.parse(
        source,
        filename=str(path),
    )

    defined_methods = {
        node.name
        for node
        in ast.walk(
            tree
        )
        if isinstance(
            node,
            (
                ast.FunctionDef,
                ast.AsyncFunctionDef,
            ),
        )
    }

    duplicated = (
        defined_methods
        & forbidden_resolution_methods
    )

    assert duplicated == set()