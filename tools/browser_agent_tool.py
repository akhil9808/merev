"""
Nexora — BrowserAgent Tool (v2.0 - Fully Improved)

Changes from v1:
  - Fixed Gmail workspace redirect with multi-strategy fallback + cookie clearing
  - Added YouTube search support (e.g. "youtube search lo-fi music")
  - Added scroll commands: "scroll down", "scroll up", "scroll to bottom"
  - Added type command: "type Hello World" (types into focused/active element)
  - Added fill command: "fill [selector] [value]" for specific inputs
  - Added screenshot command for debugging
  - Added back/forward navigation: "go back", "go forward"
  - Added tab management: "new tab", "close tab", "switch tab 2"
  - Added wait command: "wait 3" (seconds)
  - Added read command: alias for extract, cleaner output
  - Improved extract: smarter text cleanup, removes excess whitespace
  - Improved click: added aria-label, role, placeholder fallbacks
  - Improved error messages: more descriptive, actionable
  - Added URL validation and auto-https prefix
  - Typo correction dictionary expanded
  - Added shortcut aliases (e.g. "yt" → youtube, "gh" → github)
  - _safe_goto: added domcontentloaded wait strategy for faster loads
  - Thread safety: result_q errors are caught and forwarded properly
  - Browser launch: added --disable-gpu flag for stability on Windows
  - Added graceful shutdown: stop() method
  - Logging improved with timestamps
"""

# Canonical capability required by this provider.
required_capability = "network"


import atexit
import time
import threading
import queue
import locale as _locale_mod
import os
import re
from datetime import datetime

os.environ["PWDEBUG"] = "0"
# Use default Playwright browser location in AppData/Local/ms-playwright

_STOP = object()
DEFAULT_BROWSER_IDLE_TIMEOUT_SECONDS = float(
    os.environ.get("MEREV_BROWSER_IDLE_TIMEOUT_SECONDS", "180.0")
)
DEFAULT_MAX_OPEN_TABS = int(os.environ.get("MEREV_BROWSER_MAX_TABS", "5"))
BROWSER_ESTIMATED_RAM_MB = 350.0

# ──────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────

def _log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[BrowserAgent {ts}] {msg}")


def _get_system_locale() -> str:
    try:
        loc = _locale_mod.getdefaultlocale()[0]
        if loc:
            return loc.replace("_", "-")
    except Exception:
        pass
    return "en-IN"


def _normalize_url(url: str) -> str:
    """Ensure URL has a scheme."""
    url = url.strip()
    if url.startswith("http://") or url.startswith("https://"):
        return url
    return "https://" + url


# ──────────────────────────────────────────────
# Site shortcuts & typo fixes
# ──────────────────────────────────────────────

TYPO_FIXES = {
    "gmaiil": "gmail",
    "gmial":  "gmail",
    "gmaill": "gmail",
    "gooogle": "google",
    "gogle":   "google",
    "youtub":  "youtube",
    "yutube":  "youtube",
    "youtbe":  "youtube",
    "lnkedin": "linkedin",
    "githb":   "github",
    "githib":  "github",
}

SHORTCUTS = {
    "gmail":     "__gmail__",
    "google":    "https://www.google.co.in/?hl=en-IN",
    "youtube":   "https://www.youtube.com",
    "yt":        "https://www.youtube.com",
    "linkedin":  "https://www.linkedin.com",
    "li":        "https://www.linkedin.com",
    "github":    "https://github.com",
    "gh":        "https://github.com",
    "twitter":   "https://twitter.com",
    "x":         "https://x.com",
    "reddit":    "https://www.reddit.com",
    "stackoverflow": "https://stackoverflow.com",
    "so":        "https://stackoverflow.com",
    "wikipedia": "https://www.wikipedia.org",
    "wiki":      "https://www.wikipedia.org",
    "maps":      "https://maps.google.com",
    "drive":     "https://drive.google.com",
    "docs":      "https://docs.google.com",
    "sheets":    "https://sheets.google.com",
    "meet":      "https://meet.google.com",
    "calendar":  "https://calendar.google.com",
    "notion":    "https://www.notion.so",
    "claude":    "https://claude.ai",
    "chatgpt":   "https://chat.openai.com",
}


