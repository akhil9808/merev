import time
from typing import Any
from config import get_model_name, get_config
from core.runtime_profiler import profiler
from providers import CallPayload
from core.provider_runtime_registry import ProviderRuntimeRegistry, build_default_provider_runtime_registry
from prompts import load_system_prompt
from core.local_intelligence.privacy_boundary import validate_local_endpoint
from core.assistant.local_model_manager import (
    ModelLifecycleState,
    get_local_model_manager,
    resolve_ollama_runtime_options,
)

MAX_RETRIES = get_config().execution.max_retries
RETRY_DELAY = get_config().execution.retry_delay_seconds

# =====================================================================
# CIRCUIT BREAKER STATE
# =====================================================================
_CIRCUIT_STATE = {
    "is_open": False,
    "tripped_at": 0.0,
    "consecutive_failures": 0,
    "cooldown_seconds": 30.0,
    "failure_threshold": 4,
    "last_error": "",
}


def get_circuit_breaker_status() -> dict:
    """Return circuit breaker diagnostic snapshot."""
    now = time.time()
    is_open = _CIRCUIT_STATE["is_open"]
    if is_open and (now - _CIRCUIT_STATE["tripped_at"] > _CIRCUIT_STATE["cooldown_seconds"]):
        return {
            "state": "HALF_OPEN",
            "is_open": False,
            "consecutive_failures": _CIRCUIT_STATE["consecutive_failures"],
            "last_error": _CIRCUIT_STATE["last_error"],
        }
    return {
        "state": "OPEN" if is_open else "CLOSED",
        "is_open": is_open,
        "consecutive_failures": _CIRCUIT_STATE["consecutive_failures"],
        "last_error": _CIRCUIT_STATE["last_error"],
    }


def reset_circuit_breaker() -> None:
    """Explicitly reset the circuit breaker."""
    _CIRCUIT_STATE["is_open"] = False
    _CIRCUIT_STATE["tripped_at"] = 0.0
    _CIRCUIT_STATE["consecutive_failures"] = 0
    _CIRCUIT_STATE["last_error"] = ""


def safe_llm_call(
    prompt: str,
    retries: int = MAX_RETRIES,
    provider_runtime: ProviderRuntimeRegistry | None = None,
    capability_type: str = "LLMChat",
    timeout: float = 90.0,
    model: str | None = None,
    chat_history: list[dict[str, str]] | None = None,
    num_predict: int | None = None,
) -> str:
    """
    Safe LLM call with retry, exponential backoff, circuit breaking,
    and capability-based provider resolution.
    Returns response string or raises RuntimeError after all retries fail.
    """
    now = time.time()
    if _CIRCUIT_STATE["is_open"]:
        if (now - _CIRCUIT_STATE["tripped_at"]) < _CIRCUIT_STATE["cooldown_seconds"]:
            raise RuntimeError(
                f"LLM circuit breaker is OPEN (cooldown active). Last error: {_CIRCUIT_STATE['last_error']}"
            )
        _CIRCUIT_STATE["is_open"] = False

    runtime = (
        provider_runtime
        if provider_runtime is not None
        else build_default_provider_runtime_registry()
    )

    try:
        _provider = runtime.select_capability(capability_type)
    except Exception:
        _provider = runtime.select_capability("LLMChat")

    last_error = None
    delay = RETRY_DELAY
    start_time = time.time()
    success = True
    error_message = ""
    response_content = ""

    # Get caller information for profiling
    import inspect
    caller_frame = inspect.currentframe().f_back
    caller_component = "unknown"
    caller_function = "unknown"
    if caller_frame:
        caller_function = caller_frame.f_code.co_name
        caller_module = caller_frame.f_globals.get('__name__', '')
        if caller_module:
            caller_component = caller_module.split('.')[-1] if '.' in caller_module else caller_module

    target_model = model or get_model_name()
    from core.runtime.resource_lifecycle import get_lifecycle_registry
    from core.local_intelligence.hardware_monitor import HardwareMonitor
    from core.local_intelligence.stage_b_gate import ADAPTIVE_GPU_MIN_VRAM_GB

    hw = HardwareMonitor.probe_hardware(use_cache=True)
    gpu_offload_viable = bool(
        hw.gpu_detected
        and hw.gpu_status == "ONLINE"
        and hw.vram_free_gb is not None
        and hw.vram_free_gb >= ADAPTIVE_GPU_MIN_VRAM_GB
    )
    est_ram_mb = 900.0 if gpu_offload_viable else 2048.0
    est_vram_mb = 2050.0 if gpu_offload_viable else 0.0

    with get_lifecycle_registry().admitted_operation(
        operation="ollama_llm_call",
        estimated_ram_mb=est_ram_mb,
        estimated_vram_mb=est_vram_mb,
        requires_llm=True,
    ) as lease:
        if not lease.admitted:
            raise RuntimeError(f"LLM call deferred by MemoryBudgetController: {lease.reason}")
        return _execute_llm_call_admitted(
            prompt=prompt,
            retries=retries,
            runtime=runtime,
            _provider=_provider,
            capability_type=capability_type,
            timeout=timeout,
            target_model=target_model,
            chat_history=chat_history,
            num_predict=num_predict,
            caller_component=caller_component,
            caller_function=caller_function,
            start_time=start_time,
        )


