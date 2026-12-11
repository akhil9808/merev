from __future__ import annotations

import ast
import signal
import threading
from pathlib import Path
from unittest.mock import Mock

import pytest

from config.reload_controller import (
    ConfigurationReloadController,
)


ROOT = Path(__file__).resolve().parents[1]


class FakeConfigurationSystem:
    def __init__(
        self,
        result: bool = True,
    ) -> None:
        self.result = result
        self.reload_calls = 0

    def reload_configuration(self) -> bool:
        self.reload_calls += 1
        return self.result


def test_controller_requires_configuration_system():
    with pytest.raises(TypeError):
        ConfigurationReloadController(None)


def test_controller_requires_reload_configuration_method():
    with pytest.raises(TypeError):
        ConfigurationReloadController(object())


def test_explicit_reload_command_calls_configuration_system():
    manager = FakeConfigurationSystem()

    controller = ConfigurationReloadController(
        manager,
    )

    assert controller.request_reload() is True
    assert manager.reload_calls == 1


def test_failed_configuration_reload_returns_false():
    manager = FakeConfigurationSystem(
        result=False,
    )

    controller = ConfigurationReloadController(
        manager,
    )

    assert controller.request_reload() is False
    assert manager.reload_calls == 1


def test_successful_reload_notifies_runtime_listener():
    manager = FakeConfigurationSystem()

    listener = Mock()

    controller = ConfigurationReloadController(
        manager,
    )

    controller.add_reload_listener(
        listener,
    )

    assert controller.request_reload() is True

    listener.assert_called_once_with()


def test_failed_reload_does_not_notify_runtime_listener():
    manager = FakeConfigurationSystem(
        result=False,
    )

    listener = Mock()

    controller = ConfigurationReloadController(
        manager,
    )

    controller.add_reload_listener(
        listener,
    )

    assert controller.request_reload() is False

    listener.assert_not_called()


def test_duplicate_listener_registration_is_ignored():
    manager = FakeConfigurationSystem()

    listener = Mock()

    controller = ConfigurationReloadController(
        manager,
    )

    controller.add_reload_listener(
        listener,
    )

    controller.add_reload_listener(
        listener,
    )

    assert controller.request_reload() is True

    listener.assert_called_once_with()


def test_listener_must_be_callable():
    manager = FakeConfigurationSystem()

    controller = ConfigurationReloadController(
        manager,
    )

    with pytest.raises(TypeError):
        controller.add_reload_listener(
            "not-callable",
        )


def test_one_listener_failure_does_not_block_other_listeners():
    manager = FakeConfigurationSystem()

    failing_listener = Mock(
        side_effect=RuntimeError(
            "consumer failed"
        )
    )

    successful_listener = Mock()

    controller = ConfigurationReloadController(
        manager,
    )

    controller.add_reload_listener(
        failing_listener,
    )

    controller.add_reload_listener(
        successful_listener,
    )

    assert controller.request_reload() is True

    failing_listener.assert_called_once_with()
    successful_listener.assert_called_once_with()


def test_sighup_handler_uses_canonical_reload_pathway(
    monkeypatch,
):
    manager = FakeConfigurationSystem()

    controller = ConfigurationReloadController(
        manager,
    )

    registered = {}

    fake_sighup = object()

    monkeypatch.setattr(
        signal,
        "SIGHUP",
        fake_sighup,
        raising=False,
    )

    monkeypatch.setattr(
        signal,
        "getsignal",
        lambda sig: "previous-handler",
    )

    def fake_signal(
        sig,
        handler,
    ):
        registered["signal"] = sig
        registered["handler"] = handler

    monkeypatch.setattr(
        signal,
        "signal",
        fake_signal,
    )

    assert controller.install_sighup_handler() is True

    assert registered["signal"] is fake_sighup

    registered["handler"](
        1,
        None,
    )

    assert manager.reload_calls == 1


def test_sighup_installation_is_idempotent(
    monkeypatch,
):
    manager = FakeConfigurationSystem()

    controller = ConfigurationReloadController(
        manager,
    )

    fake_sighup = object()

    calls = []

    monkeypatch.setattr(
        signal,
        "SIGHUP",
        fake_sighup,
        raising=False,
    )

    monkeypatch.setattr(
        signal,
        "getsignal",
        lambda sig: "previous-handler",
    )

    monkeypatch.setattr(
        signal,
        "signal",
        lambda sig, handler: calls.append(
            (
                sig,
                handler,
            )
        ),
    )

    assert controller.install_sighup_handler() is True
    assert controller.install_sighup_handler() is True

    assert len(calls) == 1


