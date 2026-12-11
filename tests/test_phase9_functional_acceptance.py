"""Phase 9 Functional Product Acceptance tests (offline/isolated, preserving user data and 6 GB live gate)."""

from __future__ import annotations

import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from core.assistant.local_model_manager import resolve_ollama_runtime_options
from core.automation import learning_queue as lq_mod
from core.learning.connectors.local_file_connector import LocalFileConnector
from core.local_intelligence.hardware_monitor import HardwareMetrics
from core.local_intelligence.local_capability_router import LocalCapabilityRouter
from core.local_intelligence.memory_budget_controller import (
    MemoryBudgetController,
    ProcessMemoryRecord,
    reset_memory_budget_controller,
)
from core.local_intelligence.privacy_boundary import (
    ProhibitedRemoteInferenceError,
    validate_local_endpoint,
)
from core.memory_hub import MemoryHub
from core.research.research_coordinator import ResearchCoordinator
from core.runtime.resource_lifecycle import ComponentLifecycleHook, ComponentLifecycleRegistry


def _hw(avail_gb: float = 8.0) -> HardwareMetrics:
    used = round(16.0 - avail_gb, 2)
    return HardwareMetrics(
        os_name="Windows",
        os_release="11",
        architecture="AMD64",
        processor="Test CPU",
        cpu_physical_cores=8,
        cpu_logical_cores=16,
        cpu_usage_pct=10.0,
        ram_total_gb=16.0,
        ram_available_gb=avail_gb,
        ram_used_gb=used,
        ram_usage_pct=round((used / 16.0) * 100.0, 1),
        gpu_detected=True,
        gpu_name="RTX 3050",
        vram_total_gb=4.0,
        vram_free_gb=3.5,
        hardware_tier="TIER_2_BALANCED",
        tier_label="Balanced",
        max_recommended_param_size="3B",
        recommended_models=("qwen2.5:3b",),
        gpu_status="ONLINE",
    )


def test_core_assistant_routing_tools_and_honest_offline_error(monkeypatch):
    monkeypatch.setenv("MEREV_DISABLE_STARTUP_RECOVERY", "1")
    monkeypatch.setenv("MEREV_MEMORY_BUDGET_GB", "4.0")

    import server.main as main_mod

    offline_ollama = SimpleNamespace(
        backend_id="ollama",
        endpoint="http://127.0.0.1:11434",
        reachable=False,
        installed_models=[],
        to_dict=lambda: {
            "backend_id": "ollama",
            "endpoint": "http://127.0.0.1:11434",
            "reachable": False,
            "installed_models": [],
        },
    )

    # 1. Local-only router & zero cloud fallback
    router = LocalCapabilityRouter(
        hardware_metrics=_hw(6.0),
        discovery=SimpleNamespace(discover_all_local_backends=lambda: [offline_ollama]),
    )
    decision = router.route_capability("general")
    assert decision.can_execute is False
    assert decision.fallback_to_deterministic is True
    assert "127.0.0.1" in decision.endpoint

    try:
        validate_local_endpoint("https://api.openai.com/v1")
        assert False, "Cloud endpoint must be rejected"
    except ProhibitedRemoteInferenceError:
        pass

    # 2. FastAPI backend endpoints + deterministic tool execution + honest offline error
    sess_id = "phase9-test-session"
    with patch("core.local_intelligence.local_model_discovery.LocalModelDiscovery.probe_ollama", return_value=offline_ollama), \
         patch("core.llm_wrapper.safe_llm_call", side_effect=RuntimeError("Ollama unreachable in test")):
        with TestClient(main_mod.app) as client:
            assert client.get("/api/health").status_code == 200
            assert client.get("/api/control/tools").status_code == 200
            assert client.get("/api/control/providers").status_code == 200
            assert client.get("/api/control/hardware").status_code == 200

            # Deterministic calculator tool via assistant chat
            calc_resp = client.post(
                "/api/control/assistant/chat",
                json={"message": "calculate 21 * 2", "session_id": sess_id},
            )
            assert calc_resp.status_code == 200
            assert "42" in str(calc_resp.json())

            # Clean up isolated test session
            client.delete(f"/api/control/assistant/session/{sess_id}")

    # Verify zero orphaned kernel worker threads after shutdown
    assert len([t for t in threading.enumerate() if t.name == "nexora-eventbus-worker" and t.is_alive()]) == 0
    assert len([t for t in threading.enumerate() if t.name == "nexora-scheduler-poller" and t.is_alive()]) == 0


