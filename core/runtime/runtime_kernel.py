
import threading

from core.kernel.events.event_bus import (
    EventBus
)

from core.runtime.runtime_event_adapter import (
    RuntimeEventAdapter
)

from core.runtime.runtime_manager import (
    RuntimeManager
)

from core.runtime.runtime_recovery import (
    RuntimeRecovery
)

from core.observability.execution_map import (
    ExecutionMap
)

from core.runtime.runtime_registry import (
    RuntimeRegistry
)

class RuntimeKernel:

    SCHEDULER_POLL_INTERVAL_SECONDS = 1.0

    def __init__(
        self,
        event_bus=None,
    ):


        # Canonical IMP-013 EventBus is injected by the kernel
        # bootstrap. It is deliberately kept separate from the
        # legacy runtime lifecycle bus during this migration phase.
        self.canonical_event_bus = event_bus

        self.runtime_registry = (
            RuntimeRegistry()
        )

        self.runtime_manager = (
            RuntimeManager(
                registry=self.runtime_registry
            )
        )

        self.recovery = (
            RuntimeRecovery(
                registry=self.runtime_registry
            )
        )

        self.execution_map = (
            ExecutionMap()
        )
        self._booted = False

        # Scheduler polling is a runtime lifecycle concern. The
        # composition root injects the canonical scheduler callback;
        # RuntimeKernel never constructs scheduler or execution services.
        self._scheduler_execute_due = None
        self._scheduler_poll_interval_seconds = (
            self.SCHEDULER_POLL_INTERVAL_SECONDS
        )
        self._scheduler_lifecycle_lock = threading.RLock()
        self._scheduler_stop_event = threading.Event()
        self._scheduler_poller_thread = None
        self._scheduler_last_error = None

    def has_canonical_event_bus(self):
        """Return whether the canonical EventBus was injected."""

        return isinstance(
            self.canonical_event_bus,
            EventBus,
        )

    def _publish_canonical_runtime_event(
        self,
        event_name,
        runtime,
        *,
        session_id=None,
        correlation_id=None,
        causation_id=None,
        payload=None,
        metadata=None,
    ):
        """Publish a supported runtime event to the canonical EventBus."""

        if self.canonical_event_bus is None:
            return False

        event = RuntimeEventAdapter.to_event(
            event_name=event_name,
            runtime=runtime,
            session_id=session_id,
            correlation_id=correlation_id,
            causation_id=causation_id,
            payload=payload,
            metadata=metadata,
        )

        if event is None:
            return False

        return self.canonical_event_bus.publish(
            event
        )

    # ---------------------------------------------------------
    # BOOT
    # ---------------------------------------------------------

    def boot(self):

        if self._booted:

            return

        print(
            "[RuntimeKernel] "
            "Booting runtime kernel..."
        )

        recovered = (
            self.recovery
            .recover_active_runtimes()
        )

        for runtime in recovered:

            print(
                "[RuntimeKernel] "
                f"Recovered runtime: "
                f"{runtime.task_id}"
            )


        stale = (
            self.recovery
            .detect_stale_runtimes()
        )

        for runtime in stale:

            print(
                "[RuntimeKernel] "
                f"Stale runtime detected: "
                f"{runtime.task_id}"
            )

            self.recovery.mark_runtime_failed(
                runtime,
                "Kernel stale timeout"
            )


        self._booted = True

        print(
            "[RuntimeKernel] Ready"
        )

    # ---------------------------------------------------------
    # SCHEDULER LIFECYCLE
    # ---------------------------------------------------------

    def configure_scheduler_polling(
        self,
        execute_due,
        *,
        poll_interval_seconds=None,
    ):
        """
        Configure the injected canonical scheduler polling callback.

        RuntimeKernel owns only the lifecycle mechanics. The callback
        remains responsible for scheduler semantics and dispatches through
        its already-configured canonical execution gateway.
        """

        if not callable(execute_due):
            raise TypeError(
                "execute_due must be callable."
            )

        if poll_interval_seconds is None:
            poll_interval_seconds = (
                self.SCHEDULER_POLL_INTERVAL_SECONDS
            )

        if (
            not isinstance(
                poll_interval_seconds,
                (int, float),
            )
            or isinstance(
                poll_interval_seconds,
                bool,
            )
            or poll_interval_seconds <= 0
        ):
            raise ValueError(
                "poll_interval_seconds must be a positive number."
            )

        with self._scheduler_lifecycle_lock:
            if self._is_scheduler_poller_running():
                raise RuntimeError(
                    "Scheduler polling cannot be reconfigured while running."
                )

            self._scheduler_execute_due = execute_due
            self._scheduler_poll_interval_seconds = float(
                poll_interval_seconds
            )
            self._scheduler_last_error = None

    def start_scheduler_lifecycle(self):
        """Start the single canonical scheduler poller."""

        with self._scheduler_lifecycle_lock:
            if self._scheduler_execute_due is None:
                raise RuntimeError(
                    "Scheduler polling has not been configured."
                )

            if self._is_scheduler_poller_running():
                return False

            self._scheduler_stop_event.clear()

            poller = threading.Thread(
                target=self._scheduler_poll_loop,
                name="nexora-scheduler-poller",
                daemon=True,
            )

            self._scheduler_poller_thread = poller
            poller.start()

            return True

    def stop_scheduler_lifecycle(
        self,
        *,
        timeout=None,
    ):
        """Stop scheduler polling and wait for the poller to exit."""

        if (
            timeout is not None
            and (
                not isinstance(timeout, (int, float))
                or isinstance(timeout, bool)
                or timeout < 0
            )
        ):
            raise ValueError(
                "timeout must be a non-negative number or None."
            )

        with self._scheduler_lifecycle_lock:
            poller = self._scheduler_poller_thread

            if poller is None:
                return True

            self._scheduler_stop_event.set()

        if poller is not threading.current_thread():
            poller.join(timeout=timeout)

        stopped = not poller.is_alive()

        if stopped:
            with self._scheduler_lifecycle_lock:
                if self._scheduler_poller_thread is poller:
                    self._scheduler_poller_thread = None

        return stopped

    def scheduler_lifecycle_status(self):
        """Return the observable state of the scheduler lifecycle."""

        with self._scheduler_lifecycle_lock:
            return {
                "configured": (
                    self._scheduler_execute_due is not None
                ),
                "running": self._is_scheduler_poller_running(),
                "poll_interval_seconds": (
                    self._scheduler_poll_interval_seconds
                ),
                "last_error": self._scheduler_last_error,
            }

    def shutdown(
        self,
        *,
        timeout=None,
    ):
        """Stop runtime-owned background lifecycle work cleanly."""

        return self.stop_scheduler_lifecycle(
            timeout=timeout
        )

    def _scheduler_poll_loop(self):
        """Invoke the configured scheduler without owning its semantics."""

        while not self._scheduler_stop_event.is_set():
            with self._scheduler_lifecycle_lock:
                execute_due = self._scheduler_execute_due
                poll_interval_seconds = (
                    self._scheduler_poll_interval_seconds
                )

            try:
                execute_due()
            except Exception as exc:
                with self._scheduler_lifecycle_lock:
                    self._scheduler_last_error = str(exc)

                print(
                    "[RuntimeKernel] "
                    f"Scheduler poll failed: {exc}"
                )

            self._scheduler_stop_event.wait(
                poll_interval_seconds
            )

    def _is_scheduler_poller_running(self):
        poller = self._scheduler_poller_thread

        return (
            poller is not None
            and poller.is_alive()
        )

    # ---------------------------------------------------------
    # GRAPH RUNTIME EVENT
    # ---------------------------------------------------------

    def _graph_runtime_event(
        self,
        runtime,
        event_name: str,
    ):

        runtime_node = (
            runtime.task_id
        )

        event_node = (
            f"{runtime.task_id}_"
            f"{event_name}"
        )

        self.execution_map.add_node(
            node_id=runtime_node,
            node_type="runtime",
            metadata={
                "task_name": runtime.task_name,
                "status": runtime.status,
            },
        )

        self.execution_map.add_node(
            node_id=event_node,
            node_type="event",
            metadata={
                "event_name": event_name,
                "runtime_id": runtime.task_id,
            },
        )

        self.execution_map.add_edge(
            source_id=runtime_node,
            target_id=event_node,
            edge_type="runtime_event",
        )

    # ---------------------------------------------------------
    # CREATE RUNTIME
    # ---------------------------------------------------------

    def create_runtime(
        self,
        task_name: str,
        metadata=None,
    ):

        runtime = (
            self.runtime_manager
            .create_runtime(
                task_name=task_name,
                metadata=metadata or {},
            )
        )

        self._graph_runtime_event(
            runtime,
            "runtime_created"
        )


        return runtime

    # ---------------------------------------------------------
    # START
    # ---------------------------------------------------------

    def start_runtime(
        self,
        runtime,
    ):

        runtime.start()

        self.runtime_manager.update_runtime(
            runtime
        )

        self._graph_runtime_event(
            runtime,
            "runtime_started"
        )


        self._publish_canonical_runtime_event(
            "runtime_started",
            runtime,
        )

    # ---------------------------------------------------------
    # HEARTBEAT
    # ---------------------------------------------------------

    def heartbeat(
        self,
        runtime,
    ):

        runtime.heartbeat()

        self.runtime_manager.update_runtime(
            runtime
        )

        self._graph_runtime_event(
            runtime,
            "runtime_heartbeat"
        )


    # ---------------------------------------------------------
    # COMPLETE
    # ---------------------------------------------------------

    def complete_runtime(
        self,
        runtime,
    ):

        runtime.complete()

        self.runtime_manager.update_runtime(
            runtime
        )

        self._graph_runtime_event(
            runtime,
            "runtime_completed"
        )


        self._publish_canonical_runtime_event(
            "runtime_completed",
            runtime,
        )

    # ---------------------------------------------------------
    # FAIL
    # ---------------------------------------------------------

    def fail_runtime(
        self,
        runtime,
        reason: str,
    ):

        runtime.fail(reason)

        self.runtime_manager.update_runtime(
            runtime
        )

        self._graph_runtime_event(
            runtime,
            "runtime_failed"
        )


        self._publish_canonical_runtime_event(
            "runtime_failed",
            runtime,
        )

    # ---------------------------------------------------------
    # ACTIVE
    # ---------------------------------------------------------

    def active_runtimes(self):

        return (
            self.runtime_manager
            .list_active_runtimes()
        )
