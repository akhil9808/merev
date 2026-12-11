from __future__ import annotations

import json
import os
import time

from core.self_improvement.self_modification_policy import (
    SelfModificationPolicy,
)
from core.self_improvement.self_improvement_verification_registry import (
    SelfImprovementVerificationRegistry,
)
from typing import Optional


class ImprovementProposalStore:
    """
    Persistent store for governed self-improvement proposals.

    This store manages proposal lifecycle only.
    It never executes proposals.
    """

    VALID_STATUSES = {
        "pending_review",
        "approved",
        "rejected",
    }

    def __init__(
        self,
        path: str = "data/improvement_proposals.json",
        verification_registry: SelfImprovementVerificationRegistry | None = None,
    ) -> None:

        self._path = path
        self._verification_registry = verification_registry

        directory = os.path.dirname(
            self._path
        )

        if directory:
            os.makedirs(
                directory,
                exist_ok=True,
            )

        self._items = self._load()

    def _load(self) -> list[dict]:

        if not os.path.exists(
            self._path
        ):
            return []

        try:
            with open(
                self._path,
                "r",
                encoding="utf-8",
            ) as handle:

                data = json.load(
                    handle
                )

            if not isinstance(
                data,
                list,
            ):
                return []

            return [
                item
                for item in data
                if isinstance(
                    item,
                    dict,
                )
            ]

        except Exception:
            return []

    def _save(self) -> None:

        temporary = (
            f"{self._path}.tmp"
        )

        with open(
            temporary,
            "w",
            encoding="utf-8",
        ) as handle:

            json.dump(
                self._items,
                handle,
                indent=2,
                ensure_ascii=False,
            )

        os.replace(
            temporary,
            self._path,
        )

    def add(
        self,
        proposal: dict,
    ) -> dict:

        if not isinstance(
            proposal,
            dict,
        ):
            raise TypeError(
                "proposal must be a dict"
            )

        proposal_id = str(
            proposal.get(
                "proposal_id",
                "",
            )
        ).strip()

        if not proposal_id:
            raise ValueError(
                "proposal_id is required"
            )

        spec = proposal.get(
            "spec"
        )

        if not isinstance(
            spec,
            dict,
        ):
            raise ValueError(
                "proposal spec is required"
            )

        existing = self.get(
            proposal_id
        )

        now = time.strftime(
            "%Y-%m-%dT%H:%M:%S"
        )

        if existing is not None:
            return dict(
                existing
            )

        item = dict(
            proposal
        )

        item["proposal_id"] = (
            proposal_id
        )

        item["status"] = (
            "pending_review"
        )

        item["created_at"] = (
            item.get(
                "created_at"
            )
            or now
        )

        item["reviewed_at"] = None
        item["review_reason"] = None

        self._items.append(
            item
        )

        self._save()

        return dict(
            item
        )

    def get(
        self,
        proposal_id: str,
    ) -> Optional[dict]:

        target = str(
            proposal_id
        ).strip()

        for item in self._items:
            if (
                item.get(
                    "proposal_id"
                )
                == target
            ):
                return item

        return None

    def list_pending(
        self,
    ) -> list[dict]:

        return [
            dict(item)
            for item in self._items
            if item.get(
                "status"
            ) == "pending_review"
        ]

    def approve(
        self,
        proposal_id: str,
        reason: str = "",
        target_file: str | None = None,
        verification_id: str | None = None,
    ) -> Optional[dict]:

        item = self.get(
            proposal_id
        )

        if item is None:
            return None

        if item.get("status") == "approved":
            return None

        if target_file is not None:

            normalized_target = (
                SelfModificationPolicy.normalize(
                    target_file
                )
            )

            allowed, policy_reason = (
                SelfModificationPolicy.explain(
                    normalized_target
                )
            )

            if not allowed:
                raise ValueError(
                    (
                        "target_file is not eligible "
                        f"for approval binding: {policy_reason}"
                    )
                )

            item["target_file"] = (
                normalized_target
            )

        if verification_id is None:
            raise ValueError(
                "verification_id is required for approval binding"
            )

        if self._verification_registry is None:
            raise RuntimeError(
                "self-improvement verification registry is required"
            )

        normalized_verification_id = str(
            verification_id
        ).strip()

        if not normalized_verification_id:
            raise ValueError(
                "verification_id must be non-empty"
            )

        if not self._verification_registry.contains(
            normalized_verification_id
        ):
            raise KeyError(
                "Unknown self-improvement verification_id: "
                f"{normalized_verification_id!r}"
            )

        item["verification_id"] = (
            normalized_verification_id
        )

        item["status"] = (
            "approved"
        )

        item["reviewed_at"] = (
            time.strftime(
                "%Y-%m-%dT%H:%M:%S"
            )
        )

        item["review_reason"] = (
            str(
                reason
            ).strip()
            or None
        )

        self._save()

        return dict(
            item
        )

    def reject(
        self,
        proposal_id: str,
        reason: str = "",
    ) -> Optional[dict]:

        item = self.get(
            proposal_id
        )

        if item is None:
            return None

        item["status"] = (
            "rejected"
        )

        item["reviewed_at"] = (
            time.strftime(
                "%Y-%m-%dT%H:%M:%S"
            )
        )

        item["review_reason"] = (
            str(
                reason
            ).strip()
            or None
        )

        self._save()

        return dict(
            item
        )

    def list(self) -> list[dict]:
        """
        Return copies of all persisted proposals.

        The store owns lifecycle persistence only and never
        executes proposals.
        """

        return [
            dict(item)
            for item in self._items
        ]

    def count(self) -> dict:

        pending = sum(
            1
            for item in self._items
            if item.get("status")
            == "pending_review"
        )

        approved = sum(
            1
            for item in self._items
            if item.get("status")
            == "approved"
        )

        rejected = sum(
            1
            for item in self._items
            if item.get("status")
            == "rejected"
        )

        return {
            "pending": pending,
            "approved": approved,
            "rejected": rejected,
            "total": len(
                self._items
            ),
        }
