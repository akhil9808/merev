"""
Canonical transport-agnostic EventBus for Nexora.

IMP-013 responsibilities:
- validate canonical Event instances before enqueueing;
- route events by exact and wildcard topic subscriptions;
- isolate subscribers using independent queues and workers;
- keep publication non-blocking;
- preserve per-task chronological publication order;
- retry failed subscriber delivery three times;
- route terminal delivery failures to the persistent DLQ;
- append successful deliveries to the transaction log;
- remain independent of concrete message transports.
"""

from __future__ import annotations

import fnmatch
import json
import queue
import threading
import time
import traceback
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable
from uuid import UUID

from core.events.dlq import DeadLetterQueue
from core.events.schemas import Event, EventType


EventListener = Callable[[Event], Any]


class EventBus:
    """Canonical in-process asynchronous event routing controller."""

    MAX_TOPIC_CAPACITY = 5000
    MAX_DELIVERY_ATTEMPTS = 3
    RETRY_DELAY_SECONDS = 1.0

    _EVENT_TOPICS = {
        EventType.TASK_STARTED: "task.start",
        EventType.TASK_COMPLETED: "task.complete",
        EventType.TASK_FAILED: "task.fail",
        EventType.PLAN_CREATED: "plan.created",
        EventType.STEP_STARTED: "step.start",
        EventType.STEP_COMPLETED: "step.complete",
        EventType.STEP_FAILED: "step.fail",
        EventType.PROVIDER_SELECTED: "provider.selected",
        EventType.PROVIDER_FAILED: "provider.fail",
        EventType.TOOL_STARTED: "tool.start",
        EventType.TOOL_COMPLETED: "tool.complete",
        EventType.MEMORY_UPDATED: "memory.updated",
        EventType.REFLECTION_COMPLETED: "reflection.complete",
        EventType.LEARNING_COMPLETED: "learning.complete",
        EventType.CHECKPOINT_CREATED: "checkpoint.created",
        EventType.CHECKPOINT_RESTORED: "checkpoint.restored",
        EventType.SYSTEM_WARNING: "system.warning",
        EventType.SYSTEM_ERROR: "system.error",
    }

    def __init__(
        self,
        dlq: DeadLetterQueue | None = None,
        event_log_path: str | Path = "data/events/event_log.jsonl",
        memory_hub: Any | None = None,
    ) -> None:
        self._dlq = dlq or DeadLetterQueue()
        self._event_log_path = Path(event_log_path)
        self._memory_hub = memory_hub

        self._subscriptions: dict[str, list[EventListener]] = {}
        self._listener_queues: dict[
            tuple[str, EventListener],
            queue.Queue[Event | object],
        ] = {}
        self._listener_threads: dict[
            tuple[str, EventListener],
            threading.Thread,
        ] = {}

        self._subscription_lock = threading.RLock()
        self._log_lock = threading.Lock()
        self._publish_lock = threading.Lock()

        self._accepting_events = True
        self._stop_sentinel = object()
        self._last_task_timestamp: dict[UUID, float] = {}

    def publish(self, event: Event) -> bool:
        """Validate and asynchronously enqueue an event."""

        try:
            self._validate_event_schema(event)
        except Exception as exc:
            self._route_to_dlq(
                event,
                error_code="SCHEMA_VALIDATION_FAILED",
                exception=exc,
            )
            return False

        if not self._accepting_events:
            return False

        topic = self._topic_for_event(event)

        with self._publish_lock:
            if not self._validate_task_order(event):
                self._route_to_dlq(
                    event,
                    error_code="EVENT_ORDER_VIOLATION",
                    exception=ValueError(
                        "Event timestamp violates chronological task ordering."
                    ),
                )
                return False

            listeners = self._matching_listeners(topic)

            for subscription_topic, listener in listeners:
                key = (subscription_topic, listener)

                with self._subscription_lock:
                    listener_queue = self._listener_queues.get(key)

                if listener_queue is None:
                    continue

                try:
                    listener_queue.put_nowait(event)
                except queue.Full as exc:
                    self._route_to_dlq(
                        event,
                        error_code="SUBSCRIBER_QUEUE_FULL",
                        listener=listener,
                        exception=exc,
                    )

            self._last_task_timestamp[event.task_id] = event.timestamp

        return True

    def subscribe(
        self,
        topic: str,
        listener: EventListener,
    ) -> bool:
        """Register a listener for an exact or wildcard topic."""

        if not isinstance(topic, str) or not topic.strip():
            return False

        if not callable(listener):
            return False

        normalized_topic = topic.strip()
        key = (normalized_topic, listener)

        with self._subscription_lock:
            listeners = self._subscriptions.setdefault(
                normalized_topic,
                [],
            )

            if listener in listeners:
                return False

            listeners.append(listener)

            listener_queue: queue.Queue[Event | object] = queue.Queue(
                maxsize=self.MAX_TOPIC_CAPACITY
            )

            self._listener_queues[key] = listener_queue

            worker = threading.Thread(
                target=self._listener_worker,
                args=(
                    normalized_topic,
                    listener,
                    listener_queue,
                ),
                name="nexora-eventbus-worker",
                daemon=True,
            )

            self._listener_threads[key] = worker
            worker.start()

        return True

    def unsubscribe(
        self,
        topic: str,
        listener: EventListener,
    ) -> bool:
        """Remove a listener subscription."""

        key = (topic, listener)

        with self._subscription_lock:
            listeners = self._subscriptions.get(topic)

            if not listeners or listener not in listeners:
                return False

            listeners.remove(listener)

            if not listeners:
                self._subscriptions.pop(topic, None)

            listener_queue = self._listener_queues.pop(key, None)
            self._listener_threads.pop(key, None)

        if listener_queue is not None:
            try:
                listener_queue.put_nowait(self._stop_sentinel)
            except queue.Full:
                pass

        return True

    def retrieve_dlq_events(self) -> list[Any]:
        """Retrieve persisted dead-letter events."""

        for method_name in (
            "retrieve_events",
            "retrieve",
            "get_events",
            "list_events",
            "read_events",
            "load_events",
        ):
            method = getattr(self._dlq, method_name, None)

            if callable(method):
                return list(method())

        raise AttributeError(
            "DeadLetterQueue exposes no supported retrieval method."
        )

    def _validate_event_schema(self, event: Event) -> None:
        if not isinstance(event, Event):
            raise TypeError("Published object must be an Event instance.")

        if not isinstance(event.event_id, UUID):
            raise TypeError("event_id must be UUID.")

        if not isinstance(event.event_type, EventType):
            raise TypeError("event_type must be EventType.")

        if not isinstance(event.timestamp, (int, float)):
            raise TypeError("timestamp must be numeric UTC epoch time.")

        if not isinstance(event.task_id, UUID):
            raise TypeError("task_id must be UUID.")

        if not isinstance(event.session_id, UUID):
            raise TypeError("session_id must be UUID.")

        if not isinstance(event.producer, str) or not event.producer.strip():
            raise TypeError("producer must be a non-empty string.")

        if not hasattr(event.payload, "items"):
            raise TypeError("payload must be a mapping.")

        if not hasattr(event.metadata, "items"):
            raise TypeError("metadata must be a mapping.")

        if not isinstance(event.correlation_id, UUID):
            raise TypeError("correlation_id must be UUID.")

        if not isinstance(event.causation_id, UUID):
            raise TypeError("causation_id must be UUID.")

    def _topic_for_event(self, event: Event) -> str:
        try:
            return self._EVENT_TOPICS[event.event_type]
        except KeyError as exc:
            raise ValueError(
                f"Unsupported canonical event type: {event.event_type}"
            ) from exc

    def _matching_listeners(
        self,
        topic: str,
    ) -> list[tuple[str, EventListener]]:
        matches: list[tuple[str, EventListener]] = []

        with self._subscription_lock:
            subscriptions = [
                (subscription_topic, list(listeners))
                for subscription_topic, listeners in self._subscriptions.items()
            ]

        for subscription_topic, listeners in subscriptions:
            if self._topic_matches(subscription_topic, topic):
                for listener in listeners:
                    matches.append((subscription_topic, listener))

        return matches

    @staticmethod
    def _topic_matches(
        subscription_topic: str,
        event_topic: str,
    ) -> bool:
        return fnmatch.fnmatchcase(
            event_topic,
            subscription_topic,
        )

    def _validate_task_order(self, event: Event) -> bool:
        previous_timestamp = self._last_task_timestamp.get(event.task_id)

        if previous_timestamp is None:
            return True

        return event.timestamp >= previous_timestamp

    def _listener_worker(
        self,
        topic: str,
        listener: EventListener,
        listener_queue: queue.Queue[Event | object],
    ) -> None:
        while True:
            item = listener_queue.get()

            try:
                if item is self._stop_sentinel:
                    return

                if not isinstance(item, Event):
                    continue

                delivered = self._deliver_with_retry(
                    item,
                    listener,
                )

                if delivered:
                    self._append_event_log(
                        item,
                        topic,
                        listener,
                    )
            finally:
                listener_queue.task_done()

    def _deliver_with_retry(
        self,
        event: Event,
        listener: EventListener,
    ) -> bool:
        last_exception: Exception | None = None

        for attempt in range(
            1,
            self.MAX_DELIVERY_ATTEMPTS + 1,
        ):
            try:
                self._process_canonical_event(event)
                listener(event)
                return True
            except Exception as exc:
                last_exception = exc

                if attempt < self.MAX_DELIVERY_ATTEMPTS:
                    time.sleep(self.RETRY_DELAY_SECONDS)

        self._route_to_dlq(
            event,
            error_code="SUBSCRIBER_DELIVERY_FAILED",
            listener=listener,
            exception=last_exception,
        )

        return False

    def _process_canonical_event(
        self,
        event: Event,
    ) -> None:
        """Process canonical EventBus-owned event integrations."""

        if event.event_type is not EventType.MEMORY_UPDATED:
            return

        memory_hub = self._resolve_memory_hub()

        payload = dict(event.payload)
        metadata = dict(event.metadata)

        text = payload.get("text")

        if not isinstance(text, str) or not text.strip():
            raise ValueError(
                "MEMORY_UPDATED payload must contain non-empty 'text'."
            )

        memory_hub.store(
            text,
            metadata,
        )

    def _resolve_memory_hub(self) -> Any:
        """Return the canonical injected MemoryHub or fail closed."""

        if self._memory_hub is None:
            raise RuntimeError(
                "Canonical memory_hub is required for EventBus. "
                "EventBus must not construct its own MemoryHub."
            )

        return self._memory_hub

    def _route_to_dlq(
        self,
        event: Any,
        error_code: str,
        listener: EventListener | None = None,
        exception: Exception | None = None,
    ) -> None:
        listener_name = (
            listener.__class__.__name__
            if listener is not None
            else None
        )

        error_stack = (
            "".join(
                traceback.format_exception(
                    type(exception),
                    exception,
                    exception.__traceback__,
                )
            )
            if exception is not None
            else ""
        )

        metadata = {
            "error_code": error_code,
            "subscriber_class": listener_name,
            "failure_timestamp": time.time(),
            "error_stack_trace": error_stack,
        }

        candidate_calls = (
            (
                "store",
                (event,),
                {
                    "subscriber_class": listener_name,
                    "error": exception,
                    "error_code": error_code,
                },
            ),
            (
                "persist",
                (event,),
                {
                    "subscriber_class": listener_name,
                    "error": exception,
                    "error_code": error_code,
                },
            ),
            (
                "add",
                (event,),
                {
                    "subscriber_class": listener_name,
                    "error": exception,
                    "error_code": error_code,
                },
            ),
            (
                "enqueue",
                (event,),
                {"metadata": metadata},
            ),
            (
                "route",
                (event,),
                {"metadata": metadata},
            ),
        )

        last_type_error: TypeError | None = None

        for method_name, args, kwargs in candidate_calls:
            method = getattr(self._dlq, method_name, None)

            if not callable(method):
                continue

            try:
                method(*args, **kwargs)
                return
            except TypeError as exc:
                last_type_error = exc

        if last_type_error is not None:
            raise last_type_error

        raise AttributeError(
            "DeadLetterQueue exposes no supported persistence method."
        )

    def _append_event_log(
        self,
        event: Event,
        topic: str,
        listener: EventListener,
    ) -> None:
        record = self._serialize_event(event)
        record["topic"] = topic
        record["subscriber_class"] = listener.__class__.__name__
        record["delivery_timestamp"] = time.time()

        with self._log_lock:
            self._event_log_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            with self._event_log_path.open(
                "a",
                encoding="utf-8",
            ) as handle:
                handle.write(json.dumps(record, sort_keys=True, default=self._json_default))
                handle.write("\n")

    @staticmethod
    def _json_default(value: Any) -> Any:
        if hasattr(value, "__dataclass_fields__"):
            return asdict(value)
        if isinstance(value, UUID):
            return str(value)
        if isinstance(value, Enum):
            return value.value
        raise TypeError(
            f"Object of type {type(value).__name__} is not JSON serializable"
        )

    @staticmethod
    def _serialize_event(event: Event) -> dict[str, Any]:
        raw = asdict(event)

        for key in (
            "event_id",
            "task_id",
            "session_id",
            "correlation_id",
            "causation_id",
        ):
            raw[key] = str(raw[key])

        raw["event_type"] = event.event_type.value
        raw["payload"] = dict(event.payload)
        raw["metadata"] = dict(event.metadata)

        return raw

    def drain(
        self,
        timeout: float | None = None,
    ) -> bool:
        """Stop new publications and wait for subscriber queues to drain."""

        self._accepting_events = False

        with self._subscription_lock:
            queues = list(self._listener_queues.values())

        if timeout is None:
            for listener_queue in queues:
                listener_queue.join()

            return True

        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            if all(
                listener_queue.unfinished_tasks == 0
                for listener_queue in queues
            ):
                return True

            time.sleep(0.01)

        return all(
            listener_queue.unfinished_tasks == 0
            for listener_queue in queues
        )

    def active_worker_count(self) -> int:
        """Return count of currently alive EventBus listener worker threads."""
        with self._subscription_lock:
            return sum(1 for t in self._listener_threads.values() if t.is_alive())

    def shutdown(self, timeout: float | None = 3.0) -> bool:
        """
        Drain pending events, signal all EventBus worker threads to stop,
        and join them up to `timeout` seconds.

        Returns True ONLY if all workers have terminated; returns False honestly
        if any worker remains alive past the timeout.
        """
        self._accepting_events = False
        deadline = (time.monotonic() + timeout) if timeout is not None else None

        if deadline is not None:
            drain_budget = max(0.05, min(timeout * 0.5, deadline - time.monotonic()))
            self.drain(timeout=drain_budget)
        else:
            self.drain(timeout=None)

        with self._subscription_lock:
            items = list(self._listener_threads.items())
            queues = dict(self._listener_queues)

        for key, _worker in items:
            q = queues.get(key)
            if q is None:
                continue
            try:
                q.put(self._stop_sentinel, timeout=0.2)
            except queue.Full:
                pass

        still_alive = []
        for key, worker in items:
            if worker.is_alive():
                remaining = None if deadline is None else max(0.01, deadline - time.monotonic())
                if remaining is None or remaining > 0:
                    worker.join(timeout=remaining)
            if worker.is_alive():
                still_alive.append((key, worker))

        with self._subscription_lock:
            alive_keys = {k for k, _ in still_alive}
            for key, _ in items:
                if key not in alive_keys:
                    self._listener_threads.pop(key, None)
                    self._listener_queues.pop(key, None)
                    topic, listener = key
                    lst = self._subscriptions.get(topic)
                    if lst and listener in lst:
                        lst.remove(listener)
                        if not lst:
                            self._subscriptions.pop(topic, None)

        return len(still_alive) == 0