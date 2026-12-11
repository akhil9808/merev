"""Tests enforcing Stage B readiness policy on LLM admission (Objective B)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest

from core.local_intelligence.hardware_monitor import HardwareMetrics
from core.local_intelligence.memory_budget_controller import MemoryBudgetController
from core.local_intelligence.stage_b_gate import (
    STAGE_B_MIN_FREE_RAM_GB,
    STAGE_B_OS_RESERVE_GB,
    evaluate_stage_b_gate,
)
from providers import CallPayload
from providers.ollama_provider import OllamaProvider


def _hw(ram_available_gb: float, ram_total_gb: float = 16.0) -> HardwareMetrics:
    used = round(ram_total_gb - ram_available_gb, 2)
    return HardwareMetrics(
        os_name="Windows",
        os_release="11",
        architecture="AMD64",
        processor="AMD Ryzen 7 5800H",
        cpu_physical_cores=8,
        cpu_logical_cores=16,
        cpu_usage_pct=20.0,
        ram_total_gb=ram_total_gb,
        ram_available_gb=ram_available_gb,
        ram_used_gb=used,
        ram_usage_pct=round((used / ram_total_gb) * 100.0, 1),
        gpu_detected=True,
        gpu_name="RTX 3050",
        vram_total_gb=4.0,
        vram_free_gb=3.1,
        hardware_tier="TIER_3_STANDARD",
        tier_label="Standard",
        max_recommended_param_size="3b",
        recommended_models=("qwen2.5:3b",),
        gpu_status="ONLINE",
    )


def test_stage_b_gate_blocks_below_6gb_and_preserves_reserve():
    now = datetime.now(timezone.utc)
    samples = [
        {"timestamp_utc": (now - timedelta(minutes=6)).isoformat(), "ram_available_gb": 6.2, "os_reserve_gb": 2.5, "meets_ram_gate": True},
        {"timestamp_utc": (now - timedelta(minutes=1)).isoformat(), "ram_available_gb": 6.3, "os_reserve_gb": 2.5, "meets_ram_gate": True},
    ]
    res_low = evaluate_stage_b_gate(ram_available_gb=5.95, os_reserve_gb=2.5, samples=samples, now_utc=now, policy="strict_6gb")
    assert res_low.ready is False
    assert res_low.status == "blocked_stage_b_insufficient_ram"

    res_reserve = evaluate_stage_b_gate(ram_available_gb=7.0, os_reserve_gb=2.0, samples=samples, now_utc=now, policy="strict_6gb")
    assert res_reserve.ready is False
    assert res_reserve.status == "blocked_stage_b_os_reserve"

    # Adaptive GPU-aware policy: admits >=3.75 GB with >=2.2 GB VRAM, blocks below 3.75 GB or CPU <5.0 GB
    ad_gpu_ok = evaluate_stage_b_gate(ram_available_gb=4.4, os_reserve_gb=2.5, policy="adaptive", vram_free_gb=2.8, gpu_online=True)
    assert ad_gpu_ok.ready is True
    assert ad_gpu_ok.status == "ready_gpu_offload"

    ad_gpu_low = evaluate_stage_b_gate(ram_available_gb=3.4, os_reserve_gb=2.5, policy="adaptive", vram_free_gb=2.8, gpu_online=True)
    assert ad_gpu_low.ready is False
    assert ad_gpu_low.status == "blocked_stage_b_insufficient_ram"

    ad_cpu_low = evaluate_stage_b_gate(ram_available_gb=4.4, os_reserve_gb=2.5, policy="adaptive", vram_free_gb=0.5, gpu_online=False)
    assert ad_cpu_low.ready is False
    assert ad_cpu_low.status == "blocked_stage_b_insufficient_ram"

    ad_cpu_ok = evaluate_stage_b_gate(ram_available_gb=5.1, os_reserve_gb=2.5, policy="adaptive", vram_free_gb=0.5, gpu_online=False)
    assert ad_cpu_ok.ready is True
    assert ad_cpu_ok.status == "ready_cpu_fallback"


def test_stage_b_gate_requires_two_consecutive_readings_five_minutes_apart():
    now = datetime.now(timezone.utc)

    # Only 1 reading
    one = [{"timestamp_utc": (now - timedelta(minutes=1)).isoformat(), "ram_available_gb": 6.5, "os_reserve_gb": 2.5, "meets_ram_gate": True}]
    assert evaluate_stage_b_gate(ram_available_gb=6.5, samples=one, now_utc=now).ready is False

    # Two readings only 120s apart (< 300s)
    short_span = [
        {"timestamp_utc": (now - timedelta(seconds=180)).isoformat(), "ram_available_gb": 6.5, "os_reserve_gb": 2.5, "meets_ram_gate": True},
        {"timestamp_utc": (now - timedelta(seconds=60)).isoformat(), "ram_available_gb": 6.6, "os_reserve_gb": 2.5, "meets_ram_gate": True},
    ]
    r_short = evaluate_stage_b_gate(ram_available_gb=6.6, samples=short_span, now_utc=now)
    assert r_short.ready is False
    assert r_short.status == "blocked_stage_b_unverified_stability"

    # Passing readings >= 300s apart -> READY
    valid = [
        {"timestamp_utc": (now - timedelta(seconds=360)).isoformat(), "ram_available_gb": 6.4, "os_reserve_gb": 2.5, "meets_ram_gate": True},
        {"timestamp_utc": (now - timedelta(seconds=30)).isoformat(), "ram_available_gb": 6.5, "os_reserve_gb": 2.5, "meets_ram_gate": True},
    ]
    r_ok = evaluate_stage_b_gate(ram_available_gb=6.5, samples=valid, now_utc=now)
    assert r_ok.ready is True
    assert r_ok.status == "ready_for_stage_b"
    assert r_ok.ram_available_gb >= STAGE_B_MIN_FREE_RAM_GB
    assert r_ok.os_reserve_gb >= STAGE_B_OS_RESERVE_GB


def test_memory_budget_controller_rejects_llm_below_stage_b_and_admits_above():
    now = datetime.now(timezone.utc)
    valid_samples = [
        {"timestamp_utc": (now - timedelta(seconds=360)).isoformat(), "ram_available_gb": 6.8, "os_reserve_gb": 2.5, "meets_ram_gate": True},
        {"timestamp_utc": (now - timedelta(seconds=30)).isoformat(), "ram_available_gb": 6.9, "os_reserve_gb": 2.5, "meets_ram_gate": True},
    ]

    ctrl_blocked = MemoryBudgetController(
        budget_gb=4.0,
        os_reserve_gb=2.5,
        hardware_probe_fn=lambda: _hw(4.94),
        stage_b_gate_fn=lambda ram_available_gb, os_reserve_gb: evaluate_stage_b_gate(
            ram_available_gb=ram_available_gb,
            os_reserve_gb=os_reserve_gb,
            samples=valid_samples,
            now_utc=now,
        ),
    )
    dec_blocked = ctrl_blocked.evaluate_admission(
        operation="ollama_llm_call",
        estimated_ram_mb=2048.0,
        estimated_vram_mb=1500.0,
        requires_llm=True,
    )
    assert dec_blocked.admitted is False
    assert dec_blocked.status == "blocked_stage_b_insufficient_ram"

    ctrl_ready = MemoryBudgetController(
        budget_gb=4.0,
        os_reserve_gb=2.5,
        hardware_probe_fn=lambda: _hw(6.8),
        stage_b_gate_fn=lambda ram_available_gb, os_reserve_gb: evaluate_stage_b_gate(
            ram_available_gb=ram_available_gb,
            os_reserve_gb=os_reserve_gb,
            samples=valid_samples,
            now_utc=now,
        ),
    )
    dec_ready = ctrl_ready.evaluate_admission(
        operation="ollama_llm_call",
        estimated_ram_mb=2048.0,
        estimated_vram_mb=1500.0,
        requires_llm=True,
    )
    assert dec_ready.admitted is True


def test_ollama_provider_and_llm_wrapper_block_when_stage_b_blocked():
    from core.llm_wrapper import safe_llm_call
    from core.runtime.resource_lifecycle import get_lifecycle_registry

    provider = OllamaProvider()
    provider._client = MagicMock()

    ctrl_blocked = MemoryBudgetController(
        budget_gb=4.0,
        os_reserve_gb=2.5,
        hardware_probe_fn=lambda: _hw(4.9),
        stage_b_gate_fn=lambda ram_available_gb, os_reserve_gb: evaluate_stage_b_gate(
            ram_available_gb=ram_available_gb,
            os_reserve_gb=os_reserve_gb,
            samples=[],
        ),
    )
    get_lifecycle_registry().set_budget_controller(ctrl_blocked)

    # 1. Direct OllamaProvider call is blocked and never invokes client.chat
    resp = provider.execute_call(
        CallPayload(operation="chat", parameters={"model": "qwen2.5:3b", "messages": [{"role": "user", "content": "hi"}]})
    )
    assert resp.success is False
    assert "Stage B blocked" in (resp.diagnostic or "")
    provider._client.chat.assert_not_called()

    # 2. safe_llm_call is blocked and raises RuntimeError without invoking provider
    with pytest.raises(RuntimeError, match="Stage B blocked"):
        safe_llm_call("hi", model="qwen2.5:3b")

    # 3. When Stage B passes, OllamaProvider proceeds to client.chat
    now = datetime.now(timezone.utc)
    valid_samples = [
        {"timestamp_utc": (now - timedelta(seconds=360)).isoformat(), "ram_available_gb": 6.8, "os_reserve_gb": 2.5, "meets_ram_gate": True},
        {"timestamp_utc": (now - timedelta(seconds=30)).isoformat(), "ram_available_gb": 6.9, "os_reserve_gb": 2.5, "meets_ram_gate": True},
    ]
    ctrl_ready = MemoryBudgetController(
        budget_gb=4.0,
        os_reserve_gb=2.5,
        hardware_probe_fn=lambda: _hw(6.8),
        stage_b_gate_fn=lambda ram_available_gb, os_reserve_gb: evaluate_stage_b_gate(
            ram_available_gb=ram_available_gb,
            os_reserve_gb=os_reserve_gb,
            samples=valid_samples,
            now_utc=now,
        ),
    )
    get_lifecycle_registry().set_budget_controller(ctrl_ready)
    provider._client.chat.return_value = {"message": {"content": "ok"}}
    with patch("core.assistant.local_model_manager.resolve_ollama_runtime_options", return_value={"keep_alive": "2m", "options": {"num_ctx": 1536}}):
        ok_resp = provider.execute_call(
            CallPayload(operation="chat", parameters={"model": "qwen2.5:3b", "messages": [{"role": "user", "content": "hi"}]})
        )
    assert ok_resp.success is True
    provider._client.chat.assert_called_once()


def test_dynamic_p0_to_p3_priority_vram_separation_and_adaptive_context():
    from core.assistant.local_model_manager import resolve_ollama_runtime_options

    # 1. Under 4.1 GB available RAM: P3 (low) is paused/deferred, P1 (high) passes
    ctrl = MemoryBudgetController(
        budget_gb=4.0,
        os_reserve_gb=2.5,
        hardware_probe_fn=lambda: _hw(4.1),
        stage_b_gate_fn=lambda ram_available_gb, os_reserve_gb: evaluate_stage_b_gate(
            ram_available_gb=ram_available_gb,
            os_reserve_gb=os_reserve_gb,
            vram_free_gb=3.0,
            gpu_online=True,
        ),
    )
    p3_dec = ctrl.evaluate_admission("background_learning_job", estimated_ram_mb=120.0, priority="p3")
    assert p3_dec.admitted is False
    assert "deferred_priority_p3_pressure" in p3_dec.reason

    p1_dec = ctrl.evaluate_admission("desktop_chat_action", estimated_ram_mb=200.0, priority="p1")
    assert p1_dec.admitted is True

    # 2. Separate VRAM budget subtracts active VRAM reservations
    ctrl_vram = MemoryBudgetController(
        budget_gb=5.0,
        os_reserve_gb=2.5,
        hardware_probe_fn=lambda: _hw(7.0),
    )
    # Reserve 2000 MB VRAM (of 3.1 GB = 3174 MB free)
    lease = ctrl_vram.evaluate_admission("gpu_op_1", estimated_ram_mb=300.0, estimated_vram_mb=2000.0, reserve=True)
    assert lease.admitted is True
    try:
        assert ctrl_vram._active_heavy_ops[lease.reservation_id]["estimated_vram_mb"] == 2000.0
    finally:
        ctrl_vram.release_reservation(lease.reservation_id)

    # 3. Adaptive context defaults conservatively to 1536 and explains reduction to 1024
    opts_ok = resolve_ollama_runtime_options(model="qwen2.5:3b", hardware=_hw(4.5))
    assert opts_ok["options"]["num_ctx"] == 1536
    assert "context_reason" in opts_ok

    opts_crit = resolve_ollama_runtime_options(model="qwen2.5:3b", hardware=_hw(2.1))
    assert opts_crit["options"]["num_ctx"] == 1024
    assert "critical" in opts_crit["context_reason"].lower()
