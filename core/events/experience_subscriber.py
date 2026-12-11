"""
Canonical EventBus integration for NAOA-008 Experience.

TASK_STARTED opens an evidence-backed Experience.
TASK_COMPLETED / TASK_FAILED close that same Experience
when the canonical task/correlation identity matches.

This subscriber does not own task execution, planning,
decision-making, authorization, or event publication.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from core.events.schemas import Event, EventType
from core.memory_hub import MemoryHub
from core.episodic.episodic_engine import EpisodicEngine


class ExperienceEventSubscriber:

    SUPPORTED_EVENT_TYPES = frozenset(
        {
            EventType.TASK_STARTED,
            EventType.TASK_COMPLETED,
            EventType.PLAN_CREATED,
            EventType.TASK_FAILED,
            EventType.STEP_COMPLETED,
            EventType.STEP_FAILED,
            EventType.REFLECTION_COMPLETED,
        }
    )

    def __init__(
        self,
        event_bus: Any,
        episodic_engine: EpisodicEngine,
        memory_hub: MemoryHub | None = None,
    ) -> None:

        self._event_bus = event_bus
        self._episodic_engine = episodic_engine
        self._memory_hub = memory_hub
        self._registered = False

    def register(self) -> bool:

        if self._registered:
            return True

        started = self._event_bus.subscribe(
            "task.start",
            self.handle_event,
        )

        completed = self._event_bus.subscribe(
            "task.complete",
            self.handle_event,
        )

        planned = self._event_bus.subscribe(
            "plan.created",
            self.handle_event,
        )

        failed = self._event_bus.subscribe(
            "task.fail",
            self.handle_event,
        )

        reflected = self._event_bus.subscribe(
            "reflection.complete",
            self.handle_event,
        )

        if not (
            started
            and completed
            and planned
            and failed
            and reflected
        ):

            if started:
                self._event_bus.unsubscribe(
                    "task.start",
                    self.handle_event,
                )

            if completed:
                self._event_bus.unsubscribe(
                    "task.complete",
                    self.handle_event,
                )

            if planned:
                self._event_bus.unsubscribe(
                    "plan.created",
                    self.handle_event,
                )

            if failed:
                self._event_bus.unsubscribe(
                    "task.fail",
                    self.handle_event,
                )

            if reflected:
                self._event_bus.unsubscribe(
                    "reflection.complete",
                    self.handle_event,
                )

            return False

        self._registered = True

        return True

    def unregister(self) -> bool:

        if not self._registered:
            return True

        started = self._event_bus.unsubscribe(
            "task.start",
            self.handle_event,
        )

        completed = self._event_bus.unsubscribe(
            "task.complete",
            self.handle_event,
        )

        failed = self._event_bus.unsubscribe(
            "task.fail",
            self.handle_event,
        )

        planned = self._event_bus.unsubscribe(
            "plan.created",
            self.handle_event,
        )

        if (
            started
            and completed
            and planned
            and failed
        ):

            self._registered = False
            return True

        return False

    @staticmethod
    def _provenance(
        event: Event,
    ) -> dict:

        return {
            "event_id":
                str(event.event_id),

            "event_type":
                event.event_type.value,

            "task_id":
                str(event.task_id),

            "session_id":
                str(event.session_id),

            "correlation_id":
                str(event.correlation_id),

            "causation_id":
                str(event.causation_id),

            "producer":
                event.producer,
        }

    @staticmethod
    def _event_evidence(
        event: Event,
    ) -> dict:

        return {
            "provenance":
                ExperienceEventSubscriber._provenance(
                    event
                ),

            "payload":
                dict(event.payload),
        }

    def _event_already_recorded(
        self,
        event: Event,
    ) -> bool:

        event_id = str(
            event.event_id
        )

        for existing in self._episodic_engine.store.get_all():

            provenance = (
                existing.get("provenance")
                or {}
            )

            events = list(
                provenance.get("events", [])
            )

            for item in events:
                if (
                    isinstance(item, dict)
                    and item.get("event_id") == event_id
                ):
                    return True

        return False

    def _handle_start(
        self,
        event: Event,
    ) -> None:

        payload = dict(event.payload)

        task_name = (
            payload.get("task_name")
            or "Runtime task"
        )

        provenance = (
            self._provenance(event)
        )

        existing = (
            self._episodic_engine.find_open_experience(
                task_id=str(event.task_id),
                correlation_id=str(
                    event.correlation_id
                ),
            )
        )

        if existing is not None:
            return

        self._episodic_engine.remember(
            title=task_name,
            description=(
                f"Runtime task started: "
                f"{task_name}"
            ),
            concepts=[],
            outcome="",
            importance="normal",
            experience_id=str(
                uuid4()
            ),
            evidence={
                "events": [
                    self._event_evidence(
                        event
                    )
                ]
            },
            context={
                "task_id":
                    str(event.task_id),

                "session_id":
                    str(event.session_id),

                "runtime_id":
                    payload.get(
                        "runtime_id"
                    ),

                "workspace_path":
                    payload.get(
                        "workspace_path"
                    ),
            },
            action={
                "task_id":
                    payload.get(
                        "task_id"
                    ),

                "task_name":
                    task_name,
            },
            execution_location=payload.get(
                "workspace_path"
            ),
            actual_result=None,
            provenance={
                **provenance,
                "events": [
                    provenance
                ],
            },
            experience_status="started",
        )

    def _handle_plan_created(
        self,
        event: Event,
    ) -> None:

        current = self._episodic_engine.find_open_experience(
            task_id=str(event.task_id),
            correlation_id=str(event.correlation_id),
        )

        # Planning evidence belongs to the existing Experience.
        # Never create a separate Experience for PLAN_CREATED.
        if current is None:
            return

        plan_provenance = self._provenance(event)
        plan_evidence = self._event_evidence(event)

        # Canonical event delivery may be retried. Preserve one
        # historical evidence entry per event_id.
        existing_provenance = dict(
            current.get(
                'provenance'
            )
            or {}
        )

        existing_events = list(
            existing_provenance.get(
                'events',
                []
            )
        )

        if any(
            item.get('event_id') == plan_provenance['event_id']
            for item in existing_events
            if isinstance(item, dict)
        ):
            return

        existing_events.append(
            plan_provenance
        )

        evidence = dict(
            current.get(
                'evidence'
            )
            or {}
        )

        events = list(
            evidence.get(
                'events',
                []
            )
        )

        events.append(
            plan_evidence
        )

        existing_provenance['events'] = existing_events

        self._episodic_engine.update_experience(
            current['experience_id'],
            {
                'evidence': {
                    **evidence,
                    'events': events,
                },
                'provenance': existing_provenance,
            }
        )


    def _handle_terminal(
        self,
        event: Event,
    ) -> None:

        payload = dict(event.payload)

        failed = (
            event.event_type
            is EventType.TASK_FAILED
        )

        outcome = (
            "failed"
            if failed
            else "completed"
        )

        current = (
            self._episodic_engine.find_open_experience(
                task_id=str(event.task_id),
                correlation_id=str(
                    event.correlation_id
                ),
            )
        )

        terminal_provenance = (
            self._provenance(event)
        )

        terminal_evidence = (
            self._event_evidence(event)
        )

        # A canonical event may be delivered more than once.
        # Never create or append duplicate historical evidence
        # for the same event_id.
        for existing in self._episodic_engine.store.get_all():
            existing_provenance = (
                existing.get("provenance")
                or {}
            )

            existing_events = list(
                existing_provenance.get(
                    "events",
                    []
                )
            )

            if any(
                item.get("event_id")
                == terminal_provenance["event_id"]
                for item in existing_events
                if isinstance(item, dict)
            ):
                return

        if current is None:

            task_name = (
                payload.get(
                    "task_name"
                )
                or "Runtime task"
            )

            self._episodic_engine.remember(
                title=task_name,
                description=(
                    f"Runtime task {outcome}: "
                    f"{task_name}"
                ),
                concepts=[],
                outcome=outcome,
                importance="normal",
                experience_id=str(
                    uuid4()
                ),
                evidence={
                    "events": [
                        terminal_evidence
                    ]
                },
                context={
                    "task_id":
                        str(event.task_id),

                    "session_id":
                        str(event.session_id),

                    "runtime_id":
                        payload.get(
                            "runtime_id"
                        ),

                    "workspace_path":
                        payload.get(
                            "workspace_path"
                        ),
                },
                action={
                    "task_id":
                        payload.get(
                            "task_id"
                        ),

                    "task_name":
                        task_name,
                },
                execution_location=payload.get(
                    "workspace_path"
                ),
                actual_result={
                    "status":
                        payload.get(
                            "status"
                        ),

                    "error_message":
                        payload.get(
                            "error_message",
                            "",
                        ),

                    "completed_at":
                        payload.get(
                            "completed_at",
                            0.0,
                        ),

                    "failed_at":
                        payload.get(
                            "failed_at",
                            0.0,
                        ),
                },
                provenance={
                    **terminal_provenance,
                    "events": [
                        terminal_provenance
                    ],
                },
                experience_status=outcome,
            )

            return

        evidence = dict(
            current.get(
                "evidence"
            )
            or {}
        )

        events = list(
            evidence.get(
                "events",
                []
            )
        )

        events.append(
            terminal_evidence
        )

        provenance = dict(
            current.get(
                "provenance"
            )
            or {}
        )

        provenance_events = list(
            provenance.get(
                "events",
                []
            )
        )

        provenance_events.append(
            terminal_provenance
        )

        provenance.update(
            terminal_provenance
        )

        provenance["events"] = (
            provenance_events
        )

        self._episodic_engine.update_experience(
            current["experience_id"],
            {
                "description": (
                    f"Runtime task {outcome}: "
                    f"{current.get('title', 'Runtime task')}"
                ),

                "outcome":
                    outcome,

                "actual_result": {
                    "status":
                        payload.get(
                            "status"
                        ),

                    "error_message":
                        payload.get(
                            "error_message",
                            "",
                        ),

                    "completed_at":
                        payload.get(
                            "completed_at",
                            0.0,
                        ),

                    "failed_at":
                        payload.get(
                            "failed_at",
                            0.0,
                        ),
                },

                "evidence":
                    {
                        **evidence,
                        "events":
                            events,
                    },

                "provenance":
                    provenance,

                "execution_location":
                    payload.get(
                        "workspace_path"
                    ),

                "experience_status":
                    outcome,
            }
        )

    @staticmethod
    def _serialize_reflection(
        value,
    ):

        from dataclasses import asdict, is_dataclass

        if is_dataclass(value):
            return {
                str(key):
                ExperienceEventSubscriber._serialize_reflection(
                    item
                )
                for key, item in asdict(value).items()
            }

        if isinstance(value, dict):
            return {
                str(key):
                ExperienceEventSubscriber._serialize_reflection(
                    item
                )
                for key, item in value.items()
            }

        if isinstance(value, (list, tuple)):
            return [
                ExperienceEventSubscriber._serialize_reflection(
                    item
                )
                for item in value
            ]

        return value

    def _handle_step(
        self,
        event: Event,
    ) -> None:
        """
        Persist stable semantic step evidence on the active episode.

        Event identity provides idempotency. Semantic step text does not:
        legitimate executions may contain the same step more than once.
        Runtime identifiers remain provenance metadata and are deliberately
        excluded from the reusable action sequence.
        """

        if self._event_already_recorded(event):
            return

        current = self._episodic_engine.find_experience(
            task_id=str(event.task_id),
            correlation_id=str(event.correlation_id),
        )

        if current is None:
            return

        payload = event.payload or {}
        step = payload.get("step")

        if not isinstance(step, str):
            return

        step_value = step.strip()

        if not step_value:
            return

        existing_actions = current.get("actions") or []

        if isinstance(existing_actions, str):
            existing_actions = [existing_actions]

        actions = [
            str(value).strip()
            for value in existing_actions
            if str(value).strip()
        ]

        actions.append(step_value)

        provenance = dict(
            current.get("provenance") or {}
        )

        provenance_events = list(
            provenance.get("events", [])
        )

        provenance_events.append(
            self._provenance(event)
        )

        provenance["events"] = provenance_events

        evidence = dict(
            current.get("evidence") or {}
        )

        evidence_events = list(
            evidence.get("events", [])
        )

        evidence_events.append(
            self._event_evidence(event)
        )

        evidence["events"] = evidence_events

        updates = {
            "actions": actions,
            "evidence": evidence,
            "provenance": provenance,
        }

        tool = payload.get("tool")

        if tool:
            updates["last_tool"] = str(tool).strip()

        self._episodic_engine.update_experience(
            current["experience_id"],
            updates,
        )

    def _handle_reflection(
        self,
        event: Event,
    ) -> None:

        if self._event_already_recorded(event):
            return

        reflection = event.payload.get(
            "reflection"
        )

        if reflection is None:
            return

        current = self._episodic_engine.find_experience(
            task_id=str(event.task_id),
            correlation_id=str(event.correlation_id),
        )

        if current is None:
            return

        serialized = self._serialize_reflection(
            reflection
        )

        quality = None
        failure = None
        observations = []

        if isinstance(serialized, dict):
            quality = serialized.get("quality_score")
            failure = serialized.get("failure_analysis")
            observations = list(
                serialized.get("observations", []) or []
            )

        evidence = dict(
            current.get("evidence") or {}
        )

        events = list(
            evidence.get("events", [])
        )

        events.append({
            "provenance": self._provenance(event),
            "payload": {
                "reflection": serialized
            },
        })

        provenance = dict(
            current.get("provenance") or {}
        )

        provenance_events = list(
            provenance.get("events", [])
        )

        provenance_event = self._provenance(event)
        provenance_events.append(provenance_event)
        provenance["events"] = provenance_events

        experience_update = {
            "quality": quality,
            "reflection": serialized,
            "learned": {
                "failure_analysis": failure,
                "observations": observations,
            },
            "evidence": {
                **evidence,
                "events": events,
            },
            "provenance": provenance,
        }

        capability = None
        tool_id = None

        if isinstance(serialized, dict):
            capability = serialized.get("capability_type")
            tool_id = serialized.get("tool_id")

            if capability:
                experience_update["capability"] = capability

            if tool_id:
                experience_update["tool_id"] = tool_id

        self._episodic_engine.update_experience(
            current["experience_id"],
            experience_update,
        )

        # Synthesis is deliberately scoped.  If the reflection does
        # not identify a capability or tool, do not synthesize across
        # unrelated episodic experiences.
        if capability or tool_id:
            candidate = (
                self._episodic_engine.synthesize_lesson_candidate(
                    capability=capability,
                    tool_id=tool_id,
                )
            )

            if candidate is not None:
                self._episodic_engine.stage_lesson_candidate(
                    candidate,
                    self._memory_hub,
                )

    def handle_event(
        self,
        event: Event,
    ) -> None:

        if (
            event.event_type
            not in self.SUPPORTED_EVENT_TYPES
        ):
            return

        if (
            event.event_type
            is EventType.TASK_STARTED
        ):
            self._handle_start(
                event
            )
            return

        if event.event_type in {
            EventType.STEP_COMPLETED,
            EventType.STEP_FAILED,
        }:
            self._handle_step(
                event
            )
            return

        if (
            event.event_type
            is EventType.REFLECTION_COMPLETED
        ):
            self._handle_reflection(
                event
            )
            return

        if event.event_type is EventType.PLAN_CREATED:
            self._handle_plan_created(
                event
            )
            return

        self._handle_terminal(
            event
        )
