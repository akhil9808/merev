import re
from core.planning.goal_decomposer import (
    GoalDecomposer
)

from core.planning.priority_engine import (
    PriorityEngine
)

from core.planning.task_graph import (
    TaskGraph
)
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence, Tuple
from uuid import uuid4

# ---------------------------------------------------------
# CANONICAL PLANNING CONTRACTS
# ---------------------------------------------------------

@dataclass(frozen=True)
class PlanStep:
    """
    Immutable canonical unit of planned work.

    A PlanStep describes what must be accomplished and the
    abstract capability required to accomplish it. It does
    not bind execution to a concrete tool or provider.
    """

    step_id: str
    task: str
    original_query: str
    capability: str
    dependencies: Tuple[str, ...] = ()
    parallel_eligible: bool = False
    retry_limit: int = 0
    fallback_step_id: str | None = None
    inputs: Mapping[str, Any] = field(default_factory=dict)
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if not self.step_id.strip():
            raise ValueError(
                "PlanStep.step_id must not be empty"
            )

        if not self.task.strip():
            raise ValueError(
                "PlanStep.task must not be empty"
            )

        if not self.original_query.strip():
            raise ValueError(
                "PlanStep.original_query must not be empty"
            )

        if not self.capability.strip():
            raise ValueError(
                "PlanStep.capability must not be empty"
            )

        if self.retry_limit < 0:
            raise ValueError(
                "PlanStep.retry_limit must be >= 0"
            )

        if self.step_id in self.dependencies:
            raise ValueError(
                "PlanStep cannot depend on itself"
            )


@dataclass(frozen=True)
class Plan:
    """
    Immutable canonical execution plan.

    The Plan contains the complete set of PlanStep nodes
    required to satisfy a validated task.
    """

    plan_id: str
    goal: str
    steps: Tuple[PlanStep, ...]
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if not self.plan_id.strip():
            raise ValueError(
                "Plan.plan_id must not be empty"
            )

        if not self.goal.strip():
            raise ValueError(
                "Plan.goal must not be empty"
            )

        if not self.steps:
            raise ValueError(
                "Plan must contain at least one step"
            )

        step_ids = [
            step.step_id
            for step in self.steps
        ]

        if len(step_ids) != len(set(step_ids)):
            raise ValueError(
                "Plan step IDs must be unique"
            )


@dataclass(frozen=True)
class PlanCostEstimate:
    """
    Provider-agnostic estimate of plan execution cost.
    """

    step_count: int
    estimated_model_calls: int
    parallel_step_count: int
    retry_budget: int

    def __post_init__(self):
        if self.step_count < 0:
            raise ValueError(
                "step_count must be >= 0"
            )

        if self.estimated_model_calls < 0:
            raise ValueError(
                "estimated_model_calls must be >= 0"
            )

        if self.parallel_step_count < 0:
            raise ValueError(
                "parallel_step_count must be >= 0"
            )

        if self.retry_budget < 0:
            raise ValueError(
                "retry_budget must be >= 0"
            )


# ---------------------------------------------------------
# WORKER KEYWORD MAP
#
# Maps registered worker names to the task-name keywords
# that should trigger them. This lives in PlanningEngine
# so routing logic stays in the planning layer, not
# scattered across cognition or execution.
#
# Rules:
#   - Keys must exactly match registered worker names.
#   - Values are lowercased substrings matched against
#     the lowercased task string.
#   - Order in this dict determines fallback priority
#     when no keyword match is found.
# ---------------------------------------------------------

_WORKER_KEYWORD_MAP = {
    "research_worker": [
        "research",
        "retrieval",
        "memory",
        "knowledge",
        "expand",
        "explore",
    ],
    "analysis_worker": [
        "analys",
        "reasoning",
        "cognition",
        "strengthen",
        "evaluate",
        "assess",
    ],
    "summary_worker": [
        "summar",
        "roadmap",
        "plan",
        "reflect",
        "report",
    ],
}

# Default worker sequence used when no plan resolves
# to any workers (prevents silent no-op execution).
_DEFAULT_WORKER_SEQUENCE = [
    "research_worker",
    "summary_worker",
]


