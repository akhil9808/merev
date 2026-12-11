from __future__ import annotations

import io
import json

import pytest

from core.observability import (
    Logger,
    MetricType,
    MetricsRegistry,
    Tracer,
)


def test_logger_emits_required_json_shape_and_sanitizes_sensitive_data() -> None:
    stream = io.StringIO()
    logger = Logger("tests.logger", stream=stream)

    logger.log_info(
        "request received",
        {
            "trace_id": "trace-1",
            "task_id": "task-1",
            "correlation_id": "corr-1",
            "user": "alice@example.com",
            "password": "secret-value",
        },
    )

    record = json.loads(stream.getvalue())

    assert set(record) == {
        "timestamp",
        "log_level",
        "message",
        "module_name",
        "trace_id",
        "task_id",
        "correlation_id",
        "payload",
    }
    assert record["trace_id"] == "trace-1"
    assert record["payload"]["password"] == "[REDACTED]"
    assert record["payload"]["user"] == "[REDACTED]"


def test_logger_error_includes_error_code() -> None:
    stream = io.StringIO()
    logger = Logger("tests.logger", stream=stream)

    logger.log_error(
        "operation failed",
        "EXECUTION_FAILURE",
        {
            "trace_id": "trace-2",
            "task_id": "task-2",
            "correlation_id": "corr-2",
        },
    )

    record = json.loads(stream.getvalue())

    assert record["log_level"] == "ERROR"
    assert record["payload"]["error_code"] == "EXECUTION_FAILURE"


def test_tracer_preserves_propagation_context_and_records_duration() -> None:
    tracer = Tracer()

    started = tracer.start_span(
        "task.execute",
        None,
        trace_id="trace-3",
        task_id="task-3",
        request_id="request-3",
        correlation_id="corr-3",
    )

    ended = tracer.end_span(started)

    assert ended.span_id == started.span_id
    assert ended.trace_id == "trace-3"
    assert ended.task_id == "task-3"
    assert ended.request_id == "request-3"
    assert ended.correlation_id == "corr-3"
    assert ended.ended_at is not None
    assert ended.duration_ms is not None


def test_metrics_registry_enforces_metric_types_and_tags() -> None:
    registry = MetricsRegistry()

    registry.register(
        "nexora.execution.retry_count",
        "nexora.execution",
        MetricType.COUNTER,
        "Retry statistics",
        tags=("component",),
    )

    registry.increment_counter(
        "nexora.execution.retry_count",
        {"component": "task_engine"},
    )

    snapshot = registry.snapshot("nexora.execution.retry_count")
    assert snapshot["counter_value"] == 1.0

    with pytest.raises(TypeError):
        registry.record_gauge(
            "nexora.execution.retry_count",
            1.0,
            {"component": "task_engine"},
        )


def test_metrics_registry_supports_gauges_and_histograms() -> None:
    registry = MetricsRegistry()

    registry.register(
        "nexora.runtime.memory_rss_bytes",
        "nexora.runtime",
        MetricType.GAUGE,
        "Resident memory",
    )
    registry.register(
        "nexora.execution.latency_ms",
        "nexora.execution",
        MetricType.HISTOGRAM,
        "Task latency",
    )

    registry.record_gauge(
        "nexora.runtime.memory_rss_bytes",
        1234,
        {},
    )
    registry.record_histogram(
        "nexora.execution.latency_ms",
        12.5,
        {},
    )

    assert registry.snapshot(
        "nexora.runtime.memory_rss_bytes"
    )["gauge_value"] == 1234.0

    assert registry.snapshot(
        "nexora.execution.latency_ms"
    )["histogram_values"] == (12.5,)


print("PASS: IMP-015A observability primitives: 5/5")
