from typing import Optional

from core.cognition.cognitive_state import (
    CognitiveState
)

from core.cognition.pipeline_context import (
    PipelineContext
)

from core.observability.system_observer import (
    SystemObserver
)

from core.runtime.runtime_kernel import (
    RuntimeKernel
)

from core.runtime.worker_manager import (
    WorkerManager
)

from core.agents.basic_workers import (
    research_worker,
    summary_worker,
    analysis_worker,
)

from core.cognition.memory_orchestrator import (
    MemoryOrchestrator
)

from core.planning.planning_engine import (
    PlanningEngine
)

from core.llm_wrapper import safe_llm_call

from core.execution.execution_context import (
    ExecutionContext
)

class CognitivePipeline:

    def __init__(
        self,
        *,
        kernel=None,
        worker_manager=None,
        memory_orchestrator=None,
        planning_engine=None,
        capability_registry=None,
        observer=None,
    ):

        # -----------------------------------------------------
        # Infrastructure
        # -----------------------------------------------------

        self.observer = observer or SystemObserver()

        self.kernel = kernel or RuntimeKernel()

        if kernel is None:
            self.kernel.boot()

        # -----------------------------------------------------
        # Worker Manager
        # -----------------------------------------------------

        self.worker_manager = worker_manager
        # -----------------------------------------------------
        # Core Services
        # -----------------------------------------------------

        self.memory_orchestrator = (
            memory_orchestrator
            or MemoryOrchestrator()
        )

        if planning_engine is None:
            raise RuntimeError(
                "Canonical planning_engine is required. "
                "CognitivePipeline must receive the shared PlanningEngine "
                "from the composition root."
            )

        if not callable(
            getattr(planning_engine, "prepare_plan", None)
        ):
            raise TypeError(
                "planning_engine must expose callable prepare_plan()."
            )

        self.planning_engine = planning_engine

        self.capability_registry = (
            capability_registry
        )

    # ---------------------------------------------------------
    # PROCESS
    # ---------------------------------------------------------

    # ---------------------------------------------------------
    # COGNITIVE CONTEXT PREPARATION
    # ---------------------------------------------------------
    def prepare_cognitive_context(
        self,
        user_input: str,
        context: Optional[PipelineContext] = None,
    ):
        """
        Prepare canonical retrieval and reasoning context without
        executing planning, workers, reflection, or persistence.

        AgentLoop uses this as the cognitive handoff boundary.
        AgentLoop remains the single execution owner.
        """

        if context is None:
            context = PipelineContext()

        state = CognitiveState(
            user_input=user_input
        )

        memory_context = (
            self.memory_orchestrator
            .build_context(
                user_input
            )
        )
        if not isinstance(
            memory_context,
            dict,
        ):
            memory_context = {}

        context_metadata = getattr(
            context,
            "metadata",
            {},
        )

        if isinstance(
            context_metadata,
            dict,
        ):
            learning_artifacts = context_metadata.get(
                "learning_artifacts"
            )

            if isinstance(
                learning_artifacts,
                list,
            ):
                memory_context = dict(
                    memory_context
                )

                memory_context[
                    "learning_artifacts"
                ] = list(
                    learning_artifacts
                )


        state.reasoning_output[
            "memory_context"
        ] = memory_context

        self._extract_intent(state)
        self._reason(state)

        return state


    def process(
        self,
        user_input: str,
        context: Optional[
            PipelineContext
        ] = None,
    ):

        if context is None:

            context = PipelineContext()

        state = CognitiveState(
            user_input=user_input
        )

        memory_context = (
            self.memory_orchestrator
            .build_context(
                user_input
            )
        )

        state.reasoning_output[
            "memory_context"
        ] = memory_context

        try:

            # -------------------------------------------------
            # OBSERVE START
            # -------------------------------------------------

            self.observer.trace_event(
                event_name="cognitive_pipeline_started",
                payload={
                    "pipeline_id": (
                        context.pipeline_id
                    ),
                    "input": user_input,
                },
                source="cognitive_pipeline",
            )

            # -------------------------------------------------
            # STAGE 1 â€” INTENT
            # -------------------------------------------------

            self._extract_intent(state)

            # -------------------------------------------------
            # STAGE 2 â€” REASONING
            # -------------------------------------------------

            self._reason(state)

            # -------------------------------------------------
            # STAGE 3 â€” PLANNING
            # -------------------------------------------------

            self._plan(state)

            # -------------------------------------------------
            # STAGE 4 â€” EXECUTION
            # -------------------------------------------------

            self._execute(state)

            # -------------------------------------------------
            # STAGE 5 â€” REFLECTION
            # -------------------------------------------------

            self._reflect(state)

            # -------------------------------------------------
            # STAGE 6 â€” MEMORY
            # -------------------------------------------------

            self._store_memory(state)

            state.mark_success()

            self.memory_orchestrator.store_execution_result(
                state
            )

            state.set_stage(
                "completed"
            )

            self.observer.trace_event(
                event_name="cognitive_pipeline_completed",
                payload=self._safe_state_dict(
                    state
                ),
                source="cognitive_pipeline",
            )

        except Exception as e:

            state.add_error(str(e))

            state.set_stage(
                "failed"
            )

            self.observer.trace_event(
                event_name="cognitive_pipeline_failed",
                payload={
                    "error": str(e),
                    "state": self._safe_state_dict(
                        state
                    ),
                },
                source="cognitive_pipeline",
            )

        return state

    # ---------------------------------------------------------
    # INTENT EXTRACTION
    # ---------------------------------------------------------

    def _extract_intent(
        self,
        state: CognitiveState,
    ):

        state.set_stage(
            "intent_extraction"
        )

        text = (
            state.user_input.lower()
        )

        if "research" in text:

            state.intent = "research"

        elif "build" in text:

            state.intent = "build"

        elif "analyze" in text:

            state.intent = "analysis"

        else:

            state.intent = "general"

        state.goal = (
            f"Handle user request: "
            f"{state.user_input}"
        )

    # ---------------------------------------------------------
    # REASONING
    # ---------------------------------------------------------

    def _parse_structured_reasoning_response(
        self,
        response,
    ) -> tuple[str, list[str]]:
        """
        Parse the structured reasoning response used by Gate C-2.

        The only authoritative selection source is the explicit
        selected_learning_artifact_ids JSON field.

        This method does NOT infer selection from reasoning text,
        retrieval, similarity, task text, or execution outcome.
        """

        import json

        raw_response = response

        if isinstance(response, dict):
            payload = response
        else:
            raw_text = str(response or "")

            try:
                payload = json.loads(raw_text)
            except (TypeError, json.JSONDecodeError):
                return raw_text, []

        if not isinstance(payload, dict):
            return str(raw_response or ""), []

        reasoning = payload.get("reasoning")

        if isinstance(reasoning, str):
            normalized_reasoning = reasoning
        else:
            normalized_reasoning = str(raw_response or "")

        raw_selected_ids = payload.get(
            "selected_learning_artifact_ids",
            [],
        )

        if not isinstance(raw_selected_ids, list):
            return normalized_reasoning, []

        selected_ids = []
        seen = set()

        for raw_artifact_id in raw_selected_ids:
            if not isinstance(raw_artifact_id, str):
                continue

            artifact_id = raw_artifact_id.strip()

            if not artifact_id:
                continue

            if artifact_id in seen:
                continue

            seen.add(artifact_id)
            selected_ids.append(artifact_id)

        return normalized_reasoning, selected_ids


    def _reason(
        self,
        state: CognitiveState,
    ):
        state.set_stage(
            "reasoning"
        )

        memory_context = (
            state.reasoning_output.get(
                "memory_context",
                {}
            )
        )

        if not isinstance(
            memory_context,
            dict,
        ):
            memory_context = {}

        import json

        memory_text = json.dumps(
            memory_context,
            ensure_ascii=False,
            sort_keys=True,
            default=str,
        )

        prompt = (
            "Reason about the user's request using the supplied "
            "retrieved knowledge and memory context.\n\n"
            f"User request:\n{state.user_input}\n\n"
            f"Intent:\n{state.intent}\n\n"
            f"Goal:\n{state.goal}\n\n"
            "Retrieved knowledge and memory context:\n"
            f"{memory_text}\n\n"
            "Use the retrieved context when it is relevant. "
            "Do not invent facts that are not supported by the "
            "request or retrieved context. "
            "Return concise reasoning that can inform downstream "
            "Return ONLY a JSON object containing reasoning and selected_learning_artifact_ids. Use an empty list when no learned artifact should be selected. Only explicitly selected LearningArtifact IDs may appear in selected_learning_artifact_ids."
            "planning and execution."
        )

        raw_reasoning_response = safe_llm_call(
            prompt
        )

        (
            reasoning,
            selected_learning_artifact_ids,
        ) = self._parse_structured_reasoning_response(
            raw_reasoning_response
        )

        state.reasoning_output.update({
            "intent": state.intent,
            "goal": state.goal,
            "strategy": (
                "Use cognitive orchestration "
                "pipeline with retrieved knowledge."
            ),
            "reasoning": reasoning,
            "selected_learning_artifact_ids": selected_learning_artifact_ids,
            "reasoning_memory_consumed": bool(
                memory_context.get(
                    "relevant_memories"
                )
                or memory_context.get(
                    "knowledge"
                )
            ),
        })

    # ---------------------------------------------------------
    # PLANNING
    #
    # Replaces the previous hardcoded 3-step list with a
    # dynamically generated plan produced by PlanningEngine.
    #
    # The goal passed to the planner is enriched with intent
    # so GoalDecomposer's keyword templates activate correctly
    # (e.g. intent "research" â†’ goal contains "memory" hint).
    #
    # resolve_workers() then maps prioritized task names to
    # registered worker names and stores the ordered worker
    # sequence in state.execution_plan for _execute() to read.
    #
    # Graceful degradation: if planning raises for any reason,
    # the fallback plan (research â†’ summary) is used and the
    # error is recorded as a warning â€” not a pipeline failure.
    # ---------------------------------------------------------


    def _plan(self, state):
        """Build a plan from the current cognitive state.

        Downstream convergence:
            retrieved memory/knowledge -> reasoning -> planning

        The reasoning result is supplied to the existing PlanningEngine rather
        than creating a second planning/LLM path.
        """
        memory_context = (
            state.reasoning_output.get("memory_context", {}) or {}
        )

        has_memories = bool(
            memory_context.get("relevant_memories")
        )
        has_knowledge = bool(
            memory_context.get("knowledge")
        )

        intent = str(
            state.reasoning_output.get("intent", "")
        ).strip()

        reasoning = str(
            state.reasoning_output.get("reasoning", "")
        ).strip()

        # Preserve the existing goal source from the cognitive state.
        goal = getattr(state, "goal", None)

        if not goal:
            goal = (
                state.reasoning_output.get("goal")
                or state.reasoning_output.get("user_input")
                or state.reasoning_output.get("query")
                or ""
            )

        goal = str(goal).strip()

        if not goal:
            goal = "Complete the user's request."

        enriched_goal = goal

        if intent:
            enriched_goal += f"\n\nIntent:\n{intent}"

        if has_memories or has_knowledge:
            enriched_goal += (
                "\n\nRetrieved memory/knowledge is available. "
                "Use it when relevant to planning."
            )

        reasoning_hint = reasoning[:4000]

        if reasoning_hint:
            enriched_goal += (
                "\n\nCognitive reasoning to inform planning:\n"
                f"{reasoning_hint}"
            )

        plan = self.planning_engine.prepare_plan(
            enriched_goal
        )

        state.reasoning_output["plan"] = plan

        state.reasoning_output[
            "planning_memory_consumed"
        ] = bool(has_memories or has_knowledge)

        state.reasoning_output[
            "planning_reasoning_consumed"
        ] = bool(reasoning_hint)

        return state

    # ---------------------------------------------------------
    # EXECUTION
    #
    # Uses standardized ExecutionContext contracts instead of
    # arbitrary kwargs. This enables:
    #
    # - execution replay
    # - reflection scoring
    # - dependency tracking
    # - capability routing
    # - execution graph orchestration
    # - long-horizon cognition
    #
    # Each worker receives:
    # - structured inputs
    # - memory context
    # - dependency outputs
    # - metadata
    #
    # This is the beginning of contract-driven cognition.
    # ---------------------------------------------------------

    def _execute(
        self,
        state: CognitiveState,
    ):

        state.set_stage(
            "execution"
        )

        accumulated_findings = []

        memory_context = (
            state.reasoning_output.get(
                "memory_context",
                {}
            )
        )

        for step in state.execution_plan:

            worker_name = step.get(
                "action"
            )

            if not worker_name:
                continue

            # -------------------------------------------------
            # VALIDATE WORKER EXISTS
            # -------------------------------------------------

            if not self.worker_manager.worker_exists(
                worker_name
            ):

                print(
                    "[CognitivePipeline] "
                    f"Worker not registered: "
                    f"{worker_name}"
                )

                state.execution_results.append({
                    "stage": worker_name,
                    "skipped": True,
                    "reason": (
                        "worker_not_registered"
                    ),
                })

                continue

            # -------------------------------------------------
            # BUILD EXECUTION CONTEXT
            # -------------------------------------------------

            if worker_name == "research_worker":

                execution_context = (
                    ExecutionContext(
                        execution_id=(
                            "research_execution"
                        ),
                        worker_name=(
                            "research_worker"
                        ),
                        intent=state.intent,
                        goal=state.goal,
                    original_query=state.user_input,
                        inputs={
                            "query": (
                                state.user_input
                            )
                        },
                        memory_context=(
                            memory_context
                        ),
                        metadata={
                            "pipeline_stage":
                                "research"
                        },
                    )
                )

            elif worker_name == "analysis_worker":

                execution_context = (
                    ExecutionContext(
                        execution_id=(
                            "analysis_execution"
                        ),
                        worker_name=(
                            "analysis_worker"
                        ),
                        intent=state.intent,
                        goal=state.goal,
                    original_query=state.user_input,
                        inputs={
                            "findings":
                                accumulated_findings,

                            "analysis_input":
                                " ".join(
                                    accumulated_findings
                                ),
                        },
                        memory_context=(
                            memory_context
                        ),
                        dependency_outputs={
                            "research":
                                accumulated_findings
                        },
                        metadata={
                            "pipeline_stage":
                                "analysis"
                        },
                    )
                )

            elif worker_name == "summary_worker":

                execution_context = (
                    ExecutionContext(
                        execution_id=(
                            "summary_execution"
                        ),
                        worker_name=(
                            "summary_worker"
                        ),
                        intent=state.intent,
                        goal=state.goal,
                    original_query=state.user_input,
                        inputs={
                            "findings":
                                accumulated_findings
                        },
                        memory_context=(
                            memory_context
                        ),
                        dependency_outputs={
                            "research":
                                accumulated_findings
                        },
                        metadata={
                            "pipeline_stage":
                                "summary"
                        },
                    )
                )

            else:

                execution_context = (
                    ExecutionContext(
                        execution_id=(
                            f"{worker_name}_execution"
                        ),
                        worker_name=(
                            worker_name
                        ),
                        intent=state.intent,
                        goal=state.goal,
                    original_query=state.user_input,
                        inputs={
                            "query": (
                                state.user_input
                            )
                        },
                        memory_context=(
                            memory_context
                        ),
                        metadata={
                            "pipeline_stage":
                                "generic"
                        },
                    )
                )

            # -------------------------------------------------
            # EXECUTE WORKER
            # -------------------------------------------------

            result = (
                self.worker_manager.execute(
                    worker_name=worker_name,
                    agent_name=(
                        f"{worker_name}_agent"
                    ),
                    kwargs={
                        "task_context":
                            execution_context
                    },
                )
            )

            state.execution_results.append({
                "stage": worker_name,
                "result": result,
            })

            # -------------------------------------------------
            # PROPAGATE FINDINGS
            # -------------------------------------------------

            if (
                result.get("success")
                and result.get("result")
            ):

                worker_result = (
                    result["result"]
                )

                if hasattr(
                    worker_result,
                    "output"
                ):

                    output = (
                        worker_result.output
                    )

                    if isinstance(
                        output,
                        dict
                    ):

                        new_findings = (
                            output.get(
                                "findings",
                                []
                            )
                        )

                        accumulated_findings.extend(
                            new_findings
                        )

    # ---------------------------------------------------------
    # REFLECTION
    # ---------------------------------------------------------

    def _reflect(
        self,
        state: CognitiveState,
    ):

        state.set_stage(
            "reflection"
        )

        # Determine if any worker succeeded.
        worker_successes = [
            item
            for item in state.execution_results
            if (
                isinstance(
                    item.get("result"),
                    dict
                )
                and item["result"].get("success")
            )
        ]

        planning_source = (
            state.execution_plan[0].get("source")
            if state.execution_plan
            else "unknown"
        )

        state.reflection_output = {
            "success": True,
            "quality": "stable",
            "notes": (
                "Adaptive cognitive pipeline "
                "execution successful"
            ),
            "workers_executed": len(
                state.execution_results
            ),
            "workers_succeeded": len(
                worker_successes
            ),
            "plan_source": planning_source,
        }

    # ---------------------------------------------------------
    # MEMORY STORAGE
    # ---------------------------------------------------------

    def _store_memory(
        self,
        state: CognitiveState,
    ):

        state.set_stage(
            "memory_storage"
        )

        state.memory_updates.append(
            {
                "type": "episodic",
                "content": (
                    state.user_input
                ),
            }
        )

    # ---------------------------------------------------------
    # SAFE STATE SERIALIZATION
    # ---------------------------------------------------------

    def _safe_state_dict(
        self,
        state: CognitiveState,
    ):

        data = state.to_dict()

        cleaned_results = []

        for item in data.get(
            "execution_results",
            []
        ):

            cleaned_item = dict(item)

            result = cleaned_item.get(
                "result"
            )

            if isinstance(
                result,
                dict
            ):

                runtime = result.get(
                    "runtime"
                )

                worker_result = result.get(
                    "result"
                )

                if runtime and hasattr(
                    runtime,
                    "to_dict"
                ):

                    result["runtime"] = (
                        runtime.to_dict()
                    )

                if (
                    worker_result
                    and hasattr(
                        worker_result,
                        "to_dict"
                    )
                ):

                    result["result"] = (
                        worker_result.to_dict()
                    )

            cleaned_results.append(
                cleaned_item
            )

        data[
            "execution_results"
        ] = cleaned_results

        return data
