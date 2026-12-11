"""
Nexora AI OS — FileIntelligence / Watcher
==========================================
Async file system watcher daemon.

Monitors configured template directories for new files and
posts events to a processing queue consumed by the intelligence pipeline.

Design:
  - Polling-based by default (watchdog + polling observer for Windows compat)
  - Falls back to pure Python polling loop if watchdog not installed
  - Non-blocking: runs in a background thread, posts to asyncio Queue
  - Separate event queue per session — watcher never blocks AgentLoop
  - Debounced: file must stabilize (stop changing) before event is fired
  - Ignores temp files, hidden files, and system files
  - Integrates with Nexora StateManager to record watch session state

Integration:
  - Started by main.py or a dedicated watcher daemon entry point
  - Posts FileEvent to an event queue
  - A consumer coroutine (in agent_loop or a separate worker) calls
    FileAnalyzer.analyze() on each event and dispatches to Organizer

Windows compatibility:
  - Uses polling observer — no inotify / FSEvents
  - Path handling via os.path (not pathlib or POSIX-only)
  - No symlink-following by default

CHANGES FROM ORIGINAL:
  - _bridge_loop now calls defer_if_in_agent_loop() before invoking the
    on_event callback.  If AgentLoop is currently running on any thread,
    the event is deferred to the RecursionGuard queue and replayed after
    AgentLoop.run() returns — preventing nested LLM call deadlocks.
  - asyncio.get_event_loop() replaced with _get_event_loop() helper that
    uses get_running_loop() when available (Python 3.10+) and falls back
    gracefully, eliminating the DeprecationWarning on Python ≥ 3.12.
  - _bridge_loop emits structured JSON log lines to data/runtime_watcher.log
    for each routed event, capturing file_path, event_type, and whether the
    event was deferred, for post-hoc diagnosis of ordering issues.
  - All public APIs (start, stop, start_template, stop_template, events,
    poll_events, status) are unchanged.
"""

from config import get_data_dir
import asyncio
import json
import os
import queue
import threading
import time
from dataclasses import dataclass, field
from typing import Optional, Callable

from core.file_intelligence.templates import TemplateRegistry, FolderTemplate
from core.file_runtime.event_flood_guard import EventFloodGuard
from core.file_runtime.recursion_guard import defer_if_in_agent_loop

# File stability window — wait this many seconds after last modification
# before declaring a file "ready to process"
STABILITY_WINDOW_SECS = 2.0

# Polling interval for pure-Python fallback watcher
POLL_INTERVAL_SECS = 3.0

# File patterns to ignore (case-insensitive)
_IGNORE_PATTERNS = {
    ".ds_store",
    "thumbs.db",
    "desktop.ini",
    ".tmp",
    ".crdownload",   # Chrome partial download
    ".part",         # Firefox partial download
    ".download",     # General partial download
}

_IGNORE_PREFIXES = {"~$", "."}   # Temp files, hidden files
_FLOOD_GUARD = EventFloodGuard()

# Structured runtime log path — shared with recursion_guard
_RUNTIME_LOG = os.path.join(
    str(get_data_dir()),
    "runtime_watcher.log"
)


# ---------------------------------------------------------------------------
# EVENT MODEL
# ---------------------------------------------------------------------------

@dataclass
class FileEvent:
    file_path: str
    file_name: str
    template: FolderTemplate
    event_type: str = "created"      # created / modified / deleted
    detected_at: str = field(
        default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%S")
    )
    ready: bool = False              # True once file is stable


# ---------------------------------------------------------------------------
# STRUCTURED RUNTIME LOG
# ---------------------------------------------------------------------------

