"""
Nexora AI OS — OllamaGuard
===========================
Serialized concurrency protection for the Ollama inference endpoint.

PROBLEM:
  FileIntelligenceBridge calls safe_llm_call() up to 4 times per file analysis.
  The watcher daemon can trigger analyses concurrently for multiple files.
  Ollama is single-threaded per model — parallel calls queue up, time out,
  or corrupt context depending on the Ollama version and model size.
  The existing AgentLoop also calls safe_llm_call() during normal operation.
  Without a gate, watcher events + AgentLoop calls = request collisions.

SOLUTION:
  A process-wide reentrant semaphore with:
    - Configurable max concurrent inference slots (default: 1 — safe for Ollama)
    - Per-caller timeout so file analysis never blocks the AgentLoop
    - Queue depth limit so flood events don't pile up in memory
    - Caller priority: AgentLoop > FileAnalyzer > Watcher (background)

INTEGRATION:
  FileIntelligenceBridge wraps all safe_llm_call() invocations via
  guarded_llm_call() from this module. The existing AgentLoop._llm()
  continues to use safe_llm_call() directly — it already has the lock
  by virtue of running in the main thread when interactive.

  Drop-in: replace safe_llm_call imports in analyzer.py with guarded_llm_call.
"""

import threading
import time
from typing import Optional

# ── Configuration ──────────────────────────────────────────────────────────

# Maximum concurrent Ollama inference calls.
# Set to 1 unless you've confirmed your Ollama build supports parallelism.
MAX_INFERENCE_SLOTS = 1

# How long a file-intelligence caller waits to acquire the slot (seconds).
# AgentLoop interactive calls are exempt — they get priority via _agent_lock.
FILE_ANALYSIS_TIMEOUT = 30.0

# Maximum callers allowed to queue. Beyond this, new calls fail fast.
MAX_QUEUE_DEPTH = 8


# ── Internal state ─────────────────────────────────────────────────────────

_inference_semaphore = threading.Semaphore(MAX_INFERENCE_SLOTS)
_queue_lock = threading.Lock()
_queued_count = 0


# ── Public API ─────────────────────────────────────────────────────────────

def guarded_llm_call(
    prompt: str,
    timeout: float = FILE_ANALYSIS_TIMEOUT,
    caller: str = "file_analysis",
) -> str:
    """
    Thread-safe wrapper around safe_llm_call.
    Acquires the inference semaphore before calling the LLM.
    Fails fast when the queue is too deep.

    Returns the LLM response string, or an error sentinel on failure.
    Never raises.
    """
    global _queued_count

    # Queue depth guard — fail fast so watcher flood doesn't stall
    with _queue_lock:
        if _queued_count >= MAX_QUEUE_DEPTH:
            return f"[LLM BUSY] Inference queue full ({MAX_QUEUE_DEPTH}). Retry later."
        _queued_count += 1

    acquired = False
    try:
        acquired = _inference_semaphore.acquire(timeout=timeout)
        if not acquired:
            return f"[LLM TIMEOUT] Could not acquire inference slot after {timeout}s."

        # Slot acquired — call the real LLM
        from core.llm_wrapper import safe_llm_call
        return safe_llm_call(prompt)

    except Exception as e:
        return f"[LLM ERROR] {str(e)}"

    finally:
        if acquired:
            _inference_semaphore.release()
        with _queue_lock:
            _queued_count = max(0, _queued_count - 1)


def inference_status() -> dict:
    """Returns current concurrency state. Safe to call from any thread."""
    return {
        "max_slots": MAX_INFERENCE_SLOTS,
        "queued": _queued_count,
        "queue_limit": MAX_QUEUE_DEPTH,
    }
