"""
Nexora AI OS — DryRunEnforcer
==============================
Hard gate preventing any file move operation without explicit confirmation.

PROBLEM:
  During staged integration, the FileOrganizer can move files immediately
  when confidence >= threshold. This is correct behavior for steady-state
  operation but dangerous during:
    - Initial deployment (templates may be misconfigured)
    - First run on a new machine (base_path values may be wrong)
    - Testing (developer's real files could be moved unexpectedly)
    - After a code change to Organizer or Templates

  The existing dry_run=False default in analyze_and_organize() means
  production file moves are ON by default the moment the code is installed.

SOLUTION:
  A module-level switch that, when enabled, intercepts ALL calls to
  FileOrganizer._safe_move() and FileOrganizer._safe_copy() and converts
  them into dry-run log entries without touching the filesystem.

  Also provides a staged rollout policy:
    - PHASE_DRY_RUN: all moves logged only, nothing moves
    - PHASE_REVIEW_ONLY: moves go to review queue, not auto-executed
    - PHASE_LIVE: normal operation (confidence-gated moves execute)

  Current phase is read from data/file_intelligence_phase.json.
  Phase can only be advanced by explicit human command, never automatically.

INTEGRATION:
  Import at the top of organizer.py and wrap _safe_move/_safe_copy:

      from core.file_intelligence.dry_run_enforcer import enforce_dry_run_policy

      def _safe_move(src, dst):
          intercepted, result = enforce_dry_run_policy("move", src, dst)
          if intercepted:
              return True, result   # dry run "succeeded"
          # ... real move logic ...
"""

from config import get_data_dir
import json
import os
import time

# ── Phase constants ────────────────────────────────────────────────────────

PHASE_DRY_RUN     = "dry_run"      # Nothing moves. All logged.
PHASE_REVIEW_ONLY = "review_only"  # Moves go to review queue, not auto-executed.
PHASE_LIVE        = "live"         # Full operation. Confidence-gated moves execute.

_VALID_PHASES = {PHASE_DRY_RUN, PHASE_REVIEW_ONLY, PHASE_LIVE}

_PHASE_FILE = os.path.join(
    str(get_data_dir()),
    "file_intelligence_phase.json"
)

# Default phase on first install — SAFE: nothing moves until explicitly advanced
_DEFAULT_PHASE = PHASE_DRY_RUN

# Intercept log for dry-run operations
_INTERCEPT_LOG = os.path.join(
    str(get_data_dir()),
    "dry_run_intercept_log.json"
)
_LOG_MAX = 1000


# ── Phase persistence ─────────────────────────────────────────────────────

def _load_phase() -> str:
    if not os.path.exists(_PHASE_FILE):
        return _DEFAULT_PHASE
    try:
        with open(_PHASE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        phase = data.get("phase", _DEFAULT_PHASE)
        return phase if phase in _VALID_PHASES else _DEFAULT_PHASE
    except Exception:
        return _DEFAULT_PHASE


def _save_phase(phase: str):
    os.makedirs(os.path.dirname(_PHASE_FILE), exist_ok=True)
    with open(_PHASE_FILE, "w", encoding="utf-8") as f:
        json.dump({
            "phase": phase,
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }, f, indent=2)


def get_current_phase() -> str:
    return _load_phase()


def advance_phase(target_phase: str) -> tuple:
    """
    Advance to the next phase. Only forward movement allowed.
    Returns (success: bool, message: str).
    """
    if target_phase not in _VALID_PHASES:
        return False, f"Unknown phase: {target_phase!r}. Valid: {_VALID_PHASES}"

    current = _load_phase()
    order = [PHASE_DRY_RUN, PHASE_REVIEW_ONLY, PHASE_LIVE]

    current_idx = order.index(current) if current in order else 0
    target_idx = order.index(target_phase)

    if target_idx <= current_idx:
        return False, f"Cannot go from '{current}' to '{target_phase}' — only forward advancement"

    _save_phase(target_phase)
    print(f"[DryRunEnforcer] Phase advanced: {current} → {target_phase}")
    return True, f"Phase is now: {target_phase}"


# ── Intercept log ─────────────────────────────────────────────────────────

def _log_intercept(operation: str, src: str, dst: str, phase: str):
    try:
        os.makedirs(os.path.dirname(_INTERCEPT_LOG), exist_ok=True)
        log = []
        if os.path.exists(_INTERCEPT_LOG):
            with open(_INTERCEPT_LOG, "r", encoding="utf-8") as f:
                log = json.load(f)
        log.append({
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "operation": operation,
            "src": src,
            "dst": dst,
            "phase": phase,
            "intercepted": True,
        })
        if len(log) > _LOG_MAX:
            log = log[-_LOG_MAX:]
        with open(_INTERCEPT_LOG, "w", encoding="utf-8") as f:
            json.dump(log, f, indent=2)
    except Exception:
        pass


# ── Main enforcement function ─────────────────────────────────────────────

def enforce_dry_run_policy(
    operation: str,   # "move" or "copy"
    src: str,
    dst: str,
) -> tuple:
    """
    Check current phase and decide whether to intercept the file operation.

    Returns:
        (intercepted: bool, message: str)

    If intercepted=True: caller must NOT execute the real file operation.
    If intercepted=False: caller proceeds with the real operation.

    Usage in organizer.py:
        intercepted, result = enforce_dry_run_policy("move", src, dst)
        if intercepted:
            return True, result   # pretend it succeeded (dry run)
    """
    phase = _load_phase()

    if phase == PHASE_LIVE:
        return False, ""   # No interception — proceed normally

    # Intercept in DRY_RUN and REVIEW_ONLY phases
    src_name = os.path.basename(src)
    message = f"[DRY RUN / phase={phase}] Would {operation}: {src_name} → {dst}"
    print(f"[DryRunEnforcer] {message}")
    _log_intercept(operation, src, dst, phase)
    return True, dst   # Return dst as "new path" so callers don't break


# ── Status ────────────────────────────────────────────────────────────────

def status() -> dict:
    phase = _load_phase()
    intercept_count = 0
    try:
        if os.path.exists(_INTERCEPT_LOG):
            with open(_INTERCEPT_LOG, "r", encoding="utf-8") as f:
                log = json.load(f)
            intercept_count = len(log)
    except Exception:
        pass
    return {
        "current_phase": phase,
        "moves_live": phase == PHASE_LIVE,
        "intercepted_operations": intercept_count,
        "phase_file": _PHASE_FILE,
    }


def status_summary() -> str:
    s = status()
    phase = s["current_phase"]
    if phase == PHASE_DRY_RUN:
        note = "⚠ NO files will be moved. All operations are logged only."
    elif phase == PHASE_REVIEW_ONLY:
        note = "⚠ File moves require human review before executing."
    else:
        note = "✓ Live mode — confidence-gated moves are executing."
    return (
        f"FileIntelligence phase: {phase}\n"
        f"{note}\n"
        f"Intercepted operations logged: {s['intercepted_operations']}\n"
        f"To advance: call advance_phase('{_next_phase(phase)}')"
    )


def _next_phase(current: str) -> str:
    order = [PHASE_DRY_RUN, PHASE_REVIEW_ONLY, PHASE_LIVE]
    try:
        idx = order.index(current)
        return order[idx + 1] if idx + 1 < len(order) else current
    except ValueError:
        return PHASE_DRY_RUN
