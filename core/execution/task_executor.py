from __future__ import annotations

from core.execution.improvement_contract import ImprovementSpec

"""
Compatibility boundary for specialized improvement execution.

This component is intentionally NOT a generic task executor.

It may only report successful execution when a real governed
improvement handler has been supplied. Without such a handler,
improvements are explicitly NOT EXECUTED.

This prevents fabricated "completed" results from entering the
self-improvement pipeline.
"""


from typing import Any, Callable, Optional
import time


class TaskExecutor:
    """
    Compatibility adapter for specialized improvement execution.

    The class name is retained temporarily so existing construction
    sites remain stable during architecture convergence.

    No default/simulated execution exists.
    """

    def __init__(
        self,
        handler: Optional[Callable[[str], Any]] = None,
    ) -> None:
        self._handler = handler
        print("[TaskExecutor] Ready (governed handler required)")

    def set_handler(
        self,
        handler: Optional[Callable[[dict], Any]],
    ) -> None:
        """Attach or replace the governed improvement handler."""
        self._handler = handler

    # ---------------------------------------------------------
    # EXECUTE
    # ---------------------------------------------------------

    def execute(
        self,
        task: str | dict,
    ) -> dict:

        started = time.time()

        if isinstance(task, dict):

            try:
                spec = ImprovementSpec.from_dict(
                    task
                )

            except Exception as exc:

                return {
                    "task": task,
                    "status": "rejected",
                    "action": "improvement_execution",
                    "details": (
                        f"Invalid ImprovementSpec: {exc}"
                    ),
                    "execution_authority": "governed",
                    "mutation_performed": False,
                    "duration_ms": int(
                        (time.time() - started) * 1000
                    ),
                }

        elif isinstance(task, str):

            spec = ImprovementSpec.unsupported(
                improvement=task,
                target_system="unknown",
            )

        else:

            return {
                "task": task,
                "status": "rejected",
                "action": "improvement_execution",
                "details": (
                    "Improvement must be a string "
                    "or ImprovementSpec dictionary."
                ),
                "execution_authority": "governed",
                "mutation_performed": False,
                "duration_ms": int(
                    (time.time() - started) * 1000
                ),
            }

        task_text = spec.improvement

        if not task_text.strip():

            return {
                "task": task_text,
                "status": "rejected",
                "action": "improvement_execution",
                "details": (
                    "Improvement must not be empty."
                ),
                "execution_authority": "governed",
                "mutation_performed": False,
                "duration_ms": int(
                    (time.time() - started) * 1000
                ),
            }

        if self._handler is None:

            return {
                "task": task_text,
                "status": "not_executed",
                "action": "improvement_execution",
                "details": (
                    "No governed improvement capability "
                    "is configured. The improvement was "
                    "not executed."
                ),
                "execution_authority": "governed",
                "mutation_performed": False,
                "target_system": spec.target_system,
                "capability": spec.capability,
                "execution_mode": spec.execution_mode,
                "duration_ms": int(
                    (time.time() - started) * 1000
                ),
            }

        if spec.execution_mode == "unsupported":

            return {
                "task": task_text,
                "status": "not_executed",
                "action": "improvement_execution",
                "details": (
                    "Improvement has no supported "
                    "execution capability. The improvement "
                    "was not executed."
                ),
                "execution_authority": "governed",
                "mutation_performed": False,
                "target_system": spec.target_system,
                "capability": spec.capability,
                "execution_mode": spec.execution_mode,
                "duration_ms": int(
                    (time.time() - started) * 1000
                ),
            }

        if spec.execution_mode == "governed_tool":

            metadata = spec.metadata

            tool_name = str(
                metadata.get(
                    "tool_name",
                    "",
                )
            ).strip()

            description = str(
                metadata.get(
                    "description",
                    "",
                )
            ).strip()

            if not tool_name or not description:

                return {
                    "task": task_text,
                    "status": "rejected",
                    "action": "tool_creation",
                    "details": (
                        "Governed tool creation requires "
                        "tool_name and description."
                    ),
                    "execution_authority": "governed",
                    "mutation_performed": False,
                    "target_system": spec.target_system,
                    "capability": spec.capability,
                    "execution_mode": spec.execution_mode,
                    "duration_ms": int(
                        (time.time() - started) * 1000
                    ),
                }

        try:

            handler_result = self._handler(
                spec.to_dict()
            )

            if isinstance(handler_result, dict):

                status = str(
                    handler_result.get(
                        "status",
                        "completed",
                    )
                )

                mutation = bool(
                    handler_result.get(
                        "mutation_performed",
                        status == "success",
                    )
                )

                return {
                    "task": task_text,
                    "status": status,
                    "action": (
                        "tool_creation"
                        if spec.execution_mode == "governed_tool"
                        else "improvement_execution"
                    ),
                    "details": str(
                        handler_result.get(
                            "data",
                            handler_result.get(
                                "details",
                                "",
                            ),
                        )
                    ),
                    "execution_authority": "governed",
                    "mutation_performed": mutation,
                    "target_system": spec.target_system,
                    "capability": spec.capability,
                    "execution_mode": spec.execution_mode,
                    "handler_result": handler_result,
                    "duration_ms": int(
                        (time.time() - started) * 1000
                    ),
                }

            return {
                "task": task_text,
                "status": "completed",
                "action": "improvement_execution",
                "details": str(handler_result),
                "execution_authority": "governed",
                "mutation_performed": True,
                "target_system": spec.target_system,
                "capability": spec.capability,
                "execution_mode": spec.execution_mode,
                "handler_result": handler_result,
                "duration_ms": int(
                    (time.time() - started) * 1000
                ),
            }

        except Exception as exc:

            return {
                "task": task_text,
                "status": "failed",
                "action": "improvement_execution",
                "details": (
                    f"Governed improvement handler failed: {exc}"
                ),
                "execution_authority": "governed",
                "mutation_performed": False,
                "target_system": spec.target_system,
                "capability": spec.capability,
                "execution_mode": spec.execution_mode,
                "duration_ms": int(
                    (time.time() - started) * 1000
                ),
            }

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:
        return {
            "status": "ready",
            "handler_configured": self._handler is not None,
            "execution_mode": (
                "governed_handler"
                if self._handler is not None
                else "fail_closed"
            ),
        }
