from dataclasses import dataclass, field
from typing import Any, Dict
import uuid
import time


@dataclass
class PipelineContext:

    pipeline_id: str = field(
        default_factory=lambda: (
            f"pipeline_{uuid.uuid4().hex[:8]}"
        )
    )

    metadata: Dict[str, Any] = field(
        default_factory=dict
    )

    created_at: float = field(
        default_factory=time.time
    )

    # ---------------------------------------------------------
    # SERIALIZE
    # ---------------------------------------------------------

    def to_dict(self):

        return {
            "pipeline_id": self.pipeline_id,
            "metadata": self.metadata,
            "created_at": self.created_at,
        }


def assemble_task_context(
    query: str,
    *,
    session_id: str,
    chat_history: list[dict[str, Any]] | None = None,
    memory_hub: Any = None,
    workspace: Any = None,
    task_id: str | None = None,
    recalled_lessons: list[dict[str, Any]] | None = None,
    max_chars: int = 2400,
) -> Dict[str, Any]:
    """
    Assemble a bounded, session-isolated task context bundle from existing
    MemoryHub, recalled lessons, session history, and SharedWorkspace.
    """
    sections: list[str] = []
    dossier_rendered = ""

    if memory_hub is not None and hasattr(memory_hub, "assemble_context_dossier"):
        try:
            dossier = memory_hub.assemble_context_dossier(query, max_chars=min(1200, max_chars // 2))
            dossier_rendered = str((dossier or {}).get("rendered") or "").strip()
            if dossier_rendered:
                sections.append(dossier_rendered)
        except Exception:
            pass

    lessons = list(recalled_lessons or [])
    if not lessons and memory_hub is not None and hasattr(memory_hub, "retrieve_relevant_lessons"):
        try:
            lessons = memory_hub.retrieve_relevant_lessons(query, limit=3) or []
        except Exception:
            lessons = []

    if lessons:
        lesson_lines = [
            f"- {str(l.get('summary') or l.get('lesson') or '')[:180]}"
            for l in lessons[:3]
            if (l.get("summary") or l.get("lesson"))
        ]
        if lesson_lines:
            sections.append("Approved Lessons:\n" + "\n".join(lesson_lines))

    if workspace is not None and hasattr(workspace, "to_context_summary"):
        try:
            ws_summary = workspace.to_context_summary(
                session_id=session_id,
                task_id=task_id,
                max_chars=min(800, max_chars // 3),
            )
            if ws_summary:
                sections.append(ws_summary)
        except Exception:
            pass

    rendered = "\n\n".join(sections)[:max_chars]
    return {
        "session_id": session_id,
        "query": query,
        "chat_history": list((chat_history or [])[-8:]),
        "recalled_lessons": lessons,
        "dossier_rendered": dossier_rendered,
        "rendered": rendered,
    }
