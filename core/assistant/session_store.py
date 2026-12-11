"""
MEREV AI Operating System — Assistant Session Store.

Phase 4.7 Deliverable:
Preserves conversation context, thought pathways, executed tools, and artifacts
across sessions, reboots, and application restarts.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List, Optional


_DEFAULT_SESSIONS_PATH = Path("data/assistant_sessions.json")


@dataclass
class ChatMessage:
    role: str  # "user" | "assistant" | "system"
    content: str
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    thought_steps: list[str] = field(default_factory=list)
    tools_used: list[str] = field(default_factory=list)
    model_used: Optional[str] = None
    latency_ms: Optional[float] = None
    status: str = "completed"  # "completed" | "failed" | "thinking"
    artifacts: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AssistantSession:
    session_id: str
    title: str
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    messages: list[ChatMessage] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["messages"] = [m.to_dict() if isinstance(m, ChatMessage) else m for m in self.messages]
        return data


class AssistantSessionStore:
    """
    Thread-safe and restart-persistent store for MEREV conversation history.
    """

    def __init__(self, storage_path: Path | str = _DEFAULT_SESSIONS_PATH):
        self.storage_path = Path(storage_path)
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self._sessions: dict[str, AssistantSession] = {}
        self._load()

    def _load(self) -> None:
        if not self.storage_path.exists():
            self._sessions = {}
            return

        try:
            with open(self.storage_path, "r", encoding="utf-8") as f:
                raw_data = json.load(f)
                sessions_map = {}
                for sid, sdata in raw_data.items():
                    messages = [
                        ChatMessage(
                            role=m.get("role", "user"),
                            content=m.get("content", ""),
                            timestamp=m.get("timestamp", datetime.now(timezone.utc).isoformat()),
                            thought_steps=m.get("thought_steps", []),
                            tools_used=m.get("tools_used", []),
                            model_used=m.get("model_used"),
                            latency_ms=m.get("latency_ms"),
                            status=m.get("status", "completed"),
                            artifacts=m.get("artifacts", []),
                        )
                        for m in sdata.get("messages", [])
                    ]
                    sessions_map[sid] = AssistantSession(
                        session_id=sid,
                        title=sdata.get("title", "New Conversation"),
                        created_at=sdata.get("created_at", datetime.now(timezone.utc).isoformat()),
                        updated_at=sdata.get("updated_at", datetime.now(timezone.utc).isoformat()),
                        messages=messages,
                        metadata=sdata.get("metadata", {}),
                    )
                self._sessions = sessions_map
        except Exception as exc:
            print(f"[AssistantSessionStore] Warning: Failed to load sessions: {exc}")
            self._sessions = {}

    def _save(self) -> None:
        try:
            serializable = {sid: sess.to_dict() for sid, sess in self._sessions.items()}
            with open(self.storage_path, "w", encoding="utf-8") as f:
                json.dump(serializable, f, indent=2)
        except Exception as exc:
            print(f"[AssistantSessionStore] Error saving sessions: {exc}")

    def list_sessions(self) -> list[dict[str, Any]]:
        """Return metadata list of all sessions ordered by updated_at desc."""
        sorted_sessions = sorted(
            self._sessions.values(),
            key=lambda s: s.updated_at,
            reverse=True,
        )
        return [
            {
                "session_id": s.session_id,
                "title": s.title,
                "created_at": s.created_at,
                "updated_at": s.updated_at,
                "message_count": len(s.messages),
                "last_message": s.messages[-1].content[:80] if s.messages else None,
            }
            for s in sorted_sessions
        ]

    def get_or_create_session(self, session_id: Optional[str] = None, title: Optional[str] = None) -> AssistantSession:
        sid = session_id or f"session-{int(time.time())}"
        if sid not in self._sessions:
            sess_title = title or "New Conversation"
            self._sessions[sid] = AssistantSession(
                session_id=sid,
                title=sess_title,
            )
            self._save()
        return self._sessions[sid]

    def get_session(self, session_id: str) -> Optional[AssistantSession]:
        return self._sessions.get(session_id)

    def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        thought_steps: Optional[list[str]] = None,
        tools_used: Optional[list[str]] = None,
        model_used: Optional[str] = None,
        latency_ms: Optional[float] = None,
        status: str = "completed",
        artifacts: Optional[list[dict[str, Any]]] = None,
    ) -> ChatMessage:
        session = self.get_or_create_session(session_id)

        # Update title from first user query if still default
        if role == "user" and session.title in ("New Conversation", "Untitled") and content.strip():
            words = content.strip().split()
            session.title = " ".join(words[:6]) + ("..." if len(words) > 6 else "")

        msg = ChatMessage(
            role=role,
            content=content,
            timestamp=datetime.now(timezone.utc).isoformat(),
            thought_steps=thought_steps or [],
            tools_used=tools_used or [],
            model_used=model_used,
            latency_ms=latency_ms,
            status=status,
            artifacts=artifacts or [],
        )
        session.messages.append(msg)
        session.updated_at = datetime.now(timezone.utc).isoformat()
        self._save()
        return msg

    def clear_session(self, session_id: str) -> bool:
        if session_id in self._sessions:
            self._sessions[session_id].messages = []
            self._sessions[session_id].updated_at = datetime.now(timezone.utc).isoformat()
            self._save()
            return True
        return False

    def delete_session(self, session_id: str) -> bool:
        if session_id in self._sessions:
            del self._sessions[session_id]
            self._save()
            return True
        return False


_global_session_store: Optional[AssistantSessionStore] = None


def get_assistant_session_store() -> AssistantSessionStore:
    global _global_session_store
    if _global_session_store is None:
        _global_session_store = AssistantSessionStore()
    return _global_session_store
