"""
Nexora AI OS — EventFloodGuard
================================
Rate limiting and deduplication for FileWatcher events.

PROBLEM:
  A user drops 200 files into Downloads at once (e.g., unzips an archive).
  The watcher fires 200 FileEvents. Each event triggers bridge.analyze_and_organize()
  which makes 4 LLM calls. That's 800 queued Ollama calls that will:
    - Block the AgentLoop for minutes
    - Exhaust memory if queued in RAM
    - Hammer the local Ollama process until it crashes or OOMs

  Existing watcher.py has a 5-second per-file debounce but no global rate limit.
  It does NOT limit the total number of concurrent analyses or the per-minute rate.

SOLUTION:
  A stateful guard that sits between FileWatcher and FileIntelligenceBridge:

  1. Per-file deduplication window (60s): same file path → max 1 analysis
  2. Global rate limit: max N analyses per minute (default 10)
  3. Burst cap: max M files queued at once (default 20)
  4. Flood detection: if >F files arrive in <W seconds, pause and alert
  5. Priority queue: high-priority files (small, text) processed before large binaries

  All limits are configurable without code changes.

CHANGES FROM ORIGINAL:
  - enqueue() previously bypassed ALL guards (dedup, flood, size, rate, queue).
    It is now a thin wrapper that delegates to accept(), so events routed via
    enqueue() receive identical protection to events routed via accept().
    This closes a guard bypass that existed when _WatchdogHandler called
    enqueue() directly instead of accept().
  - Public interface is fully preserved: both enqueue() and accept() remain
    callable from external callers with unchanged signatures and return types.
"""

import os
import queue
import threading
import time
from dataclasses import dataclass, field
from typing import Optional, Callable

# ── Configuration ──────────────────────────────────────────────────────────

# Maximum file analyses per minute (globally, across all templates)
MAX_ANALYSES_PER_MINUTE = 10

# Maximum files queued for analysis at any moment
MAX_QUEUE_DEPTH = 20

# Per-file deduplication window (seconds): same path can't re-enter queue
FILE_DEDUP_WINDOW_SECS = 60

# Flood threshold: this many files in this many seconds triggers a pause
FLOOD_THRESHOLD_COUNT = 15
FLOOD_THRESHOLD_WINDOW_SECS = 10
FLOOD_PAUSE_SECS = 30   # pause analysis for this long after a flood

# Minimum file size to analyze (bytes). Smaller files are likely temp writes.
MIN_FILE_SIZE_BYTES = 512


# ── Internal state ─────────────────────────────────────────────────────────

@dataclass(order=True)
class _PrioritizedEvent:
    priority: int               # lower = higher priority
    event: object = field(compare=False)


