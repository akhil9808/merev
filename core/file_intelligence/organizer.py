"""
Nexora AI OS — FileIntelligence / Organizer
============================================
Deterministic file movement engine with full rollback support.

Core design principles (no hallucinated actions):
  1. COMPUTE path before touching any file — verify destination is valid
  2. BACKUP original location to FileOperationLog before any move
  3. REGISTER in RollbackRegistry before any move (enables "undo" commands)
  4. MOVE atomically (shutil.move with existence check at destination)
  5. LOG every operation with enough data for full rollback
  6. ROLLBACK restores from log — no guesswork needed
  7. DRY RUN mode computes paths without touching files

Patches applied:
  - _sanitize_path(): normalizes folder names, slashes, separators, unsafe chars
  - compute_destination() passes through _sanitize_path() before returning
  - No rollback logic changed. No public API changed.

CHANGES FROM ORIGINAL:
  - FileOrganizer.__init__() now accepts an optional rollback_registry parameter
    (RollbackRegistry instance). When provided, organize() calls
    registry.record_operation() immediately after FileOperationLog.record() —
    BEFORE any destructive file operation — so rollback data is always present
    even if the move itself fails.
  - memory_pipeline.mark_file_moved() is now wrapped in isolated_block so a
    ChromaDB or SQLite failure cannot corrupt the organizer's own success path
    or raise into AgentLoop. The organizer result is still SUCCESS even if the
    memory update fails — the record is left in STALE status for the next pipeline
    run to repair.
  - Recursive move guard: organize() checks whether the computed destination
    directory is the same as the source directory. If so, it returns SKIP to
    prevent a no-op move that would still register a rollback entry and
    increment counters.
  - All public method names preserved. No new required parameters.
"""

from config import get_data_dir
import json
import os
import re
import shutil
import time
from dataclasses import dataclass, field
from typing import Optional

from core.file_intelligence.classifier import ClassificationDecision, ClassificationAction
from core.file_intelligence.templates import TemplateRegistry, render_naming_structure
from core.file_runtime.failure_isolator import isolated_block
from core.memory.memory_pipeline import MemoryPipeline

OPERATION_LOG_PATH = os.path.join(
    str(get_data_dir()),
    "file_operation_log.json"
)
LOG_MAX_ENTRIES = 10_000


# ---------------------------------------------------------------------------
# OPERATION MODELS
# ---------------------------------------------------------------------------

@dataclass
class FileOperation:
    operation_id: str
    original_path: str
    destination_path: str
    template_id: str
    category: str
    confidence: float
    status: str = "pending"
    error: str = ""
    started_at: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%S"))
    completed_at: str = ""
    dry_run: bool = False

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class OrganizationResult:
    file_path: str
    success: bool
    operation_id: str = ""
    original_path: str = ""
    new_path: str = ""
    was_moved: bool = False
    dry_run: bool = False
    error: str = ""
    decision: Optional[ClassificationDecision] = None

    def to_dict(self) -> dict:
        return {
            "file_path": self.file_path,
            "success": self.success,
            "operation_id": self.operation_id,
            "original_path": self.original_path,
            "new_path": self.new_path,
            "was_moved": self.was_moved,
            "dry_run": self.dry_run,
            "error": self.error,
            "decision": (
                self.decision.to_dict()
                if self.decision else None
            ),
        }

    def __str__(self) -> str:
        status = "SUCCESS" if self.success else "FAILED"
        if self.dry_run:
            status = "DRY_RUN"
        return f"[{status}] {self.original_path} -> {self.new_path}"


# ---------------------------------------------------------------------------
# OPERATION LOG
# ---------------------------------------------------------------------------

