"""
MEREV Governed Self-Development — Cryptographic Human Approval Receipt.

Part of Phase 2 Deliverable:
Enforces Conditions 4, 5, and 6 of Phase 1 / Phase 2 Approval:
- Autonomous development may propose and validate improvements in sandboxes,
  but must NEVER approve its own production changes.
- Every production mutation must verify a human approval receipt bound to the
  exact validated candidate ID, target file path, and SHA-256 content hash.
- Zero approval inheritance and zero silent promotion.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Optional


@dataclass
class HumanApprovalReceipt:
    receipt_id: str
    proposal_id: str
    candidate_id: str
    target_file: str
    content_hash: str  # SHA-256 of candidate file content
    approved_by: str
    approval_timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    approval_scope: str = "single_promotion_only"
    signature: str = ""

    def payload_string(self) -> str:
        return (
            f"{self.receipt_id}:{self.proposal_id}:{self.candidate_id}:"
            f"{self.target_file}:{self.content_hash}:{self.approved_by}:"
            f"{self.approval_timestamp}:{self.approval_scope}"
        )

    def sign(self, secret: str = "merev_local_operator_key") -> None:
        """Generates an HMAC-SHA256 signature over the receipt payload."""
        sig = hmac.new(
            secret.encode("utf-8"),
            self.payload_string().encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        self.signature = sig

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "HumanApprovalReceipt":
        return cls(**data)


class HumanApprovalReceiptValidator:
    """
    Validates cryptographic receipts before any production code mutation.
    """

    DEFAULT_SECRET = "merev_local_operator_key"

    @classmethod
    def create_receipt(
        cls,
        proposal_id: str,
        candidate_id: str,
        target_file: str,
        candidate_content: str,
        approved_by: str = "human_operator",
        secret: Optional[str] = None,
    ) -> HumanApprovalReceipt:
        """Helper to create and sign a valid receipt for testing and CLI governance."""
        content_hash = hashlib.sha256(candidate_content.encode("utf-8")).hexdigest()
        receipt = HumanApprovalReceipt(
            receipt_id=f"rcpt-{uuid.uuid4().hex[:8]}",
            proposal_id=proposal_id,
            candidate_id=candidate_id,
            target_file=target_file,
            content_hash=content_hash,
            approved_by=approved_by,
        )
        receipt.sign(secret or cls.DEFAULT_SECRET)
        return receipt

    @classmethod
    def validate(
        cls,
        receipt: Optional[HumanApprovalReceipt],
        candidate: Dict[str, Any],
        actual_content: str,
        secret: Optional[str] = None,
    ) -> tuple[bool, str]:
        """
        Cryptographically validates that:
        1. Receipt exists and is non-null.
        2. Candidate ID matches.
        3. Target file matches.
        4. Content hash strictly equals sha256(actual_content).
        5. Signature is authentic and matches payload.
        6. Approval scope is strictly single_promotion_only.
        """
        if receipt is None:
            return False, "Missing human approval receipt. Production code promotion is blocked."

        # 1. Scope check
        if receipt.approval_scope != "single_promotion_only":
            return False, f"Invalid approval scope: '{receipt.approval_scope}'. Only 'single_promotion_only' is permitted."

        # 2. Candidate ID check
        expected_cand_id = candidate.get("candidate_id")
        if receipt.candidate_id != expected_cand_id:
            return False, f"Candidate ID mismatch: receipt has '{receipt.candidate_id}' but candidate is '{expected_cand_id}'"

        # 3. Target file check
        expected_target = str(candidate.get("target_file", ""))
        if receipt.target_file != expected_target:
            return False, f"Target file mismatch: receipt has '{receipt.target_file}' but candidate targets '{expected_target}'"

        # 4. Content hash check (protects against modification between approval and promotion)
        actual_hash = hashlib.sha256(actual_content.encode("utf-8")).hexdigest()
        if receipt.content_hash != actual_hash:
            return False, (
                f"Candidate content hash mismatch! Expected {receipt.content_hash[:12]}... "
                f"but actual content hashes to {actual_hash[:12]}... The candidate was modified after approval!"
            )

        # 5. Cryptographic signature check
        expected_sig = hmac.new(
            (secret or cls.DEFAULT_SECRET).encode("utf-8"),
            receipt.payload_string().encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

        if not hmac.compare_digest(receipt.signature, expected_sig):
            return False, "Receipt signature is invalid or forged."

        return True, f"Human approval receipt '{receipt.receipt_id}' verified successfully."
