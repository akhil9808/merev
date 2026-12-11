"""MEREV Computer Intelligence Engine — Windows UIA & Visual Perception Helpers."""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

try:
    import win32api
    HAS_WIN32API = True
except ImportError:
    HAS_WIN32API = False

try:
    import comtypes
    import comtypes.client
    HAS_COMTYPES = True
except ImportError:
    HAS_COMTYPES = False

try:
    from PIL import Image, ImageChops, ImageStat
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

_UIA_CONTROL_TYPES = {
    50000: "Button",
    50001: "Calendar",
    50002: "CheckBox",
    50003: "ComboBox",
    50004: "Edit",
    50005: "Hyperlink",
    50006: "Image",
    50007: "ListItem",
    50008: "List",
    50009: "Menu",
    50010: "MenuBar",
    50011: "MenuItem",
    50012: "ProgressBar",
    50013: "RadioButton",
    50014: "ScrollBar",
    50015: "Slider",
    50016: "Spinner",
    50017: "StatusBar",
    50018: "Tab",
    50019: "TabItem",
    50020: "Text",
    50021: "ToolBar",
    50022: "ToolTip",
    50023: "Tree",
    50024: "TreeItem",
    50025: "Custom",
    50026: "Group",
    50027: "Thumb",
    50028: "DataGrid",
    50029: "DataItem",
    50030: "Document",
    50031: "SplitButton",
    50032: "Window",
    50033: "Pane",
    50034: "Header",
    50035: "HeaderItem",
    50036: "Table",
    50037: "TitleBar",
    50038: "Separator",
}

_UIA_INVOKE_PATTERN_ID = 10000
_UIA_VALUE_PATTERN_ID = 10002
_UIA_SELECTION_ITEM_PATTERN_ID = 10010
_UIA_TEXT_PATTERN_ID = 10014
_UIA_TOGGLE_PATTERN_ID = 10015
_RAPIDOCR_ENGINE = None


@dataclass
class ControlInfo:
    name: str
    control_type: str
    automation_id: str
    bounding_rect: List[int]
    is_enabled: bool
    is_offscreen: bool
    value_preview: str = ""
    has_keyboard_focus: bool = False
    is_selected: Optional[bool] = None
    toggle_state: Optional[int] = None
    supported_patterns: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def discover_monitors() -> List[Dict[str, Any]]:
    """Return attached display monitors and their virtual-desktop bounds."""
    if not HAS_WIN32API:
        return []
    monitors: List[Dict[str, Any]] = []
    try:
        for idx, (hmon, _hdc, rect) in enumerate(win32api.EnumDisplayMonitors()):
            info = win32api.GetMonitorInfo(hmon)
            monitors.append(
                {
                    "index": idx,
                    "device": info.get("Device", f"DISPLAY{idx + 1}"),
                    "rect": [int(rect[0]), int(rect[1]), int(rect[2]), int(rect[3])],
                    "work_rect": [int(x) for x in info.get("Work", rect)],
                    "is_primary": bool(info.get("Flags", 0) & 1),
                }
            )
    except Exception:
        return []
    return monitors


def _read_control_value(elem: Any, uia_mod: Any) -> str:
    """Safely read text/value preview from ValuePattern or TextPattern."""
    try:
        vp_unk = elem.GetCurrentPattern(_UIA_VALUE_PATTERN_ID)
        if vp_unk:
            vp = vp_unk.QueryInterface(uia_mod.IUIAutomationValuePattern)
            val = vp.CurrentValue or ""
            if val:
                return str(val)[-2000:]
    except Exception:
        pass
    try:
        tp_unk = elem.GetCurrentPattern(_UIA_TEXT_PATTERN_ID)
        if tp_unk:
            tp = tp_unk.QueryInterface(uia_mod.IUIAutomationTextPattern)
            rng = tp.DocumentRange
            if rng:
                val = rng.GetText(2000) or ""
                if val:
                    return str(val)[-2000:]
    except Exception:
        pass
    return ""


