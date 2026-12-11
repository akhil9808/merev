"""Tests for MEREV CIE DesktopTaskExecutor, recovery, permissions, DPI/OCR, and API integration."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from PIL import Image

from core.agentic import computer_control as cc_mod
from core.agentic.computer_control import LaptopControlEngine
from core.agentic.desktop_task_engine import (
    DesktopTaskExecutor,
    classify_action_risk,
    plan_desktop_task,
)
from core.agentic.ui_perception import (
    extract_text_from_image_region,
    find_matching_controls,
    get_active_monitor,
    normalize_text_for_verification,
)


def test_partial_text_m1_mismatch_regression_and_whitespace_normalization(tmp_path):
    """Regression test for the exact live failure: 'M1 261210-231226' != 'MEREV CIE M1 Live 20261210-231226'."""
    assert normalize_text_for_verification("Hello\r\n  MEREV\tTest ") == "Hello MEREV Test"

    eng = LaptopControlEngine(screenshot_dir=str(tmp_path / "shots"), audit_log_path=str(tmp_path / "audit.jsonl"))
    s1 = str(tmp_path / "b.png")
    s2 = str(tmp_path / "a.png")
    Image.new("RGB", (100, 100), (0, 0, 0)).save(s1)
    Image.new("RGB", (100, 100), (255, 255, 255)).save(s2)

    before_s = {
        "success": True,
        "screenshot": {"path": s1},
        "windows": [{"title": "Untitled - Notepad", "rect": {"left": 0, "top": 0, "right": 100, "bottom": 100}}],
        "active_window": {"title": "Untitled - Notepad", "rect": {"left": 0, "top": 0, "right": 100, "bottom": 100}},
        "uia": {"status": "ok", "controls": []},
    }
    after_s = {
        "success": True,
        "screenshot": {"path": s2},
        "windows": [{"title": "Untitled - Notepad", "rect": {"left": 0, "top": 0, "right": 100, "bottom": 100}}],
        "active_window": {"title": "Untitled - Notepad", "rect": {"left": 0, "top": 0, "right": 100, "bottom": 100}},
        "uia": {"status": "ok", "controls": [{"control_type": "Document", "name": "Editor", "value_preview": ""}]},
    }

    with patch.object(eng, "execute_command", return_value={"success": True}):
        with patch.object(eng, "capture_desktop_state", side_effect=[before_s, after_s]):
            with patch.object(
                cc_mod,
                "extract_text_from_image_region",
                return_value={"available": True, "text": "M1 261210-231226", "lines": ["M1 261210-231226"]},
            ):
                res = eng.execute_verified_action(
                    "type_text",
                    {"text": "MEREV CIE M1 Live 20261210-231226", "expected_window": "Notepad"},
                    expected_text="MEREV CIE M1 Live 20261210-231226",
                )
                assert res["verification_status"] == "failed"
                assert res["evidence"]["source"] == "text_mismatch"
                assert "M1 261210-231226" in res["evidence"]["observed_text"]


def test_dpi_scaled_crop_coordinates_for_ocr(tmp_path):
    """Logical 1440x900 crop on a 2880x1800 physical screenshot crops at 2x scale."""
    img_path = str(tmp_path / "scaled.png")
    Image.new("RGB", (2880, 1800), (255, 255, 255)).save(img_path)

    captured_size = {}

    class _FakeOCR:
        def __call__(self, arr):
            captured_size["shape"] = arr.shape
            return ([[None, "Scaled Text OK", 0.99]], None)

    with patch("core.agentic.ui_perception._RAPIDOCR_ENGINE", _FakeOCR()):
        res = extract_text_from_image_region(
            img_path,
            crop_rect={"left": 100, "top": 100, "right": 500, "bottom": 300},
            virtual_screen_rect=(0, 0, 1440, 900),
        )
    assert res["available"] is True
    assert res["text"] == "Scaled Text OK"
    # 400x200 logical * 2.0 scale = 800x400 physical -> shape (400, 800, 3)
    assert captured_size["shape"] == (400, 800, 3)


def test_active_monitor_and_control_filtering():
    mons = [
        {"index": 0, "device": "DISPLAY1", "rect": [0, 0, 1920, 1080], "is_primary": True},
        {"index": 1, "device": "DISPLAY2", "rect": [1920, 0, 3840, 1080], "is_primary": False},
    ]
    with patch("core.agentic.ui_perception.discover_monitors", return_value=mons):
        m = get_active_monitor({"left": 2000, "top": 100, "right": 2600, "bottom": 500})
        assert m is not None
        assert m["device"] == "DISPLAY2"

    ctrls = [
        {"name": "Text Editor", "control_type": "Document", "automation_id": "RichEdit"},
        {"name": "Save", "control_type": "Button", "automation_id": "BtnSave"},
    ]
    assert len(find_matching_controls(ctrls, control_type="Document")) == 1
    assert find_matching_controls(ctrls, query="BtnSave")[0]["name"] == "Save"


def test_task_planner_permissions_and_bounded_recovery(tmp_path):
    # 1. Deterministic planning without LLM
    plan = plan_desktop_task("Open Notepad, write a short note titled MEREV Test, and verify that the note contains the requested text.")
    assert [s.action for s in plan] == ["capture_desktop_state", "launch_app", "focus_window", "type_text"]
    assert plan[-1].expected_text == "MEREV Test"

    # 2. Risk classification
    assert classify_action_risk("type_text", {"text": "MEREV Test", "expected_window": "Notepad"}) == "low_risk"
    assert classify_action_risk("delete_file", {"target": "foo.txt"}) == "confirmation_required"
    assert classify_action_risk("type_text", {"text": "delete C:\\secret"}) == "confirmation_required"

    # 3. Confirmation blocks sensitive steps without authorization
    eng = LaptopControlEngine(screenshot_dir=str(tmp_path / "shots"), audit_log_path=str(tmp_path / "audit.jsonl"))
    eb = MagicMock()
    executor = DesktopTaskExecutor(eng, event_bus=eb)

    blocked_res = executor.execute_task(
        structured_steps=[{"action": "delete_file", "target": "C:\\temp\\a.txt"}],
        authorized_high_risk=False,
    )
    assert blocked_res["status"] == "confirmation_required"
    assert blocked_res["success"] is False

    # 4. Never blindly repeat text entry when partial/mismatched text was already entered
    with patch.object(
        eng,
        "execute_verified_action",
        return_value={
            "success": False,
            "verification_status": "failed",
            "reason": "Entered text mismatch",
            "evidence": {"source": "text_mismatch", "observed_text": "partial"},
        },
    ) as mock_exec:
        mismatch_task = executor.execute_task(
            structured_steps=[
                {
                    "action": "type_text",
                    "target": "Notepad",
                    "params": {"text": "Hello"},
                    "expected_text": "Hello",
                    "recovery_strategy": "refocus_only_if_empty",
                }
            ]
        )
        assert mismatch_task["status"] == "failed"
        assert mock_exec.call_count == 1  # NO blind duplicate retry

    # 5. Safe bounded recovery when focus lost and zero text entered
    with patch.object(
        eng,
        "execute_verified_action",
        side_effect=[
            {
                "success": False,
                "verification_status": "failed",
                "reason": "Focus changed unexpectedly",
                "evidence": {"source": "focus_check", "observed_text": ""},
            },
            {
                "success": True,
                "verification_status": "verified_success",
                "reason": "UIA confirmed",
                "evidence": {"source": "uia_text", "observed_text": "Hello"},
            },
        ],
    ), patch.object(eng, "execute_command", return_value={"windows": [{"title": "Untitled - Notepad", "proc_name": "notepad.exe"}]}), patch.object(
        eng, "focus_window", return_value={"success": True, "verified_active": True}
    ):
        recovered = executor.execute_task(
            structured_steps=[
                {
                    "action": "type_text",
                    "target": "Notepad",
                    "params": {"text": "Hello"},
                    "expected_text": "Hello",
                    "recovery_strategy": "refocus_only_if_empty",
                }
            ]
        )
        assert recovered["success"] is True
        assert recovered["steps"][0]["status"] == "recovered_success"
        assert recovered["steps"][0]["attempts"] == 2
        assert eb.publish.called


def test_tool_registry_and_desktop_tool_plan_task():
    from tools import desktop_control_tool, tool_registry

    assert "desktop_control" in tool_registry.BUILTIN_TOOLS
    out = json.loads(
        desktop_control_tool.run(
            json.dumps({"action": "plan_task", "instruction": "Open Notepad and write MEREV Note"})
        )
    )
    assert out["success"] is True
    assert len(out["steps"]) == 4


def test_control_center_desktop_endpoints():
    from fastapi.testclient import TestClient
    import server.main as main_mod

    with TestClient(main_mod.app) as client:
        r_stop = client.post("/api/control/desktop/emergency-stop")
        assert r_stop.status_code == 200
        assert r_stop.json()["emergency_stopped"] is True

        r_status = client.get("/api/control/desktop/status")
        assert r_status.status_code == 200
        assert r_status.json()["emergency_stopped"] is True

        r_reset = client.post("/api/control/desktop/reset-stop")
        assert r_reset.status_code == 200
        assert r_reset.json()["emergency_stopped"] is False

        r_hist = client.get("/api/control/desktop/history?limit=5")
        assert r_hist.status_code == 200
        assert "entries" in r_hist.json()

        r_plan = client.post(
            "/api/control/desktop/plan",
            json={"instruction": "Open Notepad, write First line, select all and replace text with Second line, and close"},
        )
        assert r_plan.status_code == 200
        plan_data = r_plan.json()
        assert plan_data["success"] is True
        assert [s["action"] for s in plan_data["steps"]] == [
            "capture_desktop_state",
            "launch_app",
            "focus_window",
            "type_text",
            "send_hotkey",
            "type_text",
            "send_hotkey",
        ]

        r_bad_plan = client.post("/api/control/desktop/plan", json={"instruction": "   "})
        assert r_bad_plan.status_code == 400

        r_bad_task = client.post("/api/control/desktop/task", json={})
        assert r_bad_task.status_code == 400


def test_security_and_failure_edge_cases(tmp_path):
    from core.agentic.ui_perception import execute_uia_control_action, inspect_window_controls
    from tools import desktop_control_tool

    eng = LaptopControlEngine(screenshot_dir=str(tmp_path / "shots"), audit_log_path=str(tmp_path / "audit.jsonl"))
    hub = MagicMock()
    executor = DesktopTaskExecutor(eng, memory_hub=hub)

    # 1. Confirmation bypass attempt inside step params is stripped
    bypass_res = executor.execute_task(
        structured_steps=[{"action": "delete_file", "target": "C:\\x.txt", "params": {"confirmed": True}}],
        authorized_high_risk=False,
    )
    assert bypass_res["status"] == "confirmation_required"
    assert bypass_res["success"] is False

    # 2. Invalid window handles & stale UIA COM elements
    assert inspect_window_controls(0)["uia_available"] is False
    assert execute_uia_control_action(0, "Save", "invoke")["success"] is False

    # 3. Invalid coordinates rejected cleanly without crashing
    assert eng.click_at("bad", 10)["success"] is False
    assert eng.move_mouse(None, 20)["success"] is False
    assert eng.drag_and_drop(99999, 0, 10, 10)["success"] is False

    # 4. Clipboard failure falls back safely to keystroke typing
    mock_clip = MagicMock()
    mock_clip.paste.side_effect = RuntimeError("clipboard locked")
    mock_clip.copy.side_effect = RuntimeError("clipboard locked")
    with patch.object(eng, "get_active_window", return_value=None), patch.object(cc_mod, "HAS_PYAUTOGUI", True), patch.object(
        cc_mod, "pyautogui"
    ) as mock_ag, patch.object(cc_mod, "HAS_PYPERCLIP", True), patch.object(cc_mod, "pyperclip", mock_clip):
        clip_fb = eng.type_text("Hello Fallback")
        assert clip_fb["success"] is True
        assert clip_fb["method"] == "keystroke_typing"
        mock_ag.write.assert_called_once()

    # 5. Emergency stop activated mid-task halts immediately
    def _stop_after_first(*args, **kwargs):
        eng.emergency_stop()
        return {"success": True, "verification_status": "verified_success", "reason": "ok", "evidence": {}}

    with patch.object(eng, "execute_verified_action", side_effect=_stop_after_first):
        mid_res = executor.execute_task(
            structured_steps=[
                {"action": "focus_window", "target": "Notepad"},
                {"action": "type_text", "target": "Notepad", "params": {"text": "Second"}},
            ]
        )
        assert mid_res["status"] == "failed"
        assert mid_res["steps"][1]["actual_result"]["blocked_by"] == "emergency_stop"
    eng.reset_emergency_stop()

    # 6. MemoryHub receives lesson on verified task completion
    with patch.object(eng, "capture_desktop_state", return_value={"success": True}):
        ok_task = executor.execute_task(structured_steps=[{"action": "capture_desktop_state", "target": "desktop"}])
        assert ok_task["success"] is True
        hub.store_lesson.assert_called_once()

    # 7. Natural-language desktop_control_tool enforces confirmation on sensitive text
    out = desktop_control_tool.run("type delete C:\\important")
    assert "confirmation" in out.lower() or "error" in out.lower()


def test_workflows_a_b_c_planning():
    wf_a = plan_desktop_task("Open Notepad and write: MEREV is operating locally.")
    assert [s.action for s in wf_a] == ["capture_desktop_state", "launch_app", "focus_window", "type_text"]
    assert "MEREV is operating locally" in (wf_a[-1].expected_text or "")

    wf_b = plan_desktop_task("Select all text and replace it with: Computer Intelligence Engine verified.")
    assert [s.action for s in wf_b] == ["capture_desktop_state", "send_hotkey", "type_text"]
    assert wf_b[1].params["keys"] == ["ctrl", "a"]
    assert wf_b[2].expected_text == "Computer Intelligence Engine verified"

    wf_c = plan_desktop_task("Verify the text and close Notepad without saving.")
    assert wf_c[-1].action == "send_hotkey"
    assert wf_c[-1].params["keys"] == ["alt", "f4"]