def test_sighup_unavailable_returns_false(
    monkeypatch,
):
    manager = FakeConfigurationSystem()

    controller = ConfigurationReloadController(
        manager,
    )

    monkeypatch.delattr(
        signal,
        "SIGHUP",
        raising=False,
    )

    assert controller.install_sighup_handler() is False


def test_restore_reinstates_previous_sighup_handler(
    monkeypatch,
):
    manager = FakeConfigurationSystem()

    controller = ConfigurationReloadController(
        manager,
    )

    fake_sighup = object()

    calls = []

    previous_handler = object()

    monkeypatch.setattr(
        signal,
        "SIGHUP",
        fake_sighup,
        raising=False,
    )

    monkeypatch.setattr(
        signal,
        "getsignal",
        lambda sig: previous_handler,
    )

    monkeypatch.setattr(
        signal,
        "signal",
        lambda sig, handler: calls.append(
            (
                sig,
                handler,
            )
        ),
    )

    assert controller.install_sighup_handler() is True
    assert controller.restore_sighup_handler() is True

    assert len(calls) == 2

    assert calls[1] == (
        fake_sighup,
        previous_handler,
    )


def test_restore_without_install_returns_false(
    monkeypatch,
):
    manager = FakeConfigurationSystem()

    controller = ConfigurationReloadController(
        manager,
    )

    monkeypatch.setattr(
        signal,
        "SIGHUP",
        object(),
        raising=False,
    )

    assert controller.restore_sighup_handler() is False


def test_reload_requests_are_serialized():
    active = 0
    maximum_active = 0

    state_lock = threading.Lock()

    entered = threading.Event()
    release = threading.Event()

    class BlockingConfigurationSystem:
        def reload_configuration(self) -> bool:
            nonlocal active
            nonlocal maximum_active

            with state_lock:
                active += 1
                maximum_active = max(
                    maximum_active,
                    active,
                )

            entered.set()

            release.wait(
                timeout=2,
            )

            with state_lock:
                active -= 1

            return True

    controller = ConfigurationReloadController(
        BlockingConfigurationSystem(),
    )

    first = threading.Thread(
        target=controller.request_reload,
    )

    second = threading.Thread(
        target=controller.request_reload,
    )

    first.start()

    assert entered.wait(
        timeout=2,
    )

    second.start()

    release.set()

    first.join(
        timeout=2,
    )

    second.join(
        timeout=2,
    )

    assert not first.is_alive()
    assert not second.is_alive()

    assert maximum_active == 1


def test_controller_delegates_configuration_resolution():
    path = ROOT / "config" / "reload_controller.py"

    source = path.read_text(
        encoding="utf-8-sig",
    )

    tree = ast.parse(
        source,
        filename=str(path),
    )

    forbidden_methods = {
        "_resolve_precedence",
        "_load_profile_file",
        "_bind_env_vars",
        "_validate_configuration",
        "_deep_merge",
    }

    methods = {
        node.name
        for node in ast.walk(tree)
        if isinstance(
            node,
            (
                ast.FunctionDef,
                ast.AsyncFunctionDef,
            ),
        )
    }

    assert methods.isdisjoint(
        forbidden_methods
    )


def test_controller_has_no_upward_subsystem_imports():
    path = ROOT / "config" / "reload_controller.py"

    source = path.read_text(
        encoding="utf-8-sig",
    )

    tree = ast.parse(
        source,
        filename=str(path),
    )

    forbidden_roots = {
        "core",
        "providers",
        "tools",
        "runtime",
        "memory",
    }

    violations = []

    for node in ast.walk(tree):

        if isinstance(
            node,
            ast.Import,
        ):

            for alias in node.names:

                root = alias.name.split(
                    ".",
                    1,
                )[0]

                if root in forbidden_roots:
                    violations.append(
                        alias.name
                    )

        elif isinstance(
            node,
            ast.ImportFrom,
        ):

            if node.module:

                root = node.module.split(
                    ".",
                    1,
                )[0]

                if root in forbidden_roots:
                    violations.append(
                        node.module
                    )

    assert violations == []


def test_controller_does_not_write_configuration_files():
    path = ROOT / "config" / "reload_controller.py"

    source = path.read_text(
        encoding="utf-8-sig",
    )

    forbidden_tokens = (
        "write_text(",
        "write_bytes(",
        "open(",
        "yaml.dump",
        "yaml.safe_dump",
    )

    for token in forbidden_tokens:
        assert token not in source


def test_configuration_system_public_api_remains_unchanged():
    from config.manager import ConfigurationSystem

    public_methods = {
        name
        for name, value
        in ConfigurationSystem.__dict__.items()
        if callable(value)
        and not name.startswith("_")
    }

    assert public_methods == {
        "load_configuration",
        "get_value",
        "get_sub_config",
        "reload_configuration",
    }