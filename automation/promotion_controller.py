"""Governed promotion controller for IMP-017.

This is the authority bridge between a validated/approved evolution
experiment and the existing SelfModifier write primitive.

It does not mutate experience/episodic records.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Tuple

from automation.evolution_governance import (
    ApprovalReceipt,
    EvolutionGovernance,
    EvolutionState,
    PromotionReceipt,
    RollbackReceipt,
    ValidationReceipt,
)


class PromotionDenied(RuntimeError):
    """Raised when governed promotion cannot proceed."""


class GovernedPromotionController:
    def __init__(
        self,
        governance: EvolutionGovernance,
        self_modifier,
    ) -> None:
        self.governance = governance
        self.self_modifier = self_modifier

    def approve_and_promote(
        self,
        experiment_id: str,
        target_file: str,
        candidate_content: str,
        description: str,
        approver: str,
    ) -> Tuple[bool, str]:
        experiment = self.governance.experiments.get(experiment_id)

        if experiment is None:
            raise PromotionDenied(
                f"Unknown experiment: {experiment_id}"
            )

        if not approver.strip():
            raise PromotionDenied(
                "Explicit approver identity is required"
            )

        if experiment.state != EvolutionState.AWAITING_APPROVAL:
            raise PromotionDenied(
                "User approval requires AWAITING_APPROVAL state; "
                f"current={experiment.state.value}"
            )

        normalized_target = self.governance._normalize(target_file)
        if experiment.manifest.target_file != normalized_target:
            raise PromotionDenied(
                "Approval target differs from experiment manifest target"
            )

        import hashlib as _hashlib

        actual_hash = _hashlib.sha256(candidate_content.encode("utf-8")).hexdigest()
        if experiment.manifest.candidate_hash != actual_hash:
            raise PromotionDenied(
                "Candidate content hash does not match approved experiment manifest"
            )

        self.governance.record_approval(
            ApprovalReceipt(
                experiment_id=experiment_id,
                candidate_hash=experiment.manifest.candidate_hash,
                approved=True,
                approver=approver,
                approved_at=datetime.now(timezone.utc).isoformat(),
            )
        )

        return self.promote(
            experiment_id=experiment_id,
            target_file=target_file,
            candidate_content=candidate_content,
            description=description,
        )

    def promote(
        self,
        experiment_id: str,
        target_file: str,
        candidate_content: str,
        description: str,
    ) -> Tuple[bool, str]:
        experiment = self.governance.experiments.get(experiment_id)

        if experiment is None:
            raise PromotionDenied(
                f"Unknown experiment: {experiment_id}"
            )

        normalized_target = self.governance._normalize(target_file)

        if experiment.manifest.target_file != normalized_target:
            raise PromotionDenied(
                "Promotion target differs from approved experiment"
            )

        if experiment.state != EvolutionState.APPROVED:
            raise PromotionDenied(
                "Promotion requires APPROVED state; "
                f"current={experiment.state.value}"
            )

        # This snapshot is the real filesystem restoration boundary.
        snapshot_id = self.self_modifier.create_version_snapshot(
            f"IMP-017 pre-promotion snapshot: {experiment_id}"
        )

        if not snapshot_id:
            raise PromotionDenied(
                "Pre-promotion source snapshot failed"
            )

        self.governance.record_snapshot(
            experiment_id,
            snapshot_id,
        )

        self.governance.begin_promotion(
            experiment_id,
            candidate_content,
            snapshot_id,
        )

        try:
            success = self.self_modifier.apply_change(
                file_path=target_file,
                code_change=candidate_content,
                description=description,
                source="governed_evolution",
            )
        except Exception:
            success = False

        if not success:
            self.governance.require_rollback(
                experiment_id,
                "promotion application failed",
            )
            raise PromotionDenied(
                "Promotion failed; rollback is required"
            )

        self.governance.record_promotion(
            PromotionReceipt(
                experiment_id=experiment_id,
                candidate_hash=experiment.manifest.candidate_hash,
                snapshot_id=snapshot_id,
                source_revision=experiment.manifest.base_revision,
                changed_files=(experiment.manifest.target_file,),
                promoted_at=datetime.now(timezone.utc).isoformat(),
            )
        )

        return True, snapshot_id

    def rollback(
        self,
        experiment_id: str,
        reason: str,
    ) -> bool:
        experiment = self.governance.experiments.get(experiment_id)

        if experiment is None:
            raise PromotionDenied(
                f"Unknown experiment: {experiment_id}"
            )

        if experiment.promotion is None:
            raise PromotionDenied(
                "No promotion receipt exists"
            )

        self.governance.require_rollback(
            experiment_id,
            reason,
        )

        restored = self.self_modifier.restore_version(
            experiment.promotion.snapshot_id
        )

        if not restored:
            raise PromotionDenied(
                "Rollback failed; system remains fail-safe"
            )

        self.governance.record_rollback(
            RollbackReceipt(
                experiment_id=experiment_id,
                snapshot_id=experiment.promotion.snapshot_id,
                reason=reason,
                restored=True,
                verified_at=datetime.now(timezone.utc).isoformat(),
            )
        )

        return True
