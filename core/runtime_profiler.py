"""
Nexora AI OS — RuntimeProfiler

Collects actual runtime metrics for performance profiling.
Based on actual execution measurements, not code inspection.

Metrics collected:
- Request metrics (ID, intent, start/end time, duration, response size)
- LLM metrics (caller, prompt size, response size, duration, success/failure)
- Memory metrics (component, retrieval count, duration, records scanned, records returned)
- Tool metrics (tool name, execution duration, success/failure, caller)
- Planning metrics (planner name, duration, steps generated, steps executed)
"""

import json
import os
import time
import uuid
import threading
import hashlib
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional
from functools import wraps
from contextlib import contextmanager

PROFILER_DIR = "data/profiler"
METRICS_FILE = os.path.join(PROFILER_DIR, "runtime_metrics.jsonl")
os.makedirs(PROFILER_DIR, exist_ok=True)


@dataclass
class RequestMetric:
    request_id: str
    intent: str
    start_timestamp: float
    end_timestamp: float
    total_runtime: float
    final_response_size: int
    component: str
    original_prompt: str = ""
    normalized_prompt_hash: str = ""
    execution_mode: str = ""
    planning_count: int = 0
    tool_count: int = 0
    llm_count: int = 0


@dataclass
class LLMMetric:
    request_id: str
    caller_component: str
    caller_function: str
    prompt_size: int
    response_size: int
    duration: float
    success: bool
    error_message: str = ""


@dataclass
class MemoryMetric:
    request_id: str
    component: str
    operation: str
    retrieval_count: int
    duration: float
    records_scanned: int
    records_returned: int


@dataclass
class ToolMetric:
    request_id: str
    tool_name: str
    execution_duration: float
    success: bool
    caller_component: str
    error_message: str = ""


@dataclass
class PlanningMetric:
    request_id: str
    planner_name: str
    duration: float
    steps_generated: int
    steps_executed: int


@dataclass
class HTTPMetric:
    request_id: str
    url: str
    method: str
    duration: float
    success: bool
    response_size: int
    status_code: int


@dataclass
class StartupMetric:
    component_name: str
    duration: float
    timestamp: float