class EventFloodGuard:
    """
    Stateful guard between FileWatcher events and FileIntelligenceBridge.

    Usage:
        guard = EventFloodGuard()

        # In watcher on_event callback:
        def on_file_event(event):
            if guard.accept(event):
                # event is within limits — process it
                bridge.analyze_and_organize(event.file_path)
            # else: silently dropped — watcher will re-detect on next poll

        # Background: guard drains its internal queue at a metered rate
        guard.start_drain_worker(callback=on_file_event)
        guard.stop()  # on shutdown
    """

    def __init__(
        self,
        max_per_minute: int = MAX_ANALYSES_PER_MINUTE,
        max_queue_depth: int = MAX_QUEUE_DEPTH,
        dedup_window: float = FILE_DEDUP_WINDOW_SECS,
    ):
        self._max_per_minute = max_per_minute
        self._max_queue_depth = max_queue_depth
        self._dedup_window = dedup_window

        # Thread-safe priority queue (lower priority number = processed first)
        self._queue: queue.PriorityQueue = queue.PriorityQueue(maxsize=max_queue_depth)

        # Rate limiting: timestamps of recent analyses
        self._rate_lock = threading.Lock()
        self._recent_timestamps: list = []

        # Deduplication: path → last_accepted_time
        self._dedup_lock = threading.Lock()
        self._seen_paths: dict = {}

        # Flood detection
        self._flood_lock = threading.Lock()
        self._flood_window: list = []      # timestamps of accepted events
        self._paused_until: float = 0.0

        # Drain worker
        self._drain_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._drain_callback: Optional[Callable] = None

        # Stats
        self._stats = {
            "accepted": 0,
            "dropped_dedup": 0,
            "dropped_rate": 0,
            "dropped_flood": 0,
            "dropped_size": 0,
            "dropped_queue_full": 0,
        }

    def enqueue(self, event) -> bool:
        """
        Public entry point used by _WatchdogHandler and other synchronous
        callers that push events without waiting for a return value.

        Delegates to accept() so all guards (size, flood, dedup, rate, queue
        depth, priority) apply uniformly.  Previously this method performed a
        raw queue.put_nowait() that bypassed every protection — that path is
        intentionally removed here.

        Returns True if the event was accepted and queued, False if dropped.
        Never raises.
        """
        return self.accept(event)

    # ── Public: accept/reject decision ───────────────────────────────────

    def accept(self, event) -> bool:
        """
        Evaluate whether this event should be processed.
        Returns True if accepted and queued, False if dropped.
        Never raises.
        """
        try:
            file_path = getattr(event, "file_path", "")
            if not file_path:
                return False

            # 1. Minimum file size check
            try:
                size = os.path.getsize(file_path)
                if size < MIN_FILE_SIZE_BYTES:
                    self._stats["dropped_size"] += 1
                    return False
            except OSError:
                return False

            # 2. Flood pause check
            now = time.time()
            with self._flood_lock:
                if now < self._paused_until:
                    self._stats["dropped_flood"] += 1
                    return False

                # Flood detection: count events in the detection window
                cutoff = now - FLOOD_THRESHOLD_WINDOW_SECS
                self._flood_window = [t for t in self._flood_window if t > cutoff]
                self._flood_window.append(now)

                if len(self._flood_window) >= FLOOD_THRESHOLD_COUNT:
                    self._paused_until = now + FLOOD_PAUSE_SECS
                    print(
                        f"[EventFloodGuard] ⚠ FLOOD: {len(self._flood_window)} events "
                        f"in {FLOOD_THRESHOLD_WINDOW_SECS}s — pausing {FLOOD_PAUSE_SECS}s"
                    )
                    self._stats["dropped_flood"] += 1
                    return False

            # 3. Per-file deduplication
            norm_path = os.path.normpath(file_path)
            with self._dedup_lock:
                last_seen = self._seen_paths.get(norm_path, 0)
                if (now - last_seen) < self._dedup_window:
                    self._stats["dropped_dedup"] += 1
                    return False
                self._seen_paths[norm_path] = now

                # Expire old dedup entries to prevent unbounded growth
                if len(self._seen_paths) > 5000:
                    expire_before = now - self._dedup_window * 2
                    self._seen_paths = {
                        p: t for p, t in self._seen_paths.items()
                        if t > expire_before
                    }

            # 4. Rate limit check
            with self._rate_lock:
                minute_ago = now - 60.0
                self._recent_timestamps = [
                    t for t in self._recent_timestamps if t > minute_ago
                ]
                if len(self._recent_timestamps) >= self._max_per_minute:
                    self._stats["dropped_rate"] += 1
                    return False
                self._recent_timestamps.append(now)

            # 5. Queue depth check + priority enqueue
            priority = self._compute_priority(event, size)
            try:
                self._queue.put_nowait(_PrioritizedEvent(priority=priority, event=event))
                self._stats["accepted"] += 1
                return True
            except queue.Full:
                self._stats["dropped_queue_full"] += 1
                return False

        except Exception as e:
            print(f"[EventFloodGuard] accept() error: {e}")
            return False

    # ── Public: drain worker ──────────────────────────────────────────────

    def start_drain_worker(self, callback: Callable, interval_secs: float = None):
        """
        Start a background thread that meters events from the internal queue
        to the callback at a safe rate.

        interval_secs: seconds between drain cycles. Default derived from rate limit.
        """
        self._drain_callback = callback
        interval = interval_secs or (60.0 / self._max_per_minute)

        self._drain_thread = threading.Thread(
            target=self._drain_loop,
            args=(interval,),
            daemon=True,
            name="event-flood-drain",
        )
        self._drain_thread.start()
        print(
            f"[EventFloodGuard] Drain worker started "
            f"(rate: {self._max_per_minute}/min, interval: {interval:.1f}s)"
        )

    def stop(self):
        """Stop the drain worker thread cleanly."""
        self._stop_event.set()
        if self._drain_thread:
            self._drain_thread.join(timeout=5.0)

    def _drain_loop(self, interval: float):
        while not self._stop_event.is_set():
            try:
                item = self._queue.get(timeout=interval)
                if self._drain_callback:
                    try:
                        self._drain_callback(item.event)
                    except Exception as e:
                        print(f"[EventFloodGuard] Drain callback error: {e}")
            except queue.Empty:
                pass
            except Exception:
                pass

    # ── Priority assignment ───────────────────────────────────────────────

    def _compute_priority(self, event, file_size: int) -> int:
        """
        Lower number = higher priority.
        Small text files → priority 1 (fast, low LLM cost)
        Large binaries → priority 5 (slow, high LLM cost)
        """
        ext = os.path.splitext(getattr(event, "file_path", ""))[1].lower()
        text_exts = {".txt", ".md", ".py", ".js", ".ts", ".json", ".csv"}

        if ext in text_exts and file_size < 100_000:
            return 1
        if file_size < 1_000_000:
            return 2
        if file_size < 10_000_000:
            return 3
        if ext in {".zip", ".tar", ".gz", ".7z"}:
            return 5
        return 4

    # ── Stats ─────────────────────────────────────────────────────────────

    def stats(self) -> dict:
        total = sum(self._stats.values())
        return {
            **self._stats,
            "queue_depth": self._queue.qsize(),
            "paused": time.time() < self._paused_until,
            "total_evaluated": total,
        }

    def stats_summary(self) -> str:
        s = self.stats()
        return (
            f"EventFloodGuard: "
            f"accepted={s['accepted']} "
            f"dropped(dedup={s['dropped_dedup']}, "
            f"rate={s['dropped_rate']}, "
            f"flood={s['dropped_flood']}, "
            f"size={s['dropped_size']}, "
            f"queue_full={s['dropped_queue_full']}) "
            f"queued={s['queue_depth']}"
            + (" [PAUSED]" if s["paused"] else "")
        )
