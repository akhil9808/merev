"""
Nexora AI Operating System — Bounded Storage Monitor.

Tracks disk usage, project directory sizes, growth deltas across observations,
threshold alerts, and ranked cleanup recommendations.

Invariants:
- Bounded history: retains at most max_history_entries (default 100) to prevent self-induced growth.
- Clearly distinguishes estimated_recoverable_bytes from actual_recovered_bytes.
- Avoids expensive recursive hashing on periodic monitor ticks.
- Incremental observation tracking with persistent state in data/storage_monitor_history.jsonl.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any, Mapping, Sequence

from core.storage.storage_inventory import StorageInventory, StorageInventoryReport


@dataclass(frozen=True)
class StorageMonitorSnapshot:
    """Point-in-time snapshot of storage usage and growth telemetry."""
    timestamp: str
    disk_total_bytes: int
    disk_used_bytes: int
    disk_free_bytes: int
    disk_used_percent: float
    nexora_total_bytes: int
    aifiles_total_bytes: int
    delta_bytes_since_last: int
    growth_rate_percent: float
    warning_threshold_exceeded: bool
    critical_threshold_exceeded: bool
    largest_growth_contributors: tuple[dict[str, Any], ...]
    estimated_recoverable_bytes: int
    actual_recovered_bytes: int
    recommended_actions: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "disk_total_bytes": self.disk_total_bytes,
            "disk_used_bytes": self.disk_used_bytes,
            "disk_free_bytes": self.disk_free_bytes,
            "disk_used_percent": round(self.disk_used_percent, 2),
            "nexora_total_bytes": self.nexora_total_bytes,
            "aifiles_total_bytes": self.aifiles_total_bytes,
            "delta_bytes_since_last": self.delta_bytes_since_last,
            "growth_rate_percent": round(self.growth_rate_percent, 3),
            "warning_threshold_exceeded": self.warning_threshold_exceeded,
            "critical_threshold_exceeded": self.critical_threshold_exceeded,
            "largest_growth_contributors": list(self.largest_growth_contributors),
            "estimated_recoverable_bytes": self.estimated_recoverable_bytes,
            "actual_recovered_bytes": self.actual_recovered_bytes,
            "recommended_actions": list(self.recommended_actions),
        }


class StorageMonitor:
    """
    Bounded monitor observing disk consumption, growth deltas, and threshold alerts.
    """

    DEFAULT_WARNING_GROWTH_BYTES = 100 * 1024 * 1024   # 100 MB growth
    DEFAULT_CRITICAL_GROWTH_BYTES = 500 * 1024 * 1024  # 500 MB growth
    DEFAULT_CRITICAL_DISK_PERCENT = 90.0               # 90% disk full

    def __init__(
        self,
        workspace_root: str | Path | None = None,
        history_file: str | Path | None = None,
        max_history_entries: int = 100,
        warning_growth_bytes: int | None = None,
        critical_growth_bytes: int | None = None,
        critical_disk_percent: float | None = None,
    ) -> None:
        self.workspace_root = Path(workspace_root or os.getcwd()).resolve()
        self.history_file = Path(
            history_file or (self.workspace_root / "data" / "storage_monitor_history.jsonl")
        ).resolve()
        self.max_history_entries = max_history_entries
        self.warning_growth_bytes = warning_growth_bytes or self.DEFAULT_WARNING_GROWTH_BYTES
        self.critical_growth_bytes = critical_growth_bytes or self.DEFAULT_CRITICAL_GROWTH_BYTES
        self.critical_disk_percent = critical_disk_percent or self.DEFAULT_CRITICAL_DISK_PERCENT

        self.history_file.parent.mkdir(parents=True, exist_ok=True)

    def _get_dir_size_fast(self, path: Path) -> int:
        """Fast shallow/one-level recursive size calculation without hashing."""
        total = 0
        if not path.is_dir():
            return 0
        try:
            for entry in path.rglob("*"):
                if entry.is_file() and not entry.is_symlink():
                    try:
                        total += entry.stat().st_size
                    except (OSError, PermissionError):
                        pass
        except (OSError, PermissionError):
            pass
        return total

    def load_history(self) -> list[dict[str, Any]]:
        """Read existing bounded history from JSONL file, safely ignoring malformed lines."""
        if not self.history_file.is_file():
            return []
        entries = []
        try:
            for line in self.history_file.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line:
                    try:
                        entries.append(json.loads(line))
                    except (json.JSONDecodeError, ValueError):
                        continue
        except Exception:
            return []
        return entries

    def _save_history(self, entries: list[dict[str, Any]]) -> bool:
        """Atomically persist bounded history list. Gracefully handles unwritable disks."""
        bounded = entries[-self.max_history_entries:]
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                suffix=".tmp_hist",
                delete=False,
                dir=self.history_file.parent,
                encoding="utf-8",
            ) as tmp:
                for e in bounded:
                    tmp.write(json.dumps(e) + "\n")
                tmp_path = Path(tmp.name)

            os.replace(tmp_path, self.history_file)
            return True
        except (OSError, PermissionError):
            return False

    def record_observation(
        self,
        inventory_report: StorageInventoryReport | None = None,
        actual_recovered_bytes: int = 0,
    ) -> StorageMonitorSnapshot:
        """
        Record a storage observation, compute growth deltas, evaluate thresholds,
        and append to bounded history.
        """
        now = datetime.now(timezone.utc).isoformat()

        # Disk usage of drive containing workspace (fail-safe against measurement errors)
        try:
            usage = shutil.disk_usage(self.workspace_root)
            disk_total = usage.total
            disk_used = usage.used
            disk_free = usage.free
            disk_percent = (disk_used / disk_total * 100.0) if disk_total > 0 else 0.0
        except (OSError, ValueError):
            disk_total = 0
            disk_used = 0
            disk_free = 0
            disk_percent = 0.0

        # Project sizes
        aifiles_path = self.workspace_root / "aifiles"
        if inventory_report:
            nexora_size = inventory_report.total_size_bytes
            aifiles_size = sum(
                d.total_size_bytes for d in inventory_report.directory_summaries
                if "aifiles" in d.path.replace("\\", "/").lower()
            )
            estimated_recoverable = (
                inventory_report.total_duplicate_savings_bytes +
                sum(c.get("recoverable_bytes", 0) for c in inventory_report.cleanup_opportunities)
            )
        else:
            nexora_size = self._get_dir_size_fast(self.workspace_root)
            aifiles_size = self._get_dir_size_fast(aifiles_path)
            estimated_recoverable = 0

        # Compare with last observation
        history = self.load_history()
        delta_bytes = 0
        growth_rate = 0.0
        if history:
            last = history[-1]
            last_total = last.get("nexora_total_bytes", 0)
            delta_bytes = nexora_size - last_total
            if last_total > 0:
                growth_rate = (delta_bytes / last_total) * 100.0

        # Check thresholds
        warn_exceeded = (delta_bytes >= self.warning_growth_bytes) or (disk_percent >= 85.0)
        crit_exceeded = (delta_bytes >= self.critical_growth_bytes) or (disk_percent >= self.critical_disk_percent)

        # Largest growth contributors
        contributors: list[dict[str, Any]] = []
        if inventory_report:
            for d in inventory_report.largest_directories[:5]:
                contributors.append({
                    "path": d.path,
                    "size_bytes": d.total_size_bytes,
                    "category": d.category.value,
                })

        # Recommended actions
        actions: list[str] = []
        if estimated_recoverable > 50 * 1024 * 1024:
            actions.append(f"Execute dry-run review for estimated {estimated_recoverable // (1024*1024)}MB recoverable storage")
        if aifiles_size > 50 * 1024 * 1024:
            actions.append("Review stale AIFiles trace logs and vitest outputs")
        if not actions:
            actions.append("Storage footprint healthy; no immediate cleanup required")

        snapshot = StorageMonitorSnapshot(
            timestamp=now,
            disk_total_bytes=disk_total,
            disk_used_bytes=disk_used,
            disk_free_bytes=disk_free,
            disk_used_percent=disk_percent,
            nexora_total_bytes=nexora_size,
            aifiles_total_bytes=aifiles_size,
            delta_bytes_since_last=delta_bytes,
            growth_rate_percent=growth_rate,
            warning_threshold_exceeded=warn_exceeded,
            critical_threshold_exceeded=crit_exceeded,
            largest_growth_contributors=tuple(contributors),
            estimated_recoverable_bytes=estimated_recoverable,
            actual_recovered_bytes=actual_recovered_bytes,
            recommended_actions=tuple(actions),
        )

        history.append(snapshot.to_dict())
        self._save_history(history)
        return snapshot
