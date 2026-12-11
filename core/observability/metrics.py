"""Canonical metrics registry for IMP-015."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from threading import Lock
from typing import Mapping


class MetricType(str, Enum):
    COUNTER = "Counter"
    GAUGE = "Gauge"
    HISTOGRAM = "Histogram"


@dataclass(frozen=True)
class MetricDefinition:
    name: str
    namespace: str
    metric_type: MetricType
    description: str
    tags: tuple[str, ...] = ()


@dataclass
class _MetricState:
    definition: MetricDefinition
    counter_value: float = 0.0
    gauge_value: float | None = None
    histogram_values: list[float] = field(default_factory=list)


# IMP-015C canonical execution metric definitions.
NEXORA_EXECUTION_LATENCY_METRIC = "nexora.execution.latency_ms"
NEXORA_EXECUTION_STEP_DURATION_METRIC = "nexora.execution.step_duration_ms"
NEXORA_EXECUTION_RETRY_COUNT_METRIC = "nexora.execution.retry_count"

def create_execution_metrics_registry() -> MetricsRegistry:
    """Create a registry containing the canonical IMP-015C execution metrics."""
    registry = MetricsRegistry()

    registry.register(
        NEXORA_EXECUTION_LATENCY_METRIC,
        "nexora.execution",
        MetricType.HISTOGRAM,
        "Total task execution latency in milliseconds.",
        tags={"execution_mode": ""},
    )

    registry.register(
        NEXORA_EXECUTION_STEP_DURATION_METRIC,
        "nexora.execution",
        MetricType.HISTOGRAM,
        "Individual execution-step duration in milliseconds.",
        tags={"execution_mode": ""},
    )

    registry.register(
        NEXORA_EXECUTION_RETRY_COUNT_METRIC,
        "nexora.execution",
        MetricType.HISTOGRAM,
        "Observed retry count for an execution unit.",
        tags={"execution_mode": ""},
    )

    return registry

class MetricsRegistry:
    """Thread-safe in-process metric registry."""

    def __init__(self) -> None:
        self._metrics: dict[str, _MetricState] = {}
        self._lock = Lock()

    def register(
        self,
        name: str,
        namespace: str,
        metric_type: MetricType | str,
        description: str,
        tags: Mapping[str, str] | tuple[str, ...] = (),
    ) -> MetricDefinition:
        resolved_type = (
            metric_type
            if isinstance(metric_type, MetricType)
            else MetricType(metric_type)
        )

        tag_names = (
            tuple(tags.keys())
            if isinstance(tags, Mapping)
            else tuple(tags)
        )

        definition = MetricDefinition(
            name=name,
            namespace=namespace,
            metric_type=resolved_type,
            description=description,
            tags=tag_names,
        )

        with self._lock:
            if name in self._metrics:
                raise ValueError(f"Metric already registered: {name}")
            self._metrics[name] = _MetricState(definition=definition)

        return definition

    def increment_counter(
        self,
        metric_name: str,
        tags: Mapping[str, str],
    ) -> None:
        with self._lock:
            state = self._require(metric_name, MetricType.COUNTER)
            self._validate_tags(state.definition, tags)
            state.counter_value += 1.0

    def record_gauge(
        self,
        metric_name: str,
        value: float,
        tags: Mapping[str, str],
    ) -> None:
        with self._lock:
            state = self._require(metric_name, MetricType.GAUGE)
            self._validate_tags(state.definition, tags)
            state.gauge_value = float(value)

    def record_histogram(
        self,
        metric_name: str,
        value: float,
        tags: Mapping[str, str],
    ) -> None:
        with self._lock:
            state = self._require(metric_name, MetricType.HISTOGRAM)
            self._validate_tags(state.definition, tags)
            state.histogram_values.append(float(value))

    def snapshot(self, metric_name: str) -> dict:
        with self._lock:
            state = self._metrics.get(metric_name)
            if state is None:
                raise KeyError(metric_name)

            return {
                "definition": state.definition,
                "counter_value": state.counter_value,
                "gauge_value": state.gauge_value,
                "histogram_values": tuple(state.histogram_values),
            }

    def _require(
        self,
        metric_name: str,
        expected_type: MetricType,
    ) -> _MetricState:
        state = self._metrics.get(metric_name)
        if state is None:
            raise KeyError(metric_name)

        if state.definition.metric_type is not expected_type:
            raise TypeError(
                f"Metric {metric_name!r} is "
                f"{state.definition.metric_type.value}, "
                f"expected {expected_type.value}"
            )

        return state

    @staticmethod
    def _validate_tags(
        definition: MetricDefinition,
        tags: Mapping[str, str],
    ) -> None:
        missing = set(definition.tags) - set(tags)
        if missing:
            raise ValueError(
                f"Missing required metric tags: {sorted(missing)}"
            )
