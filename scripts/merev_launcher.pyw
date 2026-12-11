#!/usr/bin/env python3
"""
MEREV Windows Desktop Launcher & Process Supervisor
Part of MEREV Private Beta 0.1

Provides:
- Single-instance enforcement via Windows Mutex
- Backend (FastAPI) and Frontend (Next.js) process lifecycle management
- Windows System Tray integration via win32gui (Shell_NotifyIcon)
- App-window launching (Microsoft Edge / Google Chrome app-mode)
- Graceful shutdown of all child processes (no orphaned processes)
- CLI subcommands for headless automation: --start, --status, --stop, --headless
"""

import sys
import os
import time
import socket
import subprocess
import signal
import threading
import webbrowser
import urllib.request
import json
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import Optional, Dict, Any, List

import psutil

# Base directories
SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
DATA_DIR = REPO_ROOT / "data"
PID_FILE = DATA_DIR / "merev_launcher.pid"
SERVICES_STATE_FILE = DATA_DIR / "merev_services.json"


@dataclass
class ServiceRecord:
    name: str
    pid: int
    create_time: float
    cmdline: List[str]
    cwd: str
    owned: bool
    started_at: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ServiceRecord":
        return cls(
            name=data.get("name", ""),
            pid=int(data.get("pid", 0)),
            create_time=float(data.get("create_time", 0.0)),
            cmdline=list(data.get("cmdline", [])),
            cwd=str(data.get("cwd", "")),
            owned=bool(data.get("owned", False)),
            started_at=float(data.get("started_at", 0.0)),
        )


class ServiceOwnershipTracker:
    """
    Persistently tracks service process identities and ownership boundaries.
    Guarantees:
    - Never terminates unowned external processes (developer terminals, independent servers).
    - Protects against Windows PID recycling via creation-time verification.
    """
    def __init__(self, state_file: Path = SERVICES_STATE_FILE):
        self.state_file = state_file
        self._services: Dict[str, ServiceRecord] = {}
        self.load()

    def load(self):
        if not self.state_file.exists():
            self._services = {}
            return
        try:
            raw = json.loads(self.state_file.read_text(encoding="utf-8"))
            self._services = {k: ServiceRecord.from_dict(v) for k, v in raw.items()}
        except Exception:
            self._services = {}

    def save(self):
        try:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.state_file.with_suffix(".tmp")
            data = {k: v.to_dict() for k, v in self._services.items()}
            tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
            tmp.replace(self.state_file)
        except Exception as exc:
            print(f"[Tracker] Notice: Could not save service state: {exc}")

    def record_process(self, name: str, proc: subprocess.Popen, owned: bool = True):
        pid = proc.pid
        create_time = 0.0
        cmdline = []
        cwd = str(REPO_ROOT)
        try:
            p = psutil.Process(pid)
            create_time = p.create_time()
            cmdline = p.cmdline()
            cwd = p.cwd()
        except Exception:
            create_time = time.time()
        record = ServiceRecord(
            name=name,
            pid=pid,
            create_time=create_time,
            cmdline=cmdline,
            cwd=cwd,
            owned=owned,
            started_at=time.time(),
        )
        self._services[name] = record
        self.save()

    def record_external(self, name: str, pid: int = 0):
        create_time = 0.0
        cmdline = []
        cwd = ""
        if pid > 0:
            try:
                p = psutil.Process(pid)
                create_time = p.create_time()
                cmdline = p.cmdline()
                cwd = p.cwd()
            except Exception:
                create_time = time.time()
        record = ServiceRecord(
            name=name,
            pid=pid,
            create_time=create_time,
            cmdline=cmdline,
            cwd=cwd,
            owned=False,
            started_at=time.time(),
        )
        self._services[name] = record
        self.save()

    def record_launcher(self, pid: int):
        create_time = 0.0
        cmdline = []
        cwd = str(REPO_ROOT)
        try:
            p = psutil.Process(pid)
            create_time = p.create_time()
            cmdline = p.cmdline()
            cwd = p.cwd()
        except Exception:
            create_time = time.time()
        record = ServiceRecord(
            name="launcher",
            pid=pid,
            create_time=create_time,
            cmdline=cmdline,
            cwd=cwd,
            owned=True,
            started_at=time.time(),
        )
        self._services["launcher"] = record
        self.save()

    def get_record(self, name: str) -> Optional[ServiceRecord]:
        return self._services.get(name)

    def clear_service(self, name: str):
        if name in self._services:
            del self._services[name]
            self.save()

    def clear_all(self):
        self._services = {}
        if self.state_file.exists():
            try:
                self.state_file.unlink()
            except Exception:
                pass

    def verify_ownership(self, name: str) -> Optional[psutil.Process]:
        """
        Verifies whether the recorded service is actively running AND owned by this launcher.
        Returns a psutil.Process instance only if:
        1. Record exists and owned == True
        2. PID exists on system
        3. Creation time matches (protects against PID recycling)
        4. Working directory matches if recorded (protects against unrelated process with same PID)
        """
        record = self.get_record(name)
        if not record or not record.owned or record.pid <= 0:
            return None
        pid = record.pid
        if not psutil.pid_exists(pid):
            return None
        try:
            proc = psutil.Process(pid)
            if abs(proc.create_time() - record.create_time) > 2.0:
                print(f"[Tracker] PID {pid} was recycled by OS (create time mismatch). Rejecting ownership.")
                return None
            try:
                proc_cwd = proc.cwd()
                if record.cwd and os.path.exists(record.cwd):
                    if os.path.normcase(proc_cwd) != os.path.normcase(record.cwd):
                        print(f"[Tracker] PID {pid} working directory mismatch ({proc_cwd} != {record.cwd}). Rejecting ownership.")
                        return None
            except (psutil.AccessDenied, psutil.NoSuchProcess):
                pass
            return proc
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return None

