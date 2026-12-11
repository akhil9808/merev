"""
Nexora AI OS — FailureIsolator
================================
Ensures FileIntelligenceBridge failures never propagate into AgentLoop,
MemoryHub, or StateManager — the three components that cannot crash.

PROBLEM:
  FileIntelligenceBridge calls span:
    - LLM calls (can timeout, return garbled JSON, raise RuntimeError)
    - Filesystem operations (PermissionError, disk full, path not found)
    - JSON parse operations (on LLM output — frequently malformed)
    - External library calls (pypdf, watchdog — may not be installed)

  If any of these raise an unhandled exception during AgentLoop._handle_file_intelligence(),
  the exception propagates up to AgentLoop.run(), which has a bare try/except
  that still returns a score and continues — but the StepScore will register
  a circuit-breaker hit, potentially stopping execution for unrelated steps.

  A single broken PDF analysis should never trip the circuit breaker for
  a subsequent web_search step in the same session.

SOLUTION:
  A decorator and context manager that:
    1. Catches ALL exceptions from FileIntelligenceBridge operations
    2. Returns a typed ErrorResult instead of raising
    3. Logs failures to data/file_intelligence_errors.json for diagnosis
    4. Never calls sys.exit(), never re-raises into AgentLoop
    5. Provides a compatibility string so AgentLoop can return it to the user

INTEGRATION:
  Wrap FileIntelligenceBridge.run() and analyze_and_organize() with @isolated:

      from core.file_intelligence.failure_isolator import isolated, ErrorResult

      @isolated(caller="FileIntelligenceBridge.run")
      def run(self, input_data: str) -> str:
          ...

  If the method raises, @isolated returns an ErrorResult-compatible string.
  AgentLoop sees a clean string response — no exception, no circuit breaker hit.
"""

from config import get_data_dir
import functools
import json
import os
import time
import traceback
from dataclasses import dataclass


_ERROR_LOG = os.path.join(
    str(get_data_dir()),
    "file_intelligence_errors.json"
)
_ERROR_LOG_MAX = 500

# Categories of errors for structured diagnosis
_CAT_LLM      = "llm_failure"
_CAT_FS       = "filesystem_error"
_CAT_PARSE    = "parse_error"
_CAT_IMPORT   = "import_error"
_CAT_TIMEOUT  = "timeout"
_CAT_UNKNOWN  = "unknown"


# ── Error categorization ──────────────────────────────────────────────────

def _categorize(exc: Exception) -> str:
    name = type(exc).__name__
    msg = str(exc).lower()

    if "timeout" in msg or name == "TimeoutError":
        return _CAT_TIMEOUT
    if name in ("ImportError", "ModuleNotFoundError"):
        return _CAT_IMPORT
    if name in ("PermissionError", "FileNotFoundError", "OSError", "IOError"):
        return _CAT_FS
    if name in ("JSONDecodeError", "ValueError", "KeyError", "IndexError"):
        return _CAT_PARSE
    if "llm" in msg or "ollama" in msg or "runtime" in msg:
        return _CAT_LLM
    return _CAT_UNKNOWN


# ── Error log ─────────────────────────────────────────────────────────────

def _log_error(caller: str, exc: Exception, context: str = ""):
    try:
        os.makedirs(os.path.dirname(_ERROR_LOG), exist_ok=True)
        log = []
        if os.path.exists(_ERROR_LOG):
            with open(_ERROR_LOG, "r", encoding="utf-8") as f:
                log = json.load(f)

        log.append({
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "caller": caller,
            "category": _categorize(exc),
            "exception": type(exc).__name__,
            "message": str(exc)[:300],
            "context": context[:200],
            "traceback": traceback.format_exc()[-800:],
        })

        if len(log) > _ERROR_LOG_MAX:
            log = log[-_ERROR_LOG_MAX:]

        with open(_ERROR_LOG, "w", encoding="utf-8") as f:
            json.dump(log, f, indent=2)
    except Exception:
        pass   # log failure never cascades


# ── Decorator ────────────────────────────────────────────────────────────

def isolated(caller: str = "FileIntelligence", safe_return: str = None):
    """
    Decorator. Catches all exceptions from the wrapped function.
    Returns safe_return string on failure (defaults to user-friendly error message).

    Usage:
        @isolated(caller="FileIntelligenceBridge.run")
        def run(self, input_data):
            ...

        @isolated(caller="analyze_and_organize", safe_return="{}")
        def analyze_and_organize(self, file_path, dry_run=False):
            ...
    """
    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            try:
                return fn(*args, **kwargs)
            except Exception as exc:
                _log_error(caller, exc, context=str(args[1:2]))  # first non-self arg
                cat = _categorize(exc)
                fallback = safe_return if safe_return is not None else (
                    f"[FileIntelligence] {cat}: {str(exc)[:120]}. "
                    f"Check data/file_intelligence_errors.json for details."
                )
                print(f"[FailureIsolator] Caught in {caller}: {type(exc).__name__}: {exc}")
                return fallback
        return wrapper
    return decorator


# ── Context manager (for non-decorator use) ───────────────────────────────

class isolated_block:
    """
    Context manager version. Returns the exception via .error on __exit__.

    Usage:
        with isolated_block("StateMapper.record_analysis") as guard:
            state_mapper.record_analysis(result)
        if guard.error:
            print(f"Non-critical failure: {guard.error}")
    """

    def __init__(self, caller: str = "FileIntelligence", context: str = ""):
        self._caller = caller
        self._context = context
        self.error: Exception = None
        self.category: str = ""

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_val is not None:
            self.error = exc_val
            self.category = _categorize(exc_val)
            _log_error(self._caller, exc_val, self._context)
            print(
                f"[FailureIsolator] Non-critical failure in {self._caller}: "
                f"{type(exc_val).__name__}: {exc_val}"
            )
            return True   # suppress the exception — don't propagate to AgentLoop
        return False


# ── Error stats ───────────────────────────────────────────────────────────

def error_stats() -> dict:
    """Return summary of logged errors by category."""
    if not os.path.exists(_ERROR_LOG):
        return {"total": 0}
    try:
        with open(_ERROR_LOG, "r", encoding="utf-8") as f:
            log = json.load(f)
        from collections import Counter
        cats = Counter(e.get("category", "unknown") for e in log)
        callers = Counter(e.get("caller", "unknown") for e in log)
        return {
            "total": len(log),
            "by_category": dict(cats),
            "by_caller": dict(callers.most_common(5)),
            "most_recent": log[-1].get("ts", "") if log else "",
        }
    except Exception:
        return {"total": -1, "error": "could not read log"}


def error_summary() -> str:
    s = error_stats()
    if s.get("total", 0) == 0:
        return "FileIntelligence errors: none"
    lines = [f"FileIntelligence errors: {s['total']} total"]
    for cat, count in s.get("by_category", {}).items():
        lines.append(f"  {cat}: {count}")
    if s.get("most_recent"):
        lines.append(f"  Most recent: {s['most_recent']}")
    return "\n".join(lines)
