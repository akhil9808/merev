"""
MEREV Shared Workspace / Blackboard.

Provides lightweight, session-isolated, bounded shared state for tasks,
intermediate step results, artifacts, research findings, and dependencies
across collaborating agents and execution loops.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class WorkspaceTaskState:
    task_id: str
    session_id: str
    objective: str
    status: str = "created"
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    step_results: List[Dict[str, Any]] = field(default_factory=list)
    artifacts: List[Dict[str, Any]] = field(default_factory=list)
    research_findings: List[Dict[str, Any]] = field(default_factory=list)
    dependencies: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)


class SharedWorkspace:
    """
    Thread-safe, session-isolated shared workspace for multi-step tasks
    and collaborating specialists/agents.
    """

    _instance: Optional[SharedWorkspace] = None
    _instance_lock = threading.Lock()

    def __init__(self, max_tasks: int = 200) -> None:
        self._lock = threading.RLock()
        self._tasks: Dict[str, WorkspaceTaskState] = {}
        self._max_tasks = max(10, int(max_tasks))

    @classmethod
    def get_instance(cls) -> SharedWorkspace:
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        with cls._instance_lock:
            cls._instance = None

    def _evict_if_needed(self) -> None:
        if len(self._tasks) <= self._max_tasks:
            return
        oldest = sorted(self._tasks.values(), key=lambda t: t.updated_at)
        for item in oldest[: len(self._tasks) - self._max_tasks]:
            self._tasks.pop(item.task_id, None)

    def create_or_update_task(
        self,
        task_id: str,
        session_id: str,
        objective: str,
        status: str = "running",
        dependencies: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> WorkspaceTaskState:
        if not task_id or not session_id:
            raise ValueError("task_id and session_id are required")
        with self._lock:
            existing = self._tasks.get(task_id)
            if existing is not None:
                if existing.session_id != session_id:
                    raise PermissionError(
                        f"Cross-session workspace access denied for task '{task_id}'"
                    )
                existing.objective = objective or existing.objective
                existing.status = status or existing.status
                existing.updated_at = time.time()
                if dependencies:
                    existing.dependencies.update(dependencies)
                if metadata:
                    existing.metadata.update(metadata)
                return existing

            state = WorkspaceTaskState(
                task_id=task_id,
                session_id=session_id,
                objective=objective,
                status=status,
                dependencies=dict(dependencies or {}),
                metadata=dict(metadata or {}),
            )
            self._tasks[task_id] = state
            self._evict_if_needed()
            return state

    def get_task(self, task_id: str, session_id: str) -> Optional[WorkspaceTaskState]:
        with self._lock:
            state = self._tasks.get(task_id)
            if state is None or state.session_id != session_id:
                return None
            return state

    def record_step_result(
        self,
        task_id: str,
        session_id: str,
        step_name: str,
        output: Any,
        status: str = "completed",
        agent_id: Optional[str] = None,
    ) -> None:
        with self._lock:
            state = self.get_task(task_id, session_id)
            if state is None:
                state = self.create_or_update_task(
                    task_id=task_id,
                    session_id=session_id,
                    objective=step_name,
                    status="running",
                )
            state.step_results.append(
                {
                    "step_name": step_name,
                    "status": status,
                    "agent_id": agent_id or "core",
                    "output": str(output)[:2000],
                    "timestamp": time.time(),
                }
            )
            if len(state.step_results) > 50:
                state.step_results = state.step_results[-50:]
            state.updated_at = time.time()

    def add_artifact(
        self,
        task_id: str,
        session_id: str,
        artifact: Dict[str, Any],
    ) -> None:
        with self._lock:
            state = self.get_task(task_id, session_id)
            if state is None:
                return
            state.artifacts.append(dict(artifact))
            if len(state.artifacts) > 50:
                state.artifacts = state.artifacts[-50:]
            state.updated_at = time.time()

    def add_research_finding(
        self,
        task_id: str,
        session_id: str,
        finding: Dict[str, Any],
    ) -> None:
        with self._lock:
            state = self.get_task(task_id, session_id)
            if state is None:
                return
            state.research_findings.append(dict(finding))
            if len(state.research_findings) > 30:
                state.research_findings = state.research_findings[-30:]
            state.updated_at = time.time()

    def set_status(self, task_id: str, session_id: str, status: str) -> None:
        with self._lock:
            state = self.get_task(task_id, session_id)
            if state is not None:
                state.status = status
                state.updated_at = time.time()

    def list_session_tasks(self, session_id: str, limit: int = 10) -> List[WorkspaceTaskState]:
        with self._lock:
            matches = [t for t in self._tasks.values() if t.session_id == session_id]
            matches.sort(key=lambda t: t.updated_at, reverse=True)
            return matches[:limit]

    def to_context_summary(
        self,
        session_id: str,
        task_id: Optional[str] = None,
        max_chars: int = 1200,
    ) -> str:
        """Render a bounded, session-isolated workspace summary for agent context."""
        with self._lock:
            if task_id:
                tasks = [t for t in [self.get_task(task_id, session_id)] if t is not None]
            else:
                tasks = self.list_session_tasks(session_id, limit=3)
            if not tasks:
                return ""
            lines: List[str] = []
            for t in tasks:
                lines.append(f"[Workspace Task {t.task_id} ({t.status})]: {t.objective[:160]}")
                for step in t.step_results[-3:]:
                    lines.append(
                        f"  - Step {step['step_name']} [{step['status']}]: {str(step['output'])[:200]}"
                    )
                for art in t.artifacts[-2:]:
                    lines.append(f"  - Artifact: {art.get('name', 'unnamed')} ({art.get('type', 'unknown')})")
            rendered = "\n".join(lines)
            return rendered[:max_chars]


Blackboard = SharedWorkspace


def get_shared_workspace() -> SharedWorkspace:
    return SharedWorkspace.get_instance()
