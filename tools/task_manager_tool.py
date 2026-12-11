"""
Nexora / MEREV — Personal Task Manager Tool.
Canonical capability required: tool_execute.

Lightweight ToolRegistry wrapper over the existing DailyPlanner
(core.assistant.daily_planner.get_daily_planner), preserving single-source
persistence in data/personal_tasks.json.
"""

required_capability = "tool_execute"

import json
import re
from core.assistant.daily_planner import get_daily_planner


def _format_tasks(tasks: list[dict], status_label: str) -> str:
    if not tasks:
        return f"No {status_label} tasks found in data/personal_tasks.json."
    lines = [f"### 📋 Your {status_label.title()} Tasks ({len(tasks)} items):", ""]
    for t in tasks:
        prio = str(t.get("priority", "medium")).lower()
        prio_badge = f"**[{prio.upper()}]**" if prio in ("urgent", "high") else f"[{prio}]"
        desc_str = f" — {t['description']}" if t.get("description") else ""
        tid = t.get("task_id", "")
        lines.append(f"- {prio_badge} **{t.get('title', '')}** (`{tid}`){desc_str}")
    return "\n".join(lines)


def run(input_data: str) -> str:
    """Execute a personal task action against the existing DailyPlanner."""
    if not input_data or not input_data.strip():
        return "[ERROR] No task command provided. Usage: show pending tasks, add task: <title>, complete task <id>, delete task <id>"

    raw = input_data.strip()
    planner = get_daily_planner()

    # 1. Structured JSON invocation
    if raw.startswith("{") and raw.endswith("}"):
        try:
            payload = json.loads(raw)
            action = str(payload.get("action", "list")).lower()
            if action == "list":
                status = payload.get("status", "pending")
                return _format_tasks(planner.list_tasks(status=status), status)
            if action == "add":
                title = str(payload.get("title", "")).strip()
                if not title:
                    return "[ERROR] Missing task title."
                created = planner.add_task(
                    title=title,
                    description=str(payload.get("description", "")),
                    priority=str(payload.get("priority", "medium")),
                )
                return (
                    f"✅ Created personal task: **{created['title']}**\n"
                    f"- Task ID: `{created['task_id']}`\n"
                    f"- Status: `{created['status']}`\n"
                    f"- Priority: `{created['priority']}`\n"
                    "- File: `data/personal_tasks.json`"
                )
            if action == "complete":
                tid = str(payload.get("task_id", "")).strip()
                updated = planner.update_task(tid, {"status": "completed"})
                if not updated:
                    return f"[ERROR] Task ID '{tid}' not found."
                return f"✅ Marked task `{tid}` (**{updated['title']}**) as completed."
            if action == "delete":
                tid = str(payload.get("task_id", "")).strip()
                if planner.delete_task(tid):
                    return f"✅ Deleted task `{tid}` from data/personal_tasks.json."
                return f"[ERROR] Task ID '{tid}' not found."
            return f"[ERROR] Unknown task_manager action '{action}'."
        except Exception as exc:
            return f"[ERROR] Invalid task JSON payload: {exc}"

    lower = raw.lower().rstrip("?.! ").strip()

    # 2. Task creation
    create_match = re.match(
        r"^(?:add\s+a?\s*task|create\s+a?\s*task|new\s+task|remind\s+me\s+to)\s*:?\s*(.+)$",
        raw.rstrip("?.! ").strip(),
        re.IGNORECASE,
    )
    if create_match:
        title = create_match.group(1).strip()
        if not title:
            return "[ERROR] Cannot create a task with an empty title."
        created = planner.add_task(title=title, priority="medium")
        return (
            f"✅ Created personal task: **{created['title']}**\n"
            f"- Task ID: `{created['task_id']}`\n"
            f"- Status: `{created['status']}`\n"
            f"- Priority: `{created['priority']}`\n"
            "- File: `data/personal_tasks.json`"
        )

    # 3. Task completion
    complete_match = re.search(r"\b(?:complete|finish|done)\s+task\s+([a-zA-Z0-9_-]+)\b", lower)
    if complete_match:
        tid = complete_match.group(1)
        updated = planner.update_task(tid, {"status": "completed"})
        if not updated:
            return f"[ERROR] Task ID '{tid}' not found."
        return f"✅ Marked task `{tid}` (**{updated['title']}**) as completed."

    # 4. Task deletion
    delete_match = re.search(r"\b(?:delete|remove)\s+task\s+([a-zA-Z0-9_-]+)\b", lower)
    if delete_match:
        tid = delete_match.group(1)
        if planner.delete_task(tid):
            return f"✅ Deleted task `{tid}` from data/personal_tasks.json."
        return f"[ERROR] Task ID '{tid}' not found."

    # 5. Task listing / retrieval
    if re.search(r"\b(tasks?|to-?do)\b", lower) and re.search(r"\b(show|list|get|my|pending|completed|all|what|view|check)\b", lower):
        status = "pending"
        if "completed" in lower:
            status = "completed"
        elif "all tasks" in lower:
            status = "all"
        tasks = planner.list_tasks(status=status)
        return _format_tasks(tasks, status)

    return f"[ERROR] Unrecognized task command: '{raw}'"
