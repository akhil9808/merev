"""MEREV v0.1 Release Freeze verification from packaged dist/merev-v0.1-win64.zip."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

from core.assistant.backup_service import LocalBackupService


def test_release_package_checksum_and_exclusions():
    repo_root = Path(__file__).resolve().parent.parent
    dist_dir = repo_root / "dist"
    zip_path = dist_dir / "merev-v0.1-win64.zip"
    sha_path = dist_dir / "merev-v0.1-win64.sha256"
    manifest_path = dist_dir / "merev-v0.1-manifest.json"

    assert zip_path.exists()
    assert sha_path.exists()
    assert manifest_path.exists()

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    actual_sha = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    assert actual_sha == manifest["sha256"]
    assert actual_sha in sha_path.read_text(encoding="utf-8")

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
    assert "server/main.py" in names
    assert "scripts/merev_launcher.pyw" in names
    assert "nexora-frontend/.next/BUILD_ID" in names
    assert "nexora-frontend/public/merev-logo.svg" in names
    assert ".env" not in names
    assert not any(n.startswith("data/") or n.startswith(".git/") or "node_modules/" in n for n in names)


def test_isolated_package_install_upgrade_startup_and_rollback(tmp_path):
    repo_root = Path(__file__).resolve().parent.parent
    zip_path = repo_root / "dist" / "merev-v0.1-win64.zip"
    install_dir = tmp_path / "merev_v01_install"
    install_dir.mkdir(parents=True)

    # Pre-seed existing user data before extraction/upgrade
    (install_dir / "data" / "personal_notes").mkdir(parents=True)
    (install_dir / "data" / "personal_tasks.json").write_text(
        json.dumps({"u1": {"title": "Pre-existing user task"}}), encoding="utf-8"
    )
    (install_dir / "data" / "personal_notes" / "user.md").write_text("User private note", encoding="utf-8")

    # Extract packaged release into isolated directory (simulates install/upgrade)
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(install_dir)

    # Existing user data must remain untouched
    assert json.loads((install_dir / "data" / "personal_tasks.json").read_text(encoding="utf-8"))["u1"]["title"] == "Pre-existing user task"
    assert (install_dir / "data" / "personal_notes" / "user.md").read_text(encoding="utf-8") == "User private note"

    # Verify backup, simulated upgrade mutation, and rollback in isolated install
    svc = LocalBackupService(backup_dir=install_dir / "data" / "backups", root_dir=install_dir)
    snap = svc.create_backup(tag="freeze_pre_upgrade")
    (install_dir / "data" / "personal_tasks.json").write_text("{}", encoding="utf-8")
    rb = svc.restore_backup(snap["backup_id"])
    assert rb["success"] is True
    assert json.loads((install_dir / "data" / "personal_tasks.json").read_text(encoding="utf-8"))["u1"]["title"] == "Pre-existing user task"

    # Verify backend startup, /api/health, and clean shutdown from the extracted package
    probe_code = "\n".join([
        "import threading",
        "from fastapi.testclient import TestClient",
        "import server.main as m",
        "with TestClient(m.app) as c:",
        "    r = c.get('/api/health')",
        "    assert r.status_code == 200, r.text",
        "assert len([t for t in threading.enumerate() if t.name in ('nexora-eventbus-worker', 'nexora-scheduler-poller') and t.is_alive()]) == 0",
        "print('PACKAGED_STARTUP_OK')",
    ])
    env = dict(os.environ)
    env["PYTHONPATH"] = str(install_dir)
    env["MEREV_DISABLE_STARTUP_RECOVERY"] = "1"
    env["MEREV_MEMORY_BUDGET_GB"] = "4.0"
    res = subprocess.run(
        [sys.executable, "-c", probe_code],
        cwd=str(install_dir),
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert res.returncode == 0, f"stderr={res.stderr}\nstdout={res.stdout}"
    assert "PACKAGED_STARTUP_OK" in res.stdout


def test_isolated_real_launcher_backend_frontend_and_shutdown(tmp_path):
    import time
    import urllib.request
    import psutil

    repo_root = Path(__file__).resolve().parent.parent
    zip_path = repo_root / "dist" / "merev-v0.1-win64.zip"
    install_dir = tmp_path / "merev_launcher_install"
    install_dir.mkdir(parents=True)

    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(install_dir)

    nm_link = install_dir / "nexora-frontend" / "node_modules"
    nm_target = repo_root / "nexora-frontend" / "node_modules"
    assert nm_target.is_dir(), "Host nexora-frontend/node_modules prerequisite missing"
    mk = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(nm_link), str(nm_target)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert mk.returncode == 0

    env = dict(os.environ)
    env["MEREV_DISABLE_STARTUP_RECOVERY"] = "1"
    env["MEREV_MEMORY_BUDGET_GB"] = "4.0"

    launcher_proc = subprocess.Popen(
        [sys.executable, "scripts/merev_launcher.pyw", "--headless"],
        cwd=str(install_dir),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    try:
        # Wait up to 90s for both backend (8000) and frontend (3000)
        deadline = time.time() + 90.0
        back_ok = False
        front_ok = False
        while time.time() < deadline:
            if launcher_proc.poll() is not None:
                out = launcher_proc.stdout.read() if launcher_proc.stdout else ""
                raise AssertionError(f"Launcher exited early ({launcher_proc.returncode}): {out}")
            if not back_ok:
                try:
                    with urllib.request.urlopen("http://127.0.0.1:8000/api/health", timeout=2) as r:
                        if r.status == 200:
                            back_ok = True
                except Exception:
                    pass
            if not front_ok:
                try:
                    with urllib.request.urlopen("http://127.0.0.1:3000/", timeout=2) as r:
                        if r.status == 200:
                            front_ok = True
                except Exception:
                    pass
            if back_ok and front_ok:
                break
            time.sleep(1.5)

        assert back_ok, "Backend failed to respond 200 on 127.0.0.1:8000/api/health"
        if not front_ok:
            logs = "\n".join(
                f"--- {p.name} ---\n{p.read_text(encoding='utf-8', errors='replace')}"
                for p in (install_dir / "data").glob("*.log")
            )
            raise AssertionError(f"Frontend failed to respond 200 on 127.0.0.1:3000/\n{logs}")

        # Verify UI-to-backend CORS & core API endpoints + static public asset
        req = urllib.request.Request(
            "http://127.0.0.1:8000/api/health",
            headers={"Origin": "http://127.0.0.1:3000"},
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            assert r.status == 200
            assert r.headers.get("Access-Control-Allow-Origin") == "http://127.0.0.1:3000"
            health_json = json.loads(r.read().decode("utf-8"))
            assert "components" in health_json

        with urllib.request.urlopen("http://127.0.0.1:8000/api/control/tools", timeout=5) as r:
            assert r.status == 200
        with urllib.request.urlopen("http://127.0.0.1:8000/api/control/hardware", timeout=5) as r:
            assert r.status == 200
        with urllib.request.urlopen("http://127.0.0.1:3000/merev-logo.svg", timeout=5) as r:
            assert r.status == 200

        # Stop cleanly via launcher --stop
        stop_res = subprocess.run(
            [sys.executable, "scripts/merev_launcher.pyw", "--stop"],
            cwd=str(install_dir),
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert stop_res.returncode == 0, stop_res.stderr
        time.sleep(2.0)

        # Verify ports 8000 and 3000 are closed
        listening = {
            c.laddr.port
            for c in psutil.net_connections(kind="inet")
            if c.status == "LISTEN" and c.laddr.port in (3000, 8000)
        }
        assert not listening, f"Ports still listening after --stop: {listening}"
        print("REAL_LAUNCHER_E2E_OK")
    finally:
        if launcher_proc.poll() is None:
            subprocess.run(
                [sys.executable, "scripts/merev_launcher.pyw", "--stop"],
                cwd=str(install_dir),
                env=env,
                capture_output=True,
                timeout=15,
            )
            try:
                launcher_proc.wait(timeout=5)
            except Exception:
                launcher_proc.kill()
        # Remove NTFS junction safely so tmp_path cleanup never touches repo node_modules
        if nm_link.exists():
            subprocess.run(["cmd", "/c", "rmdir", str(nm_link)], capture_output=True)

