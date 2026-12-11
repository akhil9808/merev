"""
MEREV Computer Intelligence Engine — Deterministic Desktop Task & Recovery Engine.

Converts structured tasks or common desktop instructions into verified,
permission-checked execution steps with bounded self-correction and zero LLM dependency.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import re
import time
from typing import Any, Callable, Dict, List, Optional

from .computer_control import LaptopControlEngine
from .context import ActionRiskLevel, AgenticContext


IRREVERSIBLE_OR_SENSITIVE_ACTIONS = {
    "send_message",
    "submit_form",
    "delete_file",
    "purchase",
    "financial_transaction",
    "change_windows_settings",
    "install_software",
    "share_file",
}


@dataclass
class DesktopTaskStep:
    step_id: str
    action: str
    target: str
    params: Dict[str, Any]
    preconditions: List[str]
    permission_requirement: str  # "low_risk" | "confirmation_required"
    expected_outcome: str
    verification_method: str
    recovery_strategy: str
    expected_text: Optional[str] = None
    actual_result: Optional[Dict[str, Any]] = None
    status: str = "pending"
    attempts: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def classify_action_risk(action: str, params: Optional[Dict[str, Any]] = None) -> str:
    """Classify a desktop action as 'low_risk' or 'confirmation_required'."""
    act = (action or "").strip().lower()
    p = params or {}
    if act in IRREVERSIBLE_OR_SENSITIVE_ACTIONS:
        return "confirmation_required"
    combined = f"{act} {p.get('text', '')} {p.get('target', '')} {p.get('command', '')}".lower()
    sensitive_markers = (
        "delete ",
        "remove-item",
        "rm -",
        "format ",
        "send email",
        "send message",
        "submit",
        "purchase",
        "checkout",
        "pay ",
        "install ",
        "settings",
        "regedit",
        "share file",
    )
    if any(tok in combined for tok in sensitive_markers):
        return "confirmation_required"
    return "low_risk"


def plan_desktop_task(
    instruction: str = "",
    structured_steps: Optional[List[Dict[str, Any]]] = None,
) -> List[DesktopTaskStep]:
    """
    Build a deterministic sequence of DesktopTaskStep objects from either
    explicit structured steps or a natural-language instruction.
    """
    if structured_steps:
        planned: List[DesktopTaskStep] = []
        for idx, raw in enumerate(structured_steps, start=1):
            action = str(raw.get("action", "")).strip()
            target = str(raw.get("target", raw.get("window", "")) or "")
            params = dict(raw.get("params") or {})
            if target and "target" not in params and "window" not in params:
                params["expected_window" if action in ("type_text", "click_at") else "target"] = target
            perm = raw.get("permission_requirement") or classify_action_risk(action, params)
            planned.append(
                DesktopTaskStep(
                    step_id=str(raw.get("step_id") or f"step_{idx}"),
                    action=action,
                    target=target,
                    params=params,
                    preconditions=list(raw.get("preconditions") or []),
                    permission_requirement=perm,
                    expected_outcome=str(raw.get("expected_outcome") or f"Execute {action}"),
                    verification_method=str(raw.get("verification_method") or "verified_action"),
                    recovery_strategy=str(raw.get("recovery_strategy") or "abort_no_duplicate"),
                    expected_text=raw.get("expected_text"),
                )
            )
        return planned

    text = (instruction or "").strip()
    low = text.lower()
    steps: List[DesktopTaskStep] = [
        DesktopTaskStep(
            step_id="step_1",
            action="capture_desktop_state",
            target="desktop",
            params={"prefix": "task_initial", "include_controls": False},
            preconditions=[],
            permission_requirement="low_risk",
            expected_outcome="Capture initial desktop monitors and open windows",
            verification_method="capture_only",
            recovery_strategy="none",
        )
    ]

    if "notepad" in low:
        note_match = re.search(
            r"(?:titled|containing|text)[:\s]+[\"']?([^\"'\n,]+?)[\"']?(?:\s+and\s+verify|,|$)",
            text,
            re.IGNORECASE,
        ) or re.search(
            r"write[:\s]+[\"']?([^\"'\n,]+?)[\"']?(?:\s+and\s+verify|,|$)",
            text,
            re.IGNORECASE,
        )
        note_text = note_match.group(1).strip(" .,") if note_match else "MEREV Test"
        steps.extend(
            [
                DesktopTaskStep(
                    step_id="step_2",
                    action="launch_app",
                    target="Notepad",
                    params={"command": "notepad.exe", "window_keyword": "Notepad"},
                    preconditions=["desktop_captured"],
                    permission_requirement="low_risk",
                    expected_outcome="Notepad launches and window appears",
                    verification_method="process_window",
                    recovery_strategy="none",
                ),
                DesktopTaskStep(
                    step_id="step_3",
                    action="focus_window",
                    target="Notepad",
                    params={"target": "Notepad"},
                    preconditions=["notepad_launched"],
                    permission_requirement="low_risk",
                    expected_outcome="Notepad is foreground active window",
                    verification_method="win32_focus",
                    recovery_strategy="refocus_target",
                ),
                DesktopTaskStep(
                    step_id="step_4",
                    action="type_text",
                    target="Notepad",
                    params={"text": note_text, "expected_window": "Notepad"},
                    preconditions=["notepad_active"],
                    permission_requirement="low_risk",
                    expected_outcome=f"Notepad contains '{note_text}'",
                    verification_method="uia_text_or_ocr",
                    recovery_strategy="refocus_only_if_empty",
                    expected_text=note_text,
                ),
            ]
        )
        if "select all" in low or "replace" in low:
            repl_match = re.search(
                r"replace(?:\s+(?:the\s+)?text)?\s+(?:with|to)\s+[\"']?([^\"'\n,]+?)[\"']?(?:\s+and\s+verify|,|$)",
                text,
                re.IGNORECASE,
            )
            repl_text = repl_match.group(1).strip(" .,") if repl_match else f"{note_text} Updated"
            steps.extend(
                [
                    DesktopTaskStep(
                        step_id=f"step_{len(steps) + 1}",
                        action="send_hotkey",
                        target="Notepad",
                        params={"keys": ["ctrl", "a"], "expected_window": "Notepad"},
                        preconditions=["notepad_active"],
                        permission_requirement="low_risk",
                        expected_outcome="All text in Notepad selected",
                        verification_method="visual_or_uia",
                        recovery_strategy="refocus_target",
                    ),
                    DesktopTaskStep(
                        step_id=f"step_{len(steps) + 1}",
                        action="type_text",
                        target="Notepad",
                        params={"text": repl_text, "expected_window": "Notepad"},
                        preconditions=["text_selected"],
                        permission_requirement="low_risk",
                        expected_outcome=f"Notepad contains replaced text '{repl_text}'",
                        verification_method="uia_text_or_ocr",
                        recovery_strategy="refocus_only_if_empty",
                        expected_text=repl_text,
                    ),
                ]
            )
        if "close" in low:
            steps.append(
                DesktopTaskStep(
                    step_id=f"step_{len(steps) + 1}",
                    action="send_hotkey",
                    target="Notepad",
                    params={"keys": ["alt", "f4"], "expected_window": "Notepad"},
                    preconditions=["notepad_active"],
                    permission_requirement="low_risk",
                    expected_outcome="Close Notepad",
                    verification_method="window_closed",
                    recovery_strategy="none",
                )
            )
        return steps
        return steps

    if "notepad" not in low and ("select all" in low or "replace" in low or "close" in low):
        target_win = "Notepad" if "notepad" in low else ""
        if "select all" in low or "replace" in low:
            repl_match = re.search(
                r"replace(?:\s+(?:it|the\s+text))?\s+with[:\s]+[\"']?([^\"'\n]+?)[\"']?(?:\s+and\s+verify|$)",
                text,
                re.IGNORECASE,
            )
            repl_text = repl_match.group(1).strip(" .") if repl_match else "Computer Intelligence Engine verified"
            steps.extend(
                [
                    DesktopTaskStep(
                        step_id=f"step_{len(steps) + 1}",
                        action="send_hotkey",
                        target=target_win,
                        params={"keys": ["ctrl", "a"]},
                        preconditions=["editor_focused"],
                        permission_requirement="low_risk",
                        expected_outcome="Select all text in active editor",
                        verification_method="visual_or_uia",
                        recovery_strategy="none",
                    ),
                    DesktopTaskStep(
                        step_id=f"step_{len(steps) + 1}",
                        action="type_text",
                        target=target_win,
                        params={"text": repl_text},
                        preconditions=["text_selected"],
                        permission_requirement="low_risk",
                        expected_outcome=f"Replace text with '{repl_text}'",
                        verification_method="uia_text_or_ocr",
                        recovery_strategy="refocus_only_if_empty",
                        expected_text=repl_text,
                    ),
                ]
            )
        if "close" in low:
            steps.append(
                DesktopTaskStep(
                    step_id=f"step_{len(steps) + 1}",
                    action="send_hotkey",
                    target=target_win or "Notepad",
                    params={"keys": ["alt", "f4"]},
                    preconditions=["window_open"],
                    permission_requirement="low_risk",
                    expected_outcome="Close target window without saving",
                    verification_method="window_closed",
                    recovery_strategy="none",
                )
            )
        return steps

    url_match = re.search(r"(https?://\S+)", text, re.IGNORECASE)
    if url_match:
        url = url_match.group(1).rstrip(".,")
        steps.append(
            DesktopTaskStep(
                step_id="step_2",
                action="launch_app",
                target="browser",
                params={"command": f"start {url}", "window_keyword": ""},
                preconditions=["desktop_captured"],
                permission_requirement="low_risk",
                expected_outcome=f"Browser opens {url}",
                verification_method="process_window",
                recovery_strategy="none",
            )
        )
        return steps

    return steps


class DesktopTaskExecutor:
    """Executes DesktopTaskStep plans with permission checks, verification, and bounded recovery."""

    def __init__(
        self,
        engine: LaptopControlEngine,
        event_bus: Optional[Any] = None,
        memory_hub: Optional[Any] = None,
    ) -> None:
        self.engine = engine
        self.event_bus = event_bus
        self.memory_hub = memory_hub

    def _emit_event(self, topic: str, payload: Dict[str, Any]) -> None:
        if self.event_bus is None:
            return
        try:
            publish_fn = getattr(self.event_bus, "publish", None)
            if callable(publish_fn):
                publish_fn(topic, payload)
        except Exception:
            pass

    def _can_attempt_recovery(self, step: DesktopTaskStep, result: Dict[str, Any]) -> bool:
        if step.attempts >= 2:
            return False
        if step.permission_requirement == "confirmation_required":
            return False
        if step.recovery_strategy in ("none", "abort_no_duplicate"):
            return False
        ev = result.get("evidence") or {}
        if step.action == "type_text":
            # Never repeat text entry if partial or mismatched text was already observed
            if ev.get("observed_text") or ev.get("source") == "text_mismatch":
                return False
            return step.recovery_strategy == "refocus_only_if_empty" and step.target != ""
        return step.recovery_strategy in ("refocus_target",) and step.target != ""

    def execute_task(
        self,
        instruction: str = "",
        structured_steps: Optional[List[Dict[str, Any]]] = None,
        context: Optional[AgenticContext] = None,
        authorized_high_risk: bool = False,
    ) -> Dict[str, Any]:
        if self.engine.is_emergency_stopped():
            return {
                "success": False,
                "status": "failed",
                "error": "Emergency stop active.",
                "blocked_by": "emergency_stop",
                "steps": [],
            }

        planned = plan_desktop_task(instruction=instruction, structured_steps=structured_steps)
        if not authorized_high_risk and (context is None or not context.approved_receipts):
            for st in planned:
                if st.permission_requirement == "confirmation_required":
                    st.status = "confirmation_required"
                    st.actual_result = {
                        "success": False,
                        "confirmation_required": True,
                        "error": f"Step '{st.step_id}' ({st.action}) requires user confirmation.",
                    }
                    return {
                        "success": False,
                        "status": "confirmation_required",
                        "steps": [st.to_dict()],
                    }

        from core.runtime.resource_lifecycle import get_lifecycle_registry

        with get_lifecycle_registry().admitted_operation(
            operation="cie_desktop_task",
            estimated_ram_mb=16.0,
            priority="high",
        ) as lease:
            if not lease.admitted:
                return {
                    "success": False,
                    "status": "deferred_memory_pressure",
                    "error": f"Desktop task deferred by resource coordinator: {lease.reason}",
                    "steps": [],
                }
            return self._execute_task_admitted(
                instruction=instruction,
                structured_steps=structured_steps,
                context=context,
                authorized_high_risk=authorized_high_risk,
            )

    def _execute_task_admitted(
        self,
        instruction: str = "",
        structured_steps: Optional[List[Dict[str, Any]]] = None,
        context: Optional[AgenticContext] = None,
        authorized_high_risk: bool = False,
    ) -> Dict[str, Any]:
        steps = plan_desktop_task(instruction=instruction, structured_steps=structured_steps)
        self._emit_event("cie.task.started", {"instruction": instruction, "step_count": len(steps)})

        completed_steps: List[Dict[str, Any]] = []
        overall_status = "verified_success"

        for step in steps:
            if self.engine.is_emergency_stopped():
                step.status = "failed"
                step.actual_result = {"success": False, "error": "Emergency stop active.", "blocked_by": "emergency_stop"}
                completed_steps.append(step.to_dict())
                overall_status = "failed"
                break

            if step.permission_requirement == "confirmation_required" and not authorized_high_risk:
                if context is None or not context.approved_receipts:
                    step.status = "confirmation_required"
                    step.actual_result = {
                        "success": False,
                        "confirmation_required": True,
                        "error": f"Step '{step.step_id}' ({step.action}) requires user confirmation.",
                    }
                    completed_steps.append(step.to_dict())
                    overall_status = "confirmation_required"
                    break

            step.attempts += 1
            if step.action == "capture_desktop_state":
                res = self.engine.capture_desktop_state(
                    prefix=str(step.params.get("prefix", "task_state")),
                    window_target=step.params.get("target"),
                    include_controls=bool(step.params.get("include_controls", False)),
                )
                step.status = "verified_success" if res.get("success") else "failed"
                step.actual_result = res
            else:
                params = dict(step.params)
                params.pop("confirmed", None)
                params.pop("confirm", None)
                if authorized_high_risk:
                    params["confirmed"] = True
                res = self.engine.execute_verified_action(
                    step.action,
                    params,
                    expected_text=step.expected_text,
                    context=context,
                )
                step.status = str(res.get("verification_status", "uncertain"))
                step.actual_result = res

                # Bounded recovery only when safe & justified
                if step.status == "failed" and self._can_attempt_recovery(step, res):
                    # Check target still exists before attempting recovery
                    reassess = self.engine.execute_command("list_windows", {})
                    t_low = step.target.lower()
                    target_exists = any(
                        t_low in str(w.get("title", "")).lower() or t_low in str(w.get("proc_name", "")).lower()
                        for w in reassess.get("windows", [])
                    )
                    if target_exists:
                        self.engine.focus_window(step.target)
                        time.sleep(0.2)
                        step.attempts += 1
                        retry_res = self.engine.execute_verified_action(
                            step.action,
                            params,
                            expected_text=step.expected_text,
                            context=context,
                        )
                        step.actual_result = retry_res
                        retry_status = str(retry_res.get("verification_status", "uncertain"))
                        step.status = "recovered_success" if retry_status == "verified_success" else retry_status

            self._emit_event(
                "cie.step.completed",
                {"step_id": step.step_id, "action": step.action, "status": step.status},
            )
            completed_steps.append(step.to_dict())

            if step.status == "failed":
                overall_status = "failed"
                break
            if step.status == "uncertain" and overall_status in ("verified_success", "recovered_success"):
                overall_status = "uncertain"
            if step.status == "recovered_success" and overall_status == "verified_success":
                overall_status = "recovered_success"

        if overall_status in ("verified_success", "recovered_success") and self.memory_hub is not None:
            try:
                store_fn = getattr(self.memory_hub, "store_lesson", None) or getattr(self.memory_hub, "add_memory", None)
                if callable(store_fn):
                    store_fn(f"CIE verified workflow completed: {instruction or len(completed_steps)} steps")
            except Exception:
                pass

        self._emit_event("cie.task.completed", {"status": overall_status, "steps": len(completed_steps)})
        return {
            "success": overall_status in ("verified_success", "recovered_success"),
            "status": overall_status,
            "steps": completed_steps,
        }
