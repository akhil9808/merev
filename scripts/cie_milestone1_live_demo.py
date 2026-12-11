"""Live Windows Milestone 5 Demonstration using harmless Notepad."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import psutil

WT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WT_ROOT))

from core.agentic.computer_control import (
    LaptopControlEngine,
    compute_rect_center,
    normalize_window_rect,
)

ARTIFACT_DIR = Path(os.environ.get("MEREV_DEMO_ARTIFACT_DIR") or (WT_ROOT / "data" / "cie_m1_demo" / "artifacts"))


def main() -> None:
    proc = psutil.Process(os.getpid())
    rss_start_mb = round(proc.memory_info().rss / (1024 * 1024), 1)

    demo_dir = WT_ROOT / "data" / "cie_m1_demo"
    demo_dir.mkdir(parents=True, exist_ok=True)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    eng = LaptopControlEngine(
        screenshot_dir=str(demo_dir / "screenshots"),
        audit_log_path=str(demo_dir / "cie_action_audit.jsonl"),
    )

    # 1 & 2. Capture initial desktop state & list monitors/windows
    initial = eng.capture_desktop_state(prefix="m1_desktop_initial", include_controls=False)

    # 3. Launch harmless Notepad cleanly so we own and close only our demo PID
    np_proc = subprocess.Popen(["notepad.exe"])
    time.sleep(1.5)
    try:
        # 4. Focus Notepad and inspect its visible UIA controls
        focus_res = eng.focus_window("Notepad")
        time.sleep(0.5)
        controls_res = eng.inspect_window_controls("Notepad", max_controls=60)

        # 5 & 6 & 7. Perform a harmless mouse click inside Notepad's client area, then verified typing
        all_windows = eng.execute_command("list_windows", {}).get("windows", [])
        np_wins = [
            w for w in all_windows
            if w.get("pid") == np_proc.pid
            or "notepad" in str(w.get("title", "")).lower()
            or "notepad" in str(w.get("proc_name", "")).lower()
        ]
        if not np_wins:
            err_summary = {
                "success": False,
                "error": "Notepad window not found after launch; aborting before click.",
                "window_count": len(all_windows),
            }
            print(json.dumps(err_summary, indent=2))
            sys.exit(1)

        raw_rect = np_wins[0].get("rect")
        try:
            norm_rect = normalize_window_rect(raw_rect)
            cx, cy = compute_rect_center(norm_rect)
        except ValueError as exc:
            err_summary = {
                "success": False,
                "error": f"Invalid Notepad window bounds: {exc}",
                "notepad_window": np_wins[0],
            }
            print(json.dumps(err_summary, indent=2))
            sys.exit(1)

        mouse_res = eng.execute_verified_action(
            "click_at",
            {"x": cx, "y": cy, "expected_window": "Notepad"},
        )

        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        demo_text = f"MEREV is operating locally {stamp}"
        verified_res = eng.execute_verified_action(
            "type_text",
            {"text": demo_text, "expected_window": "Notepad"},
            expected_text=demo_text,
        )

        # Replace text via Select All + type_text and verify replacement
        replacement_text = f"Computer Intelligence Engine verified {stamp}"
        eng.execute_command("send_hotkey", {"keys": ["ctrl", "a"]})
        replace_res = eng.execute_verified_action(
            "type_text",
            {"text": replacement_text, "expected_window": "Notepad"},
            expected_text=replacement_text,
        )

        # Intentional mismatch verification check (must report 'failed', never false success)
        after_state = eng.capture_desktop_state(prefix="m1_desktop_final", window_target="Notepad")
        mismatch_probe = eng.execute_verified_action(
            "select_all_and_copy",
            {"expected_window": "Notepad"},
            expected_text="INTENTIONAL_MISMATCH_NOT_IN_DOCUMENT",
        )

        # Verify emergency stop blocks subsequent actions and resets cleanly
        eng.emergency_stop()
        estop_blocked = eng.execute_command("type_text", {"text": "SHOULD_NOT_TYPE"})
        eng.reset_emergency_stop()

        # Copy before/after screenshots to artifact directory for direct inspection
        b_src = verified_res.get("before_screenshot")
        a_src = verified_res.get("after_screenshot")
        if b_src and Path(b_src).is_file():
            shutil.copy2(b_src, ARTIFACT_DIR / "cie_m1_before.png")
        if a_src and Path(a_src).is_file():
            shutil.copy2(a_src, ARTIFACT_DIR / "cie_m1_after.png")

        rss_end_mb = round(proc.memory_info().rss / (1024 * 1024), 1)
        summary = {
            "rss_start_mb": rss_start_mb,
            "rss_end_mb": rss_end_mb,
            "initial_screenshot_mode": initial.get("screenshot", {}).get("mode"),
            "monitor_count": len(initial.get("monitors", [])),
            "window_count": initial.get("window_count"),
            "focus_verified_active": focus_res.get("verified_active"),
            "uia_available": controls_res.get("uia_available"),
            "uia_status": controls_res.get("status"),
            "notepad_controls_found": controls_res.get("control_count", 0),
            "sample_controls": controls_res.get("controls", [])[:6],
            "notepad_rect": norm_rect,
            "clicked_coords": [cx, cy],
            "mouse_click_verification": (
                {
                    "verification_status": mouse_res.get("verification_status"),
                    "reason": mouse_res.get("reason"),
                    "evidence": mouse_res.get("evidence"),
                    "before_screenshot": mouse_res.get("before_screenshot"),
                    "after_screenshot": mouse_res.get("after_screenshot"),
                }
                if mouse_res
                else None
            ),
            "demo_text": demo_text,
            "verification_status": verified_res.get("verification_status"),
            "verification_reason": verified_res.get("reason"),
            "verification_evidence": verified_res.get("evidence"),
            "replacement_text": replacement_text,
            "replacement_verification": {
                "verification_status": replace_res.get("verification_status"),
                "reason": replace_res.get("reason"),
                "evidence": replace_res.get("evidence"),
            },
            "active_monitor": after_state.get("active_monitor"),
            "intentional_mismatch_verification": {
                "verification_status": mismatch_probe.get("verification_status"),
                "reason": mismatch_probe.get("reason"),
            },
            "emergency_stop_verified": {
                "blocked": estop_blocked.get("success") is False and estop_blocked.get("blocked_by") == "emergency_stop",
                "blocked_by": estop_blocked.get("blocked_by"),
            },
            "visual_diff": verified_res.get("visual_diff"),
            "before_screenshot_artifact": str(ARTIFACT_DIR / "cie_m1_before.png"),
            "after_screenshot_artifact": str(ARTIFACT_DIR / "cie_m1_after.png"),
        }
        print(json.dumps(summary, indent=2))
    finally:
        # Cleanly terminate only the Notepad process we spawned (avoids save prompt)
        try:
            for p in psutil.process_iter(["pid", "name"]):
                if p.info["pid"] == np_proc.pid:
                    p.kill()
        except Exception:
            pass
        try:
            np_proc.kill()
            np_proc.wait(timeout=3)
        except Exception:
            pass


if __name__ == "__main__":
    main()