class FileOperationLog:
    """
    Persistent audit log for all file operations.
    Enables full rollback: given an operation_id, restore the original state.
    """

    def __init__(self, path: str = OPERATION_LOG_PATH):
        self._path = path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self._log: list = self._load()

    def _load(self) -> list:
        if not os.path.exists(self._path):
            return []
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []

    def _save(self):
        try:
            if len(self._log) > LOG_MAX_ENTRIES:
                self._log = self._log[-LOG_MAX_ENTRIES:]
            with open(self._path, "w", encoding="utf-8") as f:
                json.dump(self._log, f, indent=2)
        except Exception as e:
            print(f"[FileOperationLog] Save failed: {e}")

    def record(self, op: FileOperation):
        self._log.append(op.to_dict())
        self._save()

    def update_status(self, operation_id: str, status: str, error: str = ""):
        for entry in reversed(self._log):
            if entry.get("operation_id") == operation_id:
                entry["status"] = status
                entry["error"] = error
                entry["completed_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
                self._save()
                return

    def get_by_id(self, operation_id: str) -> Optional[dict]:
        for entry in reversed(self._log):
            if entry.get("operation_id") == operation_id:
                return entry
        return None

    def get_by_path(self, original_path: str) -> list:
        norm = os.path.normpath(original_path)
        return [e for e in self._log
                if os.path.normpath(e.get("original_path", "")) == norm]

    def list_recent(self, n: int = 20) -> list:
        return self._log[-n:]

    def list_by_status(self, status: str) -> list:
        return [e for e in self._log if e.get("status") == status]

    def stats(self) -> dict:
        from collections import Counter
        counts = Counter(e.get("status") for e in self._log)
        return dict(counts)


# ---------------------------------------------------------------------------
# OPERATION ID GENERATOR
# ---------------------------------------------------------------------------

def _operation_id() -> str:
    """Generate a short unique operation identifier."""
    import hashlib
    ts = str(time.time())
    return hashlib.md5(ts.encode()).hexdigest()[:12]


# ---------------------------------------------------------------------------
# PATH SANITIZATION
# ---------------------------------------------------------------------------

# Folder name aliases to normalize — maps variant → canonical lowercase form
_FOLDER_ALIASES = {
    "document":  "documents",
    "docs":      "documents",
    "personal":  "documents",
    "download":  "downloads",
    "temp":      "downloads",
    "tmp":       "downloads",
    "desktop":   "downloads",   # Desktop is NOT a safe default — route to downloads
    "image":     "images",
    "pictures":  "images",
    "photo":     "images",
    "photos":    "images",
    "video":     "videos",
    "movie":     "videos",
    "movies":    "videos",
    "music":     "audio",
    "sounds":    "audio",
    "code":      "projects",
    "src":       "projects",
    "source":    "projects",
}

# Characters not safe in folder or file name segments
_UNSAFE_CHARS_RE = re.compile(r'[<>:"|?*\x00-\x1f]')

# Multiple separators (forward or backslash) collapsed to one
_MULTI_SEP_RE = re.compile(r'[/\\]{2,}')

# Trailing/leading whitespace on each path component
_COMPONENT_STRIP_RE = re.compile(r'^\s+|\s+$')


def _sanitize_segment(segment: str) -> str:
    """
    Sanitize a single path component (folder name or filename stem):
      - Strip leading/trailing whitespace
      - Replace unsafe characters with underscore
      - Collapse internal whitespace to single underscore
      - Lowercase
    """
    s = _COMPONENT_STRIP_RE.sub("", segment)
    s = _UNSAFE_CHARS_RE.sub("_", s)
    s = re.sub(r"\s+", "_", s)
    s = s.lower()
    # Collapse multiple underscores
    s = re.sub(r"_+", "_", s)
    s = s.strip("_")
    return s if s else "file"


def _sanitize_path(path: str) -> str:
    """
    Normalize a full absolute or relative destination path.

    Steps:
      1. Unify slash direction to os.sep (Windows compat)
      2. Collapse duplicate separators
      3. Split into components
      4. Sanitize each component individually (safe chars, case)
      5. Apply folder alias normalization on non-root components
      6. Preserve the drive/root prefix on Windows (C:\\)
      7. Rejoin with os.sep
      8. Normalize via os.path.normpath

    The filename (last component including extension) has its stem sanitized
    but its extension lowercased and preserved as-is.
    """
    if not path:
        return path

    # Unify direction
    path = path.replace("\\", "/")

    # Collapse duplicate separators (but preserve leading // on UNC paths)
    unc = path.startswith("//")
    path = _MULTI_SEP_RE.sub("/", path)
    if unc:
        path = "/" + path

    # Split
    parts = path.split("/")

    sanitized = []
    for i, part in enumerate(parts):
        if not part:
            # Empty component — preserve for root slash or UNC
            sanitized.append(part)
            continue

        # Windows drive letter: C: — preserve exactly
        if re.fullmatch(r"[A-Za-z]:", part):
            sanitized.append(part)
            continue

        # Last component = filename — split stem + ext, sanitize stem only
        if i == len(parts) - 1 and "." in part:
            stem, ext = os.path.splitext(part)
            stem_clean = _sanitize_segment(stem)
            ext_clean  = ext.lower()
            sanitized.append(f"{stem_clean}{ext_clean}")
            continue

        # Directory component
        clean = _sanitize_segment(part)
        # Apply alias normalization
        clean = _FOLDER_ALIASES.get(clean, clean)
        sanitized.append(clean)

    result = "/".join(sanitized)

    # Convert back to OS-native separators
    result = result.replace("/", os.sep)

    # Final normpath — collapses . / .. safely
    return os.path.normpath(result)


# ---------------------------------------------------------------------------
# PATH COMPUTATION
# ---------------------------------------------------------------------------

def compute_destination(
    decision: ClassificationDecision,
    registry: TemplateRegistry,
    original_path: str,
) -> str:
    """
    Compute the full absolute destination path for a file.

    Priority:
      1. If decision has a selected template: render template naming structure
      2. Else: use decision.suggested_path under home as fallback

    Passes result through _sanitize_path() before returning.
    Never raises — returns empty string on failure.
    """
    try:
        template = registry.get(decision.template_id) if decision.template_id else None
        ext = os.path.splitext(original_path)[1].lower()

        if template:
            now = time.localtime()
            placeholders = {
                "category":      decision.category or "other",
                "year":          str(now.tm_year),
                "month":         f"{now.tm_mon:02d}",
                "day":           f"{now.tm_mday:02d}",
                "file_title":    decision.suggested_filename or os.path.splitext(
                                     os.path.basename(original_path)
                                 )[0],
                "content_type":  decision.category or "file",
                "project_name":  "general",
                "authors":       "unknown",
                "date_received": time.strftime("%Y-%m-%d"),
                "topic":         decision.category or "general",
            }
            relative = render_naming_structure(template, placeholders, ext)
            raw_dest = os.path.join(template.base_path, relative)
            return _sanitize_path(raw_dest)

        # Fallback: suggested_path under home
        if decision.suggested_path:
            filename = decision.suggested_filename or os.path.basename(original_path)
            if not filename.lower().endswith(ext.lower()):
                filename += ext
            raw_dest = os.path.join(
                os.path.expanduser("~"),
                decision.suggested_path,
                filename,
            )
            return _sanitize_path(raw_dest)

        return ""

    except Exception as e:
        print(f"[Organizer] compute_destination error: {e}")
        return ""


# ---------------------------------------------------------------------------
# SAFE MOVE / COPY
# ---------------------------------------------------------------------------

def _safe_move(src: str, dst: str) -> tuple[bool, str]:
    """
    Move file from src to dst.
    - Creates destination directory tree if needed
    - Handles name collision by appending counter suffix
    - Returns (success, final_destination_path_or_error)
    """
    try:
        dst_dir = os.path.dirname(dst)
        os.makedirs(dst_dir, exist_ok=True)

        if os.path.exists(dst):
            base, ext = os.path.splitext(dst)
            counter = 1
            while os.path.exists(dst):
                dst = f"{base}_{counter}{ext}"
                counter += 1

        shutil.move(src, dst)
        return True, dst
    except PermissionError as e:
        return False, f"Permission denied: {e}"
    except Exception as e:
        return False, str(e)


def _safe_copy(src: str, dst: str) -> tuple[bool, str]:
    """Copy variant — does not remove source."""
    try:
        dst_dir = os.path.dirname(dst)
        os.makedirs(dst_dir, exist_ok=True)
        if os.path.exists(dst):
            base, ext = os.path.splitext(dst)
            counter = 1
            while os.path.exists(dst):
                dst = f"{base}_{counter}{ext}"
                counter += 1
        shutil.copy2(src, dst)
        return True, dst
    except Exception as e:
        return False, str(e)


# ---------------------------------------------------------------------------
# MAIN ORGANIZER
# ---------------------------------------------------------------------------

class FileOrganizer:
    """
    Executes file organization decisions produced by FileClassifier.

    Safety contract:
      - Always logs before touching files
      - Always registers in RollbackRegistry before touching files
      - Never moves files below confidence threshold
      - Always preserves rollback data
      - Dry-run mode available for preview without changes
      - No hallucinated operations: destination is computed deterministically
      - All paths normalized through _sanitize_path()
      - Memory pipeline failures are isolated — never corrupt organizer state
    """

    def __init__(
        self,
        template_registry: Optional[TemplateRegistry] = None,
        use_copy_instead_of_move: bool = False,
        rollback_registry=None,
    ):
        self._registry = template_registry or TemplateRegistry()
        self._log = FileOperationLog()
        self._use_copy = use_copy_instead_of_move
        self._memory_pipeline = MemoryPipeline()
        # Optional RollbackRegistry — injected by the runtime orchestrator.
        # When present, record_operation() is called before every destructive
        # move so that "undo" commands work from the moment the operation starts.
        self._rollback_registry = rollback_registry

    # ------------------------------------------------------------------
    # PUBLIC: ORGANIZE
    # ------------------------------------------------------------------

    def organize(
        self,
        decision: ClassificationDecision,
        dry_run: bool = False,
    ) -> OrganizationResult:
        """
        Execute a single organization decision.
        dry_run=True computes the path but does NOT touch the file.
        """
        if decision.action != ClassificationAction.AUTO_ORGANIZE:
            return OrganizationResult(
                file_path=decision.file_path,
                success=False,
                error=f"Decision action is '{decision.action}' — not AUTO_ORGANIZE",
            )

        original = decision.file_path

        if not os.path.exists(original):
            return OrganizationResult(
                file_path=original,
                success=False,
                error="Source file does not exist",
            )

        destination = compute_destination(decision, self._registry, original)
        if not destination:
            return OrganizationResult(
                file_path=original,
                success=False,
                error="Could not compute destination path — missing template or suggested_path",
            )

        # Recursive move guard: if source and destination resolve to the same
        # directory, skip — this would be a no-op that still consumes rollback
        # entries and increments counters.
        src_dir = os.path.normpath(os.path.dirname(original))
        dst_dir = os.path.normpath(os.path.dirname(destination))
        if src_dir == dst_dir and os.path.basename(original) == os.path.basename(destination):
            print(f"[FileOrganizer] SKIP (already at destination): {os.path.basename(original)}")
            return OrganizationResult(
                file_path=original,
                success=True,
                original_path=original,
                new_path=destination,
                was_moved=False,
                dry_run=dry_run,
                decision=decision,
                error="",
            )

        op_id = _operation_id()
        op = FileOperation(
            operation_id=op_id,
            original_path=original,
            destination_path=destination,
            template_id=decision.template_id,
            category=decision.category,
            confidence=decision.confidence,
            dry_run=dry_run,
        )

        if dry_run:
            op.status = "dry_run"
            self._log.record(op)
            print(f"[FileOrganizer] DRY RUN: {os.path.basename(original)} → {destination}")
            return OrganizationResult(
                file_path=original,
                success=True,
                operation_id=op_id,
                original_path=original,
                new_path=destination,
                was_moved=False,
                dry_run=True,
                decision=decision,
            )

        # ── Pre-move: log operation so rollback data exists before any
        #    destructive action, even if the move subsequently fails.
        self._log.record(op)

        # ── Pre-move: register in RollbackRegistry so AgentLoop can
        #    answer "undo" commands without knowing the operation_id.
        if self._rollback_registry is not None:
            with isolated_block("RollbackRegistry.record_operation"):
                self._rollback_registry.record_operation(
                    operation_id=op_id,
                    src_path=original,
                    dst_path=destination,
                    category=decision.category,
                    title=decision.suggested_filename or os.path.basename(original),
                )

        if self._use_copy:
            success, result_path = _safe_copy(original, destination)
        else:
            success, result_path = _safe_move(original, destination)

        if success:
            self._log.update_status(op_id, "success")

            # Memory pipeline update is isolated: a ChromaDB or SQLite failure
            # must not change the organizer's success result or raise into
            # AgentLoop. The record is left in STALE status for the next
            # pipeline run to repair automatically.
            with isolated_block("MemoryPipeline.mark_file_moved"):
                self._memory_pipeline.mark_file_moved(
                    old_path=original,
                    new_path=result_path,
                )

            print(f"[FileOrganizer] ✓ {os.path.basename(original)} → {result_path}")
            return OrganizationResult(
                file_path=original,
                success=True,
                operation_id=op_id,
                original_path=original,
                new_path=result_path,
                was_moved=not self._use_copy,
                decision=decision,
            )
        else:
            self._log.update_status(op_id, "failed", result_path)
            print(f"[FileOrganizer] ✗ {os.path.basename(original)}: {result_path}")
            return OrganizationResult(
                file_path=original,
                success=False,
                operation_id=op_id,
                error=result_path,
                decision=decision,
            )

    def organize_batch(
        self,
        decisions: list[ClassificationDecision],
        dry_run: bool = False,
    ) -> list[OrganizationResult]:
        """
        Organize a batch of files. Auto-organize decisions only.
        Returns results in same order as input.
        """
        results = []
        for decision in decisions:
            if decision.action == ClassificationAction.AUTO_ORGANIZE:
                result = self.organize(decision, dry_run=dry_run)
            else:
                result = OrganizationResult(
                    file_path=decision.file_path,
                    success=False,
                    error=f"Skipped: action is {decision.action}",
                )
            results.append(result)
        return results

    # ------------------------------------------------------------------
    # ROLLBACK  — unchanged
    # ------------------------------------------------------------------

    def rollback(self, operation_id: str) -> tuple[bool, str]:
        """
        Restore a file to its original location using the operation log.
        Returns (success, message).
        """
        entry = self._log.get_by_id(operation_id)
        if not entry:
            return False, f"No operation found with id: {operation_id}"

        if entry.get("status") == "rolled_back":
            return False, "Operation already rolled back"

        if entry.get("dry_run"):
            return False, "Dry-run operations cannot be rolled back"

        original = entry["original_path"]
        current  = entry.get("destination_path")

        if not os.path.exists(current):
            return False, f"File not found at recorded destination: {current}"

        original_dir = os.path.dirname(original)
        os.makedirs(original_dir, exist_ok=True)

        success, result = _safe_move(current, original)
        if success:
            self._log.update_status(operation_id, "rolled_back")
            print(f"[FileOrganizer] Rolled back {operation_id}: {os.path.basename(original)}")
            return True, f"Restored to: {original}"
        else:
            return False, f"Rollback failed: {result}"

    def rollback_last(self) -> tuple[bool, str]:
        """Rollback the most recent successful operation."""
        recent = [e for e in reversed(self._log.list_recent(50))
                  if e.get("status") == "success"]
        if not recent:
            return False, "No successful operations to roll back"
        return self.rollback(recent[0]["operation_id"])

    # ------------------------------------------------------------------
    # STATS / REPORTING
    # ------------------------------------------------------------------

    def stats(self) -> dict:
        return self._log.stats()

    def recent_operations(self, n: int = 10) -> list:
        return self._log.list_recent(n)

    def operation_summary(self, n: int = 10) -> str:
        ops = self._log.list_recent(n)
        if not ops:
            return "No operations recorded."
        lines = [f"Recent file operations ({len(ops)}):"]
        for op in reversed(ops):
            icon = "✓" if op.get("status") == "success" else "✗"
            src  = os.path.basename(op.get("original_path", "?"))
            dst  = op.get("destination_path", "?")
            lines.append(f"  {icon} [{op.get('status')}] {src} → {dst}")
        return "\n".join(lines)
