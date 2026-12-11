"""Unit tests for MEREV Computer Intelligence Engine — Milestone 1 (mocked I/O)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from core.agentic import computer_control as cc_mod
from core.agentic.computer_control import LaptopControlEngine, WindowInfo
from core.agentic.ui_perception import compute_visual_diff, inspect_window_controls


def _dummy_win(title: str = "Untitled - Notepad", hwnd: int = 12345) -> WindowInfo:
    return WindowInfo(hwnd=hwnd, title=title, rect=(100, 100, 900, 700), pid=999, proc_name="notepad.exe", is_active=True)


def test_uia_graceful_fallback_when_unavailable():
    with patch.object(cc_mod, "_inspect_window_controls") as _:
        pass
    with patch("core.agentic.ui_perception.HAS_COMTYPES", False):
        res = inspect_window_controls(12345)
        assert res["uia_available"] is False
        assert res["status"] == "fallback_win32_only"
        assert res["controls"] == []


def test_mouse_action_primitives_mocked(tmp_path):
    eng = LaptopControlEngine(screenshot_dir=str(tmp_path / "shots"), audit_log_path=str(tmp_path / "audit.jsonl"))
    with patch.object(cc_mod, "HAS_PYAUTOGUI", True), patch.object(cc_mod, "pyautogui") as mock_ag:
        assert eng.execute_command("move_mouse", {"x": 200, "y": 300})["success"] is True
        mock_ag.moveTo.assert_called_with(200, 300, duration=0.1)

        assert eng.execute_command("double_click", {"x": 210, "y": 310})["success"] is True
        mock_ag.click.assert_called_with(x=210, y=310, clicks=2, button="left")

        assert eng.execute_command("right_click", {"x": 220, "y": 320})["success"] is True
        mock_ag.click.assert_called_with(x=220, y=320, clicks=1, button="right")

        assert eng.execute_command("scroll", {"clicks": -120, "x": 200, "y": 300})["success"] is True
        mock_ag.scroll.assert_called_with(-120, x=200, y=300)

        assert eng.execute_command("drag_and_drop", {"start_x": 10, "start_y": 20, "end_x": 110, "end_y": 120})["success"] is True
        mock_ag.dragTo.assert_called_with(110, 120, duration=0.3, button="left")


def test_verified_action_outcomes_verified_uncertain_and_failed(tmp_path):
    eng = LaptopControlEngine(screenshot_dir=str(tmp_path / "shots"), audit_log_path=str(tmp_path / "audit.jsonl"))
    s1 = str(tmp_path / "before.png")
    s2 = str(tmp_path / "after.png")
    from PIL import Image
    Image.new("RGB", (40, 40), (0, 0, 0)).save(s1)
    Image.new("RGB", (40, 40), (255, 255, 255)).save(s2)

    before_state = {"success": True, "screenshot": {"path": s1}, "uia": {"status": "ok", "controls": []}}
    after_uia_match = {
        "success": True,
        "screenshot": {"path": s2},
        "uia": {"status": "ok", "controls": [{"name": "Text Editor", "value_preview": "Hello MEREV"}]},
    }
    after_uia_miss_visual_hit = {
        "success": True,
        "screenshot": {"path": s2},
        "uia": {"status": "fallback_win32_only", "controls": []},
    }
    after_no_change = {
        "success": True,
        "screenshot": {"path": s1},
        "uia": {"status": "ok", "controls": []},
    }

    with patch.object(eng, "execute_command", return_value={"success": True}), patch.object(
        cc_mod, "extract_text_from_image_region", return_value={"available": False, "text": ""}
    ):
        with patch.object(eng, "capture_desktop_state", side_effect=[before_state, after_uia_match]):
            r_ok = eng.execute_verified_action("type_text", {"text": "Hello MEREV"}, expected_text="Hello MEREV")
            assert r_ok["verification_status"] == "verified_success"
            assert r_ok["success"] is True

        with patch.object(eng, "capture_desktop_state", side_effect=[before_state, after_uia_miss_visual_hit]):
            r_unc = eng.execute_verified_action("type_text", {"text": "Hello MEREV"}, expected_text="Hello MEREV")
            assert r_unc["verification_status"] == "uncertain"
            assert r_unc["success"] is False

        with patch.object(eng, "capture_desktop_state", side_effect=[before_state, after_no_change]):
            r_fail = eng.execute_verified_action("type_text", {"text": "Hello MEREV"}, expected_text="Hello MEREV")
            assert r_fail["verification_status"] == "failed"
            assert r_fail["success"] is False


def test_safety_emergency_stop_session_and_sensitive_confirmation(tmp_path):
    audit_path = tmp_path / "audit.jsonl"
    eng = LaptopControlEngine(screenshot_dir=str(tmp_path / "shots"), audit_log_path=str(audit_path))

    # 1. Sensitive action blocked without confirmation
    r_sens = eng.execute_command("type_text", {"text": "delete C:\\important"})
    assert r_sens["success"] is False
    assert r_sens["confirmation_required"] is True

    # 2. Session boundary check blocks non-interactive Session 0
    with patch.object(eng, "_is_interactive_session", return_value=False):
        r_sess = eng.execute_command("move_mouse", {"x": 10, "y": 10})
        assert r_sess["success"] is False
        assert r_sess["blocked_by"] == "session_boundary"

    # 3. Emergency stop blocks all subsequent actions until reset
    eng.emergency_stop()
    r_es = eng.execute_command("move_mouse", {"x": 10, "y": 10})
    assert r_es["success"] is False
    assert r_es["blocked_by"] == "emergency_stop"

    eng.reset_emergency_stop()
    assert eng.is_emergency_stopped() is False

    # 4. Audit log recorded all blocked/safety events
    lines = [json.loads(l) for l in audit_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(lines) >= 3


def test_verified_action_target_window_disappears(tmp_path):
    eng = LaptopControlEngine(screenshot_dir=str(tmp_path / "shots"), audit_log_path=str(tmp_path / "audit.jsonl"))
    before_state = {
        "success": True,
        "screenshot": {"path": ""},
        "windows": [{"title": "Untitled - Notepad", "hwnd": 101}],
        "active_window": {"title": "Untitled - Notepad", "hwnd": 101},
        "uia": {"status": "ok", "controls": []},
    }
    after_state = {
        "success": True,
        "screenshot": {"path": ""},
        "windows": [{"title": "Other Window", "hwnd": 202}],
        "active_window": {"title": "Other Window", "hwnd": 202},
        "uia": {"status": "ok", "controls": []},
    }
    with patch.object(eng, "execute_command", return_value={"success": True}):
        with patch.object(eng, "capture_desktop_state", side_effect=[before_state, after_state]):
            res = eng.execute_verified_action(
                "type_text",
                {"text": "hello", "expected_window": "Notepad"},
                expected_text="hello",
            )
            assert res["verification_status"] == "failed"
            assert res["success"] is False
            assert "disappeared" in res["reason"].lower()


def test_verified_action_unexpected_focus_change(tmp_path):
    eng = LaptopControlEngine(screenshot_dir=str(tmp_path / "shots"), audit_log_path=str(tmp_path / "audit.jsonl"))
    before_state = {
        "success": True,
        "screenshot": {"path": ""},
        "windows": [{"title": "Untitled - Notepad", "hwnd": 101}, {"title": "Settings", "hwnd": 303}],
        "active_window": {"title": "Untitled - Notepad", "hwnd": 101},
        "uia": {"status": "ok", "controls": []},
    }
    after_state = {
        "success": True,
        "screenshot": {"path": ""},
        "windows": [{"title": "Untitled - Notepad", "hwnd": 101}, {"title": "Settings", "hwnd": 303}],
        "active_window": {"title": "Settings", "hwnd": 303},
        "uia": {"status": "ok", "controls": []},
    }
    with patch.object(eng, "execute_command", return_value={"success": True}):
        with patch.object(eng, "capture_desktop_state", side_effect=[before_state, after_state]):
            res = eng.execute_verified_action(
                "type_text",
                {"text": "hello", "expected_window": "Notepad"},
                expected_text="hello",
            )
            assert res["verification_status"] == "failed"
            assert res["success"] is False
            assert "focus changed unexpectedly" in res["reason"].lower()


def test_audit_log_integrity_records_required_fields(tmp_path):
    audit_path = tmp_path / "audit.jsonl"
    eng = LaptopControlEngine(screenshot_dir=str(tmp_path / "shots"), audit_log_path=str(audit_path))
    with patch.object(eng, "execute_command", return_value={"success": True}):
        with patch.object(
            eng,
            "capture_desktop_state",
            side_effect=[
                {"success": True, "screenshot": {"path": ""}, "uia": {"status": "skipped", "controls": []}},
                {"success": True, "screenshot": {"path": ""}, "uia": {"status": "ok", "controls": [{"name": "Edit", "value_preview": "ok"}]}},
            ],
        ):
            eng.execute_verified_action("type_text", {"text": "ok"}, expected_text="ok")

    records = [json.loads(line) for line in audit_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(records) == 1
    rec = records[0]
    for key in ("timestamp_utc", "action", "params_keys", "success", "verification_status"):
        assert key in rec
    assert rec["verification_status"] == "verified_success"


def test_desktop_control_tool_smoke():
    from tools import desktop_control_tool

    with patch.object(
        desktop_control_tool._engine,
        "execute_command",
        return_value={"success": True, "windows": [{"title": "Notepad", "hwnd": 1}], "count": 1},
    ):
        out = json.loads(desktop_control_tool.run(json.dumps({"action": "list_windows"})))
        assert out["success"] is True
        assert out["count"] == 1


def test_cv2_and_pyautogui_lazy_import_in_clean_subprocess():
    import subprocess
    import sys

    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys; "
                "import core.agentic.computer_control; "
                "assert 'cv2' not in sys.modules; "
                "assert 'pyautogui' not in sys.modules"
            ),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr


def test_window_rect_normalization_and_validation():
    import pytest
    from core.agentic.computer_control import compute_rect_center, normalize_window_rect

    # 1. Dictionary rectangle (WindowInfo.to_dict() contract)
    dict_rect = {"left": 100, "top": 200, "right": 900, "bottom": 600, "width": 800, "height": 400}
    norm_d = normalize_window_rect(dict_rect)
    assert norm_d == {"left": 100, "top": 200, "right": 900, "bottom": 600, "width": 800, "height": 400}
    assert compute_rect_center(dict_rect) == (500, 400)

    # 2. Tuple rectangle (WindowInfo.rect contract)
    tuple_rect = (100, 200, 900, 600)
    assert normalize_window_rect(tuple_rect) == norm_d
    assert compute_rect_center(tuple_rect) == (500, 400)

    # 3. Missing coordinates
    for bad in (None, {}, {"left": 10, "top": 20}, {"left": 10, "top": 20, "right": 100, "bottom": None}, (10, 20)):
        with pytest.raises(ValueError, match="missing|4 non-null"):
            normalize_window_rect(bad)

    # 4. Invalid / minimized bounds
    with pytest.raises(ValueError, match="minimized|off-screen"):
        normalize_window_rect({"left": -32000, "top": -32000, "right": -31840, "bottom": -31972})
    with pytest.raises(ValueError, match="invalid|zero-sized"):
        normalize_window_rect({"left": 500, "top": 200, "right": 100, "bottom": 600})

    # 5. Zero-sized rectangle
    with pytest.raises(ValueError, match="zero-sized"):
        normalize_window_rect({"left": 100, "top": 200, "right": 100, "bottom": 600})
    with pytest.raises(ValueError, match="zero-sized"):
        normalize_window_rect((100, 200, 500, 200))


def test_text_verification_hierarchy_ocr_mismatch_and_not_entered(tmp_path):
    from PIL import Image

    eng = LaptopControlEngine(screenshot_dir=str(tmp_path / "shots"), audit_log_path=str(tmp_path / "audit.jsonl"))
    s1 = str(tmp_path / "before.png")
    s2 = str(tmp_path / "after.png")
    Image.new("RGB", (80, 80), (0, 0, 0)).save(s1)
    Image.new("RGB", (80, 80), (255, 255, 255)).save(s2)

    before_state = {
        "success": True,
        "screenshot": {"path": s1},
        "windows": [{"title": "Untitled - Notepad", "rect": {"left": 0, "top": 0, "right": 80, "bottom": 80}}],
        "active_window": {"title": "Untitled - Notepad", "rect": {"left": 0, "top": 0, "right": 80, "bottom": 80}},
        "uia": {"status": "ok", "controls": []},
    }
    after_ocr_state = {
        "success": True,
        "screenshot": {"path": s2},
        "windows": [{"title": "Untitled - Notepad", "rect": {"left": 0, "top": 0, "right": 80, "bottom": 80}}],
        "active_window": {"title": "Untitled - Notepad", "rect": {"left": 0, "top": 0, "right": 80, "bottom": 80}},
        "uia": {"status": "ok", "controls": [{"control_type": "Document", "name": "Text Editor", "value_preview": ""}]},
    }
    after_wrong_uia = {
        "success": True,
        "screenshot": {"path": s2},
        "windows": [{"title": "Untitled - Notepad", "rect": {"left": 0, "top": 0, "right": 80, "bottom": 80}}],
        "active_window": {"title": "Untitled - Notepad", "rect": {"left": 0, "top": 0, "right": 80, "bottom": 80}},
        "uia": {"status": "ok", "controls": [{"control_type": "Document", "name": "Text Editor", "value_preview": "Wrong Text"}]},
    }

    with patch.object(eng, "execute_command", return_value={"success": True}):
        # 1. OCR fallback confirms expected text when UIA value_preview is empty
        with patch.object(eng, "capture_desktop_state", side_effect=[before_state, after_ocr_state]):
            with patch.object(
                cc_mod,
                "extract_text_from_image_region",
                return_value={"available": True, "text": "Unique Run 123", "lines": ["Unique Run 123"]},
            ):
                r_ocr = eng.execute_verified_action(
                    "type_text",
                    {"text": "Unique Run 123", "expected_window": "Notepad"},
                    expected_text="Unique Run 123",
                )
                assert r_ocr["verification_status"] == "verified_success"
                assert r_ocr["evidence"]["source"] == "target_window_ocr"
                assert r_ocr["evidence"]["ocr_matched"] is True

        # 2. Incorrect text entered (even with visual diff) -> failed, not verified_success
        with patch.object(eng, "capture_desktop_state", side_effect=[before_state, after_wrong_uia]):
            with patch.object(cc_mod, "extract_text_from_image_region", return_value={"available": False, "text": ""}):
                r_wrong = eng.execute_verified_action(
                    "type_text",
                    {"text": "Unique Run 123", "expected_window": "Notepad"},
                    expected_text="Unique Run 123",
                )
                assert r_wrong["verification_status"] == "failed"
                assert r_wrong["evidence"]["source"] == "text_mismatch"

        # 3. Text not entered (no visual change, no UIA/OCR) -> failed
        with patch.object(eng, "capture_desktop_state", side_effect=[before_state, before_state]):
            with patch.object(cc_mod, "extract_text_from_image_region", return_value={"available": False, "text": ""}):
                r_none = eng.execute_verified_action(
                    "type_text",
                    {"text": "Unique Run 123", "expected_window": "Notepad"},
                    expected_text="Unique Run 123",
                )
                assert r_none["verification_status"] == "failed"


def test_mouse_click_verification_focusable_vs_no_effect(tmp_path):
    from PIL import Image

    eng = LaptopControlEngine(screenshot_dir=str(tmp_path / "shots"), audit_log_path=str(tmp_path / "audit.jsonl"))
    s1 = str(tmp_path / "before.png")
    s2 = str(tmp_path / "after.png")
    Image.new("RGB", (40, 40), (0, 0, 0)).save(s1)
    Image.new("RGB", (40, 40), (255, 255, 255)).save(s2)

    before_click = {
        "success": True,
        "screenshot": {"path": s1},
        "windows": [{"title": "Untitled - Notepad"}],
        "active_window": {"title": "Untitled - Notepad"},
        "uia": {"status": "ok", "controls": [{"automation_id": "ed", "control_type": "Document", "name": "Editor", "has_keyboard_focus": False, "is_selected": None, "toggle_state": None, "value_preview": ""}]},
    }
    after_focus_changed = {
        "success": True,
        "screenshot": {"path": s2},
        "windows": [{"title": "Untitled - Notepad"}],
        "active_window": {"title": "Untitled - Notepad"},
        "uia": {"status": "ok", "controls": [{"automation_id": "ed", "control_type": "Document", "name": "Editor", "has_keyboard_focus": True, "is_selected": None, "toggle_state": None, "value_preview": ""}]},
    }
    after_no_uia_change = {
        "success": True,
        "screenshot": {"path": s2},
        "windows": [{"title": "Untitled - Notepad"}],
        "active_window": {"title": "Untitled - Notepad"},
        "uia": {"status": "ok", "controls": [{"automation_id": "ed", "control_type": "Document", "name": "Editor", "has_keyboard_focus": False, "is_selected": None, "toggle_state": None, "value_preview": ""}]},
    }

    with patch.object(eng, "execute_command", return_value={"success": True}):
        # 1. Focusable control gained keyboard focus -> verified_success
        with patch.object(eng, "capture_desktop_state", side_effect=[before_click, after_focus_changed]):
            r_focus = eng.execute_verified_action("click_at", {"x": 200, "y": 200, "expected_window": "Notepad"})
            assert r_focus["verification_status"] == "verified_success"
            assert r_focus["evidence"]["source"] == "uia_state_change"
            assert r_focus["evidence"]["uia_state_changed"] is True

        # 2. No UIA state/focus change (even with visual diff) -> uncertain
        with patch.object(eng, "capture_desktop_state", side_effect=[before_click, after_no_uia_change]):
            r_unc = eng.execute_verified_action("click_at", {"x": 200, "y": 200, "expected_window": "Notepad"})
            assert r_unc["verification_status"] == "uncertain"
            assert r_unc["success"] is False
            assert r_unc["evidence"]["source"] == "none"

