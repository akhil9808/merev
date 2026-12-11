"""
Nexora AI Operating System — Storage Governance & Inventory Tool.

Exposes unified storage inventory scanning, disk growth monitoring,
retention proposal generation, and governed dry-run cleanup across Nexora and AIFiles.

Invariants:
- Declares required_capability = "filesystem_read" (or "filesystem_write" for execution).
- Strictly non-mutating for inventory, monitor, and retention evaluation.
- Deletion or cleanup requires explicit human confirmation (confirmed=True) and
  strictly excludes all protected data (memory, constitution, models, backups, user documents).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from core.storage.storage_governance import StorageGovernor
from core.storage.storage_inventory import StorageInventory
from core.storage.storage_monitor import StorageMonitor

required_capability = "filesystem_read"


def _error(message: str, **extra: Any) -> dict[str, Any]:
    return {"status": "error", "data": "[ERROR] " + message, **extra}


def _success(payload: dict[str, Any]) -> dict[str, Any]:
    return {"status": "success", "data": json.dumps(payload, ensure_ascii=False, sort_keys=True)}


def run(command: str) -> dict[str, Any]:
    try:
        if not isinstance(command, str) or not command.strip():
            raise ValueError("Storage governance input is empty.")

        raw = command.strip()
        request: dict[str, Any] = {}
        if raw.startswith("{"):
            try:
                request = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Storage governance payload is invalid JSON: {exc}") from exc
        else:
            lower = raw.lower()
            if "monitor" in lower or "growth" in lower or "usage" in lower:
                request = {"action": "monitor"}
            elif "retention" in lower or "cleanup" in lower or "proposal" in lower:
                request = {"action": "retention_proposals"}
            else:
                request = {"action": "inventory"}

        action = str(request.get("action", "inventory")).strip().lower()
        workspace_root = Path(os.environ.get("NEXORA_WORKSPACE", os.getcwd())).resolve()

        if action in ("inventory", "scan"):
            include_hashes = request.get("include_hashes", True)
            inv = StorageInventory(roots=[workspace_root])
            report = inv.scan(include_hashes=include_hashes)
            return _success(report.to_dict())

        elif action in ("monitor", "status"):
            inv = StorageInventory(roots=[workspace_root])
            report = inv.scan(include_hashes=False)
            mon = StorageMonitor(workspace_root=workspace_root)
            snapshot = mon.record_observation(inventory_report=report)
            return _success(snapshot.to_dict())

        elif action in ("retention_proposals", "proposals", "plan"):
            inv = StorageInventory(roots=[workspace_root])
            report = inv.scan(include_hashes=True)
            gov = StorageGovernor(workspace_root=workspace_root)
            proposals = gov.evaluate_retention_policies(report)
            return _success({
                "action": "retention_proposals",
                "proposals_count": len(proposals),
                "proposals": [p.to_dict() for p in proposals],
            })

        elif action in ("preview_cleanup", "preview"):
            proposal_data = request.get("proposal")
            if not proposal_data or not isinstance(proposal_data, dict):
                raise ValueError("preview_cleanup requires proposal object.")
            from core.storage.storage_governance import StorageRetentionProposal
            proposal = StorageRetentionProposal(
                proposal_id=proposal_data.get("proposal_id", "prop-custom"),
                category=proposal_data.get("category", "cache_cleanup"),
                description=proposal_data.get("description", "Preview"),
                target_paths=tuple(proposal_data.get("target_paths", ())),
                estimated_recoverable_bytes=proposal_data.get("estimated_recoverable_bytes", 0),
                is_safe=proposal_data.get("is_safe", True),
                requires_confirmation=True,
            )
            gov = StorageGovernor(workspace_root=workspace_root)
            preview = gov.preview_proposal(proposal)
            return _success(preview)

        elif action in ("execute_cleanup", "apply"):
            confirmed = request.get("confirmed", False) is True
            if not confirmed:
                raise PermissionError("execute_cleanup requires explicit confirmed=true.")
            proposal_data = request.get("proposal")
            if not proposal_data or not isinstance(proposal_data, dict):
                raise ValueError("execute_cleanup requires proposal object.")
            from core.storage.storage_governance import StorageRetentionProposal
            proposal = StorageRetentionProposal(
                proposal_id=proposal_data.get("proposal_id", "prop-custom"),
                category=proposal_data.get("category", "cache_cleanup"),
                description=proposal_data.get("description", "Execution"),
                target_paths=tuple(proposal_data.get("target_paths", ())),
                estimated_recoverable_bytes=proposal_data.get("estimated_recoverable_bytes", 0),
                is_safe=proposal_data.get("is_safe", True),
                requires_confirmation=True,
            )
            gov = StorageGovernor(workspace_root=workspace_root)
            result = gov.execute_proposal(proposal, confirmed=True)

            # Record outcome to learning bridge
            try:
                from core.storage.aifiles_learning_bridge import AIFilesLearningBridge
                bridge = AIFilesLearningBridge(workspace_root=workspace_root)
                bridge.record_outcome(
                    organization_plan_id=proposal.proposal_id,
                    approved_operation_type="cleanup",
                    execution_result="success",
                    verification_result="verified",
                    recovered_or_retained_storage_bytes=result.get("actual_recovered_bytes", 0),
                )
            except Exception:
                pass

            return _success(result)

        else:
            raise ValueError(f"Unknown storage governance action: '{action}'. Expected inventory, monitor, retention_proposals, preview_cleanup, or execute_cleanup.")

    except (ValueError, OSError, PermissionError, FileNotFoundError) as exc:
        return _error(str(exc))
    except Exception as exc:
        return _error(f"Unexpected storage governance failure: {type(exc).__name__}: {exc}")