# ──────────────────────────────────────────────
# Browser Thread
# ──────────────────────────────────────────────

class _BrowserThread:

    def __init__(
        self,
        profile_dir: str | None = None,
        idle_timeout_seconds: float = DEFAULT_BROWSER_IDLE_TIMEOUT_SECONDS,
        max_open_tabs: int = DEFAULT_MAX_OPEN_TABS,
    ):
        self._profile_dir = profile_dir or str(
            Path(__file__).resolve().parent.parent / "data" / "browser_profile"
        )
        self._cmd_queue: queue.Queue = queue.Queue()
        self._thread: threading.Thread | None = None
        self._lock = threading.RLock()
        self._idle_timeout_seconds = max(1.0, float(idle_timeout_seconds))
        self._max_open_tabs = max(1, int(max_open_tabs))
        self._active_ops: int = 0
        self._last_activity_at: float = time.monotonic()
        self._page = None
        self._starting: bool = False

    def is_running(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    def is_busy(self) -> bool:
        with self._lock:
            return self._active_ops > 0

    def get_lifecycle_status(self) -> dict:
        with self._lock:
            running = self._thread is not None and self._thread.is_alive()
            idle_sec = round(max(0.0, time.monotonic() - self._last_activity_at), 2)
            return {
                "running": running,
                "active_ops": self._active_ops,
                "idle_seconds": idle_sec if running else None,
                "idle_timeout_seconds": self._idle_timeout_seconds,
                "max_open_tabs": self._max_open_tabs,
            }

    def _ensure_started(self) -> None:
        """Lazily start (or restart) the dedicated Playwright browser thread."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            if self._starting:
                return
            self._starting = True
            try:
                self._cmd_queue = queue.Queue()
                self._last_activity_at = time.monotonic()
                self._thread = threading.Thread(
                    target=self._loop,
                    name="MEREV-BrowserAgent",
                    daemon=True,
                )
                self._thread.start()
            finally:
                self._starting = False

    # ── Public API ──────────────────────────────

    def execute(self, command: str, timeout: int = 60) -> str:
        from core.runtime.resource_lifecycle import get_lifecycle_registry

        est_mb = BROWSER_ESTIMATED_RAM_MB if not self.is_running() else 32.0
        with get_lifecycle_registry().admitted_operation(
            operation="browser_agent_launch",
            estimated_ram_mb=est_mb,
        ) as lease:
            if not lease.admitted:
                return f"[DEFERRED] Browser launch deferred due to memory budget: {lease.reason}"

            with self._lock:
                self._active_ops += 1
                self._last_activity_at = time.monotonic()

            try:
                self._ensure_started()
                result_q: queue.Queue = queue.Queue()
                self._cmd_queue.put((command, result_q))
                try:
                    return result_q.get(timeout=timeout)
                except queue.Empty:
                    return f"[ERROR] Browser action timed out after {timeout}s"
            finally:
                with self._lock:
                    self._active_ops = max(0, self._active_ops - 1)
                    self._last_activity_at = time.monotonic()

    def unload_if_idle(self, idle_seconds: float | None = None) -> bool:
        """Close idle browser session if no active operations are running."""
        threshold = (
            self._idle_timeout_seconds
            if idle_seconds is None
            else max(0.0, float(idle_seconds))
        )
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                return False
            if self._active_ops > 0:
                return False
            if (time.monotonic() - self._last_activity_at) < threshold:
                return False
        self.stop()
        return True

    def stop(self):
        """Gracefully shut down the browser thread if running."""
        with self._lock:
            thread = self._thread
            if thread is not None and thread.is_alive():
                self._cmd_queue.put(_STOP)
                self._thread = None
            else:
                self._thread = None
                thread = None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=10)

    # ── Internal navigation helpers ─────────────

    def _safe_goto(self, page, url: str, wait_until: str = "domcontentloaded", timeout_ms: int | None = None) -> tuple[bool, str | None]:
        """Navigate to URL with tiered timeouts and honest outcome reporting."""
        if timeout_ms is None:
            lower_u = (url or "").lower()
            if lower_u.endswith(".invalid") or ".invalid/" in lower_u:
                timeout_ms = 8000
            else:
                timeout_ms = 15000
        try:
            resp = page.goto(url, timeout=timeout_ms, wait_until=wait_until)
            time.sleep(0.5)
            if resp is not None and resp.status >= 400:
                return False, f"HTTP {resp.status}"
            return True, None
        except Exception as e:
            _log(f"goto failed ({url}): {e}")
            return False, str(e)

    def _force_gmail_inbox(self, page) -> bool:
        """
        Clean Gmail routing — no cookie clearing (preserves persistent login):
          - Direct inbox if already logged in
          - Login page if not authenticated
          - Single retry (no cookie wipe) if workspace redirect occurs
        Returns True on success, False if login is required.
        """
        # Step 1 — go directly to inbox
        self._safe_goto(page, "https://mail.google.com/mail/u/0/#inbox")
        current = page.url

        # Step 2 — already inside Gmail proper
        if "mail.google.com" in current and "workspace.google.com" not in current:
            try:
                page.wait_for_selector("div[role='main']", timeout=7000)
            except Exception:
                pass
            return True

        # Step 3 — login wall
        if "accounts.google.com" in current:
            return False

        # Step 4 — workspace redirect → retry ONCE (no cookie clearing)
        if "workspace.google.com" in current:
            _log("Workspace redirect detected — retrying direct inbox")
            self._safe_goto(page, "https://mail.google.com/mail/u/0/#inbox")
            current = page.url

            if "mail.google.com" in current and "workspace.google.com" not in current:
                try:
                    page.wait_for_selector("div[role='main']", timeout=7000)
                except Exception:
                    pass
                return True

            if "accounts.google.com" in current:
                return False

            _log("Still on workspace after retry — profile may need re-login")

        return False

    # ── Main thread loop ─────────────────────────

    def _trim_abandoned_tabs(self, context) -> None:
        """Close excess inactive tabs to bound browser memory."""
        try:
            pages = list(context.pages)
            while len(pages) > self._max_open_tabs:
                candidate = None
                for p in pages:
                    if p is not self._page:
                        candidate = p
                        break
                if candidate is None:
                    break
                pages.remove(candidate)
                try:
                    candidate.close()
                except Exception:
                    pass
        except Exception:
            pass

    def _loop(self):
        from playwright.sync_api import sync_playwright

        system_locale = _get_system_locale()
        _log(f"Using locale: {system_locale}")

        try:
            with sync_playwright() as pw:
                headless_mode = os.environ.get("HEADLESS_BROWSER", "1") == "1"
                context = pw.chromium.launch_persistent_context(
                    user_data_dir=self._profile_dir,
                    headless=headless_mode,
                    args=[
                        f"--lang={system_locale}",
                        "--disable-blink-features=AutomationControlled",
                        "--no-first-run",
                        "--no-default-browser-check",
                        "--disable-session-crashed-bubble",
                        "--disable-infobars",
                        "--disable-gpu",                   # stability on Windows
                        "--disable-dev-shm-usage",
                    ],
                    locale=system_locale,
                    timezone_id="Asia/Kolkata",
                    geolocation={"latitude": 18.5204, "longitude": 73.8567},
                    permissions=["geolocation"],
                    handle_sigint=False,
                    handle_sigterm=False,
                    handle_sighup=False,
                )

                # Use first existing page or open new one
                self._page = context.pages[0] if context.pages else context.new_page()

                # Close any extra tabs left over from previous session
                for p in context.pages[1:]:
                    try:
                        p.close()
                    except Exception:
                        pass

                _log("Browser ready")

                while True:
                    try:
                        item = self._cmd_queue.get(timeout=1)
                    except queue.Empty:
                        with self._lock:
                            idle_elapsed = time.monotonic() - self._last_activity_at
                            can_idle_close = (
                                self._active_ops == 0
                                and idle_elapsed >= self._idle_timeout_seconds
                            )
                        if can_idle_close:
                            _log(
                                f"Idle timeout reached ({self._idle_timeout_seconds}s); closing browser."
                            )
                            break
                        continue

                    if item is _STOP:
                        _log("Shutdown signal received")
                        break

                    command, result_q = item
                    _log(f"Command: {command!r}")

                    try:
                        if self._page is None or self._page.is_closed():
                            self._page = context.pages[-1] if context.pages else context.new_page()
                        result = self._dispatch(self._page, context, command)
                        self._trim_abandoned_tabs(context)
                    except Exception as e:
                        result = f"[ERROR] Unhandled exception: {e}"

                    with self._lock:
                        self._last_activity_at = time.monotonic()
                    result_q.put(result)

                try:
                    for p in list(context.pages):
                        try:
                            p.close()
                        except Exception:
                            pass
                    context.close()
                finally:
                    with self._lock:
                        if self._thread is threading.current_thread():
                            self._thread = None
                _log("Browser closed")

        except Exception as e:
            _log(f"Browser thread crashed: {e}")
            # Drain the queue and return errors
            while True:
                try:
                    item = self._cmd_queue.get_nowait()
                    if item is _STOP:
                        break
                    _, result_q = item
                    result_q.put(f"[ERROR] Browser thread crashed: {e}")
                except queue.Empty:
                    break

    # ── Command dispatcher ───────────────────────

    def _dispatch(self, page, context, command: str) -> str:
        cmd   = command.strip()
        lower = cmd.lower()

        # Normalize "navigate to <url>" / "go to <url>" / "browse to <url>" into "open ..."
        for nav_prefix in ("navigate to ", "go to ", "browse to ", "open url "):
            if lower.startswith(nav_prefix):
                cmd = "open " + cmd[len(nav_prefix):].strip()
                lower = cmd.lower()
                break

        # ── OPEN ──────────────────────────────────
        if lower.startswith("open ") or lower == "open":
            target = cmd[5:].strip().lower()
            target = target.replace("my ", "").strip()
            target = TYPO_FIXES.get(target, target)

            # Gmail special case
            if target == "gmail":
                success = self._force_gmail_inbox(page)
                if not success:
                    self._safe_goto(
                        page,
                        "https://accounts.google.com/ServiceLogin?service=mail&hl=en-IN"
                    )
                    return "Gmail requires login — opening sign-in page"
                return "Opened Gmail inbox"

            # Extract URL if embedded in compound command like "open http://... and extract"
            url_match = re.search(r"https?://\S+", target)
            if url_match:
                url = url_match.group(0).rstrip(".,)")
                ok, err = self._safe_goto(page, url)
                if not ok:
                    return f"[ERROR] Navigation to {url} failed: {err}"
                try:
                    page_title = page.title()
                except Exception:
                    page_title = ""
                if "extract" in lower or "read" in lower:
                    try:
                        raw = page.inner_text("body")
                        lines = [l.strip() for l in raw.splitlines() if l.strip()]
                        return f"Opened {page.url} (Title: {page_title}) and extracted content:\n" + "\n".join(lines[:100])
                    except Exception as exc:
                        return f"Opened {page.url} (Title: {page_title}; Extraction note: {exc})"
                return f"Opened {page.url} | Title: {page_title}"

            # Known shortcut
            if target in SHORTCUTS:
                url = SHORTCUTS[target]
                ok, err = self._safe_goto(page, url)
                if not ok:
                    return f"[ERROR] Navigation to {url} failed: {err}"
                return f"Opened {page.url} | Title: {page.title()}"

            # Raw URL or domain
            if target:
                url = _normalize_url(target.split()[0])
                ok, err = self._safe_goto(page, url)
                if not ok:
                    return f"[ERROR] Navigation to {url} failed: {err}"
                return f"Opened {page.url} | Title: {page.title()}"

            return "[ERROR] Please specify a site. Example: open youtube"

        # ── SEARCH ────────────────────────────────
        if lower.startswith("search ") or lower.startswith("youtube search "):
            if lower.startswith("youtube search "):
                query = cmd[15:].strip()
                encoded = query.replace(" ", "+")
                self._safe_goto(page, f"https://www.youtube.com/results?search_query={encoded}")
                return f"YouTube search: {query}"

            query = cmd[7:].strip()
            if not query:
                return "[ERROR] Please provide a search query. Example: search Python tutorials"
            self._safe_goto(page, "https://www.google.co.in")
            try:
                page.wait_for_selector("textarea[name='q'], input[name='q']", timeout=5000)
                page.fill("textarea[name='q'], input[name='q']", query)
                page.keyboard.press("Enter")
                time.sleep(2)
            except Exception as e:
                return f"[ERROR] Could not perform search: {e}"
            return f"Searched Google for: {query}"

        # ── CLICK ─────────────────────────────────
        if lower.startswith("click "):
            text = cmd[6:].strip()
            if not text:
                return "[ERROR] Please specify what to click. Example: click Sign In"

            selectors = [
                f"text={text}",
                f"a:has-text('{text}')",
                f"button:has-text('{text}')",
                f"[aria-label='{text}']",
                f"[title='{text}']",
                f"[placeholder='{text}']",
                f"input[value='{text}']",
                f"[role='button']:has-text('{text}')",
                f"span:has-text('{text}')",
            ]

            for sel in selectors:
                try:
                    page.click(sel, timeout=3000)
                    time.sleep(1.2)
                    return f"Clicked '{text}'"
                except Exception:
                    continue

            return f"[ERROR] Could not find element '{text}' on page"

        # ── TYPE ──────────────────────────────────
        if lower.startswith("type "):
            text = cmd[5:].strip()
            if not text:
                return "[ERROR] Please provide text to type. Example: type Hello World"
            page.keyboard.type(text)
            return f"Typed: {text}"

        # ── FILL ──────────────────────────────────
        # Usage: fill #email-input john@example.com
        if lower.startswith("fill "):
            parts = cmd[5:].strip().split(" ", 1)
            if len(parts) < 2:
                return "[ERROR] Usage: fill [selector] [value]"
            selector, value = parts[0], parts[1]
            try:
                page.fill(selector, value)
                return f"Filled '{selector}' with '{value}'"
            except Exception as e:
                return f"[ERROR] Could not fill '{selector}': {e}"

        # ── SCROLL ────────────────────────────────
        if lower in ("scroll down", "scroll"):
            page.keyboard.press("PageDown")
            time.sleep(0.5)
            return "Scrolled down"

        if lower == "scroll up":
            page.keyboard.press("PageUp")
            time.sleep(0.5)
            return "Scrolled up"

        if lower in ("scroll to bottom", "scroll bottom"):
            page.keyboard.press("End")
            time.sleep(0.5)
            return "Scrolled to bottom"

        if lower in ("scroll to top", "scroll top"):
            page.keyboard.press("Home")
            time.sleep(0.5)
            return "Scrolled to top"

        # ── NAVIGATION ────────────────────────────
        if lower in ("go back", "back"):
            try:
                page.go_back(timeout=10000)
                time.sleep(1)
                return "Navigated back"
            except Exception as e:
                return f"[ERROR] Can't go back: {e}"

        if lower in ("go forward", "forward"):
            try:
                page.go_forward(timeout=10000)
                time.sleep(1)
                return "Navigated forward"
            except Exception as e:
                return f"[ERROR] Can't go forward: {e}"

        if lower in ("reload", "refresh"):
            try:
                page.reload(timeout=15000)
                time.sleep(1.5)
                return "Page reloaded"
            except Exception as e:
                return f"[ERROR] Reload failed: {e}"

        # ── TAB MANAGEMENT ────────────────────────
        if lower == "new tab":
            new_page = context.new_page()
            new_page.bring_to_front()
            self._page = new_page
            return f"Opened new tab (total: {len(context.pages)})"

        if lower == "close tab":
            try:
                page.close()
                self._page = context.pages[-1] if context.pages else context.new_page()
                self._page.bring_to_front()
                return f"Closed current tab (remaining: {len(context.pages)})"
            except Exception as e:
                return f"[ERROR] Could not close tab: {e}"

        if lower.startswith("switch tab "):
            try:
                idx = int(lower.split("switch tab ")[1].strip()) - 1
                pages = context.pages
                if 0 <= idx < len(pages):
                    pages[idx].bring_to_front()
                    self._page = pages[idx]
                    return f"Switched to tab {idx + 1} ({pages[idx].url})"
                return f"[ERROR] Tab {idx + 1} does not exist (only {len(pages)} tab(s) open)"
            except ValueError:
                return "[ERROR] Usage: switch tab 2"

        # ── WAIT ──────────────────────────────────
        if lower.startswith("wait "):
            try:
                secs = float(lower.split("wait ")[1].strip())
                secs = min(secs, 30)  # cap at 30s
                time.sleep(secs)
                return f"Waited {secs}s"
            except ValueError:
                return "[ERROR] Usage: wait 3  (seconds)"

        # ── SCREENSHOT ────────────────────────────
        if lower in ("screenshot", "take screenshot", "capture"):
            shots_dir = Path(__file__).resolve().parent.parent / "data" / "screenshots"
            path = str(shots_dir / f"screenshot_{int(time.time())}.png")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            try:
                page.screenshot(path=path)
                return f"Screenshot saved: {path}"
            except Exception as e:
                return f"[ERROR] Screenshot failed: {e}"

        # ── CURRENT URL & TITLE ───────────────────
        if lower in ("url", "current url", "where am i"):
            return f"Current URL: {page.url}"

        if lower in ("title", "page title", "get title"):
            try:
                return f"Page Title: {page.title()} | URL: {page.url}"
            except Exception as e:
                return f"[ERROR] Could not read page title: {e}"

        # ── EXTRACT / READ ────────────────────────
        if lower in ("extract", "read", "read page", "get text"):
            try:
                raw = page.inner_text("body")
                # Clean up: remove excessive blank lines, limit output
                lines = [l.strip() for l in raw.splitlines()]
                lines = [l for l in lines if l]          # drop blank
                lines = lines[:150]                       # cap at 150 lines
                return "\n".join(lines)
            except Exception as e:
                return f"[ERROR] Could not extract text: {e}"

        if lower.startswith("extract") or lower.startswith("read"):
            # Legacy: "extract" with something after it treated as above
            try:
                raw = page.inner_text("body")
                lines = [l.strip() for l in raw.splitlines() if l.strip()]
                return "\n".join(lines[:150])
            except Exception as e:
                return f"[ERROR] {e}"

        # ── PRESS KEY ─────────────────────────────
        if lower.startswith("press "):
            key = cmd[6:].strip()
            try:
                page.keyboard.press(key)
                return f"Pressed key: {key}"
            except Exception as e:
                return f"[ERROR] Could not press key '{key}': {e}"

        # ── UNKNOWN ───────────────────────────────
        return (
            f"[ERROR] Unknown command: '{cmd}'\n"
            "Available: open, search, youtube search, click, type, fill, "
            "scroll down/up/top/bottom, go back, go forward, reload, "
            "new tab, close tab, switch tab N, wait N, screenshot, "
            "url, read, press [key]"
        )


# ──────────────────────────────────────────────
# Module-level singleton
# ──────────────────────────────────────────────

_browser = _BrowserThread()


def run(command: str) -> str:
    _log(f"Command received: {command!r}")
    return _browser.execute(command)


def is_browser_running() -> bool:
    return _browser.is_running()


def unload_browser_if_idle(idle_seconds: float | None = None) -> bool:
    return _browser.unload_if_idle(idle_seconds=idle_seconds)


def get_browser_lifecycle_status() -> dict:
    return _browser.get_lifecycle_status()


def shutdown():
    """Call this on app exit to cleanly close the browser."""
    _browser.stop()


def _register_browser_lifecycle():
    try:
        from core.runtime.resource_lifecycle import (
            ComponentLifecycleHook,
            get_lifecycle_registry,
        )

        get_lifecycle_registry().register(
            ComponentLifecycleHook(
                name="browser_agent",
                estimated_ram_mb=BROWSER_ESTIMATED_RAM_MB,
                is_loaded_fn=_browser.is_running,
                active_ops_fn=lambda: _browser._active_ops,
                unload_fn=lambda force=False: (
                    (_browser.stop() or True) if force else _browser.unload_if_idle(0.0)
                ),
                shutdown_fn=shutdown,
                status_fn=_browser.get_lifecycle_status,
            )
        )
    except Exception:
        pass


_register_browser_lifecycle()
atexit.register(shutdown)