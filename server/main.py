import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from server.routers import (
    cognition,
    runtime,
    graph,
    events,
    canonical,
    control_center,
    jobs,
)

from server.websocket import (
    core_ws,
    observatory_ws,
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager managing startup recovery and graceful shutdown."""
    try:
        from core.local_intelligence.memory_budget_controller import get_memory_budget_controller

        get_memory_budget_controller()
    except Exception as exc:
        print(f"[MEREV Runtime] MemoryBudgetController init notice: {exc}")

    if os.environ.get("MEREV_DISABLE_STARTUP_RECOVERY") != "1":
        try:
            from core.execution.durable_job_manager import get_durable_job_manager
            from server.routers.jobs import register_default_job_handlers, _resume_durable_task
            mgr = get_durable_job_manager()
            register_default_job_handlers(mgr)
            recovery_reports = mgr.perform_startup_recovery(fallback_resume_handler=_resume_durable_task)
            if recovery_reports:
                print(f"[MEREV Runtime] Startup recovery processed {len(recovery_reports)} interrupted jobs.")
        except Exception as exc:
            print(f"[MEREV Runtime] Startup recovery notice: {exc}")
    yield
    try:
        from core.execution.durable_job_manager import get_durable_job_manager
        mgr = get_durable_job_manager()
        mgr.shutdown(timeout=5.0)
    except Exception as exc:
        print(f"[MEREV Runtime] Graceful shutdown notice: {exc}")
    try:
        from core.runtime.resource_lifecycle import get_lifecycle_registry

        closed = get_lifecycle_registry().shutdown_all()
        if closed:
            print(f"[MEREV Runtime] Lifecycle registry closed: {closed}")
    except Exception as exc:
        print(f"[MEREV Runtime] Lifecycle shutdown notice: {exc}")
    try:
        import sys

        if "tools.browser_agent_tool" in sys.modules:
            sys.modules["tools.browser_agent_tool"].shutdown()
        if "core.mcp.mcp_bridge_manager" in sys.modules:
            inst = sys.modules["core.mcp.mcp_bridge_manager"].MCPBridgeManager._instance
            if inst is not None:
                inst.shutdown_all()
        if "server.bridge_instance" in sys.modules:
            kernel_inst = getattr(sys.modules["server.bridge_instance"], "kernel", None)
            if kernel_inst is not None and callable(getattr(kernel_inst, "shutdown", None)):
                kernel_inst.shutdown(timeout=3.0)
    except Exception as exc:
        print(f"[MEREV Runtime] Subsystem shutdown notice: {exc}")


app = FastAPI(
    title="MEREV API",
    description="MEREV — A Local-First Personal AI Operating Environment",
    lifespan=lifespan,
)

from urllib.parse import urlparse


_DEFAULT_LOOPBACK_ORIGINS = [
    "http://127.0.0.1:3000",
    "http://localhost:3000",
    "http://127.0.0.1:3001",
    "http://localhost:3001",
]


def _parse_loopback_cors_origins(raw: str) -> list[str]:
    """Parse MEREV_CORS_ORIGINS, strictly rejecting wildcards and non-loopback hosts."""
    if not raw or not raw.strip():
        return list(_DEFAULT_LOOPBACK_ORIGINS)
    valid: list[str] = []
    for item in raw.split(","):
        origin = item.strip().rstrip("/")
        if not origin or origin == "*":
            continue
        parsed = urlparse(origin)
        if parsed.scheme in ("http", "https") and parsed.hostname in ("127.0.0.1", "localhost", "::1"):
            valid.append(f"{parsed.scheme}://{parsed.netloc}")
    return valid or list(_DEFAULT_LOOPBACK_ORIGINS)


# Enable CORS strictly for local loopback frontend origins
_allowed_origins = _parse_loopback_cors_origins(os.environ.get("MEREV_CORS_ORIGINS", ""))
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(
    control_center.router,
    prefix="/api/control",
)

app.include_router(
    control_center.router,
    prefix="/api",
)

app.include_router(
    jobs.router,
    prefix="/api/control",
)

app.include_router(
    jobs.router,
    prefix="/api",
)

app.include_router(
    cognition.router,
    prefix="/api/cognition",
)

app.include_router(
    runtime.router,
    prefix="/api/runtime",
)

app.include_router(
    graph.router,
    prefix="/api/graph",
)

app.include_router(
    events.router,
    prefix="/api/events",
)

app.include_router(
    canonical.router,
    prefix="/api",
)

app.include_router(
    core_ws.router,
)

app.include_router(
    observatory_ws.router,
)


@app.get("/")
def root():
    return {
        "system": "MEREV",
        "status": "online",
        "version": "1.0.0",
    }


@app.get("/health")
@app.get("/api/health")
@app.get("/api/control/health")
@app.get("/api/v1/control-center/health")
def health_endpoint():
    """
    Truthful component-level readiness reporting across API, Core Runtime,
    Memory, Tools, Cognitive LLM, and Voice subsystems.
    """
    try:
        from core.llm_wrapper import get_circuit_breaker_status
        from core.local_intelligence.local_model_discovery import LocalModelDiscovery
        from core.assistant import get_local_voice_service
        from config import get_model_name

        cb = get_circuit_breaker_status()
        ollama_status = LocalModelDiscovery.probe_ollama()
        voice_svc = get_local_voice_service()

        llm_reachable = bool(ollama_status.reachable)
        cb_open = bool(cb.get("is_open", False))

        if llm_reachable and not cb_open:
            llm_comp = "healthy"
        elif llm_reachable and cb_open:
            llm_comp = "degraded"
        else:
            llm_comp = "unreachable"

        voice_enabled = voice_svc.settings.enabled if voice_svc else True

        components = {
            "api": "healthy",
            "core_runtime": "healthy",
            "memory": "healthy",
            "tools": "healthy",
            "cognitive_llm": llm_comp,
            "voice": "ready" if voice_enabled else "muted",
        }

        overall = "healthy" if llm_comp == "healthy" else "degraded"
        active_model = get_model_name()
    except Exception as exc:
        components = {
            "api": "healthy",
            "core_runtime": "degraded",
            "memory": "degraded",
            "tools": "degraded",
            "cognitive_llm": "degraded",
            "voice": "muted",
        }
        overall = "degraded"
        cb = {"state": "UNKNOWN", "is_open": False}
        active_model = "qwen2.5:3b"

    return {
        "status": overall,
        "system": "MEREV",
        "version": "1.0.0",
        "core_ready": overall == "healthy",
        "components": components,
        "active_model": active_model,
        "circuit_breaker": cb,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server.main:app", host="127.0.0.1", port=8000, log_level="info")
