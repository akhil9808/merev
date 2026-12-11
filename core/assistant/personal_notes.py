"""
MEREV AI Operating System — Personal Notes & Knowledge Management.

Phase 4.7 Deliverable:
Local-first document and note management subsystem.
Stores markdown notes, briefings, and synthesized knowledge under data/personal_notes/.
"""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List, Optional


_DEFAULT_NOTES_DIR = Path("data/personal_notes")


@dataclass
class NoteMetadata:
    note_id: str
    title: str
    tags: list[str] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    word_count: int = 0
    preview: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class PersonalNotesManager:
    """
    Local filesystem note and document repository.
    """

    def __init__(self, notes_dir: Path | str = _DEFAULT_NOTES_DIR):
        self.notes_dir = Path(notes_dir)
        self.notes_dir.mkdir(parents=True, exist_ok=True)
        self._ensure_sample_notes()

    def _ensure_sample_notes(self) -> None:
        if not any(self.notes_dir.glob("*.md")):
            sample_content = (
                "# Welcome to MEREV Personal Notes\n\n"
                "MEREV provides a sovereign, local-first knowledge workspace.\n\n"
                "## Capabilities\n"
                "- Write and store notes in pure Markdown.\n"
                "- Automatically index and cross-reference with local memory.\n"
                "- Zero cloud transmission — your thoughts remain on your machine.\n"
            )
            self.save_note(
                title="Welcome to MEREV Notes",
                content=sample_content,
                tags=["getting-started", "sovereignty"],
                note_id="note-welcome",
            )

    def _meta_path(self, note_id: str) -> Path:
        return self.notes_dir / f"{note_id}.meta.json"

    def _md_path(self, note_id: str) -> Path:
        return self.notes_dir / f"{note_id}.md"

    def list_notes(self) -> list[dict[str, Any]]:
        notes: list[dict[str, Any]] = []
        for md_file in self.notes_dir.glob("*.md"):
            note_id = md_file.stem
            meta_file = self._meta_path(note_id)
            if meta_file.exists():
                try:
                    with open(meta_file, "r", encoding="utf-8") as f:
                        meta_dict = json.load(f)
                        notes.append(meta_dict)
                        continue
                except Exception:
                    pass

            # Fallback read directly from md file
            try:
                content = md_file.read_text(encoding="utf-8")
                first_line = content.strip().splitlines()[0] if content.strip() else "Untitled Note"
                title = first_line.lstrip("#").strip() or "Untitled Note"
                words = len(content.split())
                notes.append({
                    "note_id": note_id,
                    "title": title,
                    "tags": [],
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                    "word_count": words,
                    "preview": content[:120].strip(),
                })
            except Exception:
                pass

        notes.sort(key=lambda n: n.get("updated_at", ""), reverse=True)
        return notes

    def get_note(self, note_id: str) -> Optional[dict[str, Any]]:
        md_file = self._md_path(note_id)
        if not md_file.exists():
            return None

        content = md_file.read_text(encoding="utf-8")
        meta_file = self._meta_path(note_id)
        meta = {}
        if meta_file.exists():
            try:
                with open(meta_file, "r", encoding="utf-8") as f:
                    meta = json.load(f)
            except Exception:
                pass

        return {
            "note_id": note_id,
            "title": meta.get("title", "Untitled Note"),
            "content": content,
            "tags": meta.get("tags", []),
            "created_at": meta.get("created_at"),
            "updated_at": meta.get("updated_at"),
            "word_count": len(content.split()),
        }

    def save_note(
        self,
        title: str,
        content: str,
        tags: Optional[list[str]] = None,
        note_id: Optional[str] = None,
    ) -> dict[str, Any]:
        nid = note_id or f"note-{uuid.uuid4().hex[:8]}"
        md_file = self._md_path(nid)
        meta_file = self._meta_path(nid)

        now = datetime.now(timezone.utc).isoformat()
        created = now
        if meta_file.exists():
            try:
                with open(meta_file, "r", encoding="utf-8") as f:
                    old_meta = json.load(f)
                    created = old_meta.get("created_at", now)
            except Exception:
                pass

        words = len(content.split())
        clean_preview = re.sub(r"[#*_`]", "", content[:140]).strip()

        meta = NoteMetadata(
            note_id=nid,
            title=title.strip() or "Untitled Note",
            tags=tags or [],
            created_at=created,
            updated_at=now,
            word_count=words,
            preview=clean_preview,
        )

        md_file.write_text(content, encoding="utf-8")
        with open(meta_file, "w", encoding="utf-8") as f:
            json.dump(meta.to_dict(), f, indent=2)

        return {
            **meta.to_dict(),
            "content": content,
        }

    def delete_note(self, note_id: str) -> bool:
        md_file = self._md_path(note_id)
        meta_file = self._meta_path(note_id)
        deleted = False
        if md_file.exists():
            md_file.unlink()
            deleted = True
        if meta_file.exists():
            meta_file.unlink()
            deleted = True
        return deleted

    def search_notes(self, query: str) -> list[dict[str, Any]]:
        query_terms = query.lower().strip().split()
        if not query_terms:
            return self.list_notes()

        results = []
        for note in self.list_notes():
            note_data = self.get_note(note["note_id"])
            if not note_data:
                continue
            haystack = (
                note_data["title"] + " " +
                note_data["content"] + " " +
                " ".join(note_data["tags"])
            ).lower()

            if all(term in haystack for term in query_terms):
                results.append(note)

        return results


_global_notes_manager: Optional[PersonalNotesManager] = None


def get_personal_notes_manager() -> PersonalNotesManager:
    global _global_notes_manager
    if _global_notes_manager is None:
        _global_notes_manager = PersonalNotesManager()
    return _global_notes_manager
