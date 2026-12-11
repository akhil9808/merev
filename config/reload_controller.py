"""
Runtime reload bridge for the canonical Nexora ConfigurationSystem.

IMP-014 requires configuration files to be re-parsed on an explicit
reload command or SIGHUP without restarting the running process.

This module deliberately does not implement configuration resolution.
ConfigurationSystem remains the single source of truth. The controller
only translates runtime reload triggers into reload_configuration()
calls and optionally notifies runtime consumers after a successful
reload.

The controller does not watch configuration files automatically.
The canonical IMP-014 contract is command/SIGHUP-triggered reload.
"""

from __future__ import annotations

import signal
import threading
from collections.abc import Callable
from typing import Any, Protocol


class ConfigurationReloader(Protocol):
    """Structural contract required by ConfigurationReloadController."""

    def reload_configuration(self) -> bool:
        """Reload the canonical configuration snapshot."""


ReloadListener = Callable[[], Any]


class ConfigurationReloadController:
    """
    Runtime bridge for explicit and SIGHUP configuration reloads.

    Responsibilities
    ----------------
    * translate an explicit reload command into ConfigurationSystem reload
    * optionally register SIGHUP when the platform exposes it
    * preserve process continuity during successful reloads
    * notify registered runtime consumers after successful reload
    * serialize concurrent reload requests
    * keep signal handling separate from configuration resolution

    The ConfigurationSystem itself remains the authoritative source for
    precedence, validation, profile loading, environment binding, and
    explicit overrides.
    """

    def __init__(
        self,
        configuration_system: ConfigurationReloader,
    ) -> None:
        if configuration_system is None:
            raise TypeError(
                "configuration_system is required"
            )

        reload_method = getattr(
            configuration_system,
            "reload_configuration",
            None,
        )

        if not callable(reload_method):
            raise TypeError(
                "configuration_system must expose "
                "reload_configuration()"
            )

        self._configuration_system = configuration_system

        self._lock = threading.RLock()

        self._listeners: list[ReloadListener] = []

        self._signal_installed = False

        self._previous_sighup_handler: Any = None

    def request_reload(self) -> bool:
        """
        Execute one synchronous configuration reload.

        Returns True only when ConfigurationSystem reports a successful
        reload. Runtime listeners are invoked only after that successful
        reload.

        Listener failures do not roll back the already-valid canonical
        configuration snapshot and do not prevent remaining listeners
        from observing the reload.
        """

        with self._lock:

            result = (
                self._configuration_system
                .reload_configuration()
            )

            if result is not True:
                return False

            listeners = tuple(self._listeners)

            for listener in listeners:
                try:
                    listener()
                except Exception:
                    # The canonical configuration has already reloaded.
                    # One consumer must not prevent other runtime
                    # consumers from observing the new snapshot.
                    continue

            return True

    def add_reload_listener(
        self,
        listener: ReloadListener,
    ) -> None:
        """
        Register a runtime consumer callback.

        The callback is invoked after each successful configuration
        reload. Duplicate registrations are ignored.
        """

        if not callable(listener):
            raise TypeError(
                "reload listener must be callable"
            )

        with self._lock:

            if listener not in self._listeners:
                self._listeners.append(listener)

    def install_sighup_handler(self) -> bool:
        """
        Install the canonical SIGHUP reload bridge when supported.

        Returns False on platforms where signal.SIGHUP is unavailable.

        Python permits signal registration only from the main thread.
        The resulting ValueError is intentionally allowed to propagate
        so callers cannot incorrectly believe the handler was installed.
        """

        sighup = getattr(
            signal,
            "SIGHUP",
            None,
        )

        if sighup is None:
            return False

        with self._lock:

            if self._signal_installed:
                return True

            self._previous_sighup_handler = signal.getsignal(
                sighup
            )

            signal.signal(
                sighup,
                self._handle_sighup,
            )

            self._signal_installed = True

            return True

    def restore_sighup_handler(self) -> bool:
        """
        Restore the signal handler that existed before installation.

        Returns False when SIGHUP is unavailable or when this controller
        has not installed a handler.
        """

        sighup = getattr(
            signal,
            "SIGHUP",
            None,
        )

        if sighup is None:
            return False

        with self._lock:

            if not self._signal_installed:
                return False

            signal.signal(
                sighup,
                self._previous_sighup_handler,
            )

            self._signal_installed = False

            self._previous_sighup_handler = None

            return True

    def _handle_sighup(
        self,
        signum: int,
        frame: Any,
    ) -> None:
        """
        Handle SIGHUP through the same canonical reload pathway.

        Signal metadata is intentionally not interpreted here.
        """

        del signum
        del frame

        self.request_reload()


__all__ = [
    "ConfigurationReloadController",
]