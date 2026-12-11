from pathlib import Path

import pytest

from core.execution.action_journal import (
    ACTION_JOURNAL_VERSION,
    ActionJournal,
)


def test_journal_version():
    assert ACTION_JOURNAL_VERSION == "MARK-021-B1.1"


def test_append_and_read_history(tmp_path: Path):
    journal = ActionJournal(
        tmp_path / "journal.jsonl"
    )

    first = journal.append(
        "action:001",
        "created",
        {"tool_name": "file_tool"},
        timestamp=100.0,
    )

    second = journal.append(
        "action:001",
        "execution_started",
        {"attempt": 1},
        timestamp=101.0,
    )

    assert first.sequence == 1
    assert second.sequence == 2

    history = journal.history("action:001")

    assert len(history) == 2
    assert history[0].phase == "created"
    assert history[1].phase == "execution_started"


def test_sequence_is_monotonic_across_actions(tmp_path: Path):
    journal = ActionJournal(
        tmp_path / "journal.jsonl"
    )

    journal.append(
        "action:001",
        "created",
        timestamp=1.0,
    )

    journal.append(
        "action:002",
        "created",
        timestamp=2.0,
    )

    journal.append(
        "action:001",
        "execution_succeeded",
        timestamp=3.0,
    )

    entries = journal.history()

    assert [entry.sequence for entry in entries] == [1, 2, 3]


def test_latest_returns_latest_action_entry(tmp_path: Path):
    journal = ActionJournal(
        tmp_path / "journal.jsonl"
    )

    journal.append(
        "action:latest",
        "created",
        timestamp=1.0,
    )

    journal.append(
        "action:latest",
        "execution_succeeded",
        {"result": "ok"},
        timestamp=2.0,
    )

    latest = journal.latest("action:latest")

    assert latest is not None
    assert latest.phase == "execution_succeeded"
    assert latest.data["result"] == "ok"


def test_snapshot_reports_current_state(tmp_path: Path):
    journal = ActionJournal(
        tmp_path / "journal.jsonl"
    )

    journal.append(
        "action:snapshot",
        "created",
    )

    journal.append(
        "action:snapshot",
        "execution_succeeded",
        {"output": "done"},
    )

    snapshot = journal.snapshot(
        "action:snapshot"
    )

    assert snapshot["action_id"] == "action:snapshot"
    assert snapshot["status"] == "succeeded"
    assert snapshot["phase"] == "execution_succeeded"
    assert snapshot["entry_count"] == 2
    assert snapshot["data"]["output"] == "done"


def test_actions_returns_unique_ids(tmp_path: Path):
    journal = ActionJournal(
        tmp_path / "journal.jsonl"
    )

    journal.append("action:a", "created")
    journal.append("action:b", "created")
    journal.append("action:a", "execution_started")
    journal.append("action:c", "created")

    assert journal.actions() == [
        "action:a",
        "action:b",
        "action:c",
    ]


def test_invalid_phase_is_rejected(tmp_path: Path):
    journal = ActionJournal(
        tmp_path / "journal.jsonl"
    )

    with pytest.raises(ValueError):
        journal.append(
            "action:bad",
            "invented_phase",
        )


def test_empty_action_id_is_rejected(tmp_path: Path):
    journal = ActionJournal(
        tmp_path / "journal.jsonl"
    )

    with pytest.raises(ValueError):
        journal.append(
            "",
            "created",
        )


def test_journal_persists_across_instances(tmp_path: Path):
    path = tmp_path / "journal.jsonl"

    first = ActionJournal(path)

    first.append(
        "action:persist",
        "created",
        {"source": "test"},
    )

    second = ActionJournal(path)

    latest = second.latest("action:persist")

    assert latest is not None
    assert latest.action_id == "action:persist"
    assert latest.phase == "created"
    assert latest.data["source"] == "test"