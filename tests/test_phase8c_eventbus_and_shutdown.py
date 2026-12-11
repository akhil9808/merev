"""Phase 8C tests: EventBus worker lifecycle, honest shutdown timeout, repeated startup/shutdown, and memory persistence."""

from __future__ import annotations

import sys
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from core.events.schemas import Event, EventType
from core.kernel.events.event_bus import EventBus
from core.memory_hub import MemoryHub


def test_eventbus_drains_preserves_order_and_terminates_workers(tmp_path):
    bus = EventBus(event_log_path=tmp_path / "events.jsonl")
    received = []

    class OrderedListener:
        def __call__(self, event: Event) -> None:
            received.append(event.payload["seq"])

    assert bus.active_worker_count() == 0
    bus.subscribe("task.*", OrderedListener())
    assert bus.active_worker_count() == 1

    tid = uuid4()
    try:
        for seq in (1, 2, 3):
            bus.publish(
                Event(
                    event_id=uuid4(),
                    event_type=EventType.TASK_STARTED,
                    timestamp=time.time(),
                    task_id=tid,
                    session_id=uuid4(),
                    producer="test",
                    payload={"seq": seq},
                    metadata={},
                    correlation_id=uuid4(),
                    causation_id=uuid4(),
                )
            )

        assert bus.shutdown(timeout=2.0) is True
        assert bus.active_worker_count() == 0
        assert received == [1, 2, 3]
    finally:
        bus.shutdown(timeout=1.0)


def test_eventbus_shutdown_returns_false_honestly_on_blocked_worker(tmp_path):
    bus = EventBus(event_log_path=tmp_path / "events_block.jsonl")
    started = threading.Event()
    release = threading.Event()

    class BlockingListener:
        def __call__(self, event: Event) -> None:
            started.set()
            release.wait(timeout=3.0)

    bus.subscribe("task.*", BlockingListener())
    bus.publish(
        Event(
            event_id=uuid4(),
            event_type=EventType.TASK_STARTED,
            timestamp=time.time(),
            task_id=uuid4(),
            session_id=uuid4(),
            producer="test",
            payload={"seq": 1},
            metadata={},
            correlation_id=uuid4(),
            causation_id=uuid4(),
        )
    )
    assert started.wait(timeout=2.0)

    # Worker is blocked -> shutdown must honestly return False
    try:
        assert bus.shutdown(timeout=0.05) is False
        assert bus.active_worker_count() == 1
    finally:
        release.set()

    # After worker unblocks, shutdown succeeds cleanly
    assert bus.shutdown(timeout=2.0) is True
    assert bus.active_worker_count() == 0


def test_repeated_app_startup_shutdown_no_thread_leaks_and_memory_intact(monkeypatch, tmp_path):
    monkeypatch.setenv("MEREV_DISABLE_STARTUP_RECOVERY", "1")
    monkeypatch.setenv("MEREV_MEMORY_BUDGET_GB", "4.0")

    import server.main as main_mod
    from server.bridge_instance import kernel

    offline_ollama = SimpleNamespace(
        backend_id="ollama",
        endpoint="http://127.0.0.1:11434",
        reachable=False,
        installed_models=[],
    )

    with patch("core.local_intelligence.local_model_discovery.LocalModelDiscovery.probe_ollama", return_value=offline_ollama):
        for _cycle in range(2):
            with TestClient(main_mod.app) as client:
                resp = client.get("/api/health")
                assert resp.status_code == 200
                assert resp.json()["components"]["api"] == "healthy"

    # After shutdown: zero EventBus workers and zero scheduler poller threads remain alive
    eb_workers = [t for t in threading.enumerate() if t.name == "nexora-eventbus-worker" and t.is_alive()]
    sched_pollers = [t for t in threading.enumerate() if t.name == "nexora-scheduler-poller" and t.is_alive()]
    assert len(eb_workers) == 0
    assert len(sched_pollers) == 0

    for heavy in ("torch", "transformers", "sentence_transformers", "cv2", "paddleocr", "playwright", "faster_whisper"):
        assert heavy not in sys.modules

    # Persistent memory survives restart
    root = str(tmp_path / "mem")
    h1 = MemoryHub(storage_root=root)
    h1._knowledge.add({
        "goal": "Phase 8C persistence",
        "lesson": "Persistent memory survives repeated restart.",
        "topic": "persistence",
        "confidence_score": 95.0,
        "evaluation_decision": "accepted",
        "content_fingerprint": "fp-8c-1",
        "evidence_ids": ["ev-8c"],
        "status": "approved",
        "type": "governed_semantic_knowledge",
    })
    h2 = MemoryHub(storage_root=root)
    recalled = h2.retrieve_relevant_lessons("Phase 8C persistence", limit=1)
    assert len(recalled) == 1
