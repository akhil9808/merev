"""
Nexora AI Operating System — Unified Storage Inventory.

Performs read-only storage analysis across Nexora and AIFiles.
Measures directory sizes, file counts and sizes by type, growth-prone state,
logs, temporary artifacts, backups, candidates, model assets, and duplicate content.

Invariants:
- Strictly read-only; never mutates, moves, or deletes files during inventory.
- Never follows symlinks outside approved roots.
- Does not scan or expose file contents unnecessarily (reads in bounded blocks for hashing).
- Accurately classifies reproducible vs. irreplaceable and recovery-critical data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import hashlib
import os
from pathlib import Path
from typing import Any, Mapping, Sequence


class StorageCategory(str, Enum):
    CORE_CODE = "core_code"
    TESTS = "tests"
    RUNTIME_STATE = "runtime_state"
    LOGS_AND_DIAGNOSTICS = "logs_and_diagnostics"
    TEMP_AND_CACHES = "temp_and_caches"
    CANDIDATES_AND_BACKUPS = "candidates_and_backups"
    REPORTS_AND_DOCS = "reports_and_docs"
    MODEL_ASSETS = "model_assets"
    AIFILES_APP = "aifiles_app"
    USER_DATA = "user_data"
    OTHER = "other"


class DataClassification(str, Enum):
    IRREPLACEABLE = "irreplaceable"
    REPRODUCIBLE = "reproducible"
    RECOVERY_CRITICAL = "recovery_critical"
    SAFE_TO_CLEAN = "safe_to_clean"
    ACTIVE = "active"
    STALE = "stale"


@dataclass(frozen=True)
class FileInfo:
    path: str
    size_bytes: int
    extension: str
    category: StorageCategory
    classification: DataClassification
    mtime: str
    is_symlink: bool = False
    sha256: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "size_bytes": self.size_bytes,
            "extension": self.extension,
            "category": self.category.value,
            "classification": self.classification.value,
            "mtime": self.mtime,
            "is_symlink": self.is_symlink,
            "sha256": self.sha256,
        }


@dataclass(frozen=True)
class DirectorySummary:
    path: str
    total_size_bytes: int
    file_count: int
    category: StorageCategory
    classification: DataClassification

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "total_size_bytes": self.total_size_bytes,
            "file_count": self.file_count,
            "category": self.category.value,
            "classification": self.classification.value,
        }


@dataclass(frozen=True)
class DuplicateGroup:
    size_bytes: int
    sha256: str
    file_count: int
    paths: tuple[str, ...]
    potential_savings_bytes: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "size_bytes": self.size_bytes,
            "sha256": self.sha256,
            "file_count": self.file_count,
            "paths": list(self.paths),
            "potential_savings_bytes": self.potential_savings_bytes,
        }


@dataclass(frozen=True)
class StorageInventoryReport:
    timestamp: str
    root_paths: tuple[str, ...]
    total_size_bytes: int
    total_files: int
    directory_summaries: tuple[DirectorySummary, ...]
    sizes_by_type: Mapping[str, int]
    counts_by_type: Mapping[str, int]
    sizes_by_category: Mapping[str, int]
    largest_files: tuple[FileInfo, ...]
    largest_directories: tuple[DirectorySummary, ...]
    duplicate_groups: tuple[DuplicateGroup, ...]
    total_duplicate_savings_bytes: int
    growth_prone_locations: tuple[dict[str, Any], ...]
    cleanup_opportunities: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "root_paths": list(self.root_paths),
            "total_size_bytes": self.total_size_bytes,
            "total_files": self.total_files,
            "directory_summaries": [d.to_dict() for d in self.directory_summaries],
            "sizes_by_type": dict(self.sizes_by_type),
            "counts_by_type": dict(self.counts_by_type),
            "sizes_by_category": dict(self.sizes_by_category),
            "largest_files": [f.to_dict() for f in self.largest_files],
            "largest_directories": [d.to_dict() for d in self.largest_directories],
            "duplicate_groups": [g.to_dict() for g in self.duplicate_groups],
            "total_duplicate_savings_bytes": self.total_duplicate_savings_bytes,
            "growth_prone_locations": list(self.growth_prone_locations),
            "cleanup_opportunities": list(self.cleanup_opportunities),
        }


class StorageInventory:
    """
    Unified read-only scanner providing comprehensive storage visibility
    across Nexora and AIFiles.
    """

    def __init__(
        self,
        roots: Sequence[str | Path] | None = None,
        max_depth: int = 8,
    ) -> None:
        if roots:
            self.roots = [Path(r).resolve() for r in roots]
        else:
            base_dir = Path(os.getcwd()).resolve()
            aifiles_dir = (base_dir / "aifiles").resolve()
            self.roots = [base_dir]
            if aifiles_dir.is_dir() and aifiles_dir not in self.roots:
                self.roots.append(aifiles_dir)

        self.max_depth = max_depth

    def _classify_path(self, path: Path) -> tuple[StorageCategory, DataClassification]:
        """Classify a file path by storage category and data value."""
        norm = path.as_posix().lower()
        ext = path.suffix.lower()

        # Recovery critical
        if ".bak" in norm or "r45h-provenance" in norm or "/.backups/" in norm:
            return StorageCategory.CANDIDATES_AND_BACKUPS, DataClassification.RECOVERY_CRITICAL

        # Irreplaceable core code & constitution
        if "/core/" in norm and ext in (".py", ".json", ".md"):
            return StorageCategory.CORE_CODE, DataClassification.IRREPLACEABLE
        if norm.endswith(".md") and any(k in norm for k in ("constitution", "gemini", "project_rules")):
            return StorageCategory.CORE_CODE, DataClassification.IRREPLACEABLE

        # Irreplaceable runtime memory / learning
        if "/data/" in norm:
            if any(k in norm for k in ("memory", "knowledge", "journal", "evolution", "learning")):
                return StorageCategory.RUNTIME_STATE, DataClassification.IRREPLACEABLE
            if "profiler" in norm or "metrics" in norm:
                return StorageCategory.RUNTIME_STATE, DataClassification.ACTIVE
            return StorageCategory.RUNTIME_STATE, DataClassification.ACTIVE

        # Tests
        if "/tests/" in norm or norm.endswith("_test.py") or norm.endswith(".test.ts"):
            return StorageCategory.TESTS, DataClassification.REPRODUCIBLE

        # AIFiles application
        if "/aifiles/" in norm:
            if any(k in norm for k in ("trace.txt", "vitest-output.txt", "audit", "coverage")):
                return StorageCategory.LOGS_AND_DIAGNOSTICS, DataClassification.STALE
            if "node_modules" in norm:
                return StorageCategory.AIFILES_APP, DataClassification.REPRODUCIBLE
            return StorageCategory.AIFILES_APP, DataClassification.ACTIVE

        # Logs & diagnostics
        if any(k in norm for k in ("/audit_output/", ".nexora_aifiles_", ".log", "diagnostic")):
            return StorageCategory.LOGS_AND_DIAGNOSTICS, DataClassification.STALE

        # Temp & caches
        if any(k in norm for k in ("__pycache__", ".pytest_cache", "/tmp_", "tmp_pytest", ".cache")):
            return StorageCategory.TEMP_AND_CACHES, DataClassification.SAFE_TO_CLEAN

        # Candidates
        if "/.candidates/" in norm:
            return StorageCategory.CANDIDATES_AND_BACKUPS, DataClassification.ACTIVE

        # Reports & docs
        if ext in (".md", ".txt", ".pdf") or "/docs/" in norm:
            return StorageCategory.REPORTS_AND_DOCS, DataClassification.ACTIVE

        # Models
        if ext in (".gguf", ".bin", ".onnx", ".safetensors"):
            return StorageCategory.MODEL_ASSETS, DataClassification.REPRODUCIBLE

        return StorageCategory.OTHER, DataClassification.ACTIVE

    def _compute_sha256_bounded(self, path: Path, max_bytes: int = 50 * 1024 * 1024) -> str | None:
        """Compute SHA-256 hash using 64KB chunks up to max_bytes."""
        try:
            if path.stat().st_size > max_bytes or path.stat().st_size == 0:
                return None
            hasher = hashlib.sha256()
            with path.open("rb") as f:
                while chunk := f.read(65536):
                    hasher.update(chunk)
            return hasher.hexdigest()
        except (OSError, PermissionError):
            return None

    def scan(
        self,
        include_hashes: bool = True,
        hash_min_size_bytes: int = 1024,
        hash_max_size_bytes: int = 50 * 1024 * 1024,
    ) -> StorageInventoryReport:
        """
        Execute read-only unified storage inventory.
        """
        now = datetime.now(timezone.utc).isoformat()
        total_size = 0
        total_files = 0

        files: list[FileInfo] = []
        dir_sizes: dict[str, int] = {}
        dir_counts: dict[str, int] = {}
        sizes_by_type: dict[str, int] = {}
        counts_by_type: dict[str, int] = {}
        sizes_by_category: dict[str, int] = {c.value: 0 for c in StorageCategory}

        # Size-bucketed hash candidates for duplicate detection
        size_to_paths: dict[int, list[Path]] = {}

        for root in self.roots:
            if not root.is_dir():
                continue

            for dirpath, dirnames, filenames in os.walk(root):
                current_dir = Path(dirpath).resolve()

                # Guard: Never follow symlinks outside approved roots
                if current_dir.is_symlink():
                    try:
                        resolved = current_dir.resolve(strict=True)
                        if not any(resolved == r or r in resolved.parents for r in self.roots):
                            dirnames.clear()
                            continue
                    except (OSError, RuntimeError):
                        dirnames.clear()
                        continue

                # Relative depth check
                try:
                    rel = current_dir.relative_to(root)
                    if len(rel.parts) > self.max_depth:
                        dirnames.clear()
                        continue
                except ValueError:
                    pass

                dir_key = str(current_dir)
                dir_sizes.setdefault(dir_key, 0)
                dir_counts.setdefault(dir_key, 0)

                for fname in filenames:
                    fpath = current_dir / fname

                    # Symlink file safety
                    is_link = fpath.is_symlink()
                    if is_link:
                        try:
                            resolved_f = fpath.resolve(strict=True)
                            if not any(resolved_f == r or r in resolved_f.parents for r in self.roots):
                                continue
                        except (OSError, RuntimeError):
                            continue

                    try:
                        st = fpath.stat()
                        size = st.st_size
                        mtime_iso = datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat()
                    except (OSError, PermissionError):
                        continue

                    total_size += size
                    total_files += 1

                    ext = fpath.suffix.lower() or "<no_ext>"
                    sizes_by_type[ext] = sizes_by_type.get(ext, 0) + size
                    counts_by_type[ext] = counts_by_type.get(ext, 0) + 1

                    category, classification = self._classify_path(fpath)
                    sizes_by_category[category.value] = sizes_by_category.get(category.value, 0) + size

                    dir_sizes[dir_key] += size
                    dir_counts[dir_key] += 1

                    # Candidate for duplicate checking
                    if include_hashes and hash_min_size_bytes <= size <= hash_max_size_bytes and not is_link:
                        size_to_paths.setdefault(size, []).append(fpath)

                    files.append(
                        FileInfo(
                            path=str(fpath),
                            size_bytes=size,
                            extension=ext,
                            category=category,
                            classification=classification,
                            mtime=mtime_iso,
                            is_symlink=is_link,
                            sha256=None,  # Computed selectively below
                        )
                    )

        # Duplicate detection (only compute hashes when >= 2 files share the exact same size)
        duplicate_groups: list[DuplicateGroup] = []
        total_dup_savings = 0

        if include_hashes:
            for size, candidate_paths in size_to_paths.items():
                if len(candidate_paths) < 2:
                    continue
                hash_to_matches: dict[str, list[str]] = {}
                for p in candidate_paths:
                    file_hash = self._compute_sha256_bounded(p, hash_max_size_bytes)
                    if file_hash:
                        hash_to_matches.setdefault(file_hash, []).append(str(p))

                for file_hash, matching_paths in hash_to_matches.items():
                    if len(matching_paths) >= 2:
                        count = len(matching_paths)
                        savings = size * (count - 1)
                        total_dup_savings += savings
                        duplicate_groups.append(
                            DuplicateGroup(
                                size_bytes=size,
                                sha256=file_hash,
                                file_count=count,
                                paths=tuple(matching_paths),
                                potential_savings_bytes=savings,
                            )
                        )

        duplicate_groups.sort(key=lambda g: g.potential_savings_bytes, reverse=True)

        # Directory summaries
        dir_summaries: list[DirectorySummary] = []
        for dpath, dsize in dir_sizes.items():
            dp = Path(dpath)
            cat, cls_type = self._classify_path(dp)
            dir_summaries.append(
                DirectorySummary(
                    path=dpath,
                    total_size_bytes=dsize,
                    file_count=dir_counts.get(dpath, 0),
                    category=cat,
                    classification=cls_type,
                )
            )

        dir_summaries.sort(key=lambda d: d.total_size_bytes, reverse=True)
        files.sort(key=lambda f: f.size_bytes, reverse=True)

        # Growth-prone runtime state detection
        growth_locations: list[dict[str, Any]] = []
        for d in dir_summaries:
            norm_d = d.path.replace("\\", "/").lower()
            if any(k in norm_d for k in ("/data", "/audit_output", "/.candidates", "trace.txt", "vitest-output")):
                growth_locations.append({
                    "path": d.path,
                    "size_bytes": d.total_size_bytes,
                    "file_count": d.file_count,
                    "category": d.category.value,
                })

        # Cleanup opportunities identification
        cleanup_ops: list[dict[str, Any]] = []
        for d in dir_summaries:
            if d.classification == DataClassification.SAFE_TO_CLEAN and d.total_size_bytes > 0:
                cleanup_ops.append({
                    "path": d.path,
                    "recoverable_bytes": d.total_size_bytes,
                    "type": "temp_cache_cleanup",
                    "safe": True,
                })
        for f in files[:20]:
            norm_f = f.path.replace("\\", "/").lower()
            if any(k in norm_f for k in ("trace.txt", "vitest-output.txt")) and f.size_bytes > 1_000_000:
                cleanup_ops.append({
                    "path": f.path,
                    "recoverable_bytes": f.size_bytes,
                    "type": "stale_test_log",
                    "safe": True,
                })

        return StorageInventoryReport(
            timestamp=now,
            root_paths=tuple(str(r) for r in self.roots),
            total_size_bytes=total_size,
            total_files=total_files,
            directory_summaries=tuple(dir_summaries),
            sizes_by_type=sizes_by_type,
            counts_by_type=counts_by_type,
            sizes_by_category=sizes_by_category,
            largest_files=tuple(files[:15]),
            largest_directories=tuple(dir_summaries[:15]),
            duplicate_groups=tuple(duplicate_groups[:20]),
            total_duplicate_savings_bytes=total_dup_savings,
            growth_prone_locations=tuple(growth_locations[:10]),
            cleanup_opportunities=tuple(cleanup_ops),
        )
