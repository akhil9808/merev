"""
MEREV Issue & Feedback Journal Service
Part of MEREV Private Beta 0.2

Provides:
- Persistent audit and tracking of system defects, execution failures, and user feedback
- Human-inspectable explanation: what happened, why it happened, and MEREV recommendations
- Resolution state machine for continuous operational learning
"""

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List, Optional
from dataclasses import dataclass, asdict, field

_DEFAULT_ISSUES_PATH = Path("data/issue_journal.json")


@dataclass
class IssueEntry:
    id: str
    timestamp: str
    component: str  # "Voice", "Model", "Task", "Memory", "Planning", "Hardware", "User"
    title: str
    what_happened: str
    why_it_happened: str
    recommendation: str
    severity: str = "WARNING"  # "INFO" | "WARNING" | "ERROR" | "CRITICAL"
    resolved: bool = False
    resolution_notes: Optional[str] = None
    resolved_at: Optional[str] = None
    user_feedback: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class IssueJournalService:
    def __init__(self, store_path: Path = _DEFAULT_ISSUES_PATH):
        self.store_path = store_path
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self.issues: list[IssueEntry] = []
        self._load()

    def _load(self):
        if not self.store_path.exists():
            # Seed with known hardware advisory issues for transparency
            self.issues = [
                IssueEntry(
                    id="ISSUE-HW-001",
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    component="Hardware",
                    title="NVIDIA RTX 3050 Laptop GPU in D3cold Lost State",
                    what_happened="NVML reports GPU is lost (error code 6). Dedicated GPU did not recover from ACPI deep sleep.",
                    why_it_happened="Hybrid Optimus power-saving mode puts dGPU on unpowered PCI bus in user-space sessions.",
                    recommendation="MEREV transparently falls back to AMD Ryzen 7 5800H CPU (~5.8 tok/s). To re-enable dGPU, reboot the host or restart the NVIDIA Display Driver.",
                    severity="WARNING",
                    resolved=False
                ),
                IssueEntry(
                    id="ISSUE-VOICE-001",
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    component="Voice",
                    title="Cold Whisper Model Initialization Latency",
                    what_happened="Initial offline CPU transcription of first audio utterance requires model weights load into RAM.",
                    why_it_happened="faster-whisper model loads on first use to conserve system RAM when idle.",
                    recommendation="Configured cpu_threads=8 and language='en' to reduce warm transcription to ~2.3 seconds. Browser Web Speech remains recommended for zero-latency interactive voice.",
                    severity="INFO",
                    resolved=True,
                    resolution_notes="Optimized threads and VAD filtering in LocalVoiceService."
                )
            ]
            self._save()
            return

        try:
            with open(self.store_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            valid_keys = {
                "id", "timestamp", "component", "title", "what_happened",
                "why_it_happened", "recommendation", "severity", "resolved",
                "resolution_notes", "resolved_at", "user_feedback", "metadata"
            }
            loaded = []
            for item in data:
                if isinstance(item, dict):
                    filtered = {k: v for k, v in item.items() if k in valid_keys}
                    loaded.append(IssueEntry(**filtered))
            self.issues = loaded
        except Exception:
            self.issues = []

    def _save(self):
        with open(self.store_path, "w", encoding="utf-8") as f:
            json.dump([item.to_dict() for item in self.issues], f, indent=2)

    def list_issues(self, component: Optional[str] = None, unresolved_only: bool = False) -> list[dict[str, Any]]:
        self._load()
        items = self.issues
        if component:
            items = [i for i in items if i.component.lower() == component.lower()]
        if unresolved_only:
            items = [i for i in items if not i.resolved]
        # Return newest first
        return [i.to_dict() for i in reversed(items)]

    def log_issue(
        self,
        component: str,
        title: str,
        what_happened: str,
        why_it_happened: str,
        recommendation: str,
        severity: str = "WARNING",
        metadata: Optional[dict[str, Any]] = None,
        user_feedback: Optional[str] = None
    ) -> dict[str, Any]:
        self._load()
        issue_id = f"ISSUE-{int(time.time()*1000)%1000000:06d}"
        entry = IssueEntry(
            id=issue_id,
            timestamp=datetime.now(timezone.utc).isoformat(),
            component=component,
            title=title,
            what_happened=what_happened,
            why_it_happened=why_it_happened,
            recommendation=recommendation,
            severity=severity,
            metadata=metadata or {},
            user_feedback=user_feedback
        )
        self.issues.append(entry)
        self._save()
        return entry.to_dict()

    def resolve_issue(self, issue_id: str, resolution_notes: str) -> Optional[dict[str, Any]]:
        self._load()
        for item in self.issues:
            if item.id == issue_id:
                item.resolved = True
                item.resolution_notes = resolution_notes
                item.resolved_at = datetime.now(timezone.utc).isoformat()
                self._save()
                return item.to_dict()
        return None

    def reopen_issue(self, issue_id: str) -> Optional[dict[str, Any]]:
        self._load()
        for item in self.issues:
            if item.id == issue_id:
                item.resolved = False
                item.resolved_at = None
                self._save()
                return item.to_dict()
        return None

    def add_user_feedback(self, title: str, feedback: str, rating: Optional[int] = None) -> dict[str, Any]:
        return self.log_issue(
            component="User",
            title=title,
            what_happened=feedback,
            why_it_happened="Explicit user feedback submitted through Control Center.",
            recommendation="Review feedback in continuous product engineering roadmap.",
            severity="INFO",
            metadata={"rating": rating} if rating else {},
            user_feedback=feedback
        )


_global_issue_journal: Optional[IssueJournalService] = None


def get_issue_journal() -> IssueJournalService:
    global _global_issue_journal
    if _global_issue_journal is None:
        _global_issue_journal = IssueJournalService()
    return _global_issue_journal