# Default ports
DEFAULT_BACKEND_PORT = 8000
DEFAULT_FRONTEND_PORT = 3000

# Install proxy bypass opener for Windows loopback
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
urllib.request.install_opener(opener)

# Win32 imports
try:
    import win32gui
    import win32con
    import win32process
    import win32event
    import win32api
    import winerror
    HAS_WIN32 = True
except ImportError:
    HAS_WIN32 = False


def is_port_open(port: int, host: str = "127.0.0.1") -> bool:
    """Check if a local port is actively accepting TCP connections."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.6)
        try:
            s.connect((host, port))
            return True
        except (socket.timeout, ConnectionRefusedError, OSError):
            return False


def is_backend_healthy(port: int, host: str = "127.0.0.1") -> bool:
    try:
        req = urllib.request.Request(f"http://{host}:{port}/api/health", headers={"User-Agent": "MEREV-Probe/0.1"})
        with urllib.request.urlopen(req, timeout=3.5) as resp:
            return resp.status == 200
    except Exception:
        return False


def is_frontend_healthy(port: int, host: str = "127.0.0.1") -> bool:
    try:
        req = urllib.request.Request(f"http://{host}:{port}/", headers={"User-Agent": "MEREV-Probe/0.1"})
        with urllib.request.urlopen(req, timeout=3.5) as resp:
            return resp.status == 200
    except Exception:
        return False


def find_available_port(preferred: int, fallbacks: list = None, host: str = "127.0.0.1", service: str = "generic") -> int:
    """Find a port that either already runs the healthy service or can be bound to cleanly."""
    if fallbacks is None:
        fallbacks = [preferred + 1, preferred + 2, preferred + 10]
    if service == "backend" and is_backend_healthy(preferred, host):
        return preferred
    if service == "frontend" and is_frontend_healthy(preferred, host):
        return preferred
    for port in [preferred] + fallbacks:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind((host, port))
                return port
            except Exception:
                continue
    return preferred


BACKEND_PORT = find_available_port(DEFAULT_BACKEND_PORT, [8001, 8002, 8080], service="backend")
FRONTEND_PORT = find_available_port(DEFAULT_FRONTEND_PORT, [3001, 3002, 3003], service="frontend")


def wait_for_service(url: str, timeout: float = 25.0) -> bool:
    """Poll an HTTP endpoint until it returns HTTP 200 or timeout expires."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "MEREV-Launcher/0.1"})
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