def _read_selection_and_toggle(elem: Any, uia_mod: Any) -> tuple[Optional[bool], Optional[int]]:
    is_selected: Optional[bool] = None
    toggle_state: Optional[int] = None
    try:
        sp_unk = elem.GetCurrentPattern(_UIA_SELECTION_ITEM_PATTERN_ID)
        if sp_unk:
            sp = sp_unk.QueryInterface(uia_mod.IUIAutomationSelectionItemPattern)
            is_selected = bool(sp.CurrentIsSelected)
    except Exception:
        pass
    try:
        tg_unk = elem.GetCurrentPattern(_UIA_TOGGLE_PATTERN_ID)
        if tg_unk:
            tg = tg_unk.QueryInterface(uia_mod.IUIAutomationTogglePattern)
            toggle_state = int(tg.CurrentToggleState)
    except Exception:
        pass
    return is_selected, toggle_state


def _detect_supported_patterns(elem: Any) -> List[str]:
    patterns: List[str] = []
    checks = (
        (_UIA_INVOKE_PATTERN_ID, "Invoke"),
        (_UIA_VALUE_PATTERN_ID, "Value"),
        (_UIA_TEXT_PATTERN_ID, "Text"),
        (_UIA_SELECTION_ITEM_PATTERN_ID, "SelectionItem"),
        (_UIA_TOGGLE_PATTERN_ID, "Toggle"),
    )
    for pid, label in checks:
        try:
            if elem.GetCurrentPattern(pid):
                patterns.append(label)
        except Exception:
            continue
    return patterns


def get_active_monitor(window_rect: Any = None) -> Optional[Dict[str, Any]]:
    """Identify the monitor containing window_rect, or the primary monitor fallback."""
    monitors = discover_monitors()
    if not monitors:
        return None
    if window_rect is not None:
        try:
            cx, cy = compute_rect_center(window_rect)
            for mon in monitors:
                r = mon.get("rect", [0, 0, 0, 0])
                if r[0] <= cx <= r[2] and r[1] <= cy <= r[3]:
                    return mon
        except ValueError:
            pass
    for mon in monitors:
        if mon.get("is_primary"):
            return mon
    return monitors[0]


