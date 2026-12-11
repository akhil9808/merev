"""
MEREV AI Operating System — Storage Auditor Tool.

Exposes read-only audit capabilities for personal tasks, personal notes,
and Daily Briefing source verification.
"""

from __future__ import annotations

import json
from typing import Any
from core.assistant.storage_auditor import get_storage_auditor

required_capability = "filesystem_read"


def run(command: str) -> dict[str, Any]:
    auditor = get_storage_auditor()
    cmd = (command or "").strip().lower()

    try:
        if "note" in cmd and not ("task" in cmd or "brief" in cmd):
            report = auditor.audit_notes_storage()
            data = json.dumps(report.to_dict(), indent=2)
        elif "task" in cmd and not ("note" in cmd or "brief" in cmd):
            report = auditor.audit_task_storage()
            data = json.dumps(report.to_dict(), indent=2)
        else:
            data = auditor.generate_full_audit_markdown()

        return {"status": "success", "data": data}
    except Exception as exc:
        return {"status": "error", "data": f"[ERROR] Storage audit failed: {exc}"}
