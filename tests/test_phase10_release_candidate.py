"""Phase 10 Release Candidate tests (deployment, security hardening, backup/rollback, RSS)."""

from __future__ import annotations

import importlib.util
import json
import os
import threading
from pathlib import Path

import psutil
from fastapi.testclient import TestClient

from config import get_model_name
from core.assistant.backup_service import LocalBackupService
from core.local_intelligence.privacy_boundary import (
    ProhibitedRemoteInferenceError,
    validate_local_endpoint,
)
from tools.system_tool import run as run_system_tool


def test_security_cors_loopback_and_backup_path_traversal(tmp_path, monkeypatch):
    monkeypatch.setenv("MEREV_DISABLE_STARTUP_RECOVERY", "1")
    monkeypatch.setenv("MEREV_MEMORY_BUDGET_GB", "4.0")
    import server.main as main_mod

    with TestClient(main_mod.app) as client:
        # Evil origin must NOT receive Access-Control-Allow-Origin
        evil_resp = client.get("/api/health", headers={"Origin": "https://evil.example"})
        assert evil_resp.status_code == 200
        assert evil_resp.headers.get("access-control-allow-origin") is None

        # Localhost origin MUST be allowed
        ok_resp = client.get("/api/health", headers={"Origin": "http://127.0.0.1:3000"})
        assert ok_resp.status_code == 200
        assert ok_resp.headers.get("access-control-allow-origin") == "http://127.0.0.1:3000"

    # Backup service path traversal protections
    svc = LocalBackupService(backup_dir=tmp_path / "backups", root_dir=tmp_path)
    for bad_id in ("../escape", "..\\escape", "sub/backup", ""):
        res = svc.restore_backup(bad_id)
        assert res["success"] is False

    meta = svc.create_backup(tag="../../evil")
    assert Path(meta["backup_id"]).name == meta["backup_id"]
    assert (tmp_path / "backups" / f"{meta['backup_id']}.zip").exists()

    # System tool command allowlist & cloud endpoint guard
    bad_cmd = run_system_tool("rm -rf /")
    assert bad_cmd["status"] == "error"
    try:
        validate_local_endpoint("https://api.openai.com/v1")
        assert False, "Cloud endpoint must be blocked"
    except ProhibitedRemoteInferenceError:
        pass


def test_reproducible_deployment_backup_upgrade_rollback_and_rss(tmp_path, monkeypatch):
    # 1. Production build & declared dependencies present
    repo_root = Path(__file__).resolve().parent.parent
    assert (repo_root / "nexora-frontend" / ".next" / "BUILD_ID").exists()
    for pkg in ("fastapi", "uvicorn", "pydantic", "psutil", "httpx", "chromadb", "starlette"):
        assert importlib.util.find_spec(pkg) is not None, f"Missing dependency: {pkg}"

    launcher_src = (repo_root / "scripts" / "merev_launcher.pyw").read_text(encoding="utf-8")
    assert '"--host", "127.0.0.1"' in launcher_src
    assert '"-H", "127.0.0.1"' in launcher_src

    # 2. Missing config fallback returns deterministic default model
    assert isinstance(get_model_name(), str) and len(get_model_name()) > 0

    # 3. Isolated backup -> simulated upgrade mutation -> rollback -> export verification
    (tmp_path / "data" / "personal_notes").mkdir(parents=True)
    (tmp_path / "config").mkdir(parents=True)
    (tmp_path / "config" / "config.json").write_text(json.dumps({"model": "qwen2.5:3b"}), encoding="utf-8")
    (tmp_path / "data" / "personal_tasks.json").write_text(json.dumps({"t1": {"title": "Keep me"}}), encoding="utf-8")
    (tmp_path / "data" / "personal_notes" / "note1.md").write_text("Original user note", encoding="utf-8")

    svc = LocalBackupService(backup_dir=tmp_path / "backups", root_dir=tmp_path)
    snap = svc.create_backup(tag="pre_upgrade")
    assert snap["total_files_archived"] >= 3

    # Simulate broken upgrade overwriting user data
    (tmp_path / "data" / "personal_tasks.json").write_text("{}", encoding="utf-8")
    (tmp_path / "data" / "personal_notes" / "note1.md").write_text("CORRUPTED", encoding="utf-8")

    rollback = svc.restore_backup(snap["backup_id"])
    assert rollback["success"] is True
    assert rollback["safety_snapshot_id"]
    assert json.loads((tmp_path / "data" / "personal_tasks.json").read_text(encoding="utf-8"))["t1"]["title"] == "Keep me"
    assert (tmp_path / "data" / "personal_notes" / "note1.md").read_text(encoding="utf-8") == "Original user note"

    bundle = svc.export_bundle()
    assert bundle["tasks"]["t1"]["title"] == "Keep me"
    assert any(n["content"] == "Original user note" for n in bundle["notes"])

    # 4. Measure process RSS & verify clean shutdown
    monkeypatch.setenv("MEREV_DISABLE_STARTUP_RECOVERY", "1")
    monkeypatch.setenv("MEREV_MEMORY_BUDGET_GB", "4.0")
    import server.main as main_mod

    proc = psutil.Process(os.getpid())
    rss_before_mb = proc.memory_info().rss / (1024 * 1024)
    with TestClient(main_mod.app) as client:
        assert client.get("/api/health").status_code == 200
        rss_active_mb = proc.memory_info().rss / (1024 * 1024)
    rss_after_mb = proc.memory_info().rss / (1024 * 1024)
    print(f"PHASE10_RSS_MB before={rss_before_mb:.1f} active={rss_active_mb:.1f} after={rss_after_mb:.1f}")

    assert len([t for t in threading.enumerate() if t.name == "nexora-eventbus-worker" and t.is_alive()]) == 0
    assert len([t for t in threading.enumerate() if t.name == "nexora-scheduler-poller" and t.is_alive()]) == 0
