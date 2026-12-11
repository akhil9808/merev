"""Tests for MEREV concurrent workload admission and recoverable failure handling."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from core.agentic import computer_control as cc_mod
from core.agentic.computer_control import LaptopControlEngine
from core.agentic.desktop_task_engine import DesktopTaskExecutor
from core.agentic.ui_perception import extract_text_from_image_region
from core.local_intelligence.hardware_monitor import HardwareMetrics
from core.local_intelligence.memory_budget_controller import MemoryBudgetController
from core.local_intelligence.stage_b_gate import evaluate_stage_b_gate
from core.runtime.resource_lifecycle import ComponentLifecycleRegistry


def _hw(ram_avail: float, vram_free: float = 2.8) -> HardwareMetrics:
    used = round(16.0 - ram_avail, 2)
    return HardwareMetrics(
        os_name="Windows",
        os_release="11",
        architecture="AMD64",
        processor="AMD Ryzen 7 5800H",
        cpu_physical_cores=8,
        cpu_logical_cores=16,
        cpu_usage_pct=25.0,
        ram_total_gb=16.0,
        ram_available_gb=ram_avail,
        ram_used_gb=used,
        ram_usage_pct=round((used / 16.0) * 100.0, 1),
        gpu_detected=True,
        gpu_name="RTX 3050",
        vram_total_gb=4.0,
        vram_free_gb=vram_free,
        hardware_tier="TIER_3_STANDARD",
        tier_label="Standard",
        max_recommended_param_size="3b",
        recommended_models=("qwen2.5:3b",),
        gpu_status="ONLINE",
    )


def test_leases_release_on_ollama_error_timeout_ocr_failure_and_cancellation(tmp_path):
    reg = ComponentLifecycleRegistry()
    ctrl = MemoryBudgetController(
        budget_gb=5.0,
        os_reserve_gb=2.5,
        hardware_probe_fn=lambda: _hw(6.5, 2.8),
        lifecycle_registry=reg,
        stage_b_gate_fn=lambda ram_available_gb, os_reserve_gb: evaluate_stage_b_gate(
            ram_available_gb=ram_available_gb,
            os_reserve_gb=os_reserve_gb,
            vram_free_gb=2.8,
            gpu_online=True,
        ),
    )

    # 1. Inference timeout / Ollama error releases lease cleanly
    with pytest.raises(TimeoutError):
        with reg.admitted_operation("ollama_llm_call", estimated_ram_mb=900.0, estimated_vram_mb=2050.0, requires_llm=True) as lease:
            assert lease.admitted is True
            assert len(ctrl._active_heavy_ops) == 1
            raise TimeoutError("Ollama request timed out")
    assert len(ctrl._active_heavy_ops) == 0

    # 2. OCR failure releases cie_ocr lease cleanly
    from PIL import Image

    img_p = str(tmp_path / "shot.png")
    Image.new("RGB", (40, 40), (255, 255, 255)).save(img_p)
    with patch("core.runtime.resource_lifecycle.get_lifecycle_registry", return_value=reg), patch(
        "core.agentic.ui_perception._RAPIDOCR_ENGINE", side_effect=RuntimeError("OCR engine crash")
    ):
        ocr_res = extract_text_from_image_region(img_p)
        assert ocr_res["available"] is False
        assert "OCR engine crash" in ocr_res["error"]
    assert len(ctrl._active_heavy_ops) == 0

    # 3. Cancelled background P3 task releases lease & does not leak
    with pytest.raises(RuntimeError, match="cancelled"):
        with reg.admitted_operation("background_learning_job", estimated_ram_mb=120.0, priority="p3") as p3_lease:
            assert p3_lease.admitted is True
            raise RuntimeError("Task cancelled")
    assert len(ctrl._active_heavy_ops) == 0


def test_p3_p2_pressure_deferral_and_recovery_when_ram_recovers():
    ram_state = {"avail": 4.1}
    reg = ComponentLifecycleRegistry()
    ctrl = MemoryBudgetController(
        budget_gb=4.0,
        os_reserve_gb=2.5,
        hardware_probe_fn=lambda: _hw(ram_state["avail"], 2.8),
        lifecycle_registry=reg,
        stage_b_gate_fn=lambda ram_available_gb, os_reserve_gb: evaluate_stage_b_gate(
            ram_available_gb=ram_available_gb,
            os_reserve_gb=os_reserve_gb,
            vram_free_gb=2.8,
            gpu_online=True,
        ),
    )

    # Under 4.1 GB: P3 paused, P2 admitted, P1 admitted
    assert ctrl.evaluate_admission("bg_learning", 120.0, priority="p3").admitted is False
    assert ctrl.evaluate_admission("on_demand_ocr", 120.0, priority="p2").admitted is True
    assert ctrl.evaluate_admission("interactive_chat", 120.0, priority="p1").admitted is True

    # Under 3.2 GB: P2 also deferred while P0 critical remains admitted
    ram_state["avail"] = 3.2
    assert ctrl.evaluate_admission("on_demand_ocr", 120.0, priority="p2").admitted is False
    assert ctrl.evaluate_admission("safety_stop", 10.0, priority="p0").admitted is True

    # Recovery to 5.0 GB: P3 and P2 resume
    ram_state["avail"] = 5.0
    assert ctrl.evaluate_admission("bg_learning", 120.0, priority="p3").admitted is True
    assert ctrl.evaluate_admission("on_demand_ocr", 120.0, priority="p2").admitted is True


def test_cie_interrupted_window_no_duplicate_retry(tmp_path):
    eng = LaptopControlEngine(screenshot_dir=str(tmp_path / "shots"), audit_log_path=str(tmp_path / "audit.jsonl"))
    executor = DesktopTaskExecutor(eng)

    with patch.object(
        eng,
        "execute_verified_action",
        return_value={
            "success": False,
            "verification_status": "failed",
            "reason": "Target window 'Notepad' disappeared during execution.",
            "evidence": {"source": "window_presence"},
        },
    ) as mock_exec, patch.object(eng, "execute_command", return_value={"windows": []}):
        res = executor.execute_task(
            structured_steps=[
                {
                    "action": "type_text",
                    "target": "Notepad",
                    "params": {"text": "No Duplicate"},
                    "expected_text": "No Duplicate",
                    "recovery_strategy": "refocus_only_if_empty",
                }
            ]
        )
        assert res["status"] == "failed"
        assert mock_exec.call_count == 1


def test_expired_resource_lease_safety_and_cleanup():
    import time

    reg = ComponentLifecycleRegistry()
    ctrl = MemoryBudgetController(
        budget_gb=5.0,
        os_reserve_gb=2.5,
        hardware_probe_fn=lambda: _hw(6.5, 2.8),
        lifecycle_registry=reg,
    )

    # Pinned lease exceeding short TTL must NOT silently evict while active, and releases cleanly on exit
    with reg.admitted_operation(
        "long_running_op",
        estimated_ram_mb=200.0,
        priority="high",
        reservation_ttl_seconds=0.05,
    ) as lease:
        assert lease.admitted is True
        time.sleep(0.08)
        # Still tracked as active while inside the context
        assert lease.reservation_id in ctrl._active_heavy_ops
    assert lease.reservation_id not in ctrl._active_heavy_ops
    assert len(ctrl._active_heavy_ops) == 0


def test_pressure_hysteresis_downgrade_and_clean_recovery():
    import time
    from core.local_intelligence.memory_budget_controller import BudgetMode

    ram_state = {"avail": 4.2}
    reg = ComponentLifecycleRegistry()
    ctrl = MemoryBudgetController(
        budget_gb=4.0,
        os_reserve_gb=2.5,
        recovery_window_seconds=0.02,
        hardware_probe_fn=lambda: _hw(ram_state["avail"], 2.8),
        lifecycle_registry=reg,
        stage_b_gate_fn=lambda ram_available_gb, os_reserve_gb: evaluate_stage_b_gate(
            ram_available_gb=ram_available_gb,
            os_reserve_gb=os_reserve_gb,
            vram_free_gb=2.8,
            gpu_online=True,
        ),
    )

    assert ctrl.get_profile().mode == BudgetMode.COMPACT

    # External RAM dip below 2.50 GB -> RESTRICTED; below 2.00 GB -> SURVIVAL
    ram_state["avail"] = 2.3
    ctrl.capture_snapshot()
    assert ctrl.get_profile().mode == BudgetMode.RESTRICTED

    ram_state["avail"] = 1.95
    ctrl.capture_snapshot()
    assert ctrl.get_profile().mode == BudgetMode.SURVIVAL
    assert ctrl.evaluate_admission("ollama_llm_call", 900.0, requires_llm=True).admitted is False
    assert ctrl.evaluate_admission("bg_learn", 120.0, priority="p3").admitted is False
    assert ctrl.evaluate_admission("on_demand_ocr", 120.0, priority="p2").admitted is False

    # Natural recovery >= 3.00 GB over >= 2 clean probes + recovery_window_seconds -> COMPACT
    ram_state["avail"] = 3.9
    time.sleep(0.03)
    ctrl.capture_snapshot()
    ctrl.capture_snapshot()
    assert ctrl.get_profile().mode == BudgetMode.COMPACT
    assert ctrl.evaluate_admission("ollama_llm_call", 900.0, requires_llm=True).admitted is True
    assert len(ctrl._active_heavy_ops) == 0