def _log_bridge_event(action: str, event: FileEvent, detail: str = ""):
    """
    Append a structured JSON log line to runtime_watcher.log.
    Covers: routed, deferred, dropped, stability_requeue.
    Never raises — log failure must not affect the bridge loop.
    """
    try:
        entry = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "component": "watcher_bridge",
            "action": action,
            "file_path": event.file_path,
            "file_name": event.file_name,
            "event_type": event.event_type,
            "detail": detail,
        }
        os.makedirs(os.path.dirname(_RUNTIME_LOG), exist_ok=True)
        with open(_RUNTIME_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception:
        pass


# ---------------------------------------------------------------------------
# FILE FILTERS
# ---------------------------------------------------------------------------

def _should_ignore(file_path: str) -> bool:
    """Return True if this file should be ignored by the watcher."""
    name = os.path.basename(file_path).lower()

    # Hidden / temp file by prefix
    if any(name.startswith(p) for p in _IGNORE_PREFIXES):
        return True

    # Specific filenames and extensions
    if any(name.endswith(pat) or name == pat for pat in _IGNORE_PATTERNS):
        return True

    # Zero-byte files (often temp writes)
    try:
        if os.path.getsize(file_path) == 0:
            return True
    except OSError:
        return True

    return False


def _is_stable(file_path: str, window: float = STABILITY_WINDOW_SECS) -> bool:
    """
    Check if a file has not been modified in the past `window` seconds.
    Used to debounce events — avoid processing files mid-write.
    """
    try:
        mtime = os.path.getmtime(file_path)
        return (time.time() - mtime) >= window
    except OSError:
        return False


# ---------------------------------------------------------------------------
# ASYNCIO COMPAT HELPER
# ---------------------------------------------------------------------------

def _get_event_loop() -> Optional[asyncio.AbstractEventLoop]:
    """
    Return the running event loop if one exists, otherwise None.
    Uses get_running_loop() (Python 3.7+) to avoid the DeprecationWarning
    issued by get_event_loop() when there is no current event loop on
    Python >= 3.10.
    """
    try:
        return asyncio.get_running_loop()
    except RuntimeError:
        # No running loop in this thread — bridge thread calling this is normal
        return None


# ---------------------------------------------------------------------------
# WATCHDOG-BASED WATCHER (preferred path)
# ---------------------------------------------------------------------------

class _WatchdogHandler:
    """Minimal watchdog event handler that posts to our queue."""

    def __init__(self, template: FolderTemplate, event_queue: queue.Queue):
        self._template = template
        self._queue = event_queue

    def on_created(self, file_path: str):
        if _should_ignore(file_path):
            return
        event = FileEvent(
            file_path=file_path,
            file_name=os.path.basename(file_path),
            template=self._template,
            event_type="created",
        )
        _FLOOD_GUARD.enqueue(event)

    def on_modified(self, file_path: str):
        if _should_ignore(file_path):
            return
        event = FileEvent(
            file_path=file_path,
            file_name=os.path.basename(file_path),
            template=self._template,
            event_type="modified",
        )
        _FLOOD_GUARD.enqueue(event)


def _try_start_watchdog(
    template: FolderTemplate,
    event_queue: queue.Queue
) -> Optional[object]:
    """
    Attempt to start a watchdog PollingObserver.
    Returns observer object or None if watchdog not available.
    """
    try:
        from watchdog.observers.polling import PollingObserver
        from watchdog.events import FileSystemEventHandler

        class _Handler(FileSystemEventHandler):
            def __init__(self, handler: _WatchdogHandler):
                self._h = handler

            def on_created(self, event):
                if not event.is_directory:
                    self._h.on_created(event.src_path)

            def on_modified(self, event):
                if not event.is_directory:
                    self._h.on_modified(event.src_path)

        handler = _WatchdogHandler(template, event_queue)
        observer = PollingObserver(timeout=POLL_INTERVAL_SECS)
        observer.schedule(_Handler(handler), template.base_path, recursive=True)
        observer.start()
        print(f"[FileWatcher] Watchdog watching: {template.base_path}")
        return observer
    except ImportError:
        return None
    except Exception as e:
        print(f"[FileWatcher] Watchdog error for {template.base_path}: {e}")
        return None


# ---------------------------------------------------------------------------
# PURE-PYTHON POLLING FALLBACK
# ---------------------------------------------------------------------------

class _PollingWatcher:
    """
    Pure-Python directory poller — no dependencies.
    Tracks (path → mtime) state and emits events on changes.
    """

    def __init__(
        self,
        template: FolderTemplate,
        event_queue: queue.Queue,
        interval: float = POLL_INTERVAL_SECS,
    ):
        self._template = template
        self._queue = event_queue
        self._interval = interval
        self._state: dict = {}
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self):
        self._thread = threading.Thread(
            target=self._poll_loop,
            daemon=True,
            name=f"poller-{self._template.id}",
        )
        self._thread.start()
        print(f"[FileWatcher] Polling: {self._template.base_path}")

    def stop(self):
        self._stop_event.set()

    def _poll_loop(self):
        # Initial scan to populate state (avoid false positives on startup)
        self._scan(initial=True)

        while not self._stop_event.is_set():
            time.sleep(self._interval)
            self._scan(initial=False)

    def _scan(self, initial: bool):
        base = self._template.base_path
        if not os.path.exists(base):
            return

        current_state: dict = {}

        for root, dirs, files in os.walk(base):
            # Skip hidden directories
            dirs[:] = [d for d in dirs if not d.startswith(".")]

            for fname in files:
                fpath = os.path.join(root, fname)

                if _should_ignore(fpath):
                    continue

                try:
                    mtime = os.path.getmtime(fpath)
                except OSError:
                    continue

                current_state[fpath] = mtime

                if initial:
                    continue

                prev_mtime = self._state.get(fpath)

                if prev_mtime is None:
                    self._queue.put(FileEvent(
                        file_path=fpath,
                        file_name=os.path.basename(fpath),
                        template=self._template,
                        event_type="created",
                    ))
                elif mtime != prev_mtime:
                    self._queue.put(FileEvent(
                        file_path=fpath,
                        file_name=os.path.basename(fpath),
                        template=self._template,
                        event_type="modified",
                    ))

        self._state = current_state