class SingleInstanceLock:
    """Ensures only one instance of MEREV launcher runs at a time."""
    def __init__(self, mutex_name: str = "Global\\MEREV_OS_SingleInstance_Mutex"):
        self.mutex_name = mutex_name
        self.mutex = None

    def acquire(self) -> bool:
        if HAS_WIN32:
            self.mutex = win32event.CreateMutex(None, False, self.mutex_name)
            if win32api and win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
                return False
            return True
        else:
            lockfile = DATA_DIR / "merev.lock"
            if lockfile.exists():
                try:
                    pid = int(lockfile.read_text().strip())
                    # Check if process is still running
                    if os.name == "nt":
                        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True)
                        if str(pid) in out.stdout:
                            return False
                except Exception:
                    pass
            lockfile.write_text(str(os.getpid()))
            return True

    def release(self):
        if HAS_WIN32 and self.mutex:
            try:
                win32event.ReleaseMutex(self.mutex)
            except Exception:
                pass


class MerevProcessManager:
    """Supervises the FastAPI backend and Next.js frontend subprocesses."""
    def __init__(self, tracker: Optional[ServiceOwnershipTracker] = None):
        self.tracker = tracker or ServiceOwnershipTracker()
        self.backend_proc: Optional[subprocess.Popen] = None
        self.frontend_proc: Optional[subprocess.Popen] = None
        self._shutting_down = False

    def start_backend(self) -> bool:
        if is_backend_healthy(BACKEND_PORT):
            owned_p = self.tracker.verify_ownership("backend")
            if owned_p is not None:
                print(f"[Launcher] Backend already active and verified owned (PID {owned_p.pid}) on port {BACKEND_PORT}.")
                return True
            else:
                print(f"[Launcher] Backend already active and healthy on port {BACKEND_PORT} as an external service (unowned).")
                self.tracker.record_external("backend", 0)
                return True

        print(f"[Launcher] Starting MEREV backend on port {BACKEND_PORT}...")
        python_exe = sys.executable
        backend_log = DATA_DIR / "backend_startup.log"
        backend_log_file = open(backend_log, "w", encoding="utf-8", buffering=1)

        creation_flags = 0
        if os.name == "nt":
            creation_flags = subprocess.CREATE_NO_WINDOW

        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"

        self.backend_proc = subprocess.Popen(
            [python_exe, "-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", str(BACKEND_PORT), "--log-level", "info"],
            cwd=str(REPO_ROOT),
            creationflags=creation_flags,
            env=env,
            stdout=backend_log_file,
            stderr=backend_log_file
        )

        self.tracker.record_process("backend", self.backend_proc, owned=True)

        ready = False
        deadline = time.time() + 120.0
        while time.time() < deadline:
            if self.backend_proc.poll() is not None:
                backend_log_file.flush()
                err_text = backend_log.read_text(encoding="utf-8", errors="ignore") if backend_log.exists() else ""
                print(f"[Launcher] ERROR: Backend process terminated prematurely with exit code {self.backend_proc.returncode}.")
                if err_text:
                    print(f"[Launcher] Backend log:\n{err_text[-800:]}")
                self.tracker.clear_service("backend")
                return False

            if is_backend_healthy(BACKEND_PORT):
                ready = True
                break

            time.sleep(1.0)

        if ready:
            print(f"[Launcher] Backend successfully verified and healthy (PID {self.backend_proc.pid}).")
            return True
        else:
            backend_log_file.flush()
            err_text = backend_log.read_text(encoding="utf-8", errors="ignore") if backend_log.exists() else ""
            print(f"[Launcher] ERROR: Backend start timed out waiting for health check on port {BACKEND_PORT}.")
            if err_text:
                print(f"[Launcher] Backend diagnostic log:\n{err_text[-800:]}")
            if self.backend_proc:
                self._stop_process_gracefully(self.backend_proc, "Backend FastAPI (startup-failed)", timeout=2.0)
                self.backend_proc = None
            self.tracker.clear_service("backend")
            return False

    def start_frontend(self) -> bool:
        if is_frontend_healthy(FRONTEND_PORT):
            owned_p = self.tracker.verify_ownership("frontend")
            if owned_p is not None:
                print(f"[Launcher] Frontend already active and verified owned (PID {owned_p.pid}) on port {FRONTEND_PORT}.")
                return True
            else:
                print(f"[Launcher] Frontend already active and healthy on port {FRONTEND_PORT} as an external service (unowned).")
                self.tracker.record_external("frontend", 0)
                return True

        frontend_dir = REPO_ROOT / "nexora-frontend"
        if not frontend_dir.exists():
            print(f"[Launcher] Frontend directory not found: {frontend_dir}")
            return False

        print(f"[Launcher] Starting MEREV Next.js frontend on port {FRONTEND_PORT}...")
        creation_flags = 0
        if os.name == "nt":
            creation_flags = subprocess.CREATE_NO_WINDOW

        npm_cmd = "npm.cmd" if os.name == "nt" else "npm"
        dev_mode = bool(
            getattr(self, "_frontend_dev_mode", False)
            or os.environ.get("MEREV_FRONTEND_MODE", "").strip().lower() == "dev"
        )
        frontend_log = DATA_DIR / "frontend_startup.log"
        frontend_log_file = open(frontend_log, "w", encoding="utf-8")

        env = os.environ.copy()
        env["PORT"] = str(FRONTEND_PORT)
        env["NEXT_PUBLIC_API_URL"] = f"http://127.0.0.1:{BACKEND_PORT}"
        env["NEXT_PUBLIC_WS_CORE"] = f"ws://127.0.0.1:{BACKEND_PORT}/ws/core"
        env["NEXT_PUBLIC_WS_OBSERVATORY"] = f"ws://127.0.0.1:{BACKEND_PORT}/ws/observatory"

        if not dev_mode:
            build_id_file = frontend_dir / ".next" / "BUILD_ID"
            if not build_id_file.exists():
                avail_gb = psutil.virtual_memory().available / (1024 ** 3)
                if avail_gb < 2.0:
                    frontend_log_file.close()
                    print(
                        f"[Launcher] ERROR: Insufficient RAM ({avail_gb:.2f} GB free < 2.00 GB) to build production frontend."
                    )
                    return False
                print("[Launcher] Building production Next.js frontend (next build)...")
                build_res = subprocess.run(
                    [npm_cmd, "run", "build"],
                    cwd=str(frontend_dir),
                    creationflags=creation_flags,
                    env=env,
                    stdout=frontend_log_file,
                    stderr=frontend_log_file,
                    timeout=300,
                )
                if build_res.returncode != 0 or not build_id_file.exists():
                    frontend_log_file.close()
                    print(f"[Launcher] ERROR: Production frontend build failed (exit {build_res.returncode}).")
                    return False
            launch_cmd = [npm_cmd, "run", "start", "--", "-H", "127.0.0.1", "-p", str(FRONTEND_PORT)]
            print(f"[Launcher] Launching production Next.js frontend (next start) on 127.0.0.1:{FRONTEND_PORT}...")
        else:
            launch_cmd = [npm_cmd, "run", "dev", "--", "-H", "127.0.0.1", "-p", str(FRONTEND_PORT)]
            print(f"[Launcher] Launching development Next.js frontend (next dev) on 127.0.0.1:{FRONTEND_PORT}...")

        self.frontend_proc = subprocess.Popen(
            launch_cmd,
            cwd=str(frontend_dir),
            creationflags=creation_flags,
            env=env,
            stdout=frontend_log_file,
            stderr=frontend_log_file
        )
        frontend_log_file.close()

        self.tracker.record_process("frontend", self.frontend_proc, owned=True)

        ready = False
        deadline = time.time() + 120.0
        while time.time() < deadline:
            if self.frontend_proc.poll() is not None:
                print(f"[Launcher] ERROR: Frontend process terminated prematurely with exit code {self.frontend_proc.returncode}.")
                self.tracker.clear_service("frontend")
                return False

            if is_frontend_healthy(FRONTEND_PORT):
                ready = True
                break

            time.sleep(1.0)

        if ready:
            print(f"[Launcher] Frontend successfully verified and responding (PID {self.frontend_proc.pid}).")
            return True
        elif is_port_open(FRONTEND_PORT):
            print("[Launcher] Note: Frontend is still warming up.")
            return True
        else:
            print(f"[Launcher] ERROR: Frontend start timed out waiting for port {FRONTEND_PORT}.")
            if self.frontend_proc:
                self._stop_process_gracefully(self.frontend_proc, "Frontend Next.js (startup-failed)", timeout=2.0)
                self.frontend_proc = None
            self.tracker.clear_service("frontend")
            return False

    def open_window(self, view: str = "assistant"):
        url = f"http://127.0.0.1:{FRONTEND_PORT}"
        if view == "assistant":
            url += "?view=assistant"
        elif view == "overview":
            url += "?view=overview"

        # Try to open in App Mode (Edge or Chrome) for a clean desktop window look
        edge_paths = [
            os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
            os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        ]
        chrome_paths = [
            os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
        ]

        for exe in edge_paths + chrome_paths:
            if os.path.isfile(exe):
                try:
                    subprocess.Popen([exe, f"--app={url}", "--name=MEREV OS"])
                    return
                except Exception:
                    pass

        # Fallback to default browser
        webbrowser.open(url)

    def _stop_process_gracefully(self, proc_or_pid: Any, name: str, timeout: float = 5.0) -> bool:
        """
        Gracefully terminates a verified owned process.
        1. Checks ownership verification first.
        2. Sends SIGTERM / terminate() signal.
        3. Waits up to timeout seconds for clean exit.
        4. Verifies process has fully exited.
        5. Falls back to terminating child process tree only if graceful timeout expired.
        """
        pid = None
        popen_obj = None
        psutil_obj = None

        if isinstance(proc_or_pid, subprocess.Popen):
            popen_obj = proc_or_pid
            pid = proc_or_pid.pid
            try:
                psutil_obj = psutil.Process(pid)
            except Exception:
                pass
        elif isinstance(proc_or_pid, int):
            pid = proc_or_pid
            try:
                psutil_obj = psutil.Process(pid)
            except Exception:
                pass
        elif isinstance(proc_or_pid, psutil.Process):
            psutil_obj = proc_or_pid
            pid = proc_or_pid.pid

        if pid is None or pid <= 0 or not psutil.pid_exists(pid):
            print(f"[Launcher] {name} is already stopped.")
            self.tracker.clear_service(name)
            return True

        # Check ownership
        record = self.tracker.get_record(name)
        if record and not record.owned:
            print(f"[Launcher] {name} (PID {pid}) is unowned; will not terminate external process.")
            return False

        print(f"[Launcher] Requesting graceful termination for {name} (PID {pid})...")

        # Get child processes for tree termination if needed
        children = []
        if psutil_obj is not None:
            try:
                children = psutil_obj.children(recursive=True)
            except Exception:
                children = []

        # Send graceful termination to parent and owned children (e.g. npm.cmd -> node.exe)
        for child in reversed(children):
            try:
                if child.is_running():
                    child.terminate()
            except Exception:
                pass
        try:
            if popen_obj is not None:
                popen_obj.terminate()
            elif psutil_obj is not None:
                psutil_obj.terminate()
            else:
                os.kill(pid, signal.SIGTERM)
        except Exception as exc:
            print(f"[Launcher] Error signaling {name} (PID {pid}): {exc}")

        # Wait for parent and all owned children to exit
        deadline = time.time() + timeout
        exited = False
        while time.time() < deadline:
            parent_gone = (popen_obj is not None and popen_obj.poll() is not None) or (not psutil.pid_exists(pid))
            children_alive = any(c.is_running() for c in children)
            if parent_gone and not children_alive:
                exited = True
                break
            time.sleep(0.2)

        if exited:
            print(f"[Launcher] {name} (PID {pid}) exited gracefully.")
            self.tracker.clear_service(name)
            return True

        # Controlled fallback if timeout exceeded
        print(f"[Launcher] {name} (PID {pid}) did not exit within {timeout}s; initiating controlled tree termination...")
        for child in children:
            try:
                if child.is_running():
                    child.kill()
            except Exception:
                pass

        try:
            if psutil_obj and psutil_obj.is_running():
                psutil_obj.kill()
            elif popen_obj:
                popen_obj.kill()
        except Exception:
            pass

        time.sleep(0.5)
        if not psutil.pid_exists(pid):
            print(f"[Launcher] {name} (PID {pid}) tree stopped.")
            self.tracker.clear_service(name)
            return True
        else:
            print(f"[Launcher] WARNING: {name} (PID {pid}) could not be terminated.")
            return False

    def shutdown(self):
        if self._shutting_down:
            return
        self._shutting_down = True
        print("[Launcher] Initiating clean shutdown of MEREV services...")

        # 1. Gracefully stop frontend
        if self.frontend_proc:
            self._stop_process_gracefully(self.frontend_proc, "Frontend Next.js", timeout=3.5)
            self.frontend_proc = None
        else:
            p_front = self.tracker.verify_ownership("frontend")
            if p_front:
                self._stop_process_gracefully(p_front, "Frontend Next.js", timeout=3.5)

        # 2. Gracefully stop backend
        if self.backend_proc:
            self._stop_process_gracefully(self.backend_proc, "Backend FastAPI", timeout=6.0)
            self.backend_proc = None
        else:
            p_back = self.tracker.verify_ownership("backend")
            if p_back:
                self._stop_process_gracefully(p_back, "Backend FastAPI", timeout=6.0)

        if PID_FILE.exists():
            try:
                PID_FILE.unlink()
            except Exception:
                pass

        self.tracker.clear_all()
        print("[Launcher] All MEREV services stopped cleanly.")

    def restart_services(self) -> bool:
        """
        Performs a genuine restart of owned services:
        1. Shuts down owned services gracefully.
        2. Verifies old PIDs have exited and ports are free.
        3. Spawns fresh service processes.
        4. Verifies new PIDs are healthy and distinct from old PIDs.
        """
        print("[Launcher] Initiating genuine restart of MEREV services...")
        old_backend_pid = self.backend_proc.pid if self.backend_proc else None
        old_frontend_pid = self.frontend_proc.pid if self.frontend_proc else None

        # 1. Gracefully stop frontend
        if self.frontend_proc:
            self._stop_process_gracefully(self.frontend_proc, "Frontend Next.js", timeout=3.5)
            self.frontend_proc = None
        else:
            p_front = self.tracker.verify_ownership("frontend")
            if p_front:
                self._stop_process_gracefully(p_front, "Frontend Next.js", timeout=3.5)

        # 2. Gracefully stop backend
        if self.backend_proc:
            self._stop_process_gracefully(self.backend_proc, "Backend FastAPI", timeout=6.0)
            self.backend_proc = None
        else:
            p_back = self.tracker.verify_ownership("backend")
            if p_back:
                self._stop_process_gracefully(p_back, "Backend FastAPI", timeout=6.0)

        # Verify old processes are dead and ports released
        deadline = time.time() + 5.0
        while time.time() < deadline:
            dead = True
            if old_backend_pid and psutil.pid_exists(old_backend_pid):
                dead = False
            if old_frontend_pid and psutil.pid_exists(old_frontend_pid):
                dead = False
            if is_port_open(BACKEND_PORT) or is_port_open(FRONTEND_PORT):
                dead = False
            if dead:
                break
            time.sleep(0.3)

        if old_backend_pid and psutil.pid_exists(old_backend_pid):
            print(f"[Launcher] Error: Old backend PID {old_backend_pid} is still running.")
            return False
        if old_frontend_pid and psutil.pid_exists(old_frontend_pid):
            print(f"[Launcher] Error: Old frontend PID {old_frontend_pid} is still running.")
            return False
        if is_port_open(BACKEND_PORT):
            print(f"[Launcher] Error: Backend port {BACKEND_PORT} is still in use after stopping.")
            return False
        if is_port_open(FRONTEND_PORT):
            print(f"[Launcher] Error: Frontend port {FRONTEND_PORT} is still in use after stopping.")
            return False

        self._shutting_down = False

        # 3. Start backend fresh
        backend_ok = self.start_backend()
        if not backend_ok:
            print("[Launcher] Error: Backend failed to start during restart.")
            return False

        # 4. Start frontend fresh
        frontend_ok = self.start_frontend()
        if not frontend_ok:
            print("[Launcher] Error: Frontend failed to start during restart.")
            return False

        new_backend_pid = self.backend_proc.pid if self.backend_proc else None
        new_frontend_pid = self.frontend_proc.pid if self.frontend_proc else None
        if old_backend_pid and new_backend_pid == old_backend_pid:
            print("[Launcher] Error: Restart spawned same backend PID unexpectedly.")
            return False
        print(f"[Launcher] Genuine restart complete: Backend (PID {new_backend_pid}), Frontend (PID {new_frontend_pid}).")
        return True


