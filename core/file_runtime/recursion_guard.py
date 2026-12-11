"""
Nexora AI OS — RecursionGuard
==============================
Prevents AgentLoop from calling FileIntelligenceBridge during an
active AgentLoop execution — which would cause nested LLM calls
and potentially loop back into the same code path.

PROBLEM:
  AgentLoop.run() is called by main.py for every user request.
  FileIntelligenceBridge.analyze() internally calls safe_llm_call() 4 times.
  If a file event fires WHILE AgentLoop.run() is executing, and the watcher
  callback calls bridge.analyze_and_organize(), we get:

      AgentLoop.run()
        └─ safe_llm_call()        ← Ollama slot 1 taken
           └─ [watcher fires]
              └─ bridge.analyze() ← tries Ollama slot 1 → DEADLOCK or timeout

  Additionally, AgentLoop._infer_tool() can theoretically select
  "file_intelligence" as a tool mid-execution, calling back into bridge.run()
  from inside AgentLoop.run() — a direct re-entry.

SOLUTION:
  Thread-local COUNTER on the AgentLoop execution thread (not a boolean).
  Using a counter makes the guard fully re-entrant: nested agent_execution
  context managers (e.g. test harnesses, recursive tool calls) cannot
  prematurely clear the flag when the outer frame is still running.

  FileIntelligenceBridge checks this flag before any LLM call.
  Watcher events posted during AgentLoop execution are deferred to a
  post-execution queue and processed after AgentLoop.run() returns.

INTEGRATION:
  1. Wrap AgentLoop.run() with the @agent_execution context manager.
  2. FileIntelligenceBridge.analyze() calls assert_not_in_agent_loop()
     before starting the 4-stage LLM pipeline.
  3. FileWatcher's synchronous on_event callback calls
     defer_if_in_agent_loop() to buffer events during execution.

CHANGES FROM ORIGINAL:
  - _local.in_agent_loop is now an integer counter (depth), not a bool.
    is_agent_running() returns True iff counter >= 1.
    This makes nested agent_execution blocks safe and idempotent.
  - drain_deferred_events() emits a structured JSON log entry per
    drained event to data/runtime_watcher.log for post-hoc diagnosis.
  - deferred_queue_size() is unchanged (public API preserved).
  - AGENT_LOOP_PATCH helper string is preserved for documentation.
"""

from config import get_data_dir
import json
import os
import queue
import threading
import time
from typing import Callable

# Thread-local counter: incremented on enter, decremented on exit.
# in_agent_loop >= 1 means the current thread is inside at least one
# active AgentLoop.run() frame.
_local = threading.local()

# Deferred event queue: FileEvents buffered during AgentLoop execution
_deferred_events: queue.Queue = queue.Queue(maxsize=64)

# Structured runtime log for deferred event drain audit
_RUNTIME_LOG = os.path.join(
    str(get_data_dir()),
    "runtime_watcher.log"
)


# ── Agent execution flag ──────────────────────────────────────────────────

def mark_agent_running():
    """
    Increment the agent-loop depth counter on the current thread.
    Call at the START of AgentLoop.run().
    Safe to call from nested frames — counter tracks depth correctly.
    """
    if not hasattr(_local, "in_agent_loop"):
        _local.in_agent_loop = 0
    _local.in_agent_loop += 1


def mark_agent_done():
    """
    Decrement the agent-loop depth counter on the current thread.
    Call at the END of AgentLoop.run() (in finally block).
    Never goes below zero — guards against mismatched calls.
    """
    if not hasattr(_local, "in_agent_loop"):
        _local.in_agent_loop = 0
        return
    _local.in_agent_loop = max(0, _local.in_agent_loop - 1)


def is_agent_running() -> bool:
    """Returns True if the current thread is inside at least one AgentLoop.run()."""
    return getattr(_local, "in_agent_loop", 0) >= 1


