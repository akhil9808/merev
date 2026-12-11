"""
Nexora Self Evolution - Sandbox Manager
======================================
Creates isolated runtime copies safely.
"""

import os
import shutil
import time
from pathlib import Path


EXCLUDED_DIRS = {
    "venv",
    ".git",
    "__pycache__",
    "sandbox",
    "logs",
    "models",
    ".idea",
    ".vscode",
    "node_modules",
}

EXCLUDED_FILES = {
    ".pyc",
    ".pyo",
    ".log",
}


class SandboxManager:

    def __init__(self):
        self.base_path = Path("sandbox/temp_runtime")
        self.base_path.mkdir(parents=True, exist_ok=True)

    def _ignore_filter(self, directory, contents):
        ignored = []

        for item in contents:

            full_path = os.path.join(directory, item)

            # Ignore directories
            if os.path.isdir(full_path):
                if item.lower() in EXCLUDED_DIRS:
                    ignored.append(item)
                    continue

            # Ignore file extensions
            for ext in EXCLUDED_FILES:
                if item.lower().endswith(ext):
                    ignored.append(item)
                    break

        return ignored

    def create_runtime_copy(self, source_path: str) -> str:

        runtime_name = f"runtime_{int(time.time())}"

        runtime_path = self.base_path / runtime_name

        print(f"[SandboxManager] Creating sandbox: {runtime_path}")

        shutil.copytree(
            source_path,
            runtime_path,
            ignore=self._ignore_filter,
            dirs_exist_ok=True
        )

        print("[SandboxManager] Sandbox ready")

        return str(runtime_path)

    def cleanup_old_sandboxes(self, max_age_hours=24):

        now = time.time()

        for item in self.base_path.iterdir():

            if not item.is_dir():
                continue

            age_hours = (now - item.stat().st_mtime) / 3600

            if age_hours > max_age_hours:

                try:
                    shutil.rmtree(item)
                    print(f"[SandboxManager] Removed old sandbox: {item}")

                except Exception as e:
                    print(f"[SandboxManager] Cleanup failed: {e}")