class RuntimeProfiler:
    """
    Singleton profiler for collecting runtime metrics.
    Thread-safe for concurrent execution.
    """
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._request_context = threading.local()
        self._metrics: List[Dict] = []
        self._lock = threading.Lock()

    def _normalize_prompt(self, prompt: str) -> str:
        """Normalize prompt for hashing (lowercase, strip whitespace)."""
        return " ".join(prompt.lower().strip().split())

    def start_request(self, intent: str, component: str = "main", original_prompt: str = "") -> str:
        """Start a new request context and return request ID."""
        request_id = str(uuid.uuid4())
        self._request_context.request_id = request_id
        self._request_context.intent = intent
        self._request_context.component = component
        self._request_context.start_timestamp = time.time()
        self._request_context.original_prompt = original_prompt
        self._request_context.normalized_prompt_hash = hashlib.sha256(
            self._normalize_prompt(original_prompt).encode()
        ).hexdigest()[:16]
        self._request_context.execution_mode = intent
        self._request_context.planning_count = 0
        self._request_context.tool_count = 0
        self._request_context.llm_count = 0
        return request_id

    def end_request(self, response_size: int = 0) -> Optional[RequestMetric]:
        """End current request and record metric."""
        if not hasattr(self._request_context, 'request_id'):
            return None

        request_id = self._request_context.request_id
        intent = self._request_context.intent
        component = self._request_context.component
        start_timestamp = self._request_context.start_timestamp
        end_timestamp = time.time()
        original_prompt = getattr(self._request_context, 'original_prompt', "")
        normalized_prompt_hash = getattr(self._request_context, 'normalized_prompt_hash', "")
        execution_mode = getattr(self._request_context, 'execution_mode', "")
        planning_count = getattr(self._request_context, 'planning_count', 0)
        tool_count = getattr(self._request_context, 'tool_count', 0)
        llm_count = getattr(self._request_context, 'llm_count', 0)

        metric = RequestMetric(
            request_id=request_id,
            intent=intent,
            start_timestamp=start_timestamp,
            end_timestamp=end_timestamp,
            total_runtime=end_timestamp - start_timestamp,
            final_response_size=response_size,
            component=component,
            original_prompt=original_prompt,
            normalized_prompt_hash=normalized_prompt_hash,
            execution_mode=execution_mode,
            planning_count=planning_count,
            tool_count=tool_count,
            llm_count=llm_count
        )

        self._record_metric("request", asdict(metric))
        return metric

    def get_current_request_id(self) -> Optional[str]:
        """Get current request ID from context."""
        return getattr(self._request_context, 'request_id', None)

    def record_llm_call(
        self,
        caller_component: str,
        caller_function: str,
        prompt: str,
        response: str,
        duration: float,
        success: bool,
        error_message: str = ""
    ):
        """Record an LLM call metric."""
        request_id = self.get_current_request_id()
        if not request_id:
            return

        metric = LLMMetric(
            request_id=request_id,
            caller_component=caller_component,
            caller_function=caller_function,
            prompt_size=len(prompt),
            response_size=len(response),
            duration=duration,
            success=success,
            error_message=error_message
        )
        self._record_metric("llm", asdict(metric))
        
        # Increment LLM counter
        if hasattr(self._request_context, 'llm_count'):
            self._request_context.llm_count += 1

    def record_memory_operation(
        self,
        component: str,
        operation: str,
        duration: float,
        records_scanned: int,
        records_returned: int
    ):
        """Record a memory operation metric."""
        request_id = self.get_current_request_id()
        if not request_id:
            return

        metric = MemoryMetric(
            request_id=request_id,
            component=component,
            operation=operation,
            retrieval_count=1,
            duration=duration,
            records_scanned=records_scanned,
            records_returned=records_returned
        )
        self._record_metric("memory", asdict(metric))

    def record_tool_execution(
        self,
        tool_name: str,
        duration: float,
        success: bool,
        caller_component: str,
        error_message: str = ""
    ):
        """Record a tool execution metric."""
        request_id = self.get_current_request_id()
        if not request_id:
            return

        metric = ToolMetric(
            request_id=request_id,
            tool_name=tool_name,
            execution_duration=duration,
            success=success,
            caller_component=caller_component,
            error_message=error_message
        )
        self._record_metric("tool", asdict(metric))
        
        # Increment tool counter
        if hasattr(self._request_context, 'tool_count'):
            self._request_context.tool_count += 1

    def record_planning(
        self,
        planner_name: str,
        duration: float,
        steps_generated: int,
        steps_executed: int
    ):
        """Record a planning metric."""
        request_id = self.get_current_request_id()
        if not request_id:
            return

        metric = PlanningMetric(
            request_id=request_id,
            planner_name=planner_name,
            duration=duration,
            steps_generated=steps_generated,
            steps_executed=steps_executed
        )
        self._record_metric("planning", asdict(metric))
        
        # Increment planning counter
        if hasattr(self._request_context, 'planning_count'):
            self._request_context.planning_count += 1

    def record_http_call(
        self,
        url: str,
        method: str,
        duration: float,
        success: bool,
        response_size: int,
        status_code: int
    ):
        """Record an HTTP call metric."""
        request_id = self.get_current_request_id()
        if not request_id:
            return

        metric = HTTPMetric(
            request_id=request_id,
            url=url,
            method=method,
            duration=duration,
            success=success,
            response_size=response_size,
            status_code=status_code
        )
        self._record_metric("http", asdict(metric))

    def record_startup(self, component_name: str, duration: float):
        """Record a startup metric (not tied to request)."""
        metric = StartupMetric(
            component_name=component_name,
            duration=duration,
            timestamp=time.time()
        )
        self._record_metric("startup", asdict(metric))

    def _record_metric(self, metric_type: str, metric_data: Dict):
        """Thread-safe metric recording."""
        with self._lock:
            entry = {
                "metric_type": metric_type,
                "timestamp": time.time(),
                "data": metric_data
            }
            self._metrics.append(entry)
            # Write to file immediately for durability
            self._write_to_file(entry)

    def _write_to_file(self, entry: Dict):
        """Write metric entry to file."""
        try:
            with open(METRICS_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception as e:
            print(f"[RuntimeProfiler] Failed to write metric: {e}")

    def get_metrics(self) -> List[Dict]:
        """Get all collected metrics."""
        with self._lock:
            return self._metrics.copy()

    def get_metrics_by_type(self, metric_type: str) -> List[Dict]:
        """Get metrics of specific type."""
        with self._lock:
            return [m for m in self._metrics if m["metric_type"] == metric_type]

    def clear_metrics(self):
        """Clear all metrics."""
        with self._lock:
            self._metrics.clear()
            if os.path.exists(METRICS_FILE):
                os.remove(METRICS_FILE)

    def generate_report(self) -> Dict:
        """Generate summary report from collected metrics."""
        metrics = self.get_metrics()
        report = {
            "total_metrics": len(metrics),
            "by_type": {},
            "slowest_operations": [],
            "most_frequent_operations": [],
            "llm_stats": {},
            "memory_stats": {},
            "tool_stats": {},
            "startup_stats": {}
        }

        # Count by type
        for metric in metrics:
            metric_type = metric["metric_type"]
            report["by_type"][metric_type] = report["by_type"].get(metric_type, 0) + 1

        # Slowest operations (all metrics with duration)
        operations_with_duration = []
        for metric in metrics:
            data = metric["data"]
            duration = None
            operation_name = metric["metric_type"]

            if metric_type := metric["metric_type"]:
                if metric_type == "llm":
                    duration = data.get("duration")
                    operation_name = f"{data.get('caller_component')}.{data.get('caller_function')}"
                elif metric_type == "memory":
                    duration = data.get("duration")
                    operation_name = f"{data.get('component')}.{data.get('operation')}"
                elif metric_type == "tool":
                    duration = data.get("execution_duration")
                    operation_name = data.get("tool_name")
                elif metric_type == "planning":
                    duration = data.get("duration")
                    operation_name = data.get("planner_name")
                elif metric_type == "http":
                    duration = data.get("duration")
                    operation_name = data.get("url")
                elif metric_type == "startup":
                    duration = data.get("duration")
                    operation_name = data.get("component_name")

            if duration is not None:
                operations_with_duration.append({
                    "operation": operation_name,
                    "duration": duration,
                    "metric_type": metric_type,
                    "timestamp": metric["timestamp"]
                })

        # Sort by duration
        operations_with_duration.sort(key=lambda x: x["duration"], reverse=True)
        report["slowest_operations"] = operations_with_duration[:20]

        # Most frequent operations
        operation_counts = {}
        for metric in metrics:
            operation_name = metric["metric_type"]
            data = metric["data"]

            if metric_type := metric["metric_type"]:
                if metric_type == "llm":
                    operation_name = f"{data.get('caller_component')}.{data.get('caller_function')}"
                elif metric_type == "tool":
                    operation_name = data.get("tool_name")
                elif metric_type == "memory":
                    operation_name = f"{data.get('component')}.{data.get('operation')}"

            operation_counts[operation_name] = operation_counts.get(operation_name, 0) + 1

        most_frequent = sorted(operation_counts.items(), key=lambda x: x[1], reverse=True)
        report["most_frequent_operations"] = [
            {"operation": op, "count": count} for op, count in most_frequent[:20]
        ]

        # LLM statistics
        llm_metrics = [m["data"] for m in metrics if m["metric_type"] == "llm"]
        if llm_metrics:
            report["llm_stats"] = {
                "total_calls": len(llm_metrics),
                "successful_calls": sum(1 for m in llm_metrics if m["success"]),
                "failed_calls": sum(1 for m in llm_metrics if not m["success"]),
                "average_duration": sum(m["duration"] for m in llm_metrics) / len(llm_metrics),
                "average_prompt_size": sum(m["prompt_size"] for m in llm_metrics) / len(llm_metrics),
                "average_response_size": sum(m["response_size"] for m in llm_metrics) / len(llm_metrics),
                "slowest_call": max(llm_metrics, key=lambda x: x["duration"]),
                "by_caller": {}
            }
            for m in llm_metrics:
                caller = f"{m['caller_component']}.{m['caller_function']}"
                if caller not in report["llm_stats"]["by_caller"]:
                    report["llm_stats"]["by_caller"][caller] = {"count": 0, "total_duration": 0}
                report["llm_stats"]["by_caller"][caller]["count"] += 1
                report["llm_stats"]["by_caller"][caller]["total_duration"] += m["duration"]

        # Memory statistics
        memory_metrics = [m["data"] for m in metrics if m["metric_type"] == "memory"]
        if memory_metrics:
            report["memory_stats"] = {
                "total_retrievals": len(memory_metrics),
                "average_duration": sum(m["duration"] for m in memory_metrics) / len(memory_metrics),
                "total_records_scanned": sum(m["records_scanned"] for m in memory_metrics),
                "total_records_returned": sum(m["records_returned"] for m in memory_metrics),
                "largest_scan": max(memory_metrics, key=lambda x: x["records_scanned"]),
                "by_component": {}
            }
            for m in memory_metrics:
                component = m["component"]
                if component not in report["memory_stats"]["by_component"]:
                    report["memory_stats"]["by_component"][component] = {"count": 0, "total_duration": 0}
                report["memory_stats"]["by_component"][component]["count"] += 1
                report["memory_stats"]["by_component"][component]["total_duration"] += m["duration"]

        # Tool statistics
        tool_metrics = [m["data"] for m in metrics if m["metric_type"] == "tool"]
        if tool_metrics:
            report["tool_stats"] = {
                "total_executions": len(tool_metrics),
                "successful_executions": sum(1 for m in tool_metrics if m["success"]),
                "failed_executions": sum(1 for m in tool_metrics if not m["success"]),
                "average_duration": sum(m["execution_duration"] for m in tool_metrics) / len(tool_metrics),
                "most_used": {},
                "slowest": max(tool_metrics, key=lambda x: x["execution_duration"])
            }
            for m in tool_metrics:
                tool = m["tool_name"]
                if tool not in report["tool_stats"]["most_used"]:
                    report["tool_stats"]["most_used"][tool] = {"count": 0, "total_duration": 0}
                report["tool_stats"]["most_used"][tool]["count"] += 1
                report["tool_stats"]["most_used"][tool]["total_duration"] += m["execution_duration"]

        # Startup statistics
        startup_metrics = [m["data"] for m in metrics if m["metric_type"] == "startup"]
        if startup_metrics:
            report["startup_stats"] = {
                "total_startup_time": sum(m["duration"] for m in startup_metrics),
                "component_times": {m["component_name"]: m["duration"] for m in startup_metrics}
            }

        return report


# Global profiler instance
profiler = RuntimeProfiler()


# Decorators for easy instrumentation
def profile_llm(caller_component: str):
    """Decorator to profile LLM calls."""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            start = time.time()
            prompt = str(args[0]) if args else ""
            success = True
            error_message = ""
            response = ""
            try:
                response = func(*args, **kwargs)
                return response
            except Exception as e:
                success = False
                error_message = str(e)
                raise
            finally:
                duration = time.time() - start
                profiler.record_llm_call(
                    caller_component=caller_component,
                    caller_function=func.__name__,
                    prompt=prompt,
                    response=str(response),
                    duration=duration,
                    success=success,
                    error_message=error_message
                )
        return wrapper
    return decorator


def profile_tool(tool_name: str, caller_component: str):
    """Decorator to profile tool execution."""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            start = time.time()
            success = True
            error_message = ""
            try:
                response = func(*args, **kwargs)
                return response
            except Exception as e:
                success = False
                error_message = str(e)
                raise
            finally:
                duration = time.time() - start
                profiler.record_tool_execution(
                    tool_name=tool_name,
                    duration=duration,
                    success=success,
                    caller_component=caller_component,
                    error_message=error_message
                )
        return wrapper
    return decorator


def profile_memory(component: str, operation: str):
    """Decorator to profile memory operations."""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            start = time.time()
            records_scanned = 0
            records_returned = 0
            try:
                result = func(*args, **kwargs)
                # Try to extract record counts from result
                if isinstance(result, (list, dict)):
                    records_returned = len(result) if isinstance(result, list) else 1
                return result
            except Exception as e:
                raise
            finally:
                duration = time.time() - start
                profiler.record_memory_operation(
                    component=component,
                    operation=operation,
                    duration=duration,
                    records_scanned=records_scanned,
                    records_returned=records_returned
                )
        return wrapper
    return decorator


def profile_planning(planner_name: str):
    """Decorator to profile planning operations."""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            start = time.time()
            steps_generated = 0
            steps_executed = 0
            try:
                result = func(*args, **kwargs)
                # Try to extract step counts from result
                if isinstance(result, list):
                    steps_generated = len(result)
                return result
            except Exception as e:
                raise
            finally:
                duration = time.time() - start
                profiler.record_planning(
                    planner_name=planner_name,
                    duration=duration,
                    steps_generated=steps_generated,
                    steps_executed=steps_executed
                )
        return wrapper
    return decorator


@contextmanager
def profile_http(url: str, method: str = "GET"):
    """Context manager to profile HTTP calls."""
    start = time.time()
    success = True
    response_size = 0
    status_code = 0
    try:
        yield
    except Exception as e:
        success = False
        raise
    finally:
        duration = time.time() - start
        profiler.record_http_call(
            url=url,
            method=method,
            duration=duration,
            success=success,
            response_size=response_size,
            status_code=status_code
        )


@contextmanager
def profile_component(component_name: str):
    """Context manager to profile component startup."""
    start = time.time()
    try:
        yield
    finally:
        duration = time.time() - start
        profiler.record_startup(component_name, duration)