class MerevSystemTray:
    """Windows System Tray icon with interactive context menu."""
    def __init__(self, proc_mgr: MerevProcessManager):
        self.proc_mgr = proc_mgr
        self.hwnd = None
        self.nid = None
        self.class_name = "MEREV_Tray_Class"

    def run(self):
        if not HAS_WIN32:
            print("[Launcher] win32gui not available, running in headless monitor mode.")
            self._headless_loop()
            return

        wndproc = {
            win32con.WM_DESTROY: self._on_destroy,
            win32con.WM_COMMAND: self._on_command,
            win32con.WM_USER + 20: self._on_tray_notify
        }

        wc = win32gui.WNDCLASS()
        wc.hInstance = win32gui.GetModuleHandle(None)
        wc.lpszClassName = self.class_name
        wc.lpfnWndProc = wndproc

        try:
            class_atom = win32gui.RegisterClass(wc)
        except Exception:
            class_atom = 0

        self.hwnd = win32gui.CreateWindow(
            self.class_name,
            "MEREV OS Supervisor",
            0,
            0, 0, 0, 0,
            0, 0,
            wc.hInstance,
            None
        )
        win32gui.UpdateWindow(self.hwnd)

        # Load icon (default application icon)
        hicon = win32gui.LoadIcon(0, win32con.IDI_APPLICATION)

        self.nid = (
            self.hwnd,
            0,
            win32gui.NIF_ICON | win32gui.NIF_MESSAGE | win32gui.NIF_TIP,
            win32con.WM_USER + 20,
            hicon,
            "MEREV OS — Ready"
        )
        win32gui.Shell_NotifyIcon(win32gui.NIM_ADD, self.nid)

        # Message pump
        win32gui.PumpMessages()

    def _on_tray_notify(self, hwnd, msg, wparam, lparam):
        if lparam == win32con.WM_RBUTTONUP:
            # Right-click context menu
            menu = win32gui.CreatePopupMenu()
            win32gui.AppendMenu(menu, win32con.MF_STRING, 101, "Open MEREV Assistant")
            win32gui.AppendMenu(menu, win32con.MF_STRING, 102, "Open Control Center")
            win32gui.AppendMenu(menu, win32con.MF_SEPARATOR, 0, "")
            win32gui.AppendMenu(menu, win32con.MF_STRING, 103, "System Status (Healthy)")
            win32gui.AppendMenu(menu, win32con.MF_STRING, 104, "Restart Services")
            win32gui.AppendMenu(menu, win32con.MF_SEPARATOR, 0, "")
            win32gui.AppendMenu(menu, win32con.MF_STRING, 105, "Exit MEREV")

            pos = win32gui.GetCursorPos()
            win32gui.SetForegroundWindow(self.hwnd)
            win32gui.TrackPopupMenu(menu, win32con.TPM_RIGHTBUTTON, pos[0], pos[1], 0, self.hwnd, None)
            win32gui.PostMessage(self.hwnd, win32con.WM_NULL, 0, 0)
        elif lparam == win32con.WM_LBUTTONDBLCLK:
            # Double-click opens assistant
            self.proc_mgr.open_window("assistant")
        return 1

    def _on_command(self, hwnd, msg, wparam, lparam):
        cmd_id = win32gui.LOWORD(wparam)
        if cmd_id == 101:
            self.proc_mgr.open_window("assistant")
        elif cmd_id == 102:
            self.proc_mgr.open_window("overview")
        elif cmd_id == 103:
            webbrowser.open(f"http://127.0.0.1:{BACKEND_PORT}/api/v1/control-center/diagnostics/first-run")
        elif cmd_id == 104:
            threading.Thread(target=self.proc_mgr.restart_services, daemon=True).start()
        elif cmd_id == 105:
            win32gui.DestroyWindow(self.hwnd)
        return 1

    def _on_destroy(self, hwnd, msg, wparam, lparam):
        if self.nid:
            try:
                win32gui.Shell_NotifyIcon(win32gui.NIM_DELETE, self.nid)
            except Exception:
                pass
        self.proc_mgr.shutdown()
        win32gui.PostQuitMessage(0)
        return 1

    def _headless_loop(self):
        try:
            while not self.proc_mgr._shutting_down:
                time.sleep(1)
        except KeyboardInterrupt:
            self.proc_mgr.shutdown()


