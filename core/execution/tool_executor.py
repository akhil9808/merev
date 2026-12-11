"""
Nexora AI OS â€” ToolExecutor

Canonical execution boundary between AgentLoop and ToolRegistry.

Responsibilities:
- receive a selected tool execution request
- delegate execution to the provided ToolRegistry
- provide a stable execution interface for future policy,
  permission, sandbox, retry, and lifecycle controls

This layer must remain thin during the initial migration.
ToolRegistry continues to own tool discovery, creation, loading,
and low-level tool dispatch.
"""

from dataclasses import replace

from core.execution.action_contract import ActionIdentity
from core.execution.action_journal import ActionJournal
from core.execution.confirmation_policy import ConfirmationPolicy


class ToolExecutor:

    def __init__(
        self,
        tool_registry,
        permission_manager=None,
        action_journal=None,
        confirmation_policy=None,
        confirmation_handler=None,
        event_bus=None,
    ):
        if tool_registry is None:
            raise ValueError(
                "ToolExecutor requires a tool_registry"
            )

        self.tool_registry = tool_registry
        self._permission_manager = permission_manager
        self._action_journal = action_journal
        self._confirmation_policy = (
            confirmation_policy
            if confirmation_policy is not None
            else ConfirmationPolicy()
        )
        self._confirmation_handler = confirmation_handler
        self._event_bus = event_bus
        self._recent_failures = {}

    def _emit_tool_event(self, topic: str, payload: dict) -> None:
        if self._event_bus is None or not hasattr(self._event_bus, "publish"):
            return
        try:
            self._event_bus.publish(topic, payload)
        except Exception:
            pass

    def should_skip(
        self,
        tool_name: str,
    ) -> bool:
        """
        Return True when a tool has reached the repeated
        failure threshold within the active failure window.

        Expired failure state is cleared automatically.
        """

        import time

        failure = self._recent_failures.get(
            tool_name
        )

        if failure is None:
            return False

        _, count, timestamp = failure

        if time.time() - timestamp > 60:
            self._recent_failures.pop(
                tool_name,
                None,
            )
            return False

        return count >= 3

    def get_failure(
        self,
        tool_name: str,
    ):
        """
        Return the latest tracked failure for a tool.
        """

        return self._recent_failures.get(
            tool_name
        )

    def record_failure(
        self,
        tool_name: str,
        error_message: str,
    ):
        """
        Record a tool execution failure.
        """

        import time

        if tool_name in self._recent_failures:

            last_error, count, _ = (
                self._recent_failures[
                    tool_name
                ]
            )

            if last_error == error_message:

                self._recent_failures[
                    tool_name
                ] = (
                    error_message,
                    count + 1,
                    time.time(),
                )

            else:

                self._recent_failures[
                    tool_name
                ] = (
                    error_message,
                    1,
                    time.time(),
                )

        else:

            self._recent_failures[
                tool_name
            ] = (
                error_message,
                1,
                time.time(),
            )

    def record_success(
        self,
        tool_name: str,
    ):
        """
        Clear tracked failures after successful execution.
        """

        self._recent_failures.pop(
            tool_name,
            None,
        )

    def _ensure_action_journal(self):
        """
        Return the configured canonical ActionJournal.

        The journal is observational only. Lazy construction is used only
        when composition has not explicitly supplied an instance.
        """
        if self._action_journal is None:
            self._action_journal = ActionJournal()

        return self._action_journal

    def _build_action_identity(
        self,
        execution_context,
        tool_name: str,
    ):
        """
        Normalize the existing ExecutionContext into canonical action
        identity and attach the selected tool name.
        """
        identity = ActionIdentity.from_execution_context(
            execution_context
        )

        if identity.tool_name != tool_name:
            identity = replace(
                identity,
                tool_name=tool_name,
            )

        return identity

    def _journal_phase(
        self,
        identity,
        phase: str,
        data=None,
    ) -> None:
        """
        Record one observational lifecycle phase.

        Journal failures never become authorization or execution failures.
        """
        try:
            self._ensure_action_journal().append(
                identity.action_id,
                phase,
                data=data,
            )
        except Exception:
            return

    def _confirmation_decision(
        self,
        action_identity,
        effective_capability: str,
    ):
        """
        Evaluate confirmation policy against the effective provider
        capability while preserving the canonical ActionIdentity.

        The derived policy identity is observational and does not replace
        the canonical action identity.
        """
        policy_identity = replace(
            action_identity,
            capability_type=effective_capability,
        )

        return (
            self._confirmation_policy.evaluate(
                policy_identity
            ),
            policy_identity,
        )

    def _obtain_confirmation(
        self,
        policy_identity,
        decision,
    ) -> bool:
        """
        Obtain explicit human confirmation when policy requires it.

        No handler means confirmation is unavailable and the action is
        blocked. Handler exceptions fail closed.
        """
        if decision.decision != "confirm":
            return False

        handler = self._confirmation_handler

        if handler is None:
            return False

        try:
            return bool(
                handler(
                    policy_identity,
                    decision,
                )
            )
        except Exception:
            return False

    def execute(
        self,
        tool_name: str,
        input_data: str,
        description: str = "",
        *,
        execution_runtime=None,
        execution_context=None,
        resource_policy=None,
    ) -> dict:
        """
        Execute a tool through the configured ToolRegistry
        and return a normalized response.

        When a canonical execution runtime and context are
        supplied, resource policy enforcement occurs before
        ToolRegistry dispatch.

        ToolExecutor does not own or create execution runtime
        state. AgentLoop remains the canonical lifecycle owner.
        """

        if (
            execution_runtime is None
            and execution_context is None
        ):
            raise ValueError(
                "execution_runtime and execution_context are required "
                "for canonical tool execution"
            )

        if (
            execution_runtime is None
            and execution_context is not None
        ):
            raise ValueError(
                "execution_runtime is required when "
                "execution_context is provided"
            )

        if (
            execution_runtime is not None
            and execution_context is None
        ):
            raise ValueError(
                "execution_context is required when "
                "execution_runtime is provided"
            )

        action_identity = self._build_action_identity(
            execution_context,
            tool_name,
        )

        self._journal_phase(
            action_identity,
            "created",
            {
                "tool_name": tool_name,
                "requested_capability": (
                    execution_context.capability_type
                ),
                "agent_name": action_identity.agent_name,
                "plan_id": action_identity.plan_id,
                "step_id": action_identity.step_id,
            },
        )

        if self._permission_manager is None:
            self._journal_phase(
                action_identity,
                "cancelled",
                {
                    "reason": "permission_manager_not_configured",
                },
            )

            return {
                "status": "error",
                "output": (
                    "[AUTHORIZATION DENIED] "
                    "Canonical permission authority is not configured."
                ),
            }

        agent_name = (
            execution_context.metadata.get("worker_name")
            or execution_context.metadata.get("agent_name")
            or execution_context.metadata.get("worker_name")
        )

        if not agent_name:
            self._journal_phase(
                action_identity,
                "cancelled",
                {
                    "reason": "missing_agent_identity",
                },
            )

            return {
                "status": "error",
                "output": (
                    "[AUTHORIZATION DENIED] "
                    "Execution context has no agent identity."
                ),
            }

        requested_capability = execution_context.capability_type

        if not requested_capability:
            self._journal_phase(
                action_identity,
                "cancelled",
                {
                    "reason": "missing_requested_capability",
                },
            )

            return {
                "status": "error",
                "output": (
                    "[AUTHORIZATION DENIED] "
                    "Execution context has no capability."
                ),
            }

        # Provider-declared capability takes precedence over the generic
        # tool gateway capability. This is metadata-driven: there is no
        # hard-coded tool-name -> permission mapping in the executor.
        declared_capability = self.tool_registry.get_required_capability(
            tool_name
        )

        # Production providers must explicitly declare their capability.
        # Do not silently fall back to the generic execution capability.
        if not declared_capability:
            self._journal_phase(
                action_identity,
                "cancelled",
                {
                    "reason": "tool_provider_missing_declared_capability",
                    "tool_name": tool_name,
                },
            )

            return {
                "status": "error",
                "output": (
                    "[AUTHORIZATION DENIED] "
                    "Tool provider has no declared capability: "
                    f"{tool_name}"
                ),
            }

        effective_capability = declared_capability

        permission_allowed = (
            self._permission_manager.validate_capability(
                agent_name,
                effective_capability,
            )
        )

        if not permission_allowed:
            self._journal_phase(
                action_identity,
                "cancelled",
                {
                    "reason": "permission_denied",
                    "effective_capability": effective_capability,
                },
            )

            return {
                "status": "error",
                "output": (
                    "[AUTHORIZATION DENIED] "
                    f"Permission denied for {agent_name}: "
                    f"{effective_capability}"
                ),
            }

        self._journal_phase(
            action_identity,
            "authorized",
            {
                "effective_capability": effective_capability,
                "declared_capability": declared_capability,
            },
        )

        try:
            confirmation_decision, policy_identity = (
                self._confirmation_decision(
                    action_identity,
                    effective_capability,
                )
            )
        except Exception as exc:
            self._journal_phase(
                action_identity,
                "confirmation_required",
                {
                    "decision": "blocked",
                    "reason": "confirmation_policy_error",
                    "error_type": type(exc).__name__,
                },
            )

            self._journal_phase(
                action_identity,
                "cancelled",
                {
                    "reason": "confirmation_policy_error",
                },
            )

            return {
                "status": "error",
                "output": (
                    "[CONFIRMATION BLOCKED] "
                    "Confirmation policy evaluation failed."
                ),
            }

        if confirmation_decision.decision == "never_auto":
            self._journal_phase(
                action_identity,
                "confirmation_required",
                {
                    "decision": confirmation_decision.decision,
                    "risk_class": confirmation_decision.risk_class,
                    "reason": confirmation_decision.reason,
                    "policy_version": (
                        confirmation_decision.policy_version
                    ),
                },
            )

            self._journal_phase(
                action_identity,
                "cancelled",
                {
                    "reason": "never_auto_policy",
                    "risk_class": confirmation_decision.risk_class,
                },
            )

            return {
                "status": "error",
                "output": (
                    "[CONFIRMATION BLOCKED] "
                    "This action is classified as high-risk and "
                    "cannot be auto-confirmed."
                ),
            }

        if confirmation_decision.decision == "confirm":
            self._journal_phase(
                action_identity,
                "confirmation_required",
                {
                    "decision": confirmation_decision.decision,
                    "risk_class": confirmation_decision.risk_class,
                    "reason": confirmation_decision.reason,
                    "policy_version": (
                        confirmation_decision.policy_version
                    ),
                },
            )

            confirmed = self._obtain_confirmation(
                policy_identity,
                confirmation_decision,
            )

            if not confirmed:
                self._journal_phase(
                    action_identity,
                    "cancelled",
                    {
                        "reason": "confirmation_not_granted",
                        "risk_class": confirmation_decision.risk_class,
                    },
                )

                return {
                    "status": "error",
                    "output": (
                        "[CONFIRMATION REQUIRED] "
                        "Human confirmation was not granted."
                    ),
                }

            self._journal_phase(
                action_identity,
                "confirmed",
                {
                    "risk_class": confirmation_decision.risk_class,
                    "policy_version": (
                        confirmation_decision.policy_version
                    ),
                },
            )

        if execution_runtime is not None:

            enforcement = (
                execution_runtime.enforce_resource_policy(
                    execution_context,
                    policy=resource_policy,
                )
            )

            if not enforcement.allowed:

                reason = (
                    enforcement.reason
                    or "Execution denied by resource policy"
                )

                self._journal_phase(
                    action_identity,
                    "cancelled",
                    {
                        "reason": "resource_policy_denied",
                        "detail": reason,
                    },
                )

                return {
                    "status": "error",
                    "output": (
                        "[RESOURCE POLICY DENIED] "
                        f"{reason}"
                    ),
                    "enforcement": enforcement,
                }

        self._journal_phase(
            action_identity,
            "execution_started",
            {
                "tool_name": tool_name,
            },
        )
        self._emit_tool_event(
            "tool.start",
            {"tool_name": tool_name, "action_id": getattr(action_identity, "action_id", "")},
        )

        try:
            response = self.tool_registry.execute(
                tool_name,
                input_data,
                description=description,
            )
        except Exception as exc:
            self._journal_phase(
                action_identity,
                "execution_failed",
                {
                    "tool_name": tool_name,
                    "error_type": type(exc).__name__,
                },
            )
            self._emit_tool_event(
                "tool.complete",
                {"tool_name": tool_name, "status": "error", "error": type(exc).__name__},
            )
            raise

        normalized = self._normalize_response(
            response
        )
        self._emit_tool_event(
            "tool.complete",
            {
                "tool_name": tool_name,
                "status": normalized.get("status") if isinstance(normalized, dict) else "success",
            },
        )

        self._journal_phase(
            action_identity,
            "execution_succeeded",
            {
                "tool_name": tool_name,
                "result_status": (
                    normalized.get("status")
                    if isinstance(normalized, dict)
                    else None
                ),
            },
        )

        return normalized

    def _normalize_response(
        self,
        response,
    ) -> dict:
        """
        Normalize ToolRegistry responses into a stable
        status/output structure.
        """

        if isinstance(
            response,
            dict,
        ):
            output = response.get(
                "data",
                str(response),
            )

            status = response.get(
                "status",
                "success",
            )

        elif isinstance(
            response,
            list,
        ):
            output = "\n".join(
                str(item)
                for item in response[:10]
            )

            status = "success"

        else:
            output = str(
                response
            )

            status = "success"

        return {
            "status": status,
            "output": output,
        }
