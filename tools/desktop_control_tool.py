"""
Nexora / MEREV — Desktop Control & Real Computer Use Tool.
Canonical capability required: runtime_control.

Supports both structured JSON command payloads and natural language commands.
Operates via the Observe -> Understand -> Act -> Verify cycle.
"""

# Canonical capability required by this provider.
required_capability = "tool_execute"

import json
import os
import re
import subprocess
from core.agentic.computer_control import LaptopControlEngine

_engine = LaptopControlEngine()


def run(input_data: str) -> str:
    """
    Universal entry point for desktop and laptop control.
    Supports JSON commands or natural language commands.
    """
    if not input_data or not input_data.strip():
        return "[ERROR] No desktop command provided."

    raw = input_data.strip()

    # 1. Structured JSON invocation
    if raw.startswith("{") and raw.endswith("}"):
        try:
            payload = json.loads(raw)
            action = payload.get("action") or payload.get("command", "")
            params = payload.get("params", payload)
            if action == "plan_task":
                from core.agentic.desktop_task_engine import plan_desktop_task

                steps = plan_desktop_task(
                    instruction=str(params.get("instruction", payload.get("instruction", ""))),
                    structured_steps=params.get("steps") or payload.get("steps"),
                )
                res = {"success": True, "steps": [s.to_dict() for s in steps]}
            elif action == "execute_task":
                from core.agentic.desktop_task_engine import DesktopTaskExecutor

                executor = DesktopTaskExecutor(_engine)
                res = executor.execute_task(
                    instruction=str(params.get("instruction", payload.get("instruction", ""))),
                    structured_steps=params.get("steps") or payload.get("steps"),
                    authorized_high_risk=bool(params.get("confirm", payload.get("confirm", False))),
                )
            elif payload.get("verified"):
                res = _engine.execute_verified_action(
                    action,
                    params,
                    expected_text=payload.get("expected_text"),
                )
            else:
                res = _engine.execute_command(action, params)
            return json.dumps(res, indent=2)
        except Exception as exc:
            return f"[ERROR] JSON command parsing failed: {exc}"

    command = raw.lower().rstrip("?.! ").strip()
    for prefix in ("desktop control ", "desktop: ", "desktop ", "computer: ", "computer "):
        if command.startswith(prefix):
            command = command[len(prefix):].strip()
            raw = raw[len(prefix):].strip()
            break

    # 2. Window management commands
    if (
        command in ("list windows", "show windows", "get windows", "open windows")
        or re.search(r"\b(list|show|get)\b.*\b(open\s+(desktop\s+)?windows?|windows)\b", command)
    ):
        wins = _engine.list_open_windows()
        formatted = [f"[{w.hwnd}] '{w.title}' (proc: {w.proc_name})" for w in wins[:15]]
        return f"Open Windows ({len(wins)} total):\n" + "\n".join(formatted)

    if (
        command in ("active window", "current window", "focused window")
        or re.search(r"\b(active|current|focused)\s+window\b", command)
    ):
        active = _engine.get_active_window()
        if active:
            return f"Active Window: [{active.hwnd}] '{active.title}' (Process: {active.proc_name})"
        return "No active window detected."

    if (
        command.startswith("focus window ")
        or command.startswith("switch to ")
        or command.startswith("switch window to ")
        or command.startswith("focus on ")
    ):
        target = re.sub(
            r"^(?:focus window|switch window to|switch to|focus on)\s+",
            "",
            raw,
            flags=re.IGNORECASE,
        ).strip()
        res = _engine.focus_window(target)
        if res["success"]:
            return f"Focused window: '{res['title']}' [HWND {res['hwnd']}] (verified_active={res.get('verified_active')})"
        return f"[ERROR] Could not focus window '{target}': {res.get('error', 'unknown error')}"

    # 3. Screenshot & Perception
    if command in ("discover monitors", "list monitors", "monitors"):
        return json.dumps(_engine.discover_monitors(), indent=2)

    if command in ("inspect controls", "list controls", "ui controls"):
        return json.dumps(_engine.inspect_window_controls(), indent=2)

    if command in ("screenshot", "take screenshot", "take a screenshot", "capture screen", "capture the screen"):
        res = _engine.capture_screenshot("desktop_action")
        if res["success"]:
            return f"Screenshot captured: {res['path']} (Size: {res['size']})"
        return f"[ERROR] Screenshot failed: {res.get('error')}"

    # 4. Typing and Hotkeys
    if command.startswith("type "):
        text = raw[5:].strip()
        res = _engine.execute_command("type_text", {"text": text})
        if res["success"]:
            return f"Typed {res['length']} characters via {res['method']}."
        return f"[ERROR] Typing failed: {res.get('error')}"

    if command.startswith("hotkey "):
        keys = [k.strip() for k in raw[7:].strip().split("+") if k.strip()]
        res = _engine.execute_command("send_hotkey", {"keys": keys})
        if res["success"]:
            return f"Sent hotkey: {'+'.join(res['hotkey'])}"
        return f"[ERROR] Hotkey failed: {res.get('error')}"

    # 5. Legacy backward-compatibility commands
    if "open vscode" in command:
        res = _engine.launch_application(
            os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe"),
            "Visual Studio Code",
        )
        if res["success"]:
            return "VS Code opened successfully."
        return f"[ERROR] {res.get('error')}"

    elif "open downloads" in command:
        downloads_path = os.path.join(os.path.expanduser("~"), "Downloads")
        os.startfile(downloads_path)
        return "Downloads folder opened."

    elif (command in ("open desktop", "open desktop folder") or command.startswith("open desktop ")) and "window" not in command:
        desktop_path = os.path.join(os.path.expanduser("~"), "Desktop")
        os.startfile(desktop_path)
        return "Desktop folder opened."

    elif "create" in command and "file" in command:
        desktop_path = os.path.join(os.path.expanduser("~"), "Desktop")
        filename = "nexora_generated.py"
        if ".py" in command:
            match = re.search(r'(\w+\.py)', command)
            if match:
                filename = match.group(1)
        file_path = os.path.join(desktop_path, filename)
        with open(file_path, "w", encoding="utf-8") as f:
            f.write("# Created by Nexora\nprint('Hello from Nexora')\n")
        return f"Created file: {file_path}"

    elif "open terminal" in command or command == "open cmd":
        res = _engine.launch_application("cmd.exe", "Command Prompt")
        if res["success"]:
            return "Terminal opened."
        return f"[ERROR] {res.get('error')}"

    # 6. General application launching
    elif command.startswith("open ") or command.startswith("launch "):
        app_target = raw.split(" ", 1)[1].strip()
        res = _engine.execute_command("launch_app", {"command": app_target, "window_keyword": app_target})
        if res["success"]:
            return f"Application '{app_target}' launched (PID: {res['pid']})."
        return f"[ERROR] Could not launch '{app_target}': {res.get('error')}"

    return (
        f"Desktop action '{raw}' processed. Available actions: "
        "list_windows, get_active_window, discover_monitors, inspect_controls, "
        "capture_desktop_state, focus_window, launch_app, click_window, move_mouse, "
        "click_at, double_click, right_click, scroll, drag_and_drop, type_text, "
        "send_hotkey, screenshot, read_clipboard, emergency_stop, reset_emergency_stop."
    )