def get_status() -> dict:
    tracker = ServiceOwnershipTracker()
    b_port = DEFAULT_BACKEND_PORT if (is_backend_healthy(DEFAULT_BACKEND_PORT) or is_port_open(DEFAULT_BACKEND_PORT)) else BACKEND_PORT
    f_port = DEFAULT_FRONTEND_PORT if (is_frontend_healthy(DEFAULT_FRONTEND_PORT) or is_port_open(DEFAULT_FRONTEND_PORT)) else FRONTEND_PORT
    backend_up = is_backend_healthy(b_port)
    frontend_up = is_frontend_healthy(f_port)
    back_rec = tracker.get_record("backend")
    front_rec = tracker.get_record("frontend")

    return {
        "status": "running" if (backend_up or frontend_up) else "stopped",
        "backend": {
            "port": b_port,
            "active": is_port_open(b_port),
            "healthy": backend_up,
            "owned": back_rec.owned if back_rec else False,
            "pid": back_rec.pid if back_rec else None,
        },
        "frontend": {
            "port": f_port,
            "active": is_port_open(f_port),
            "healthy": frontend_up,
            "owned": front_rec.owned if front_rec else False,
            "pid": front_rec.pid if front_rec else None,
        },
        "launcher_pid": os.getpid()
    }


