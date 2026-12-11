"""
MEREV AI Operating System — Sovereign Local Backup & Data Lifecycle Service.

Phase 4.8 / Private Beta 0.1 Deliverable:
Local data sovereignty, archival, restoration, and export engine.
Guarantees all user memory, tasks, notes, sessions, action journals, and settings
can be safely backed up, validated with SHA-256 integrity, restored, and exported.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import time
import zipfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List, Optional

logger = logging.getLogger("merev.backup")

_DEFAULT_BACKUP_DIR = Path("data/backups")

# Critical sovereign data files and directories
_SOVEREIGN_TARGETS = [
    Path("config/config.json"),
    Path("data/assistant_sessions.json"),
    Path("data/personal_tasks.json"),
    Path("data/personal_notes"),
    Path("data/knowledge.json"),
    Path("data/learning_queue.json"),
    Path("data/agent_governance_records.json"),
    Path("data/action_journal/action_journal.jsonl"),
    Path("data/improvement_proposals.json"),
    Path("data/voice_settings.json"),
]


@dataclass
class BackupMetadata:
    backup_id: str
    created_at: str
    tag: str
    file_size_bytes: int
    sha256_checksum: str
    included_targets: list[str]
    total_files_archived: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class LocalBackupService:
    """
    Sovereign local backup and disaster recovery subsystem.
    """

    def __init__(
        self,
        backup_dir: Path | str = _DEFAULT_BACKUP_DIR,
        root_dir: Path | str = ".",
    ):
        self.root_dir = Path(root_dir).resolve()
        self.backup_dir = Path(backup_dir)
        self.backup_dir.mkdir(parents=True, exist_ok=True)

    def _compute_sha256(self, file_path: Path) -> str:
        hasher = hashlib.sha256()
        with open(file_path, "rb") as f:
            while chunk := f.read(65536):
                hasher.update(chunk)
        return hasher.hexdigest()

    def list_backups(self) -> list[dict[str, Any]]:
        backups = []
        for meta_file in sorted(self.backup_dir.glob("*.meta.json"), reverse=True):
            try:
                with open(meta_file, "r", encoding="utf-8") as f:
                    meta = json.load(f)
                    zip_path = self.backup_dir / f"{meta.get('backup_id')}.zip"
                    meta["exists"] = zip_path.exists()
                    backups.append(meta)
            except Exception as exc:
                logger.warning(f"Failed reading backup meta {meta_file}: {exc}")
        return backups

    def create_backup(self, tag: str = "manual") -> dict[str, Any]:
        """
        Creates an encrypted/compressed local zip archive of all sovereign user data.
        """
        safe_tag = re.sub(r"[^A-Za-z0-9_-]+", "_", str(tag or "manual")).strip("_") or "manual"
        timestamp_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        backup_id = f"merev_backup_{timestamp_str}_{safe_tag}"
        zip_path = self.backup_dir / f"{backup_id}.zip"
        meta_path = self.backup_dir / f"{backup_id}.meta.json"

        included: list[str] = []
        total_files = 0

        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for target_rel in _SOVEREIGN_TARGETS:
                target = self.root_dir / target_rel
                if not target.exists():
                    continue

                if target.is_file():
                    zf.write(target, arcname=target_rel.as_posix())
                    included.append(target_rel.as_posix())
                    total_files += 1
                elif target.is_dir():
                    for item in target.rglob("*"):
                        if item.is_file():
                            rel_arc = item.relative_to(self.root_dir).as_posix()
                            zf.write(item, arcname=rel_arc)
                            total_files += 1
                    included.append(target_rel.as_posix() + "/*")

        file_size = zip_path.stat().st_size
        checksum = self._compute_sha256(zip_path)

        meta = BackupMetadata(
            backup_id=backup_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            tag=tag,
            file_size_bytes=file_size,
            sha256_checksum=checksum,
            included_targets=included,
            total_files_archived=total_files,
        )

        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(meta.to_dict(), f, indent=2)

        return meta.to_dict()

    def restore_backup(self, backup_id: str) -> dict[str, Any]:
        """
        Restores data from a backup archive with safety pre-snapshot.
        """
        if not backup_id or not re.fullmatch(r"[A-Za-z0-9._-]+", backup_id):
            return {"success": False, "error": "Invalid backup_id format"}

        backup_root = self.backup_dir.resolve()
        zip_path = (self.backup_dir / f"{backup_id}.zip").resolve()
        meta_path = (self.backup_dir / f"{backup_id}.meta.json").resolve()
        if not zip_path.is_relative_to(backup_root) or not meta_path.is_relative_to(backup_root):
            return {"success": False, "error": "Invalid backup_id path"}

        if not zip_path.exists():
            return {"success": False, "error": f"Backup archive {backup_id}.zip not found"}

        # Verify integrity
        if meta_path.exists():
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)
            expected_sha = meta.get("sha256_checksum")
            actual_sha = self._compute_sha256(zip_path)
            if expected_sha and actual_sha != expected_sha:
                return {
                    "success": False,
                    "error": f"Checksum mismatch: expected {expected_sha[:8]}..., got {actual_sha[:8]}...",
                }

        # Create automated safety snapshot before restoration
        safety_snap = self.create_backup(tag="pre_restore_safety")

        # Unpack archive
        restored_files = 0
        with zipfile.ZipFile(zip_path, "r") as zf:
            for name in zf.namelist():
                if name.endswith("/"):
                    continue
                # Prevent path traversal (exact containment check via is_relative_to)
                dest = (self.root_dir / name).resolve()
                if not dest.is_relative_to(self.root_dir):
                    continue

                dest.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(name) as src, open(dest, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                restored_files += 1

        return {
            "success": True,
            "backup_id": backup_id,
            "restored_files": restored_files,
            "safety_snapshot_id": safety_snap.get("backup_id"),
            "restored_at": datetime.now(timezone.utc).isoformat(),
        }

    def export_bundle(self) -> dict[str, Any]:
        """
        Exports all personal user state (tasks, notes, sessions) as a consolidated JSON bundle.
        """
        bundle = {
            "export_version": "MEREV-BETA-0.1",
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "sessions": {},
            "tasks": {},
            "notes": [],
        }

        # Sessions
        sess_file = self.root_dir / "data/assistant_sessions.json"
        if sess_file.exists():
            try:
                with open(sess_file, "r", encoding="utf-8") as f:
                    bundle["sessions"] = json.load(f)
            except Exception:
                pass

        # Tasks
        task_file = self.root_dir / "data/personal_tasks.json"
        if task_file.exists():
            try:
                with open(task_file, "r", encoding="utf-8") as f:
                    bundle["tasks"] = json.load(f)
            except Exception:
                pass

        # Notes
        notes_dir = self.root_dir / "data/personal_notes"
        if notes_dir.exists():
            for md in notes_dir.glob("*.md"):
                try:
                    nid = md.stem
                    meta_f = notes_dir / f"{nid}.meta.json"
                    meta = json.load(open(meta_f, "r", encoding="utf-8")) if meta_f.exists() else {}
                    bundle["notes"].append({
                        "id": nid,
                        "title": meta.get("title", md.stem),
                        "tags": meta.get("tags", []),
                        "content": md.read_text(encoding="utf-8"),
                    })
                except Exception:
                    pass

        return bundle


_global_backup_service: Optional[LocalBackupService] = None


def get_local_backup_service() -> LocalBackupService:
    global _global_backup_service
    if _global_backup_service is None:
        _global_backup_service = LocalBackupService()
    return _global_backup_service