# These names were historically emitted as a generic fallback
# for arbitrary goals. They are now explicitly forbidden unless
# the user's actual goal calls for that work.
_FORBIDDEN_GENERIC_FALLBACK_TASKS = {
    "research goal requirements",
    "create implementation roadmap",
}


class PlanningEngine:

    def __init__(self):

        self.decomposer = (
            GoalDecomposer()
        )

        self.priority_engine = (
            PriorityEngine()
        )

        self.task_graph = (
            TaskGraph()
        )

        print(
            "[PlanningEngine] Ready"
        )

    # ---------------------------------------------------------
    # PLAN
    # ---------------------------------------------------------

    def plan(
        self,
        goal: str,
    ) -> dict:

        tasks = (
            self.decomposer
            .decompose(goal)
        )

        prioritized = (
            self.priority_engine
            .prioritize(tasks)
        )

        graph = (
            self.task_graph
            .build(prioritized)
        )

        return {
            "goal":
                goal,

            "tasks":
                prioritized,

            "graph":
                graph,
        }

    # ---------------------------------------------------------
    # FORMULATE CANONICAL PLAN
    # ---------------------------------------------------------

    def formulate_plan(
        self,
        goal: str,
        original_query: str | None = None,
        *,
        experience_lessons: Sequence[Mapping[str, Any]] | None = None,
        user_constraints: Sequence[str] | None = None,
    ) -> Plan:
        """
        Produce the canonical immutable Plan representation.

        This is the canonical planning entry point for new
        orchestration code.

        The existing plan() method remains available as a
        compatibility API for legacy consumers.

        Planning remains capability-oriented. Concrete tools,
        providers, and workers are selected by later execution
        layers rather than embedded into the canonical plan.
        """

        if not isinstance(goal, str):
            raise TypeError(
                "goal must be a string"
            )

        normalized_goal = goal.strip()

        if not normalized_goal:
            raise ValueError(
                "goal must not be empty"
            )

        preserved_original_query = (
            original_query
            if isinstance(original_query, str)
            else goal
        )

        if not preserved_original_query.strip():
            raise ValueError(
                "original_query must not be empty"
            )

        tasks = (
            self.decomposer
            .decompose(normalized_goal)
        )

        # -----------------------------------------------------
        # EXPERIENCE LESSON STRATEGY EVALUATION
        # -----------------------------------------------------
        applied_strategy = None
        applied_lesson_id = None

        if experience_lessons:
            for lesson in experience_lessons:
                if not isinstance(lesson, (dict, Mapping)):
                    continue
                status = str(lesson.get("status") or "").strip().lower()
                if status != "approved":
                    continue
                confidence = float(lesson.get("confidence", 0.0) or 0.0)
                if confidence < 0.6:
                    continue
                if lesson.get("superseded_by"):
                    continue

                meta = lesson.get("metadata") or {}
                pattern = str(
                    lesson.get("pattern")
                    or meta.get("pattern")
                    or lesson.get("subject")
                    or ""
                ).strip().lower()

                # Check if lesson is relevant to current goal
                if pattern and pattern in normalized_goal.lower():
                    strategy = str(
                        lesson.get("strategy")
                        or meta.get("strategy")
                        or ""
                    ).strip().lower()

                    if strategy == "verify_before_execute":
                        # Check user constraints: user instruction takes precedence
                        user_forbids_verify = False
                        if user_constraints:
                            for c in user_constraints:
                                if "skip verification" in c.lower() or "no verify" in c.lower():
                                    user_forbids_verify = True
                                    break

                        if not user_forbids_verify:
                            has_verify = any("verify" in str(t).lower() for t in tasks)
                            if not has_verify:
                                tasks = [f"Verify prerequisites for {normalized_goal}"] + list(tasks)
                                applied_strategy = "verify_before_execute"
                                applied_lesson_id = str(
                                    lesson.get("artifact_id")
                                    or meta.get("artifact_id")
                                    or lesson.get("id")
                                    or "lesson"
                                )
                                break

                    elif strategy == "decompose_with_summary":
                        has_summary = any("summar" in str(t).lower() for t in tasks)
                        if not has_summary:
                            tasks = list(tasks) + [f"Summarize outcomes for {normalized_goal}"]
                            applied_strategy = "decompose_with_summary"
                            applied_lesson_id = str(
                                lesson.get("artifact_id")
                                or meta.get("artifact_id")
                                or lesson.get("id")
                                or "lesson"
                            )
                            break

        prioritized = (
            self.priority_engine
            .prioritize(tasks)
        )

        steps = []

        previous_step_id = None

        for index, task_entry in enumerate(
            prioritized,
            start=1,
        ):
            step_id = (
                f"step-{index}"
            )

            task_name = self._extract_task_name(
                task_entry
            )

            capability = (
                self._infer_capability(
                    task_name
                )
            )

            dependencies = ()

            if previous_step_id is not None:
                dependencies = (
                    previous_step_id,
                )

            metadata = dict(
                self._build_step_metadata(
                    task_entry
                )
            )

            if applied_strategy:
                metadata["applied_strategy"] = applied_strategy
                metadata["strategy_lesson_id"] = applied_lesson_id

            steps.append(
                PlanStep(
                    step_id=step_id,
                    task=task_name,
                    original_query=preserved_original_query,
                    capability=capability,
                    dependencies=dependencies,
                    parallel_eligible=False,
                    retry_limit=0,
                    metadata=metadata,
                )
            )

            previous_step_id = step_id

        if not steps:
            steps.append(
                PlanStep(
                    step_id="step-1",
                    task=normalized_goal,
                    original_query=preserved_original_query,
                    capability="general",
                    dependencies=(),
                    parallel_eligible=False,
                    retry_limit=0,
                    metadata={
                        "source":
                            "planning_fallback",
                    },
                )
            )

        plan_meta = {
            "planner":
                self.__class__.__name__,
            "canonical":
                True,
            "goal_contract": {
                "version": 1,
                "original_query":
                    preserved_original_query,
                "normalized_goal":
                    normalized_goal,
            },
        }
        if applied_strategy:
            plan_meta["applied_strategy"] = applied_strategy
            plan_meta["strategy_lesson_id"] = applied_lesson_id
        if user_constraints:
            plan_meta["user_constraints"] = list(user_constraints)

        return Plan(
            plan_id=(
                f"plan-{uuid4().hex}"
            ),
            goal=normalized_goal,
            steps=tuple(steps),
            metadata=plan_meta,
        )

    # ---------------------------------------------------------
    # VALIDATE CANONICAL PLAN
    # ---------------------------------------------------------

    def validate_plan(
        self,
        plan: Plan,
        *,
        user_constraints: Sequence[str] | None = None,
    ) -> bool:
        """
        Validate structural integrity of a canonical Plan.

        Validation remains provider-agnostic and does not
        resolve concrete tools, workers, or execution targets.
        """

        if not isinstance(plan, Plan):
            raise TypeError(
                "plan must be a Plan instance"
            )

        step_ids = {
            step.step_id
            for step in plan.steps
        }

        # -----------------------------------------------------
        # GOAL CONTRACT / PROVENANCE INVARIANTS
        # -----------------------------------------------------

        goal_contract = plan.metadata.get(
            "goal_contract",
            {},
        )

        original_query = goal_contract.get(
            "original_query",
        )

        if not isinstance(
            original_query,
            str,
        ) or not original_query.strip():
            if plan.steps and isinstance(plan.steps[0].original_query, str) and plan.steps[0].original_query.strip():
                original_query = plan.steps[0].original_query
            else:
                raise ValueError(
                    "Canonical Plan is missing a valid "
                    "goal_contract.original_query"
                )

        normalized_goal = goal_contract.get("normalized_goal", plan.goal)
        if normalized_goal != plan.goal:
            raise ValueError(
                "Canonical Plan goal contract does not "
                "match Plan.goal"
            )

        if (
            original_query.strip()
            != plan.goal.strip()
        ):
            raise ValueError(
                "Canonical Plan original query does not "
                "match Plan.goal"
            )

        for step in plan.steps:
            if step.original_query != original_query:
                raise ValueError(
                    "PlanStep original_query drift detected: "
                    f"step={step.step_id!r}"
                )

            lowered_task = step.task.strip().lower()

            if (
                lowered_task
                in _FORBIDDEN_GENERIC_FALLBACK_TASKS
            ):
                raise ValueError(
                    "Planner emitted forbidden generic fallback "
                    f"task {step.task!r} for goal "
                    f"{plan.goal!r}"
                )

        # -----------------------------------------------------
        # PLAN COHERENCE & CONSTRAINTS VALIDATION
        # -----------------------------------------------------
        coherence_ok, coherence_reasons = self.validate_plan_coherence(
            plan,
            user_constraints=user_constraints,
        )
        if not coherence_ok:
            raise ValueError(
                "Plan coherence validation failed: "
                + "; ".join(coherence_reasons)
            )

        for step in plan.steps:

            for dependency in step.dependencies:

                if dependency not in step_ids:
                    raise ValueError(
                        "Plan step dependency does not exist: "
                        f"step={step.step_id!r}, "
                        f"dependency={dependency!r}"
                    )

            fallback_step_id = (
                step.fallback_step_id
            )

            if fallback_step_id is not None:

                if fallback_step_id == step.step_id:
                    raise ValueError(
                        "PlanStep cannot use itself "
                        "as fallback"
                    )

                if fallback_step_id not in step_ids:
                    raise ValueError(
                        "Plan step fallback does not exist: "
                        f"step={step.step_id!r}, "
                        f"fallback={fallback_step_id!r}"
                    )

        dependencies_by_step = {
            step.step_id: step.dependencies
            for step in plan.steps
        }

        visiting = set()
        visited = set()

        def visit(
            step_id: str,
        ) -> None:

            if step_id in visited:
                return

            if step_id in visiting:
                raise ValueError(
                    "Plan dependency cycle detected: "
                    f"step={step_id!r}"
                )

            visiting.add(
                step_id
            )

            for dependency in (
                dependencies_by_step[
                    step_id
                ]
            ):
                visit(
                    dependency
                )

            visiting.remove(
                step_id
            )

            visited.add(
                step_id
            )

        for step_id in step_ids:
            visit(
                step_id
            )

        return True

    # ---------------------------------------------------------
    # PLAN COHERENCE & CONSTRAINTS VALIDATION
    # ---------------------------------------------------------

    def validate_plan_coherence(
        self,
        plan: Plan,
        *,
        user_constraints: Sequence[str] | None = None,
    ) -> tuple[bool, list[str]]:
        """
        Validate plan coherence: detect incomplete, contradictory, or redundant steps,
        and verify compliance with user constraints.
        """
        reasons = []

        # 1. Incomplete / Degenerate steps
        for step in plan.steps:
            cleaned_task = step.task.strip()
            if not cleaned_task or len(cleaned_task) < 3:
                reasons.append(f"Step {step.step_id} has an empty or trivial task description")
            elif cleaned_task.lower() in {"execute planned task", "run", "do task", "execute step"}:
                reasons.append(f"Step {step.step_id} has a degenerate/vacuous task description: {step.task!r}")

        # 2. Redundant duplicate steps
        seen_tasks = {}
        for step in plan.steps:
            norm_task = " ".join(step.task.lower().split())
            key = (norm_task, step.capability)
            if key in seen_tasks:
                prior_id = seen_tasks[key]
                reasons.append(
                    f"Redundant step detected: {step.step_id} duplicates {prior_id} "
                    f"with identical task {step.task!r} and capability {step.capability!r}"
                )
            else:
                seen_tasks[key] = step.step_id

        # 3. Contradictory steps
        deleted_targets = set()
        for step in plan.steps:
            lower = step.task.lower()
            if "delete" in lower or "remove" in lower:
                words = lower.split()
                deleted_targets.update(w for w in words if "." in w or len(w) > 4)
            if "read" in lower or "open" in lower:
                for target in deleted_targets:
                    if target in lower:
                        reasons.append(
                            f"Contradictory step detected: {step.step_id} attempts to read {target} "
                            f"which was marked for deletion in the same plan"
                        )

        # 4. User constraint violations
        constraints = list(user_constraints or [])
        meta_constraints = plan.metadata.get("user_constraints")
        if isinstance(meta_constraints, (list, tuple)):
            constraints.extend(meta_constraints)

        for constraint in constraints:
            lower_c = str(constraint).lower()
            if any(term in lower_c for term in ["no file write", "read only", "read-only", "do not write", "without writing", "without modifying"]):
                for step in plan.steps:
                    if step.capability == "file_write" or "create file" in step.task.lower() or "write file" in step.task.lower():
                        reasons.append(
                            f"Plan step {step.step_id} ({step.task!r}) violates user constraint: {constraint!r}"
                        )
            if any(term in lower_c for term in ["no web search", "no search", "offline", "do not search online"]):
                for step in plan.steps:
                    if step.capability in {"web_search", "search"} or "search" in step.task.lower():
                        reasons.append(
                            f"Plan step {step.step_id} ({step.task!r}) violates user constraint: {constraint!r}"
                        )

        return (len(reasons) == 0, reasons)

    # ---------------------------------------------------------
    # TASK COMPLEXITY & REQUIREMENT ASSESSMENT
    # ---------------------------------------------------------

    def assess_task_complexity(
        self,
        goal: str,
    ) -> dict[str, Any]:
        """
        Assess task complexity, inferred capabilities, and missing requirements.
        """
        norm_goal = str(goal or "").strip()
        lower = norm_goal.lower()

        required_caps = []
        if any(w in lower for w in ["search", "find", "research", "lookup"]):
            required_caps.append("research")
        if any(w in lower for w in ["write", "create file", "save"]):
            required_caps.append("file_write")
        if any(w in lower for w in ["read", "open", "load file"]):
            required_caps.append("file_read")
        if any(w in lower for w in ["summar", "synthes"]):
            required_caps.append("summary")
        if any(w in lower for w in ["calc", "compute", "math"]):
            required_caps.append("computation")
        if any(w in lower for w in ["analy", "statist"]):
            required_caps.append("analysis")

        if not required_caps:
            required_caps.append("general")

        missing_prereqs = []
        if "summary" in required_caps and "file" in lower:
            if "file_read" not in required_caps and "file_write" not in required_caps:
                missing_prereqs.append("file_read")

        step_count_estimate = len(required_caps)
        if step_count_estimate <= 1:
            complexity = "low"
        elif step_count_estimate <= 3:
            complexity = "moderate"
        else:
            complexity = "high"

        return {
            "complexity_level": complexity,
            "required_capabilities": required_caps,
            "missing_prerequisites": missing_prereqs,
            "estimated_step_count": step_count_estimate,
        }

    # ---------------------------------------------------------
    # PREPARE CANONICAL PLAN
    # ---------------------------------------------------------

    def prepare_plan(
        self,
        goal: str,
        original_query: str | None = None,
        *,
        experience_lessons: Sequence[Mapping[str, Any]] | None = None,
        user_constraints: Sequence[str] | None = None,
    ) -> tuple[Plan, PlanCostEstimate]:
        """
        Formulate, validate, and estimate a canonical Plan.

        This is the canonical preparation boundary for future
        orchestration consumers. It does not resolve concrete
        tools, providers, workers, or execution targets.

        The legacy plan() API remains unchanged for existing
        consumers.
        """

        plan = self.formulate_plan(
            goal,
            original_query=original_query,
            experience_lessons=experience_lessons,
            user_constraints=user_constraints,
        )

        self.validate_plan(
            plan,
            user_constraints=user_constraints,
        )

        cost_estimate = (
            self.estimate_plan_cost(
                plan
            )
        )

        return (
            plan,
            cost_estimate,
        )

    # ---------------------------------------------------------
    # ESTIMATE CANONICAL PLAN COST
    # ---------------------------------------------------------

    def estimate_plan_cost(
        self,
        plan: Plan,
    ) -> PlanCostEstimate:
        """
        Return a provider-agnostic structural cost estimate.

        This does not estimate money or token usage because
        those depend on concrete execution providers selected
        after planning.
        """

        if not isinstance(plan, Plan):
            raise TypeError(
                "plan must be a Plan instance"
            )

        return PlanCostEstimate(
            step_count=len(
                plan.steps
            ),
            estimated_model_calls=len(
                plan.steps
            ),
            parallel_step_count=sum(
                1
                for step in plan.steps
                if step.parallel_eligible
            ),
            retry_budget=sum(
                step.retry_limit
                for step in plan.steps
            ),
        )

    # ---------------------------------------------------------
    # CANONICAL PLAN HELPERS
    # ---------------------------------------------------------

    def _extract_task_name(
        self,
        task_entry,
    ) -> str:
        """
        Normalize a legacy decomposed task into canonical text.
        """

        if isinstance(
            task_entry,
            dict,
        ):
            task_name = task_entry.get(
                "task",
                ""
            )
        else:
            task_name = str(
                task_entry
            )

        task_name = str(
            task_name
        ).strip()

        if not task_name:
            return "Execute planned task"

        return task_name

    def _infer_capability(
        self,
        task_name: str,
    ) -> str:
        """
        Infer an abstract capability from existing planning
        keywords without binding the plan to a worker.
        """

        lower_task = (
            task_name.lower()
        )

        # Explicit capability phrases must win over generic fallback.
        # This keeps concrete filesystem requests deterministic.
        if re.search(
            r"\b(create|make)\s+(?:a\s+)?file\b",
            lower_task,
        ):
            return "file_write"

        if re.search(
            r"\b(write|save)\s+(?:exact\s+content\s+)?(?:to|into)?\s*(?:a\s+)?file\b",
            lower_task,
        ):
            return "file_write"

        if re.search(
            r"\b(read|open|load)\s+(?:the\s+)?file\b",
            lower_task,
        ):
            return "file_read"

        capability_map = {
            "file_write": [
                "create file",
                "make file",
                "write file",
                "write exact content",
                "save file",
            ],
            "file_read": [
                "read file",
                "open file",
                "load file",
                "read the file",
            ],
            "summary": [
                "summar",
                "summarise",
            ],
            "research": [
                "research",
                "retrieval",
                "memory",
                "knowledge",
                "expand",
                "explore",
            ],
            "analysis": [
                "analys",
                "reasoning",
                "cognition",
                "strengthen",
                "evaluate",
                "assess",
            ],
            "roadmap": [
                "roadmap",
            ],
        }

        for capability, keywords in (
            capability_map.items()
        ):
            if any(
                keyword in lower_task
                for keyword in keywords
            ):
                return capability

        return "general"

    def _build_step_metadata(
        self,
        task_entry,
    ) -> Mapping[str, Any]:
        """
        Preserve non-canonical legacy planning information as
        metadata without exposing the mutable source object.
        """

        if not isinstance(
            task_entry,
            dict,
        ):
            return {
                "source":
                    "legacy_planning_pipeline",
            }

        return {
            key: value
            for key, value in task_entry.items()
            if key != "task"
        }

    # ---------------------------------------------------------
    # RESOLVE WORKERS
    #
    # Converts a prioritized task list (from plan()) into an
    # ordered, deduplicated list of worker names that are
    # actually registered in the WorkerManager.
    #
    # Parameters
    # ----------
    # tasks : list
    #     The ``tasks`` list from plan() — each item is a dict
    #     with keys ``task`` (str) and ``priority_score`` (int).
    # registered_workers : list[str]
    #     Worker names currently registered; obtained via
    #     WorkerManager.list_workers().
    #
    # Returns
    # -------
    # list[str]
    #     Ordered worker names to execute.  Falls back to
    #     _DEFAULT_WORKER_SEQUENCE (filtered to registered) if
    #     no task maps to any registered worker.
    # ---------------------------------------------------------

    def resolve_workers(
        self,
        tasks: list,
        registered_workers: list,
    ) -> list:

        resolved = []

        registered_set = set(
            registered_workers
        )

        for task_entry in tasks:

            task_name = task_entry.get(
                "task",
                ""
            ).lower()

            for worker_name, keywords in (
                _WORKER_KEYWORD_MAP.items()
            ):

                if worker_name not in registered_set:
                    continue

                if worker_name in resolved:
                    continue

                for kw in keywords:

                    if kw in task_name:

                        resolved.append(
                            worker_name
                        )

                        break

        # -----------------------------------------------------
        # FALLBACK — use default sequence if nothing resolved
        # -----------------------------------------------------

        if not resolved:

            resolved = [
                w for w in
                _DEFAULT_WORKER_SEQUENCE
                if w in registered_set
            ]

        return resolved

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "systems": [
                "goal_decomposer",
                "priority_engine",
                "task_graph",
            ]
        }
