"""
Nexora MARK-021-B0 — Canonical Action Identity Contract.

Additive identity envelope for one executable action.

This module:
- does not execute actions;
- does not authorize actions;
- does not replace ExecutionContext;
- does not replace PermissionManager;
- does not replace ExecutionRuntime;
- does not create a second registry;
- does not perform rollback.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping
import uuid


ACTION_CONTRACT_VERSION = "MARK-021-B0.1"


@dataclass(frozen=True)
class ActionIdentity:
    """Canonical identity for one executable action."""

    action_id: str
    execution_id: str | None
    plan_id: str | None
    step_id: str | None
    agent_name: str
    capability_type: str
    tool_name: str | None
    original_query: str | None
    reversible: bool | None
    confirmation_required: bool | None

    @classmethod
    def from_execution_context(
        cls,
        context: Any,
    ) -> "ActionIdentity":
        """Normalize the existing execution context."""

        metadata = getattr(context, "metadata", None)

        if not isinstance(metadata, Mapping):
            metadata = {}

        execution_id = cls._clean(
            getattr(context, "execution_id", None)
        )

        plan_id = cls._clean(
            getattr(context, "plan_id", None)
        )

        step_id = cls._clean(
            getattr(context, "step_id", None)
        )

        capability_type = (
            cls._clean(
                getattr(context, "capability_type", None)
            )
            or cls._clean(metadata.get("capability_type"))
            or cls._clean(metadata.get("capability"))
            or ""
        )

        agent_name = (
            cls._clean(metadata.get("agent_name"))
            or cls._clean(metadata.get("worker_name"))
            or ""
        )

        tool_name = (
            cls._clean(metadata.get("tool_name"))
            or cls._clean(metadata.get("tool"))
        )

        original_query = cls._clean(
            metadata.get("original_query")
        )

        action_id = cls._clean(
            metadata.get("action_id")
        )

        if not action_id:
            if execution_id:
                action_id = f"action:{execution_id}"
            else:
                action_id = f"action:{uuid.uuid4()}"

        return cls(
            action_id=action_id,
            execution_id=execution_id,
            plan_id=plan_id,
            step_id=step_id,
            agent_name=agent_name,
            capability_type=capability_type,
            tool_name=tool_name,
            original_query=original_query,
            reversible=cls._optional_bool(
                metadata.get("reversible")
            ),
            confirmation_required=cls._optional_bool(
                metadata.get("confirmation_required")
            ),
        )

    def to_metadata(
        self,
        base: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Merge canonical action identity into metadata."""

        result = dict(base or {})

        result["action_id"] = self.action_id

        if self.execution_id is not None:
            result["execution_id"] = self.execution_id

        if self.plan_id is not None:
            result["plan_id"] = self.plan_id

        if self.step_id is not None:
            result["step_id"] = self.step_id

        if self.agent_name:
            result["agent_name"] = self.agent_name

        if self.capability_type:
            result["capability_type"] = self.capability_type

        if self.tool_name is not None:
            result["tool_name"] = self.tool_name

        if self.original_query is not None:
            result["original_query"] = self.original_query

        if self.reversible is not None:
            result["reversible"] = self.reversible

        if self.confirmation_required is not None:
            result["confirmation_required"] = self.confirmation_required

        result["action_contract_version"] = ACTION_CONTRACT_VERSION

        return result

    def as_dict(self) -> dict[str, Any]:
        """Return a stable serializable representation."""

        return {
            "action_contract_version": ACTION_CONTRACT_VERSION,
            "action_id": self.action_id,
            "execution_id": self.execution_id,
            "plan_id": self.plan_id,
            "step_id": self.step_id,
            "agent_name": self.agent_name,
            "capability_type": self.capability_type,
            "tool_name": self.tool_name,
            "original_query": self.original_query,
            "reversible": self.reversible,
            "confirmation_required": self.confirmation_required,
        }

    @staticmethod
    def _clean(value: Any) -> str | None:
        if value is None:
            return None

        text = str(value).strip()

        return text or None

    @staticmethod
    def _optional_bool(value: Any) -> bool | None:
        if value is None:
            return None

        if isinstance(value, bool):
            return value

        if isinstance(value, str):
            normalized = value.strip().lower()

            if normalized in {"true", "1", "yes"}:
                return True

            if normalized in {"false", "0", "no"}:
                return False

        return None