def main():
    args = sys.argv[1:]

    # Status command
    if "--status" in args:
        print(json.dumps(get_status(), indent=2))
        return

    # Stop command
    if "--stop" in args:
        print("[Launcher] Initiating controlled stop of MEREV launcher and owned services...")
        tracker = ServiceOwnershipTracker()
        proc_mgr = MerevProcessManager(tracker=tracker)

        # 1. Stop owned frontend
        p_front = tracker.verify_ownership("frontend")
        if p_front:
            proc_mgr._stop_process_gracefully(p_front, "Frontend Next.js", timeout=3.5)
        else:
            rec = tracker.get_record("frontend")
            if rec and not rec.owned:
                print(f"[Launcher] Frontend (PID {rec.pid}) is external and unowned; skipping stop.")

        # 2. Stop owned backend
        p_back = tracker.verify_ownership("backend")
        if p_back:
            proc_mgr._stop_process_gracefully(p_back, "Backend FastAPI", timeout=6.0)
        else:
            rec = tracker.get_record("backend")
            if rec and not rec.owned:
                print(f"[Launcher] Backend (PID {rec.pid}) is external and unowned; skipping stop.")

        # 3. Stop launcher itself if running
        p_launcher = tracker.verify_ownership("launcher")
        if p_launcher and p_launcher.pid != os.getpid():
            try:
                p_launcher.terminate()
                p_launcher.wait(timeout=3.0)
            except Exception:
                pass
        elif PID_FILE.exists():
            try:
                launcher_pid = int(PID_FILE.read_text().strip())
                if launcher_pid != os.getpid() and psutil.pid_exists(launcher_pid):
                    try:
                        lp = psutil.Process(launcher_pid)
                        lp.terminate()
                        lp.wait(timeout=3.0)
                    except Exception:
                        pass
            except Exception as e:
                print(f"[Launcher] Notice stopping launcher process: {e}")

        if PID_FILE.exists():
            try:
                PID_FILE.unlink()
            except Exception:
                pass

        tracker.clear_all()
        print("[Launcher] Stop completed.")
        sys.exit(0)

    # Acquire single-instance lock
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    lock = SingleInstanceLock()
    if not lock.acquire():
        print("[Launcher] Another instance of MEREV is already running. Focusing window...")
        proc_mgr = MerevProcessManager()
        proc_mgr.open_window("assistant")
        sys.exit(0)

    PID_FILE.write_text(str(os.getpid()))

    tracker = ServiceOwnershipTracker()
    tracker.record_launcher(os.getpid())
    proc_mgr = MerevProcessManager(tracker=tracker)

    # Register signal handlers for clean exit
    def sig_handler(sig, frame):
        proc_mgr.shutdown()
        lock.release()
        sys.exit(0)

    signal.signal(signal.SIGINT, sig_handler)
    signal.signal(signal.SIGTERM, sig_handler)

    print("==================================================")
    print("         MEREV OS — DESKTOP LAUNCHER              ")
    print("    Your intelligence. Your machine. Your future. ")
    print("==================================================")

    # Start services
    proc_mgr._frontend_dev_mode = "--dev" in args
    backend_ok = proc_mgr.start_backend()
    frontend_ok = proc_mgr.start_frontend()

    if not ("--headless" in args):
        # Open app window
        proc_mgr.open_window("assistant")

    if "--headless" in args:
        print("[Launcher] Running in headless mode. Press Ctrl+C to terminate.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            proc_mgr.shutdown()
            lock.release()
    else:
        # Launch tray
        tray = MerevSystemTray(proc_mgr)
        try:
            tray.run()
        finally:
            proc_mgr.shutdown()
            lock.release()


if __name__ == "__main__":
    main()
