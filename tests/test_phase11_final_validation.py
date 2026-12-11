"""Phase 11 Final Release Validation tests (CORS parsing, secret exclusion, 2-5 GB profiles, packaging)."""

from __future__ import annotations

import zipfile
from pathlib import Path

from core.assistant.backup_service import LocalBackupService, _SOVEREIGN_TARGETS
from core.local_intelligence.hardware_monitor import HardwareMetrics
from core.local_intelligence.memory_budget_controller import (
    MemoryBudgetController,
    ProcessMemoryRecord,
    reset_memory_budget_controller,
)
from server.main import _DEFAULT_LOOPBACK_ORIGINS, _parse_loopback_cors_origins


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


def test_cors_env_parsing_rejects_wildcards_and_non_loopback():
    assert _parse_loopback_cors_origins("") == _DEFAULT_LOOPBACK_ORIGINS
    assert _parse_loopback_cors_origins("*") == _DEFAULT_LOOPBACK_ORIGINS
    assert _parse_loopback_cors_origins("https://evil.example, *") == _DEFAULT_LOOPBACK_ORIGINS
    parsed = _parse_loopback_cors_origins(
        "http://127.0.0.1:3000/, https://evil.example, http://localhost:3001, *"
    )
    assert parsed == ["http://127.0.0.1:3000", "http://localhost:3001"]


def test_backup_excludes_env_and_secrets(tmp_path):
    assert all(".env" not in str(t) for t in _SOVEREIGN_TARGETS)
    (tmp_path / ".env").write_text("GITHUB_TOKEN=super_secret_value\n", encoding="utf-8")
    (tmp_path / "data").mkdir(parents=True)
    (tmp_path / "data" / "personal_tasks.json").write_text("{}", encoding="utf-8")

    svc = LocalBackupService(backup_dir=tmp_path / "backups", root_dir=tmp_path)
    meta = svc.create_backup(tag="phase11_secret_check")
    zip_path = tmp_path / "backups" / f"{meta['backup_id']}.zip"
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
    assert ".env" not in names
    assert "data/personal_tasks.json" in names


def test_memory_profiles_2_to_5gb_and_2_5gb_os_reserve():
    try:
        for profile_gb in (2.0, 3.0, 4.0, 5.0):
            avail = {"gb": 2.1}
            ctrl = MemoryBudgetController(
                budget_gb=profile_gb,
                os_reserve_gb=2.5,
                hardware_probe_fn=lambda: _hw(avail["gb"]),
                process_collector_fn=lambda: (
                    [ProcessMemoryRecord(1, "python.exe", "merev_core", 256.0, 200.0, "direct_pid")],
                    [],
                ),
            )
            snap = ctrl.capture_snapshot()
            assert snap.configured_budget_gb == profile_gb
            assert snap.os_reserve_gb == 2.5

            deferred = ctrl.evaluate_admission("heavy_test", estimated_ram_mb=200.0)
            assert deferred.admitted is False

            avail["gb"] = 8.0
            admitted = ctrl.evaluate_admission("heavy_test", estimated_ram_mb=200.0)
            assert admitted.admitted is True
    finally:
        reset_memory_budget_controller(force=True)


def test_release_package_files_present():
    root = Path(__file__).resolve().parent.parent
    required = [
        "requirements.txt",
        ".env.example",
        "scripts/install_merev_beta.ps1",
        "scripts/merev_launcher.pyw",
        "scripts/stage_b_readiness_monitor.py",
        "scripts/merev_v01_acceptance.py",
        "nexora-frontend/.next/BUILD_ID",
        "architecture_audit/MEREV_V01_DEPLOYMENT_AND_OPERATIONS.md",
    ]
    for rel in required:
        assert (root / rel).exists(), f"Missing release package artifact: {rel}"
