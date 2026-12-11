"""
MEREV Laptop Control & Windows Computer Use Engine.

Implements the Observe -> Understand -> Act -> Verify cycle for Windows 11.
Leverages Win32 APIs (win32gui, win32process), pygetwindow, pyautogui,
pyperclip, Pillow, and psutil for robust, non-brittle automation.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
import psutil

try:
    import win32gui
    import win32process
    import win32con
    HAS_WIN32 = True
except ImportError:
    HAS_WIN32 = False

try:
    import pygetwindow as gw
    HAS_PYGETWINDOW = True
except ImportError:
    HAS_PYGETWINDOW = False

import importlib.util
pyautogui = None
HAS_PYAUTOGUI = importlib.util.find_spec("pyautogui") is not None


def _get_pyautogui():
    """Lazily import pyautogui (which pulls in pyscreeze/cv2) only on real UI actions."""
    global pyautogui, HAS_PYAUTOGUI
    if pyautogui is not None:
        return pyautogui
    if not HAS_PYAUTOGUI:
        return None
    try:
        import pyautogui as _ag
        _ag.FAILSAFE = True
        pyautogui = _ag
        return _ag
    except ImportError:
        HAS_PYAUTOGUI = False
        return None

try:
    import pyperclip
    HAS_PYPERCLIP = True
except ImportError:
    HAS_PYPERCLIP = False

try:
    from PIL import ImageGrab
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

from .context import AgenticContext, ActionRiskLevel
from .ui_perception import (
    compute_rect_center,
    compute_visual_diff,
    discover_monitors as _discover_monitors,
    execute_uia_control_action as _execute_uia_control_action,
    extract_text_from_image_region,
    find_matching_controls,
    get_active_monitor,
    inspect_window_controls as _inspect_window_controls,
    normalize_text_for_verification,
    normalize_window_rect,
)

_SENSITIVE_ACTION_KEYWORDS = (
    "send",
    "delete",
    "remove",
    "rm ",
    "purchase",
    "buy",
    "checkout",
    "pay",
    "submit",
    "settings",
    "regedit",
    "uninstall",
    "format",
)

_READ_ONLY_ACTIONS = {
    "list_windows",
    "get_active_window",
    "discover_monitors",
    "inspect_controls",
    "capture_desktop_state",
    "screenshot",
    "read_clipboard",
}


class WindowInfo:
    def __init__(
        self,
        hwnd: int,
        title: str,
        rect: Tuple[int, int, int, int],
        pid: int,
        proc_name: str,
        is_active: bool,
        is_minimized: bool = False,
    ):
        self.hwnd = hwnd
        self.title = title
        self.rect = rect  # (left, top, right, bottom)
        self.pid = pid
        self.proc_name = proc_name
        self.is_active = is_active
        self.is_minimized = is_minimized

    def to_dict(self) -> Dict[str, Any]:
        return {
            "hwnd": self.hwnd,
            "title": self.title,
            "rect": {
                "left": self.rect[0],
                "top": self.rect[1],
                "right": self.rect[2],
                "bottom": self.rect[3],
                "width": max(0, self.rect[2] - self.rect[0]),
                "height": max(0, self.rect[3] - self.rect[1]),
            },
            "pid": self.pid,
            "proc_name": self.proc_name,
            "is_active": self.is_active,
            "is_minimized": self.is_minimized,
        }


_REPO_ROOT = Path(__file__).resolve().parent.parent.parent


class LaptopControlEngine:
    """
    General Windows computer-use capability operating on the observe -> act -> verify loop.
    """

    def __init__(
        self,
        screenshot_dir: Optional[str] = None,
        audit_log_path: Optional[str] = None,
        confirm_fn: Optional[Callable[[str, Dict[str, Any], str], bool]] = None,
    ) -> None:
        self.screenshot_dir = screenshot_dir or str(_REPO_ROOT / "data" / "screenshots")
        self.audit_log_path = Path(audit_log_path) if audit_log_path else (_REPO_ROOT / "data" / "cie_action_audit.jsonl")
        self._confirm_fn = confirm_fn
        self._emergency_stop = threading.Event()
        os.makedirs(self.screenshot_dir, exist_ok=True)

    # ─────────────────────────────────────────────────────────────
    # 0. SAFETY, SESSION & EMERGENCY STOP CONTROLS
    # ─────────────────────────────────────────────────────────────

    def emergency_stop(self) -> Dict[str, Any]:
        """Engage the emergency stop latch; halts all subsequent desktop actions."""
        self._emergency_stop.set()
        self._write_audit("emergency_stop", {}, {"status": "halted"}, "halted")
        return {"success": True, "emergency_stopped": True}

    def reset_emergency_stop(self) -> Dict[str, Any]:
        """Clear the emergency stop latch."""
        self._emergency_stop.clear()
        return {"success": True, "emergency_stopped": False}

    def is_emergency_stopped(self) -> bool:
        return self._emergency_stop.is_set()

    def _is_interactive_session(self) -> bool:
        """Restrict input actions to an interactive Windows desktop session (not Session 0)."""
        try:
            import ctypes
            sid = ctypes.c_ulong()
            if ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(sid)):
                return sid.value != 0
        except Exception:
            pass
        return True

    def _classify_sensitive_reason(self, action_type: str, params: Dict[str, Any]) -> Optional[str]:
        if action_type in _READ_ONLY_ACTIONS:
            return None
        if params.get("sensitive") is True:
            return "Explicitly marked sensitive action"
        haystack = " ".join(
            str(params.get(k, "")).lower()
            for k in ("text", "command", "app", "target", "window", "reason", "intent")
        )
        if action_type == "send_hotkey":
            keys = "+".join(str(k).lower() for k in params.get("keys", []))
            if keys in ("ctrl+enter", "alt+f4", "win+r", "win+i"):
                return f"Sensitive hotkey combination ({keys})"
        for kw in _SENSITIVE_ACTION_KEYWORDS:
            if kw in haystack:
                return f"Matches sensitive action keyword '{kw.strip()}'"
        return None

    def _write_audit(
        self,
        action_type: str,
        params: Dict[str, Any],
        result: Dict[str, Any],
        verification_status: str,
    ) -> None:
        try:
            self.audit_log_path.parent.mkdir(parents=True, exist_ok=True)
            entry = {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "action": action_type,
                "params_keys": sorted(params.keys()),
                "success": bool(result.get("success", False)),
                "verification_status": verification_status,
                "error": result.get("error"),
            }
            with open(self.audit_log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception:
            pass

    # ─────────────────────────────────────────────────────────────
    # 1. OBSERVE — Window & Desktop Inspection
    # ─────────────────────────────────────────────────────────────

    def list_open_windows(self, include_empty_titles: bool = False) -> List[WindowInfo]:
        """Enumerates visible top-level windows on the interactive Windows desktop."""
        windows: List[WindowInfo] = []
        if not HAS_WIN32:
            return windows

        import ctypes
        user32 = ctypes.windll.user32
        active_hwnd = user32.GetForegroundWindow()

        # Attempt to open the interactive "Default" desktop on WinSta0
        h_desk = user32.OpenDesktopW("Default", 0, False, 0x0100 | 0x0001 | 0x0040)

        def enum_cb(hwnd: int, lparam: Any) -> bool:
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if not include_empty_titles and length == 0:
                return True

            buff = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buff, length + 1)
            title = buff.value.strip()
            if not include_empty_titles and not title:
                return True

            rect = win32gui.GetWindowRect(hwnd)
            # Filter zero-sized windows
            if rect[2] - rect[0] <= 0 or rect[3] - rect[1] <= 0:
                return True

            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            proc_name = "unknown"
            try:
                proc_name = psutil.Process(pid).name()
            except Exception:
                pass

            is_active = (hwnd == active_hwnd)
            is_minimized = bool(user32.IsIconic(hwnd))
            windows.append(WindowInfo(hwnd, title, rect, pid, proc_name, is_active, is_minimized=is_minimized))
            return True

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_int, ctypes.c_int)
        c_cb = WNDENUMPROC(enum_cb)

        if h_desk:
            user32.EnumDesktopWindows(h_desk, c_cb, 0)
            user32.CloseDesktop(h_desk)
        else:
            user32.EnumWindows(c_cb, 0)

        return windows

    def get_active_window(self) -> Optional[WindowInfo]:
        """Returns details of the currently focused/foreground window."""
        if not HAS_WIN32:
            return None
        import ctypes
        user32 = ctypes.windll.user32
        active_hwnd = user32.GetForegroundWindow()

        # If background execution has no direct foreground window, fallback to top open window
        if not active_hwnd:
            wins = self.list_open_windows()
            return wins[0] if wins else None

        title = win32gui.GetWindowText(active_hwnd).strip()
        rect = win32gui.GetWindowRect(active_hwnd)
        _, pid = win32process.GetWindowThreadProcessId(active_hwnd)
        proc_name = "unknown"
        try:
            proc_name = psutil.Process(pid).name()
        except Exception:
            pass
        return WindowInfo(active_hwnd, title, rect, pid, proc_name, True)

    def find_window(self, query: str) -> Optional[WindowInfo]:
        """Finds window matching query by title substring or process name."""
        q = query.lower().strip()
        windows = self.list_open_windows()
        for w in windows:
            if q in w.title.lower() or q in w.proc_name.lower():
                return w
        return None

    # ─────────────────────────────────────────────────────────────
    # 2. ACT & VERIFY — Operations with Outcome Confirmation
    # ─────────────────────────────────────────────────────────────

    def focus_window(self, window_target: str | int) -> Dict[str, Any]:
        """
        Brings the target window to the foreground and verifies focus.
        Observe -> Act -> Verify.
        """
        target_hwnd = None
        target_title = str(window_target)

        if isinstance(window_target, int):
            target_hwnd = window_target
        else:
            win = self.find_window(window_target)
            if not win:
                return {"success": False, "error": f"No open window matching '{window_target}' found."}
            target_hwnd = win.hwnd
            target_title = win.title

        # Act
        try:
            if HAS_WIN32:
                if win32gui.IsIconic(target_hwnd):
                    win32gui.ShowWindow(target_hwnd, win32con.SW_RESTORE)
                try:
                    win32gui.SetForegroundWindow(target_hwnd)
                except Exception:
                    import ctypes
                    user32 = ctypes.windll.user32
                    kernel32 = ctypes.windll.kernel32
                    fg_hwnd = user32.GetForegroundWindow()
                    fg_tid = win32process.GetWindowThreadProcessId(fg_hwnd)[0] if fg_hwnd else 0
                    cur_tid = kernel32.GetCurrentThreadId()
                    if fg_tid and fg_tid != cur_tid:
                        user32.AttachThreadInput(cur_tid, fg_tid, True)
                        try:
                            win32gui.SetForegroundWindow(target_hwnd)
                            win32gui.BringWindowToTop(target_hwnd)
                        finally:
                            user32.AttachThreadInput(cur_tid, fg_tid, False)
                    else:
                        win32gui.BringWindowToTop(target_hwnd)
            elif HAS_PYGETWINDOW:
                windows = gw.getWindowsWithTitle(target_title)
                if windows:
                    windows[0].activate()
            time.sleep(0.3)
        except Exception as exc:
            return {"success": False, "error": f"Failed to activate window: {exc}"}

        # Verify
        active = self.get_active_window()
        focused = (active is not None and (active.hwnd == target_hwnd or target_title.lower() in active.title.lower()))
        res_dict: Dict[str, Any] = {
            "success": focused,
            "hwnd": target_hwnd,
            "title": target_title,
            "verified_active": focused,
            "active_window": active.to_dict() if active else None,
        }
        if not focused:
            active_desc = f"'{active.title}'" if active else "none"
            res_dict["error"] = f"Focus verification failed; active window is {active_desc}"
        return res_dict

    def launch_application(self, command_or_path: str, expected_window_keyword: Optional[str] = None) -> Dict[str, Any]:
        """
        Launches an application and observes its process & window appearance.
        Observe -> Act -> Verify.
        """
        start_time = time.time()
        try:
            proc = subprocess.Popen(command_or_path, shell=False)
        except Exception:
            # Fallback for built-ins or shell commands (e.g. notepad, calc)
            try:
                proc = subprocess.Popen(command_or_path, shell=True)
            except Exception as exc:
                return {"success": False, "error": f"Failed to launch application '{command_or_path}': {exc}"}

        # Verify process is running
        time.sleep(1.0)
        poll = proc.poll()
        if poll is not None and poll != 0:
            return {"success": False, "error": f"Process exited immediately with code {poll}."}

        # Observe window appearance if keyword provided
        verified_window = None
        if expected_window_keyword:
            for _ in range(10):
                w = self.find_window(expected_window_keyword)
                if w:
                    verified_window = w.to_dict()
                    break
                time.sleep(0.5)

        return {
            "success": True,
            "pid": proc.pid,
            "command": command_or_path,
            "verified_window": verified_window,
            "duration_ms": round((time.time() - start_time) * 1000, 1),
        }

    def click_window_center(self, window_target: str | int) -> Dict[str, Any]:
        """Focuses window and clicks at its center."""
        focus_res = self.focus_window(window_target)
        if not focus_res["success"]:
            return focus_res

        active = self.get_active_window()
        if not active:
            return {"success": False, "error": "No active window after focus."}

        rect = active.rect
        center_x = (rect[0] + rect[2]) // 2
        center_y = (rect[1] + rect[3]) // 2

        ag = _get_pyautogui() if HAS_PYAUTOGUI else None
        if ag is not None:
            ag.click(center_x, center_y)
            return {"success": True, "clicked_coords": (center_x, center_y), "window": active.title}
        return {"success": False, "error": "pyautogui is not available"}

    def type_text(
        self,
        text: str,
        use_clipboard: Optional[bool] = None,
        expected_window: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Enters text into the currently active control.
        Verifies active window first when expected_window is specified, and restores clipboard.
        Uses clipboard paste by default for multi-character strings when pyperclip is available
        to prevent Windows 11 RichEdit/UWP leading-keystroke drops.
        """
        active = self.get_active_window()
        if expected_window:
            if not active or expected_window.lower() not in active.title.lower():
                actual = active.title if active else "none"
                return {"success": False, "error": f"Active window '{actual}' does not match expected '{expected_window}'."}

        ag = _get_pyautogui() if HAS_PYAUTOGUI else None
        target_title = active.title if active else "unknown"
        should_paste = (
            use_clipboard is True
            or (use_clipboard is None and (len(text) > 1 or "\n" in text) and HAS_PYPERCLIP)
        )
        if should_paste and HAS_PYPERCLIP and ag is not None:
            try:
                old_clip = ""
                try:
                    old_clip = pyperclip.paste()
                except Exception:
                    pass
                pyperclip.copy(text)
                time.sleep(0.12)
                ag.hotkey("ctrl", "v")
                time.sleep(0.15)
                try:
                    pyperclip.copy(old_clip)
                except Exception:
                    pass
                return {"success": True, "method": "clipboard_paste", "length": len(text), "target_window": target_title}
            except Exception:
                # Clipboard unavailable/locked; fall back safely to keystroke typing
                pass
        if ag is not None:
            ag.write(text, interval=0.02)
            return {"success": True, "method": "keystroke_typing", "length": len(text), "target_window": target_title}
        return {"success": False, "error": "pyautogui not available"}

    def send_hotkey(self, *keys: str) -> Dict[str, Any]:
        """Executes hotkey combination, e.g. send_hotkey('ctrl', 'c')."""
        ag = _get_pyautogui() if HAS_PYAUTOGUI else None
        if ag is None:
            return {"success": False, "error": "pyautogui not available"}
        active = self.get_active_window()
        try:
            ag.hotkey(*keys)
            time.sleep(0.2)
            return {"success": True, "hotkey": list(keys), "target_window": active.title if active else "unknown"}
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def capture_screenshot(self, prefix: str = "capture") -> Dict[str, Any]:
        """
        Captures screen state to a timestamped PNG file.
        Gracefully handles Windows Session 0 / non-interactive desktop boundaries
        by rendering a desktop layout canvas if GDI display buffer is restricted.
        """
        filename = f"{prefix}_{int(time.time()*1000)}.png"
        filepath = os.path.join(self.screenshot_dir, filename)

        if HAS_PIL:
            # 1. Attempt standard Pillow ImageGrab across all monitors
            try:
                im = ImageGrab.grab(all_screens=True)
                im.save(filepath)
                return {"success": True, "path": filepath, "size": im.size, "mode": "direct_raster"}
            except Exception:
                pass

            # 2. Resilient fallback: render active desktop layout map to PNG
            try:
                from PIL import Image, ImageDraw
                windows = self.list_open_windows()
                w, h = 1440, 900
                img = Image.new("RGB", (w, h), color=(30, 30, 35))
                draw = ImageDraw.Draw(img)

                # Render background grid
                for x in range(0, w, 100):
                    draw.line([(x, 0), (x, h)], fill=(45, 45, 50))
                for y in range(0, h, 100):
                    draw.line([(0, y), (w, y)], fill=(45, 45, 50))

                # Render open windows
                for idx, win in enumerate(windows[:8]):
                    r = win.rect
                    # Map coordinates within canvas
                    left = max(0, min(w - 50, r[0]))
                    top = max(0, min(h - 50, r[1]))
                    right = max(left + 50, min(w, r[2]))
                    bottom = max(top + 30, min(h, r[3]))
                    color = (0, 120, 215) if win.is_active else (70, 70, 80)
                    draw.rectangle([left, top, right, bottom], outline=color, width=2)
                    draw.rectangle([left, top, right, top + 24], fill=color)
                    draw.text((left + 6, top + 5), f"{win.proc_name}: {win.title[:30]}", fill=(255, 255, 255))

                img.save(filepath)
                return {"success": True, "path": filepath, "size": img.size, "mode": "desktop_layout_snapshot"}
            except Exception as exc:
                return {"success": False, "error": f"Snapshot failed: {exc}"}

        return {"success": False, "error": "Pillow not available"}

    def read_clipboard_content(self) -> str:
        """Reads text content currently in the Windows clipboard."""
        if HAS_PYPERCLIP:
            return pyperclip.paste()
        return ""

    def discover_monitors(self) -> List[Dict[str, Any]]:
        """Enumerate attached display monitors and their bounds."""
        return _discover_monitors()

    def inspect_window_controls(
        self,
        window_target: Optional[str | int] = None,
        max_controls: int = 80,
    ) -> Dict[str, Any]:
        """Inspect visible Windows UI Automation controls for a target or active window."""
        win = self.find_window(window_target) if window_target is not None else self.get_active_window()
        if not win:
            return {"success": False, "uia_available": False, "status": "fallback_win32_only", "controls": [], "error": "Target window not found"}
        res = _inspect_window_controls(win.hwnd, max_controls=max_controls)
        res["success"] = True
        res["window"] = win.to_dict()
        return res

    def capture_desktop_state(
        self,
        prefix: str = "desktop_state",
        window_target: Optional[str | int] = None,
        include_controls: bool = True,
    ) -> Dict[str, Any]:
        """Capture full desktop screenshot, monitors, windows, and UIA controls."""
        shot = self.capture_screenshot(prefix=prefix)
        monitors = self.discover_monitors()
        windows = self.list_open_windows()
        active = self.get_active_window()
        uia_info: Dict[str, Any] = {"uia_available": False, "status": "skipped", "controls": []}
        if include_controls:
            target_win = self.find_window(window_target) if window_target is not None else active
            if target_win:
                uia_info = _inspect_window_controls(target_win.hwnd)
        return {
            "success": bool(shot.get("success", False)),
            "screenshot": shot,
            "monitors": monitors,
            "active_monitor": get_active_monitor(active.rect if active else None),
            "active_window": active.to_dict() if active else None,
            "window_count": len(windows),
            "windows": [w.to_dict() for w in windows[:25]],
            "uia": uia_info,
        }

    # ─────────────────────────────────────────────────────────────
    # 2b. EXTENDED MOUSE PRIMITIVES (Milestone 2)
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def _parse_coords(x: Any, y: Any) -> Tuple[int, int]:
        if x is None or y is None or isinstance(x, bool) or isinstance(y, bool):
            raise ValueError(f"Coordinates cannot be null or boolean (x={x!r}, y={y!r}).")
        ix, iy = int(x), int(y)
        if ix < -10000 or ix > 20000 or iy < -10000 or iy > 20000:
            raise ValueError(f"Coordinates out of safe desktop bounds: ({ix}, {iy}).")
        return ix, iy

    def move_mouse(self, x: int, y: int, duration: float = 0.1) -> Dict[str, Any]:
        try:
            ix, iy = self._parse_coords(x, y)
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": f"Invalid coordinates: {exc}"}
        ag = _get_pyautogui() if HAS_PYAUTOGUI else None
        if ag is None:
            return {"success": False, "error": "pyautogui not available"}
        ag.moveTo(ix, iy, duration=max(0.0, float(duration)))
        return {"success": True, "x": ix, "y": iy}

    def click_at(self, x: int, y: int, button: str = "left", clicks: int = 1) -> Dict[str, Any]:
        try:
            ix, iy = self._parse_coords(x, y)
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": f"Invalid coordinates: {exc}"}
        ag = _get_pyautogui() if HAS_PYAUTOGUI else None
        if ag is None:
            return {"success": False, "error": "pyautogui not available"}
        ag.click(x=ix, y=iy, clicks=int(clicks), button=str(button))
        return {"success": True, "x": ix, "y": iy, "button": button, "clicks": int(clicks)}

    def double_click(self, x: int, y: int) -> Dict[str, Any]:
        return self.click_at(x, y, button="left", clicks=2)

    def right_click(self, x: int, y: int) -> Dict[str, Any]:
        return self.click_at(x, y, button="right", clicks=1)

    def scroll(self, clicks: int, x: Optional[int] = None, y: Optional[int] = None) -> Dict[str, Any]:
        ag = _get_pyautogui() if HAS_PYAUTOGUI else None
        if ag is None:
            return {"success": False, "error": "pyautogui not available"}
        if x is not None and y is not None:
            try:
                ix, iy = self._parse_coords(x, y)
            except (TypeError, ValueError) as exc:
                return {"success": False, "error": f"Invalid coordinates: {exc}"}
            ag.scroll(int(clicks), x=ix, y=iy)
            return {"success": True, "clicks": int(clicks), "x": ix, "y": iy}
        ag.scroll(int(clicks))
        return {"success": True, "clicks": int(clicks), "x": x, "y": y}

    def drag_and_drop(
        self,
        start_x: int,
        start_y: int,
        end_x: int,
        end_y: int,
        duration: float = 0.3,
        button: str = "left",
    ) -> Dict[str, Any]:
        try:
            sx, sy = self._parse_coords(start_x, start_y)
            ex, ey = self._parse_coords(end_x, end_y)
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": f"Invalid coordinates: {exc}"}
        ag = _get_pyautogui() if HAS_PYAUTOGUI else None
        if ag is None:
            return {"success": False, "error": "pyautogui not available"}
        ag.moveTo(sx, sy, duration=0.1)
        ag.dragTo(ex, ey, duration=max(0.1, float(duration)), button=button)
        return {
            "success": True,
            "start": [sx, sy],
            "end": [ex, ey],
            "button": button,
        }

    # ─────────────────────────────────────────────────────────────
    # 3. HIGH-LEVEL WORKFLOW DISPATCHER
    # ─────────────────────────────────────────────────────────────

    def execute_command(self, action_type: str, params: Dict[str, Any], context: Optional[AgenticContext] = None) -> Dict[str, Any]:
        """
        Unified entrypoint for computer-use commands with safety, session, confirmation, and audit controls.
        """
        if context:
            context.check_cancellation()
            context.check_resources()

        if self.is_emergency_stopped() and action_type != "reset_emergency_stop":
            res = {"success": False, "error": "Emergency stop is active; desktop actions halted.", "blocked_by": "emergency_stop"}
            self._write_audit(action_type, params, res, "blocked_emergency_stop")
            return res

        if action_type not in _READ_ONLY_ACTIONS and not self._is_interactive_session():
            res = {"success": False, "error": "Desktop input actions are restricted to an interactive user session.", "blocked_by": "session_boundary"}
            self._write_audit(action_type, params, res, "blocked_session_boundary")
            return res

        sensitive_reason = self._classify_sensitive_reason(action_type, params)
        if sensitive_reason and params.get("confirmed") is not True:
            approved = bool(self._confirm_fn(action_type, params, sensitive_reason)) if self._confirm_fn else False
            if not approved:
                res = {
                    "success": False,
                    "confirmation_required": True,
                    "reason": sensitive_reason,
                    "error": f"User confirmation required before executing '{action_type}': {sensitive_reason}",
                }
                self._write_audit(action_type, params, res, "confirmation_required")
                return res

        start = time.time()
        res: Dict[str, Any] = {}

        if action_type == "list_windows":
            wins = self.list_open_windows()
            res = {"success": True, "count": len(wins), "windows": [w.to_dict() for w in wins]}

        elif action_type == "get_active_window":
            active = self.get_active_window()
            res = {"success": True, "active_window": active.to_dict() if active else None}

        elif action_type == "discover_monitors":
            mons = self.discover_monitors()
            res = {"success": True, "count": len(mons), "monitors": mons}

        elif action_type == "inspect_controls":
            target = params.get("target") or params.get("window")
            res = self.inspect_window_controls(target, max_controls=int(params.get("max_controls", 80)))

        elif action_type == "capture_desktop_state":
            res = self.capture_desktop_state(
                prefix=params.get("prefix", "desktop_state"),
                window_target=params.get("target") or params.get("window"),
                include_controls=bool(params.get("include_controls", True)),
            )

        elif action_type == "focus_window":
            target = params.get("target") or params.get("window", "")
            res = self.focus_window(target)

        elif action_type == "launch_app":
            cmd = params.get("command") or params.get("app", "")
            kw = params.get("window_keyword")
            res = self.launch_application(cmd, expected_window_keyword=kw)

        elif action_type == "click_window":
            target = params.get("target") or params.get("window", "")
            res = self.click_window_center(target)

        elif action_type == "move_mouse":
            res = self.move_mouse(params.get("x", 0), params.get("y", 0), duration=params.get("duration", 0.1))

        elif action_type == "click_at":
            res = self.click_at(params.get("x", 0), params.get("y", 0), button=params.get("button", "left"), clicks=params.get("clicks", 1))

        elif action_type == "double_click":
            res = self.double_click(params.get("x", 0), params.get("y", 0))

        elif action_type == "right_click":
            res = self.right_click(params.get("x", 0), params.get("y", 0))

        elif action_type == "scroll":
            res = self.scroll(params.get("clicks", 0), x=params.get("x"), y=params.get("y"))

        elif action_type == "drag_and_drop":
            res = self.drag_and_drop(
                params.get("start_x", 0),
                params.get("start_y", 0),
                params.get("end_x", 0),
                params.get("end_y", 0),
                duration=params.get("duration", 0.3),
                button=params.get("button", "left"),
            )

        elif action_type == "type_text":
            text = params.get("text", "")
            use_clip = params.get("use_clipboard", None)
            expected_win = params.get("expected_window")
            res = self.type_text(text, use_clipboard=use_clip, expected_window=expected_win)

        elif action_type == "uia_action":
            target = params.get("target") or params.get("window", "")
            win = self.find_window(str(target)) if target else self.get_active_window()
            if not win:
                res = {"success": False, "error": f"Target window '{target}' not found."}
            else:
                res = _execute_uia_control_action(
                    hwnd=win.hwnd,
                    control_query=str(params.get("control_query", "")),
                    pattern_action=str(params.get("pattern_action", "invoke")),
                    value=params.get("value"),
                    control_type=params.get("control_type"),
                )

        elif action_type == "select_all_and_copy":
            res = self.send_hotkey("ctrl", "a")
            if res.get("success"):
                res = self.send_hotkey("ctrl", "c")
                if res.get("success") and HAS_PYPERCLIP:
                    try:
                        res["copied_text"] = pyperclip.paste()
                    except Exception:
                        pass

        elif action_type == "key_navigation":
            key = str(params.get("key", "tab")).strip()
            ag = _get_pyautogui() if HAS_PYAUTOGUI else None
            if ag is None:
                res = {"success": False, "error": "pyautogui not available"}
            else:
                ag.press(key)
                res = {"success": True, "key": key}

        elif action_type == "send_hotkey":
            keys = params.get("keys", [])
            if isinstance(keys, str):
                keys = [k.strip() for k in keys.split("+")]
            res = self.send_hotkey(*keys)

        elif action_type == "screenshot":
            prefix = params.get("prefix", "merev_desktop")
            res = self.capture_screenshot(prefix)

        elif action_type == "read_clipboard":
            txt = self.read_clipboard_content()
            res = {"success": True, "clipboard_text": txt}

        elif action_type == "emergency_stop":
            res = self.emergency_stop()

        elif action_type == "reset_emergency_stop":
            res = self.reset_emergency_stop()

        else:
            res = {"success": False, "error": f"Unknown computer action '{action_type}'"}

        duration_ms = (time.time() - start) * 1000
        res["duration_ms"] = round(duration_ms, 1)
        self._write_audit(action_type, params, res, "executed" if res.get("success") else "failed")

        if context:
            context.record_step(
                step_name=f"DesktopAction:{action_type}",
                action=action_type,
                params=params,
                observation=res,
                success=res.get("success", False),
                duration_ms=duration_ms,
            )

        return res

    def execute_verified_action(
        self,
        action_type: str,
        params: Dict[str, Any],
        expected_text: Optional[str] = None,
        verifier: Optional[Callable[[Dict[str, Any], Dict[str, Any], Dict[str, Any]], tuple[str, str]]] = None,
        context: Optional[AgenticContext] = None,
    ) -> Dict[str, Any]:
        """
        Execute an action using the full Observe -> Act -> Verify cycle:
        captures before/after state and reports verified_success, failed, or uncertain.
        """
        target = params.get("target") or params.get("window") or params.get("expected_window")
        before = self.capture_desktop_state(prefix=f"{action_type}_before", window_target=target)
        res = self.execute_command(action_type, params, context=context)
        if not res.get("success"):
            self._write_audit(action_type, params, res, "failed")
            return {
                "success": False,
                "verification_status": "failed",
                "reason": res.get("error", "Action execution failed"),
                "confirmation_required": bool(res.get("confirmation_required")),
                "blocked_by": res.get("blocked_by"),
                "evidence": {
                    "source": "execution_blocked",
                    "confirmation_required": bool(res.get("confirmation_required")),
                    "blocked_by": res.get("blocked_by"),
                },
                "action_result": res,
                "before_state": before,
                "after_state": None,
            }

        time.sleep(0.25)
        after = self.capture_desktop_state(prefix=f"{action_type}_after", window_target=target)
        b_path = before.get("screenshot", {}).get("path", "")
        a_path = after.get("screenshot", {}).get("path", "")
        visual_diff = compute_visual_diff(b_path, a_path) if (b_path and a_path) else {"available": False, "changed": False}

        status = "uncertain"
        reason = "Input sent, but no deterministic state change was confirmed."
        evidence: Dict[str, Any] = {
            "source": None,
            "uia_matched": False,
            "ocr_matched": False,
            "uia_state_changed": False,
            "visual_diff": visual_diff,
            "target_window": target,
        }

        if verifier is not None:
            status, reason = verifier(before, after, res)
            evidence["source"] = "custom_verifier"
        else:
            # Check for target window disappearance or unexpected focus change first
            uia_skipped = after.get("uia", {}).get("status") == "skipped"
            target_disappeared = False
            if target and not uia_skipped:
                t_lower = str(target).lower()
                before_present = any(
                    t_lower in str(w.get("title", "")).lower()
                    for w in before.get("windows", [])
                ) or (
                    before.get("active_window") is not None
                    and t_lower in str(before["active_window"].get("title", "")).lower()
                )
                after_present = any(
                    t_lower in str(w.get("title", "")).lower()
                    for w in after.get("windows", [])
                ) or (
                    after.get("active_window") is not None
                    and t_lower in str(after["active_window"].get("title", "")).lower()
                )
                if before_present and not after_present:
                    target_disappeared = True
                    status = "failed"
                    reason = f"Target window '{target}' disappeared during execution."
                    evidence["source"] = "window_presence"

            if not target_disappeared and target and action_type in (
                "type_text",
                "click_at",
                "double_click",
                "right_click",
                "click_window",
            ):
                after_active = after.get("active_window")
                if after_active is not None:
                    active_title = str(after_active.get("title", ""))
                    if str(target).lower() not in active_title.lower():
                        status = "failed"
                        reason = f"Focus changed unexpectedly to '{active_title}' (expected '{target}')."
                        evidence["source"] = "focus_check"

        if status != "failed" and verifier is None and expected_text:
            norm_expected = normalize_text_for_verification(expected_text)
            evidence["requested_text"] = expected_text
            uia_controls = after.get("uia", {}).get("controls", [])
            matched = any(
                norm_expected in normalize_text_for_verification(c.get("value_preview", ""))
                or norm_expected in normalize_text_for_verification(c.get("name", ""))
                for c in uia_controls
            )
            if matched:
                status = "verified_success"
                reason = f"UIA control state confirmed expected text '{expected_text}'."
                evidence["source"] = "uia_text"
                evidence["uia_matched"] = True
                evidence["observed_text"] = expected_text
            else:
                ocr_res: Dict[str, Any] = {"available": False, "text": ""}
                if a_path:
                    crop_rect = None
                    # Prefer exact Document/Edit control bounds when UIA exposes them
                    for c in uia_controls:
                        if c.get("control_type") in ("Document", "Edit") and c.get("bounding_rect"):
                            crop_rect = c["bounding_rect"]
                            break
                    if crop_rect is None and target:
                        t_low = str(target).lower()
                        for w in after.get("windows", []):
                            if t_low in str(w.get("title", "")).lower():
                                crop_rect = w.get("rect")
                                break
                        if crop_rect is None and after.get("active_window"):
                            crop_rect = after["active_window"].get("rect")
                    ocr_res = extract_text_from_image_region(a_path, crop_rect=crop_rect)
                    evidence["ocr_available"] = bool(ocr_res.get("available"))
                    evidence["crop_rect"] = crop_rect

                ocr_text = str(ocr_res.get("text", "") or "")
                norm_ocr = normalize_text_for_verification(ocr_text)
                if ocr_res.get("available") and norm_expected and norm_expected in norm_ocr:
                    status = "verified_success"
                    reason = f"Target-window OCR confirmed expected text '{expected_text}'."
                    evidence["source"] = "target_window_ocr"
                    evidence["ocr_matched"] = True
                    evidence["observed_text"] = ocr_text[:200]
                    evidence["ocr_preview"] = ocr_text[:200]
                else:
                    uia_text_values = [
                        str(c.get("value_preview", "")).strip()
                        for c in uia_controls
                        if c.get("control_type") in ("Document", "Edit") and str(c.get("value_preview", "")).strip()
                    ]
                    observed_text = (uia_text_values[0] if uia_text_values else ocr_text[:200]).strip()
                    evidence["observed_text"] = observed_text
                    if not visual_diff.get("changed"):
                        status = "failed"
                        reason = f"Neither UIA, target-window OCR, nor visual diff confirmed '{expected_text}'."
                        evidence["source"] = "none"
                    elif observed_text:
                        status = "failed"
                        reason = (
                            f"Entered text mismatch: observed '{observed_text[:80]}' "
                            f"instead of '{expected_text}'."
                        )
                        evidence["source"] = "text_mismatch"
                    else:
                        status = "uncertain"
                        reason = (
                            f"Visual screen changed (mean_diff={visual_diff.get('mean_diff')}), "
                            f"but neither UIA nor target-window OCR confirmed '{expected_text}'."
                        )
                        evidence["source"] = "visual_diff_only"
        elif status != "failed" and verifier is None and action_type == "focus_window":
            if res.get("verified_active"):
                status = "verified_success"
                reason = f"Active window confirmed as '{res.get('title')}'."
                evidence["source"] = "win32_focus"
            else:
                status = "failed"
                reason = "Target window did not become active."
                evidence["source"] = "win32_focus"
        elif status != "failed" and verifier is None and action_type == "launch_app":
            if res.get("verified_window") or res.get("pid"):
                status = "verified_success"
                reason = f"Application process/window verified (pid={res.get('pid')})."
                evidence["source"] = "process_window"
            else:
                status = "uncertain"
                reason = "Launch invoked without verified window."
                evidence["source"] = "none"
        elif status != "failed" and verifier is None and action_type in ("click_at", "double_click", "right_click", "click_window"):
            b_ctrls = before.get("uia", {}).get("controls", [])
            a_ctrls = after.get("uia", {}).get("controls", [])
            b_sig = [
                (
                    c.get("automation_id"),
                    c.get("control_type"),
                    c.get("name"),
                    c.get("has_keyboard_focus"),
                    c.get("is_selected"),
                    c.get("toggle_state"),
                    c.get("value_preview"),
                )
                for c in b_ctrls
            ]
            a_sig = [
                (
                    c.get("automation_id"),
                    c.get("control_type"),
                    c.get("name"),
                    c.get("has_keyboard_focus"),
                    c.get("is_selected"),
                    c.get("toggle_state"),
                    c.get("value_preview"),
                )
                for c in a_ctrls
            ]
            uia_changed = bool(a_ctrls) and (b_sig != a_sig)
            if uia_changed:
                status = "verified_success"
                reason = "UIA focus, selection, or control state change confirmed after mouse click."
                evidence["source"] = "uia_state_change"
                evidence["uia_state_changed"] = True
            else:
                status = "uncertain"
                reason = "Mouse input dispatched, but no deterministic UIA focus, selection, or state change was observed."
                evidence["source"] = "none"
        elif status != "failed" and verifier is None and visual_diff.get("changed"):
            status = "verified_success"
            reason = f"Visual state change confirmed (mean_diff={visual_diff.get('mean_diff')})."
            evidence["source"] = "visual_diff"

        self._write_audit(action_type, params, res, status)
        return {
            "success": status == "verified_success",
            "verification_status": status,
            "reason": reason,
            "evidence": evidence,
            "action_result": res,
            "visual_diff": visual_diff,
            "before_screenshot": b_path,
            "after_screenshot": a_path,
            "before_uia_status": before.get("uia", {}).get("status"),
            "after_uia_status": after.get("uia", {}).get("status"),
            "after_controls_count": len(after.get("uia", {}).get("controls", [])),
        }
