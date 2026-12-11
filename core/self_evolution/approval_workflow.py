import hashlib
import json
import os
import time
from typing import Any, Dict, Optional


class ApprovalWorkflow:
    """
    Human approval gate.

    Nexora NEVER applies patches automatically. Every approval must bind to
    candidate_id, target_file, and content_hash, and must fail closed on
    missing, generic, mismatched, or expired approvals.
    """

    def __init__(self, path: str = "data/self_evolution/pending_approvals.json"):
        self.path = path
        os.makedirs(os.path.dirname(self.path), exist_ok=True)

    def _load(self) -> list[Dict[str, Any]]:
        if not os.path.exists(self.path):
            return []
        with open(self.path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []

    def _save(self, data: list[Dict[str, Any]]) -> None:
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def submit(
        self,
        title: str,
        summary: str,
        patch_path: str,
        *,
        candidate_id: str = "",
        target_file: str = "",
        content_hash: str = "",
        ttl_seconds: int = 3600,
    ) -> Dict[str, Any]:
        now = int(time.time())
        item = {
            "created_at": now,
            "expires_at": now + max(60, int(ttl_seconds)),
            "title": title,
            "summary": summary,
            "patch_path": patch_path,
            "candidate_id": candidate_id,
            "target_file": target_file,
            "content_hash": content_hash,
            "status": "pending_human_approval",
            "approved_by": None,
        }
        data = self._load()
        data.append(item)
        self._save(data)
        print("[ApprovalWorkflow] Approval requested")
        return item

    def list_pending(self) -> list[Dict[str, Any]]:
        return [
            item
            for item in self._load()
            if item.get("status") in ("pending", "pending_human_approval")
        ]

    def approve_candidate(
        self,
        *,
        candidate_id: str,
        target_file: str,
        content_hash: str,
        approver: str,
    ) -> bool:
        if not candidate_id or not target_file or not content_hash or not (approver or "").strip():
            return False
        data = self._load()
        updated = False
        now = int(time.time())
        for item in data:
            if (
                item.get("candidate_id") == candidate_id
                and item.get("target_file") == target_file
                and item.get("content_hash") == content_hash
                and item.get("status") in ("pending", "pending_human_approval")
            ):
                if item.get("expires_at") and now > int(item["expires_at"]):
                    item["status"] = "expired"
                    continue
                item["status"] = "approved"
                item["approved_by"] = approver.strip()
                item["approved_at"] = now
                updated = True
        if updated:
            self._save(data)
        return updated

    def verify_approval(
        self,
        *,
        candidate_id: str,
        target_file: str,
        candidate_content: str,
        authorization: Optional[str] = None,
    ) -> tuple[bool, str]:
        """
        Fail-closed verification that an exact human approval exists for
        (candidate_id, target_file, sha256(candidate_content)).
        Generic 'approve' strings alone are NEVER sufficient.
        """
        if not candidate_id or not target_file:
            return False, "candidate_id and target_file are required"
        if authorization is not None and str(authorization).strip().lower() == "approve":
            # Generic 'approve' string cannot bypass persisted bound approval
            pass
        actual_hash = hashlib.sha256(candidate_content.encode("utf-8")).hexdigest()
        now = int(time.time())
        for item in reversed(self._load()):
            if item.get("candidate_id") != candidate_id:
                continue
            if item.get("status") != "approved":
                return False, f"candidate status is '{item.get('status')}', not 'approved'"
            if item.get("target_file") != target_file:
                return False, "approval target_file mismatch"
            if item.get("content_hash") != actual_hash:
                return False, "candidate content hash mismatch (content modified or wrong candidate)"
            if item.get("expires_at") and now > int(item["expires_at"]):
                return False, "approval expired"
            if not item.get("approved_by"):
                return False, "missing approver identity"
            return True, "verified"
        return False, "no bound human approval found"