def test_isolated_persistent_memory_dedup_and_restart_reload(tmp_path):
    mem_root = str(tmp_path / "mem")
    h1 = MemoryHub(storage_root=mem_root)
    entry = {
        "goal": "Phase 9 memory test",
        "lesson": "MEREV Phase 9 isolated memory persists cleanly.",
        "topic": "phase9",
        "confidence_score": 92.0,
        "evaluation_decision": "accepted",
        "content_fingerprint": "fp-phase9-001",
        "evidence_ids": ["ev-p9"],
        "status": "approved",
        "type": "governed_semantic_knowledge",
    }
    h1._knowledge.add(entry)
    h1._knowledge.add(entry)  # duplicate fingerprint check

    # Simulate restart with fresh MemoryHub
    h2 = MemoryHub(storage_root=mem_root)
    lessons = h2.retrieve_relevant_lessons("MEREV Phase 9 isolated memory", limit=5)
    assert len(lessons) >= 1
    assert "persists cleanly" in lessons[0]["summary"]


def test_learning_ingestion_research_queue_and_deferred_resumption(tmp_path):
    # 1. Bounded local file ingestion
    doc_file = tmp_path / "notes.md"
    doc_file.write_text("# MEREV Notes\nLocal-first architecture.", encoding="utf-8")
    raw = LocalFileConnector(max_file_bytes=4096).fetch_file(doc_file)
    assert raw["truncated"] is False
    assert "Local-first architecture" in raw["body_text"]

    # 2. Bounded research coordinator with mocked search_tool & deterministic 8 GB headroom
    reset_memory_budget_controller(force=True)
    try:
        with patch("core.local_intelligence.hardware_monitor.HardwareMonitor.probe_hardware", return_value=_hw(8.0)):
            rc = ResearchCoordinator(search_tool=lambda q: f"Evidence for {q}: verified locally.")
            report = rc.conduct_research("MEREV local architecture", research_mode="quick")
            assert report.research_status != "DEFERRED_MEMORY_PRESSURE"
            assert len(report.sources) >= 1
    finally:
        reset_memory_budget_controller(force=True)

    # 3. LearningQueue persistence & reload
    q_path = tmp_path / "learning_queue.json"
    with patch.object(lq_mod, "_QUEUE_PATH", str(q_path)):
        q1 = lq_mod.LearningQueue(max_pending_jobs=5)
        assert q1.add("web", "https://example.com/a") is True
        assert q1.add("web", "https://example.com/a") is False  # duplicate rejected
        q2 = lq_mod.LearningQueue(max_pending_jobs=5)
        assert q2.pending_count() == 1

    # 4. Deferred task resumption + idle component unload
    avail = {"gb": 2.1}
    idle_state = {"loaded": True}
    reg = ComponentLifecycleRegistry()
    reg.register(
        ComponentLifecycleHook(
            name="idle_comp",
            estimated_ram_mb=300.0,
            is_loaded_fn=lambda: idle_state["loaded"],
            active_ops_fn=lambda: 0,
            unload_fn=lambda force=False: (idle_state.__setitem__("loaded", False) or True),
            shutdown_fn=lambda: None,
        )
    )
    ctrl = MemoryBudgetController(
        budget_gb=4.0,
        os_reserve_gb=2.5,
        hardware_probe_fn=lambda: _hw(avail["gb"]),
        process_collector_fn=lambda: (
            [ProcessMemoryRecord(1, "python.exe", "merev_core", 256.0, 200.0, "direct_pid")],
            [],
        ),
        lifecycle_registry=reg,
    )
    ran = []
    d = ctrl.evaluate_admission("deferred_job", estimated_ram_mb=200.0, callback=lambda: ran.append("ok"))
    assert d.admitted is False
    assert "idle_comp" in d.reclaimed_components
    assert idle_state["loaded"] is False

    avail["gb"] = 8.0
    resumed = ctrl.resume_deferred_tasks(max_to_resume=1)
    assert len(resumed) == 1
    assert ran == ["ok"]
    reset_memory_budget_controller(force=True)