# ---------------------------------------------------------------------------
# MAIN WATCHER
# ---------------------------------------------------------------------------

class FileWatcher:
    """
    Manages directory watchers for all watchable templates.

    Usage:
        watcher = FileWatcher()
        watcher.start()

        # In an async consumer:
        async for event in watcher.events():
            await process_event(event)

        watcher.stop()

    Thread model:
      - One background thread per watched template
      - Events post to a shared thread-safe queue
      - async events() generator bridges queue → asyncio
    """

    def __init__(
        self,
        template_registry: Optional[TemplateRegistry] = None,
        on_event: Optional[Callable[[FileEvent], None]] = None,
    ):
        self._registry = template_registry or TemplateRegistry()
        self._on_event = on_event       # Optional synchronous callback
        self._raw_queue: queue.Queue = queue.Queue()
        self._async_queue: Optional[asyncio.Queue] = None
        self._watchers: dict = {}       # template_id → observer or _PollingWatcher
        self._running = False
        self._debounce: dict = {}       # file_path → last_event_time

    # ------------------------------------------------------------------
    # LIFECYCLE
    # ------------------------------------------------------------------

    def start(self, template_ids: Optional[list] = None):
        """
        Start watchers for all watchable templates (or a subset if template_ids given).
        """
        self._running = True
        templates = self._registry.list_watchable()

        if template_ids:
            templates = [t for t in templates if t.id in template_ids]

        for template in templates:
            self._start_template_watcher(template)

        # Start bridge thread: raw_queue → async_queue / on_event callback
        bridge = threading.Thread(
            target=self._bridge_loop,
            daemon=True,
            name="watcher-bridge",
        )
        bridge.start()

        print(f"[FileWatcher] Started watching {len(self._watchers)} directories")

    def stop(self):
        """Stop all watchers cleanly."""
        self._running = False
        for name, watcher in self._watchers.items():
            try:
                if hasattr(watcher, "stop"):
                    watcher.stop()
                if hasattr(watcher, "join"):
                    watcher.join(timeout=2)
            except Exception:
                pass
        self._watchers.clear()
        print("[FileWatcher] Stopped all watchers")

    def start_template(self, template_id: str) -> bool:
        """Start watcher for a single template by id."""
        template = self._registry.get(template_id)
        if not template:
            return False
        if template_id in self._watchers:
            return True  # Already watching
        self._start_template_watcher(template)
        return True

    def stop_template(self, template_id: str):
        """Stop watcher for a single template."""
        watcher = self._watchers.pop(template_id, None)
        if watcher:
            try:
                if hasattr(watcher, "stop"):
                    watcher.stop()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # ASYNC EVENT STREAM
    # ------------------------------------------------------------------

    async def events(self, timeout: float = 1.0):
        """
        Async generator that yields FileEvent objects as they arrive.

        Usage:
            async for event in watcher.events():
                await handle(event)
        """
        if self._async_queue is None:
            self._async_queue = asyncio.Queue()

        while self._running:
            try:
                event = await asyncio.wait_for(
                    self._async_queue.get(),
                    timeout=timeout
                )
                # Stability check — wait until file stops changing
                if not _is_stable(event.file_path):
                    # Re-queue after a short delay
                    await asyncio.sleep(STABILITY_WINDOW_SECS)
                    if os.path.exists(event.file_path):
                        await self._async_queue.put(event)
                    continue

                event.ready = True
                yield event
            except asyncio.TimeoutError:
                continue
            except Exception:
                continue

    # ------------------------------------------------------------------
    # SYNCHRONOUS POLL (for non-async contexts)
    # ------------------------------------------------------------------

    def poll_events(self, timeout: float = 0.1) -> list[FileEvent]:
        """
        Non-blocking poll for pending events.
        Returns a list of ready FileEvents.
        Suitable for use in synchronous AgentLoop.
        """
        events = []
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                event = self._raw_queue.get_nowait()
                if _is_stable(event.file_path):
                    event.ready = True
                    events.append(event)
                else:
                    # File still being written — put back
                    self._raw_queue.put(event)
                    break
            except queue.Empty:
                break
        return events

    # ------------------------------------------------------------------
    # INTERNAL
    # ------------------------------------------------------------------

    def _start_template_watcher(self, template: FolderTemplate):
        base = template.base_path
        if not os.path.exists(base):
            try:
                os.makedirs(base, exist_ok=True)
            except Exception:
                print(f"[FileWatcher] Cannot create/access: {base}")
                return

        # Try watchdog first
        observer = _try_start_watchdog(template, self._raw_queue)
        if observer:
            self._watchers[template.id] = observer
            return

        # Fall back to pure-Python polling
        poller = _PollingWatcher(template, self._raw_queue)
        poller.start()
        self._watchers[template.id] = poller

    def _bridge_loop(self):
        """
        Thread that reads from raw_queue and:
          1. Debounces duplicate events for same file
          2. Checks RecursionGuard — defers event if AgentLoop is active
          3. Pushes to async_queue if available
          4. Calls on_event callback if set
          5. Logs each routing decision to runtime_watcher.log

        RecursionGuard integration:
          defer_if_in_agent_loop() is called before invoking any downstream
          callback. If AgentLoop is running on ANY thread, the event is placed
          in the RecursionGuard deferred queue. AgentLoop.run() must call
          drain_deferred_events() after it completes to replay these events.
          This prevents the nested-LLM-call deadlock described in recursion_guard.py.
        """
        DEBOUNCE_SECS = 5.0

        while self._running:
            try:
                event = self._raw_queue.get(timeout=1.0)

                # Debounce — skip if we fired this file recently
                now = time.time()
                last = self._debounce.get(event.file_path, 0)
                if (now - last) < DEBOUNCE_SECS:
                    _log_bridge_event("debounced", event)
                    continue
                self._debounce[event.file_path] = now

                # RecursionGuard: defer if AgentLoop is executing
                if self._on_event is not None:
                    if defer_if_in_agent_loop(event, self._on_event):
                        _log_bridge_event("deferred", event, "agent_loop_active")
                        # Do not route to async_queue either — the deferred
                        # replay will call on_event which handles both paths.
                        continue

                # Route to async consumer
                if self._async_queue is not None:
                    try:
                        loop = _get_event_loop()
                        if loop is not None and loop.is_running():
                            loop.call_soon_threadsafe(
                                self._async_queue.put_nowait, event
                            )
                        # If no running loop, async consumer is not active — skip
                    except Exception:
                        pass

                # Route to synchronous callback
                if self._on_event is not None:
                    try:
                        self._on_event(event)
                        _log_bridge_event("routed", event)
                    except Exception as e:
                        _log_bridge_event("callback_error", event, str(e))

            except queue.Empty:
                continue
            except Exception:
                continue

    def status(self) -> dict:
        return {
            "running": self._running,
            "watched_templates": list(self._watchers.keys()),
            "pending_events": self._raw_queue.qsize(),
        }
