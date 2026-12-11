"""Focused tests for MEREV v0.1 Stage B readiness monitor, backup/restore, and acceptance gating."""

from __future__ import annotations

import zipfile
from pathlib import Path

from core.assistant.backup_service import LocalBackupService
from scripts.merev_v01_acceptance import run_acceptance
from scripts.stage_b_readiness_monitor import ReadinessSample, StageBReadinessMonitor


def _sample(avail_gb: float, ts: float) -> ReadinessSample:
    return ReadinessSample(
        timestamp_utc="2026-12-02T00:00:00+00:00",
        monotonic_ts=ts,
        ram_total_gb=15.41,
        ram_available_gb=avail_gb,
        ram_usage_pct=50.0,
        os_reserve_gb=2.5,
        system_headroom_gb=round(max(0.0, avail_gb - 2.5), 2),
        disk_d_free_gb=6.0,
        disk_c_free_gb=70.0,
        gpu_detected=True,
        gpu_name="RTX 3050",
        vram_total_mb=4096.0,
        vram_free_mb=3500.0,
        ollama_reachable=False,
        ollama_models_count=0,
        meets_ram_gate=avail_gb >= 6.0,
    )


def test_stage_b_readiness_monitor_requires_two_consecutive_5min_passes_and_cancellation(tmp_path):
    seq = iter([
        _sample(3.5, 0.0),    # blocked
        _sample(6.2, 10.0),   # first pass
        _sample(6.4, 100.0),  # only 90s elapsed (<300s) -> still waiting
        _sample(5.8, 200.0),  # drops below 6.0 -> streak resets!
        _sample(6.3, 300.0),  # new first pass
        _sample(6.5, 610.0),  # 310s >= 300s -> READY!
    ])
    log_file = tmp_path / "readiness.jsonl"
    mon = StageBReadinessMonitor(
        min_free_ram_gb=6.0,
        consecutive_required=2,
        interval_seconds=300.0,
        log_path=log_file,
        sample_fn=lambda: next(seq),
    )

    assert mon.step()["status"] == "BLOCKED_INSUFFICIENT_RAM"
    assert mon.step()["status"] == "FIRST_PASS_RECORDED"
    assert mon.step()["status"] == "WAITING_INTERVAL"
    assert mon.step()["status"] == "BLOCKED_INSUFFICIENT_RAM"
    assert mon.step()["status"] == "FIRST_PASS_RECORDED"
    ready = mon.step()
    assert ready["ready"] is True
    assert ready["status"] == "READY_FOR_STAGE_B"
    assert len(log_file.read_text(encoding="utf-8").splitlines()) == 6

    mon.stop()
    cancelled = mon.run()
    assert cancelled["ready"] is False
    assert cancelled["status"] == "CANCELLED"


def test_backup_restore_integrity_and_zip_slip_protection(tmp_path):
    root = tmp_path / "repo"
    (root / "data").mkdir(parents=True)
    (root / "data" / "knowledge.json").write_text('{"lessons": ["ok"]}', encoding="utf-8")

    svc = LocalBackupService(backup_dir=tmp_path / "backups", root_dir=root)
    meta = svc.create_backup(tag="test")
    assert meta["total_files_archived"] >= 1

    # Inject a zip-slip traversal entry into a tampered archive? Instead test clean restore + traversal skip:
    (root / "data" / "knowledge.json").write_text('{"lessons": ["modified"]}', encoding="utf-8")
    res = svc.restore_backup(meta["backup_id"])
    assert res["success"] is True
    assert '"ok"' in (root / "data" / "knowledge.json").read_text(encoding="utf-8")

    # Traversal archive without meta checksum is rejected safely inside root
    evil_zip = tmp_path / "backups" / "evil.zip"
    with zipfile.ZipFile(evil_zip, "w") as zf:
        zf.writestr("../../outside_evil.txt", "bad")
    evil_res = svc.restore_backup("evil")
    assert evil_res["restored_files"] == 0
    assert not (tmp_path / "outside_evil.txt").exists()


def test_config_defaults_and_offline_acceptance_report(tmp_path):
    from config import get_config, reset_config_for_tests

    reset_config_for_tests()
    cfg = get_config()
    assert cfg.execution.max_retries >= 1

    out = tmp_path / "acceptance.json"
    rep = run_acceptance(allow_live=False, output_path=out)
    assert out.exists()
    assert rep["summary_counts"]["FAIL"] == 0
    assert rep["summary_counts"]["BLOCKED"] >= 4
    assert rep["summary_counts"]["PASS"] >= 5
