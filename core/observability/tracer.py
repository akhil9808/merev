"""Canonical distributed trace context for IMP-015."""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from uuid import uuid4


@dataclass(frozen=True)
class SpanContext:
    span_id: str
    trace_id: str
    parent_span_id: str | None = None
    task_id: str | None = None
    request_id: str | None = None
    correlation_id: str | None = None
    span_name: str = ""
    started_at: float = 0.0
    ended_at: float | None = None

    @property
    def duration_ms(self) -> float | None:
        if self.ended_at is None:
            return None
        return (self.ended_at - self.started_at) * 1000.0


class Tracer:
    """Create immutable span contexts while preserving propagation IDs."""

    def start_span(
        self,
        span_name: str,
        parent_span_id: str | None,
        *,
        trace_id: str | None = None,
        task_id: str | None = None,
        request_id: str | None = None,
        correlation_id: str | None = None,
    ) -> SpanContext:
        return SpanContext(
            span_id=str(uuid4()),
            trace_id=trace_id or str(uuid4()),
            parent_span_id=parent_span_id,
            task_id=task_id,
            request_id=request_id,
            correlation_id=correlation_id,
            span_name=span_name,
            started_at=perf_counter(),
        )

    def end_span(self, context: SpanContext) -> SpanContext:
        return SpanContext(
            span_id=context.span_id,
            trace_id=context.trace_id,
            parent_span_id=context.parent_span_id,
            task_id=context.task_id,
            request_id=context.request_id,
            correlation_id=context.correlation_id,
            span_name=context.span_name,
            started_at=context.started_at,
            ended_at=perf_counter(),
        )
