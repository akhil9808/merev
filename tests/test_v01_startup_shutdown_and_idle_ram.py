"""Focused MEREV v0.1 startup, shutdown, health, idle-RAM, memory, tool, and recovery validation."""

from __future__ import annotations

import os
import sys
from unittest.mock import patch

from fastapi.testclient import TestClient


def test_backend_startup_health_idle_ram_and_clean_shutdown(monkeypatch):
    monkeypatch.setenv("MEREV_DISABLE_STARTUP_RECOVERY", "1")
    monkeypatch.setenv("MEREV_MEMORY_BUDGET_GB", "4.0")

    import server.main as main_mod
    from types import SimpleNamespace

    offline_ollama = SimpleNamespace(
        backend_id="ollama",
        endpoint="http://127.0.0.1:11434",
        reachable=False,
        installed_models=[],
    )

    with patch("core.local_intelligence.local_model_discovery.LocalModelDiscovery.probe_ollama", return_value=offline_ollama):
        with TestClient(main_mod.app) as client:
            resp = client.get("/api/health")
            assert resp.status_code == 200
            data = resp.json()
            assert data["components"]["api"] == "healthy"
            assert data["components"]["core_runtime"] == "healthy"
            assert data["components"]["memory"] == "healthy"
            assert data["components"]["tools"] == "healthy"
            assert data["components"]["cognitive_llm"] == "unreachable"

            # Heavy AI libs must remain unloaded during idle boot + /api/health
            for heavy in ("torch", "transformers", "sentence_transformers", "cv2", "paddleocr", "playwright", "faster_whisper"):
                assert heavy not in sys.modules, f"{heavy} should remain lazy on idle boot"

    # After TestClient lifespan exit, scheduler poller should be stopped
    from server.bridge_instance import kernel
    rk = kernel.container.get("runtime_kernel")
    assert rk._is_scheduler_poller_running() is False