def find_matching_controls(
    controls: List[Dict[str, Any]],
    query: Optional[str] = None,
    control_type: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Filter UIA control dicts by name/automation_id substring and/or control_type."""
    q_low = (query or "").strip().lower()
    ct_low = (control_type or "").strip().lower()
    matches: List[Dict[str, Any]] = []
    for ctrl in controls:
        if ct_low and str(ctrl.get("control_type", "")).lower() != ct_low:
            continue
        if q_low:
            name_low = str(ctrl.get("name", "")).lower()
            aid_low = str(ctrl.get("automation_id", "")).lower()
            if q_low not in name_low and q_low not in aid_low:
                continue
        matches.append(ctrl)
    return matches


def execute_uia_control_action(
    hwnd: int,
    control_query: str,
    pattern_action: str,
    value: Optional[str] = None,
    control_type: Optional[str] = None,
    max_search: int = 120,
) -> Dict[str, Any]:
    """
    Execute a semantic UI Automation pattern action ('invoke', 'set_value',
    'select', 'toggle', or 'focus') on the first matching control in hwnd.
    """
    if not hwnd:
        return {"success": False, "error": "Invalid hwnd"}
    if not HAS_COMTYPES:
        return {"success": False, "error": "comtypes unavailable"}

    action_l = (pattern_action or "").strip().lower()
    query_l = (control_query or "").strip().lower()
    ct_l = (control_type or "").strip().lower()
    initialized = False
    try:
        try:
            comtypes.CoInitialize()
            initialized = True
        except Exception:
            pass

        uia_mod = comtypes.client.GetModule("UIAutomationCore.dll")
        uia = comtypes.client.CreateObject(
            "{ff48dba4-60ef-4201-aa87-54103eef594e}",
            interface=uia_mod.IUIAutomation,
        )
        root = uia.ElementFromHandle(int(hwnd))
        if not root:
            return {"success": False, "error": "ElementFromHandle returned null"}

        walker = uia.ControlViewWalker
        queue: deque[Any] = deque([root])
        visited = 0
        target_elem = None
        target_name = ""
        target_type = ""

        while queue and visited < max_search:
            node = queue.popleft()
            visited += 1
            try:
                ctype_id = int(node.CurrentControlType)
                ctype_name = _UIA_CONTROL_TYPES.get(ctype_id, f"Type_{ctype_id}")
                name = str(node.CurrentName or "")
                aid = str(node.CurrentAutomationId or "")
                type_ok = (not ct_l) or (ctype_name.lower() == ct_l)
                query_ok = (not query_l) or (query_l in name.lower()) or (query_l in aid.lower())
                if type_ok and query_ok:
                    target_elem = node
                    target_name = name
                    target_type = ctype_name
                    break
            except Exception:
                pass
            try:
                child = walker.GetFirstChildElement(node)
                while child and len(queue) < max_search * 2:
                    queue.append(child)
                    child = walker.GetNextSiblingElement(child)
            except Exception:
                pass

        if target_elem is None:
            return {"success": False, "error": f"Control matching '{control_query}' not found."}

        if action_l == "focus":
            target_elem.SetFocus()
            return {"success": True, "pattern": "Focus", "control": target_name, "control_type": target_type}
        if action_l == "invoke":
            unk = target_elem.GetCurrentPattern(_UIA_INVOKE_PATTERN_ID)
            if not unk:
                return {"success": False, "error": f"Control '{target_name}' does not support InvokePattern."}
            unk.QueryInterface(uia_mod.IUIAutomationInvokePattern).Invoke()
            return {"success": True, "pattern": "Invoke", "control": target_name, "control_type": target_type}
        if action_l == "set_value":
            unk = target_elem.GetCurrentPattern(_UIA_VALUE_PATTERN_ID)
            if not unk:
                return {"success": False, "error": f"Control '{target_name}' does not support ValuePattern."}
            unk.QueryInterface(uia_mod.IUIAutomationValuePattern).SetValue(str(value or ""))
            return {"success": True, "pattern": "Value", "control": target_name, "control_type": target_type}
        if action_l == "select":
            unk = target_elem.GetCurrentPattern(_UIA_SELECTION_ITEM_PATTERN_ID)
            if not unk:
                return {"success": False, "error": f"Control '{target_name}' does not support SelectionItemPattern."}
            unk.QueryInterface(uia_mod.IUIAutomationSelectionItemPattern).Select()
            return {"success": True, "pattern": "SelectionItem", "control": target_name, "control_type": target_type}
        if action_l == "toggle":
            unk = target_elem.GetCurrentPattern(_UIA_TOGGLE_PATTERN_ID)
            if not unk:
                return {"success": False, "error": f"Control '{target_name}' does not support TogglePattern."}
            unk.QueryInterface(uia_mod.IUIAutomationTogglePattern).Toggle()
            return {"success": True, "pattern": "Toggle", "control": target_name, "control_type": target_type}

        return {"success": False, "error": f"Unsupported UIA pattern action: {pattern_action}"}
    except Exception as exc:
        return {"success": False, "error": str(exc)}
    finally:
        if initialized:
            try:
                comtypes.CoUninitialize()
            except Exception:
                pass


def inspect_window_controls(
    hwnd: int,
    max_controls: int = 80,
    max_depth: int = 6,
) -> Dict[str, Any]:
    """Inspect visible UI Automation controls for a window handle with graceful fallback."""
    if not hwnd:
        return {"uia_available": False, "status": "fallback_win32_only", "controls": [], "error": "Invalid hwnd"}
    if not HAS_COMTYPES:
        return {"uia_available": False, "status": "fallback_win32_only", "controls": [], "error": "comtypes unavailable"}

    initialized = False
    try:
        try:
            comtypes.CoInitialize()
            initialized = True
        except Exception:
            pass

        uia_mod = comtypes.client.GetModule("UIAutomationCore.dll")
        uia = comtypes.client.CreateObject(
            "{ff48dba4-60ef-4201-aa87-54103eef594e}",
            interface=uia_mod.IUIAutomation,
        )
        root = uia.ElementFromHandle(int(hwnd))
        if not root:
            return {"uia_available": False, "status": "fallback_win32_only", "controls": [], "error": "ElementFromHandle returned null"}

        walker = uia.ControlViewWalker
        controls: List[Dict[str, Any]] = []
        queue: deque[tuple[Any, int]] = deque([(root, 0)])

        while queue and len(controls) < max_controls:
            node, depth = queue.popleft()
            try:
                ctype_id = int(node.CurrentControlType)
                rect = node.CurrentBoundingRectangle
                brect = [int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)]
                offscreen = bool(node.CurrentIsOffscreen)
                if not offscreen and (brect[2] > brect[0] and brect[3] > brect[1]):
                    try:
                        has_focus = bool(node.CurrentHasKeyboardFocus)
                    except Exception:
                        has_focus = False
                    is_selected, toggle_state = _read_selection_and_toggle(node, uia_mod)
                    controls.append(
                        ControlInfo(
                            name=str(node.CurrentName or ""),
                            control_type=_UIA_CONTROL_TYPES.get(ctype_id, f"Type_{ctype_id}"),
                            automation_id=str(node.CurrentAutomationId or ""),
                            bounding_rect=brect,
                            is_enabled=bool(node.CurrentIsEnabled),
                            is_offscreen=offscreen,
                            value_preview=_read_control_value(node, uia_mod),
                            has_keyboard_focus=has_focus,
                            is_selected=is_selected,
                            toggle_state=toggle_state,
                            supported_patterns=_detect_supported_patterns(node),
                        ).to_dict()
                    )
            except Exception:
                pass

            if depth < max_depth:
                try:
                    child = walker.GetFirstChildElement(node)
                    while child and len(queue) < max_controls * 2:
                        queue.append((child, depth + 1))
                        child = walker.GetNextSiblingElement(child)
                except Exception:
                    pass

        # Ensure Document (50030) / Edit (50004) controls are included even if deep in the tree
        has_text_ctrl = any(c.get("control_type") in ("Document", "Edit") for c in controls)
        if not has_text_ctrl:
            try:
                cond_doc = uia.CreatePropertyCondition(30003, 50030)  # UIA_ControlTypePropertyId
                cond_edit = uia.CreatePropertyCondition(30003, 50004)
                cond_or = uia.CreateOrCondition(cond_doc, cond_edit)
                found = root.FindAll(4, cond_or)  # TreeScope_Descendants = 4
                if found:
                    for idx in range(min(int(found.Length), 5)):
                        elem = found.GetElement(idx)
                        ctype_id = int(elem.CurrentControlType)
                        rect = elem.CurrentBoundingRectangle
                        brect = [int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)]
                        try:
                            has_focus = bool(elem.CurrentHasKeyboardFocus)
                        except Exception:
                            has_focus = False
                        is_selected, toggle_state = _read_selection_and_toggle(elem, uia_mod)
                        controls.append(
                            ControlInfo(
                                name=str(elem.CurrentName or ""),
                                control_type=_UIA_CONTROL_TYPES.get(ctype_id, f"Type_{ctype_id}"),
                                automation_id=str(elem.CurrentAutomationId or ""),
                                bounding_rect=brect,
                                is_enabled=bool(elem.CurrentIsEnabled),
                                is_offscreen=bool(elem.CurrentIsOffscreen),
                                value_preview=_read_control_value(elem, uia_mod),
                                has_keyboard_focus=has_focus,
                                is_selected=is_selected,
                                toggle_state=toggle_state,
                                supported_patterns=_detect_supported_patterns(elem),
                            ).to_dict()
                        )
            except Exception:
                pass

        return {
            "uia_available": True,
            "status": "ok",
            "control_count": len(controls),
            "controls": controls,
        }
    except Exception as exc:
        return {
            "uia_available": False,
            "status": "fallback_win32_only",
            "controls": [],
            "error": str(exc),
        }
    finally:
        if initialized:
            try:
                comtypes.CoUninitialize()
            except Exception:
                pass


def compute_visual_diff(before_path: str, after_path: str) -> Dict[str, Any]:
    """Deterministically compare two screenshots without loading an LLM."""
    if not HAS_PIL:
        return {"available": False, "changed": False, "mean_diff": 0.0}
    try:
        with Image.open(before_path) as im1, Image.open(after_path) as im2:
            rgb1 = im1.convert("RGB")
            rgb2 = im2.convert("RGB")
            if rgb1.size != rgb2.size:
                return {"available": True, "changed": True, "size_changed": True, "mean_diff": 255.0}
            diff = ImageChops.difference(rgb1, rgb2)
            bbox = diff.getbbox()
            stat = ImageStat.Stat(diff)
            mean_diff = round(sum(stat.mean) / max(1, len(stat.mean)), 4)
            return {
                "available": True,
                "changed": bbox is not None and mean_diff > 0.0,
                "mean_diff": mean_diff,
                "diff_bbox": list(bbox) if bbox else None,
            }
    except Exception as exc:
        return {"available": False, "changed": False, "mean_diff": 0.0, "error": str(exc)}


def normalize_window_rect(rect: Any) -> Dict[str, int]:
    """
    Normalize and validate a window bounding rectangle into named coordinates:
    {"left", "top", "right", "bottom", "width", "height"}.

    Accepts either a dict with left/top/right/bottom keys (as returned by
    WindowInfo.to_dict()) or a 4-element tuple/list (WindowInfo.rect).
    Raises ValueError for missing coordinates, invalid/minimized bounds,
    or zero-sized windows.
    """
    if rect is None:
        raise ValueError("Window rectangle is missing (None).")

    if isinstance(rect, dict):
        missing = [k for k in ("left", "top", "right", "bottom") if k not in rect or rect[k] is None]
        if missing:
            raise ValueError(f"Window rectangle missing coordinates: {', '.join(missing)}.")
        raw_left, raw_top, raw_right, raw_bottom = (
            rect["left"],
            rect["top"],
            rect["right"],
            rect["bottom"],
        )
    elif isinstance(rect, (tuple, list)):
        if len(rect) != 4 or any(v is None for v in rect):
            raise ValueError("Window rectangle tuple/list must contain 4 non-null coordinates.")
        raw_left, raw_top, raw_right, raw_bottom = rect
    else:
        raise ValueError(f"Unsupported window rectangle type: {type(rect).__name__}.")

    try:
        left = int(raw_left)
        top = int(raw_top)
        right = int(raw_right)
        bottom = int(raw_bottom)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Window rectangle coordinates must be numeric: {exc}") from exc

    # Classic Windows minimized / iconic sentinel (-32000, -32000, ...)
    if left <= -30000 or top <= -30000 or right <= -30000 or bottom <= -30000:
        raise ValueError(
            f"Window appears minimized or off-screen (left={left}, top={top}, right={right}, bottom={bottom})."
        )

    width = right - left
    height = bottom - top
    if width <= 0 or height <= 0:
        raise ValueError(
            f"Window rectangle has invalid or zero-sized bounds (width={width}, height={height})."
        )

    return {
        "left": left,
        "top": top,
        "right": right,
        "bottom": bottom,
        "width": width,
        "height": height,
    }


def compute_rect_center(rect: Any) -> tuple[int, int]:
    """Validate and compute (cx, cy) center coordinates from normalized window bounds."""
    norm = normalize_window_rect(rect)
    cx = (norm["left"] + norm["right"]) // 2
    cy = (norm["top"] + norm["bottom"]) // 2
    return cx, cy


def get_virtual_screen_rect() -> tuple[int, int, int, int]:
    """Return (left, top, right, bottom) of the Win32 virtual desktop."""
    if not HAS_WIN32API:
        return (0, 0, 0, 0)
    try:
        vx = int(win32api.GetSystemMetrics(76))  # SM_XVIRTUALSCREEN
        vy = int(win32api.GetSystemMetrics(77))  # SM_YVIRTUALSCREEN
        vw = int(win32api.GetSystemMetrics(78))  # SM_CXVIRTUALSCREEN
        vh = int(win32api.GetSystemMetrics(79))  # SM_CYVIRTUALSCREEN
        return (vx, vy, vx + vw, vy + vh)
    except Exception:
        return (0, 0, 0, 0)


def normalize_text_for_verification(text: str) -> str:
    """
    Normalize only harmless line-ending and whitespace differences for text comparison.
    Preserves all alphanumeric characters, case, hyphens, and punctuation.
    """
    import re

    normalized = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    return re.sub(r"\s+", " ", normalized).strip()


def extract_text_from_image_region(
    image_path: str,
    crop_rect: Any = None,
    virtual_screen_rect: Optional[tuple[int, int, int, int]] = None,
) -> Dict[str, Any]:
    """
    Extract text from a screenshot (cropped to crop_rect if provided) using
    lazy-imported rapidocr_onnxruntime. Handles DPI scaling and multi-monitor
    offsets when virtual_screen_rect is available.
    """
    global _RAPIDOCR_ENGINE
    if not HAS_PIL or not image_path:
        return {"available": False, "text": "", "lines": [], "error": "PIL or image_path unavailable"}
    try:
        with Image.open(image_path) as img:
            rgb = img.convert("RGB")
            if crop_rect is not None:
                try:
                    norm = normalize_window_rect(crop_rect)
                    vx, vy, vr, vb = virtual_screen_rect or get_virtual_screen_rect()
                    vw = vr - vx
                    vh = vb - vy
                    scale_x = (rgb.width / vw) if vw > 0 else 1.0
                    scale_y = (rgb.height / vh) if vh > 0 else 1.0
                    left = max(0, min(rgb.width - 1, int((norm["left"] - vx) * scale_x)))
                    top = max(0, min(rgb.height - 1, int((norm["top"] - vy) * scale_y)))
                    right = max(left + 1, min(rgb.width, int((norm["right"] - vx) * scale_x)))
                    bottom = max(top + 1, min(rgb.height, int((norm["bottom"] - vy) * scale_y)))
                    rgb = rgb.crop((left, top, right, bottom))
                except ValueError:
                    pass

            from core.runtime.resource_lifecycle import get_lifecycle_registry

            with get_lifecycle_registry().admitted_operation(
                operation="cie_ocr",
                estimated_ram_mb=220.0,
                priority="normal",
            ) as lease:
                if not lease.admitted:
                    return {
                        "available": False,
                        "text": "",
                        "lines": [],
                        "error": f"CIE OCR deferred by resource coordinator: {lease.reason}",
                    }
                if _RAPIDOCR_ENGINE is None:
                    from rapidocr_onnxruntime import RapidOCR

                    _RAPIDOCR_ENGINE = RapidOCR()

                import numpy as np

                result, _ = _RAPIDOCR_ENGINE(np.asarray(rgb))
                lines = [str(item[1]) for item in (result or []) if len(item) >= 2 and item[1]]
                return {
                    "available": True,
                    "text": "\n".join(lines),
                    "lines": lines,
                }
    except Exception as exc:
        return {"available": False, "text": "", "lines": [], "error": str(exc)}