def assert_not_in_agent_loop(caller: str = "FileIntelligence"):
    """
    Raises RuntimeError if called from within an active AgentLoop execution.
    FileIntelligenceBridge calls this before starting LLM pipeline stages.
    """
    if is_agent_running():
        raise RuntimeError(
            f"[RecursionGuard] {caller} cannot call LLM from inside AgentLoop.run(). "
            "Use defer_if_in_agent_loop() to queue the event instead."
        )


# ── Deferred event queue ──────────────────────────────────────────────────

def defer_if_in_agent_loop(event, callback: Callable) -> bool:
    """
    If inside AgentLoop.run(), push (event, callback) to the deferred queue.
    Returns True if deferred, False if safe to execute immediately.

    Usage in watcher on_event handler:
        def _on_watcher_event(event):
            if defer_if_in_agent_loop(event, _process_event):
                return   # will be replayed after AgentLoop finishes
            _process_event(event)
    """
    if not is_agent_running():
        return False

    try:
        _deferred_events.put_nowait((event, callback))
        return True
    except queue.Full:
        # Queue is full — silently drop the event (watcher will re-detect on next poll)
        _write_runtime_log("deferred_dropped", event, "queue_full")
        return True


def drain_deferred_events(max_drain: int = 16):
    """
    Process all deferred events that accumulated during AgentLoop execution.
    Call this from main.py immediately after AgentLoop.run() returns.

    max_drain: safety limit so a flood of deferred events doesn't block main loop.

    Each drained event is written to data/runtime_watcher.log as a structured
    JSON line for post-hoc diagnosis of execution ordering issues.
    """
    drained = 0
    while drained < max_drain:
        try:
            event, callback = _deferred_events.get_nowait()
            _write_runtime_log("draining", event)
            try:
                callback(event)
                _write_runtime_log("drained_ok", event)
            except Exception as e:
                _write_runtime_log("drain_error", event, str(e))
                print(f"[RecursionGuard] Deferred event error: {e}")
            drained += 1
        except queue.Empty:
            break

    if drained:
        print(f"[RecursionGuard] Drained {drained} deferred file events")


def deferred_queue_size() -> int:
    return _deferred_events.qsize()


# ── Structured runtime log ────────────────────────────────────────────────

def _write_runtime_log(action: str, event, detail: str = ""):
    """
    Append a single JSON log line to runtime_watcher.log.
    Never raises — log failure must not affect the caller.
    """
    try:
        file_path = getattr(event, "file_path", "")
        entry = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "action": action,
            "file_path": file_path,
            "depth": getattr(_local, "in_agent_loop", 0),
            "detail": detail,
        }
        os.makedirs(os.path.dirname(_RUNTIME_LOG), exist_ok=True)
        with open(_RUNTIME_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception:
        pass


# ── Context manager for AgentLoop.run() ──────────────────────────────────

class agent_execution:
    """
    Context manager. Wrap AgentLoop.run() body with this.

    Re-entrant: nesting multiple agent_execution blocks on the same thread
    is safe — the inner frame increments the counter, the outer frame
    decrements it. is_agent_running() returns True until the outermost
    frame exits.

    Usage in agent_loop.py:

        from core.file_intelligence.recursion_guard import agent_execution

        def run(self, user_input, tool_registry, state=None):
            with agent_execution():
                # ... existing run() body ...
    """
    def __enter__(self):
        mark_agent_running()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        mark_agent_done()
        return False  # never suppress exceptions


# ── Patch helper (minimal-touch application) ─────────────────────────────

AGENT_LOOP_PATCH = '''
# ── ADD AT TOP OF AgentLoop.run() ──────────────────────────────────────
from core.file_intelligence.recursion_guard import (
    agent_execution, drain_deferred_events
)

# Wrap the entire run() body:
def run(self, user_input: str, tool_registry, state=None) -> str:
    with agent_execution():
        result = self._run_inner(user_input, tool_registry, state)
    drain_deferred_events()   # process file events that queued during execution
    return result

# Rename the existing run() body to _run_inner(). No other changes needed.
# ───────────────────────────────────────────────────────────────────────
'''
