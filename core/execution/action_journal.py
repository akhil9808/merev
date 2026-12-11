"""
Nexora MARK-021-B1 — Canonical Action Journal.

Durable lifecycle journal for executable actions.

The ActionJournal records:
- action identity;
- lifecycle phase;
- timestamps;
- authorization/confirmation observations;
- execution result observations;
- reversibility and compensation metadata.

The journal is NOT:
- an execution engine;
- an authorization authority;
- a permission manager;
- a checkpoint manager;
- a rollback engine;
- a second tool registry.

It is an audit/recovery-oriented record owned by the execution domain.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from typing import Any, Mapping
import json
import time


ACTION_JOURNAL_VERSION = "MARK-021-B1.1"

VALID_PHASES = frozenset(
    {
        "created",
        "authorized",
        "confirmation_required",
        "confirmed",
        "execution_started",
        "execution_succeeded",
        "execution_failed",
        "verification_succeeded",
        "verification_failed",
        "compensation_started",
        "compensation_succeeded",
        "compensation_failed",
        "cancelled",
    }
)


@dataclass(frozen=True)
class ActionJournalEntry:
    """One immutable lifecycle observation."""

    sequence: int
    action_id: str
    phase: str
    timestamp: float
    data: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "journal_version": ACTION_JOURNAL_VERSION,
            "sequence": self.sequence,
            "action_id": self.action_id,
            "phase": self.phase,
            "timestamp": self.timestamp,
            "data": dict(self.data),
        }


class ActionJournal:
    """
    Append-only JSONL action journal.

    The journal has no authority over execution. It only records facts or
    observations supplied by the caller.
    """

    def __init__(
        self,
        path: str | Path = "data/action_journal/action_journal.jsonl",
    ) -> None:
        self.path = Path(path)
        self._lock = RLock()

        if self.path.parent:
            self.path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

    def append(
        self,
        action_id: str,
        phase: str,
        data: Mapping[str, Any] | None = None,
        *,
        timestamp: float | None = None,
    ) -> ActionJournalEntry:
        """Append one lifecycle observation."""

        action_id = str(action_id or "").strip()

        if not action_id:
            raise ValueError("action_id must be a non-empty string")

        phase = str(phase or "").strip()

        if phase not in VALID_PHASES:
            raise ValueError(
                f"Unsupported action journal phase: {phase}"
            )

        with self._lock:
            entries = self._read_entries_unlocked()

            next_sequence = (
                entries[-1].sequence + 1
                if entries
                else 1
            )

            entry = ActionJournalEntry(
                sequence=next_sequence,
                action_id=action_id,
                phase=phase,
                timestamp=(
                    float(timestamp)
                    if timestamp is not None
                    else time.time()
                ),
                data=dict(data or {}),
            )

            with self.path.open(
                "a",
                encoding="utf-8",
            ) as handle:
                handle.write(
                    json.dumps(
                        entry.as_dict(),
                        ensure_ascii=False,
                        sort_keys=True,
                    )
                    + "\n"
                )

            return entry

    def history(
        self,
        action_id: str | None = None,
    ) -> list[ActionJournalEntry]:
        """Return journal entries, optionally scoped to one action."""

        action_filter = (
            str(action_id).strip()
            if action_id is not None
            else None
        )

        with self._lock:
            entries = self._read_entries_unlocked()

        if action_filter is None:
            return entries

        return [
            entry
            for entry in entries
            if entry.action_id == action_filter
        ]

    def latest(
        self,
        action_id: str,
    ) -> ActionJournalEntry | None:
        """Return the latest entry for one action."""

        entries = self.history(action_id)

        return entries[-1] if entries else None

    def actions(self) -> list[str]:
        """Return unique action IDs in first-seen order."""

        result: list[str] = []
        seen: set[str] = set()

        for entry in self.history():
            if entry.action_id not in seen:
                seen.add(entry.action_id)
                result.append(entry.action_id)

        return result

    def snapshot(
        self,
        action_id: str,
    ) -> dict[str, Any]:
        """
        Return a compact lifecycle snapshot for one action.
        """

        history = self.history(action_id)

        if not history:
            return {
                "action_id": str(action_id),
                "status": "unknown",
                "phase": None,
                "sequence": None,
                "entry_count": 0,
            }

        latest = history[-1]

        return {
            "action_id": latest.action_id,
            "status": self._status_for_phase(
                latest.phase
            ),
            "phase": latest.phase,
            "sequence": latest.sequence,
            "entry_count": len(history),
            "timestamp": latest.timestamp,
            "data": dict(latest.data),
        }

    def clear_for_testing(self) -> None:
        """
        Remove the journal file.

        This exists only for isolated test environments and does not participate
        in runtime execution.
        """

        with self._lock:
            if self.path.exists():
                self.path.unlink()

    def _read_entries_unlocked(
        self,
    ) -> list[ActionJournalEntry]:
        if not self.path.exists():
            return []

        entries: list[ActionJournalEntry] = []

        with self.path.open(
            "r",
            encoding="utf-8",
        ) as handle:

            for line_number, raw_line in enumerate(
                handle,
                start=1,
            ):
                line = raw_line.strip()

                if not line:
                    continue

                try:
                    payload = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"Invalid action journal JSON at line {line_number}"
                    ) from exc

                entries.append(
                    ActionJournalEntry(
                        sequence=int(
                            payload["sequence"]
                        ),
                        action_id=str(
                            payload["action_id"]
                        ),
                        phase=str(
                            payload["phase"]
                        ),
                        timestamp=float(
                            payload["timestamp"]
                        ),
                        data=dict(
                            payload.get(
                                "data",
                                {},
                            )
                        ),
                    )
                )

        return entries

    @staticmethod
    def _status_for_phase(
        phase: str,
    ) -> str:
        if phase in {
            "execution_succeeded",
            "verification_succeeded",
            "compensation_succeeded",
        }:
            return "succeeded"

        if phase in {
            "execution_failed",
            "verification_failed",
            "compensation_failed",
        }:
            return "failed"

        if phase == "cancelled":
            return "cancelled"

        if phase in {
            "execution_started",
            "compensation_started",
            "confirmed",
            "authorized",
            "confirmation_required",
            "created",
        }:
            return "in_progress"

        return "unknown"