def _execute_llm_call_admitted(
    *,
    prompt: str,
    retries: int,
    runtime: Any,
    _provider: Any,
    capability_type: str,
    timeout: float,
    target_model: str,
    chat_history: list[dict[str, str]] | None,
    num_predict: int | None,
    caller_component: str,
    caller_function: str,
    start_time: float,
) -> str:
    last_error = None
    delay = RETRY_DELAY
    success = True
    error_message = ""
    response_content = ""
    mgr = get_local_model_manager()
    runtime_opts = resolve_ollama_runtime_options(model=target_model)
    cpu_fallback_forced = False

    for attempt in range(1, retries + 1):
        try:
            call_timeout = int(timeout)
            call_options = dict(runtime_opts["options"])
            if cpu_fallback_forced:
                call_options["num_gpu"] = 0
            if num_predict is not None:
                call_options["num_predict"] = int(num_predict)

            mgr.set_lifecycle_state(
                ModelLifecycleState.ACTIVE,
                target_model,
                "cpu_fallback" if cpu_fallback_forced else runtime_opts["offload_mode"],
            )
            response = _provider_response = _provider.execute_call(
                CallPayload(
                    operation="chat",
                    parameters={
                        "model": target_model,
                        "messages": (
                            [{"role": "system", "content": load_system_prompt()}]
                            + [
                                {"role": m["role"], "content": str(m["content"])}
                                for m in (chat_history or [])
                                if isinstance(m, dict) and "role" in m and "content" in m
                            ]
                            + [{"role": "user", "content": prompt}]
                        ),
                        "options": call_options,
                        "keep_alive": runtime_opts["keep_alive"],
                    },
                )
            )

            if not _provider_response.success:
                raise RuntimeError(
                    _provider_response.diagnostic
                    or _provider_response.error_code
                    or "Provider call failed."
                )

            response = _provider_response.data

            if not isinstance(
                response,
                dict,
            ):
                raise ValueError(
                    "Provider returned an invalid canonical response payload."
                )

            content = response.get(
                "content"
            )
            if content is None and isinstance(response.get("message"), dict):
                content = response["message"].get("content")

            if isinstance(
                content,
                str,
            ) and content.strip():
                response_content = content.strip()
                _CIRCUIT_STATE["consecutive_failures"] = 0
                _CIRCUIT_STATE["is_open"] = False
                _CIRCUIT_STATE["last_error"] = ""
                mgr.set_lifecycle_state(
                    ModelLifecycleState.MEMORY_PRESSURE if runtime_opts["memory_pressure"] else ModelLifecycleState.IDLE,
                    target_model,
                )
                break
            raise ValueError("Empty response from LLM")

        except Exception as e:
            last_error = e
            err_str = str(e).lower()
            is_gpu_alloc_error = (
                not cpu_fallback_forced
                and "num_gpu" not in call_options
                and any(tok in err_str for tok in ("cuda", "vram", "cublas", "gpu", "out of memory"))
            )
            if is_gpu_alloc_error:
                cpu_fallback_forced = True
                continue

            is_connection_error = any(
                conn_err in err_str
                for conn_err in ("connect", "refused", "timed out", "unreachable", "timeout")
            )
            if is_connection_error:
                _CIRCUIT_STATE["consecutive_failures"] += 1
                _CIRCUIT_STATE["last_error"] = str(e)
                if _CIRCUIT_STATE["consecutive_failures"] >= _CIRCUIT_STATE["failure_threshold"]:
                    _CIRCUIT_STATE["is_open"] = True
                    _CIRCUIT_STATE["tripped_at"] = time.time()
                    mgr.set_lifecycle_state(ModelLifecycleState.FAILED, target_model)
                    break

            if attempt < retries and not _CIRCUIT_STATE["is_open"]:
                time.sleep(delay)
                delay *= 2

    if not response_content:
        success = False
        error_message = str(last_error)
        mgr.set_lifecycle_state(ModelLifecycleState.FAILED, target_model)
        raise RuntimeError(f"LLM failed after {retries} attempts: {last_error}")

    # Record LLM metric
    duration = time.time() - start_time
    profiler.record_llm_call(
        caller_component=caller_component,
        caller_function=caller_function,
        prompt=prompt,
        response=response_content,
        duration=duration,
        success=success,
        error_message=error_message
    )

    return response_content
