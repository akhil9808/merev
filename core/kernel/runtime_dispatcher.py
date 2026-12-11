"""
Canonical runtime dispatcher for IMP-012.

This module bridges the published KernelInterface target contract
to existing Nexora runtime instances.

It does not construct runtime subsystems. All dependencies are
injected by the composition root.
"""

from __future__ import annotations
import re

from dataclasses import dataclass
import json
import re
import uuid
from typing import Any

from api.contracts import CanonicalAPIRequest
from core.completion import CompletionContract
from core.execution.improvement_contract import ImprovementSpec
from core.kernel.execution.execution_runtime import ExecutionContext


@dataclass(frozen=True)
class TaskDispatchResult:
    """
    Internal dispatcher result carrying completion semantics.

    The wrapped task result remains untouched. Completion authority
    remains inside TaskEngine/CompletionGate.
    """

    result: Any
    completion_contract_supplied: bool
    completion_verified: bool


class RuntimeDispatcher:
    """
    Dispatch canonical kernel targets to existing runtime services.

    The dispatcher owns no runtime subsystem lifecycle.
    """

    def __init__(
        self,
        task_engine: Any,
        agent_loop: Any,
        tool_registry: Any,
        knowledge_engine: Any = None,
        memory_hub: Any = None,
        execution_engine: Any = None,
        tool_executor: Any = None,
        knowledge_ingestor: Any = None,
        execution_runtime: Any = None,
        system_runner: Any = None,
        improvement_proposal_store: Any = None,
        learning_upgrade_bridge: Any = None,
        proposal_execution_service: Any = None,
        learning_approval_service: Any = None,
        post_promotion_outcome_service: Any = None,
    ) -> None:
        if task_engine is None:
            raise ValueError("task_engine is required.")

        if agent_loop is None:
            raise ValueError("agent_loop is required.")

        if tool_registry is None:
            raise ValueError("tool_registry is required.")

        self._task_engine = task_engine
        self._agent_loop = agent_loop
        self._tool_registry = tool_registry
        self._knowledge_engine = knowledge_engine
        self._memory_hub = memory_hub
        self._execution_engine = execution_engine
        self._tool_executor = tool_executor
        self._knowledge_ingestor = knowledge_ingestor
        self._execution_runtime = execution_runtime
        self._system_runner = system_runner
        self._improvement_proposal_store = improvement_proposal_store
        self._learning_upgrade_bridge = learning_upgrade_bridge
        self._proposal_execution_service = proposal_execution_service
        self._learning_approval_service = learning_approval_service
        self._post_promotion_outcome_service = post_promotion_outcome_service

    def _run_task_engine(
        self,
        request: CanonicalAPIRequest,
        execution_task_id: str | None = None,
    ) -> Any:
        completion_contract = (
            self._resolve_completion_contract(request)
        )

        trace_context = request.client_metadata.get(
            "_trace_context"
        )

        kwargs = {
            "session_id": request.session_id,
        }

        if isinstance(trace_context, dict):
            kwargs["trace_context"] = dict(
                trace_context
            )

        if execution_task_id is not None:
            kwargs["task_id"] = execution_task_id

        if "category" in request.client_metadata:
            kwargs["category"] = request.client_metadata["category"]

        if "adaptive_policy" in request.client_metadata:
            kwargs["adaptive_policy"] = request.client_metadata["adaptive_policy"]

        if "enable_adaptive_replanning" in request.client_metadata:
            kwargs["enable_adaptive_replanning"] = request.client_metadata["enable_adaptive_replanning"]

        if "enable_experiential_planning" in request.client_metadata:
            kwargs["enable_experiential_planning"] = request.client_metadata["enable_experiential_planning"]

        if "experiential_policy" in request.client_metadata:
            kwargs["experiential_policy"] = request.client_metadata["experiential_policy"]

        if "user_constraints" in request.client_metadata:
            kwargs["user_constraints"] = request.client_metadata["user_constraints"]

        if completion_contract is None:
            return self._task_engine.run(
                request.query_string,
                self._agent_loop,
                self._tool_registry,
                **kwargs,
            )

        completion_state: dict[str, Any] = {}

        result = self._task_engine.run(
            request.query_string,
            self._agent_loop,
            self._tool_registry,
            completion_contract=completion_contract,
            completion_state=completion_state,
            **kwargs,
        )

        return TaskDispatchResult(
            result=result,
            completion_contract_supplied=True,
            completion_verified=bool(
                completion_state.get("verified")
            ),
        )

    @staticmethod
    def _resolve_completion_contract(
        request: CanonicalAPIRequest,
    ) -> CompletionContract | None:
        """
        Resolve an internally supplied typed completion contract.

        The contract is intentionally carried through client_metadata only
        as an internal execution-context object. Public transports cannot
        manufacture a CompletionContract from serialized request data.
        """
        candidate = request.client_metadata.get(
            "_completion_contract"
        )

        if candidate is None:
            return None

        if not isinstance(candidate, CompletionContract):
            raise TypeError(
                "_completion_contract must be a CompletionContract."
            )

        return candidate

    def _run_conversation(
        self,
        request: CanonicalAPIRequest,
    ) -> Any:
        """
        Execute a normal conversational request through the canonical
        AgentLoop without constructing a second agent/runtime.

        Chat-specific memory extraction remains part of the existing
        behavior, but the operation is now owned by the dispatcher
        rather than main.py.
        """

        if self._memory_hub is not None:
            auto_extract = getattr(
                self._memory_hub,
                "auto_extract",
                None,
            )

            if callable(auto_extract):
                auto_extract(
                    request.query_string
                )

        chat_history = None
        trace_context = None
        meta = getattr(request, "client_metadata", None)
        if meta is not None and hasattr(meta, "get"):
            chat_history = meta.get("chat_history")
            trace_context = meta.get("_trace_context")

        return self._agent_loop.run(
            request.query_string,
            self._tool_registry,
            None,
            session_id=getattr(request, "session_id", None),
            trace_context=trace_context,
            chat_history=chat_history,
        )

    def _run_memory(
        self,
        request: CanonicalAPIRequest,
    ) -> Any:
        """
        Execute an explicit canonical memory request.

        The RuntimeDispatcher owns execution routing, while MemoryHub
        remains the sole memory owner.

        Supported prototype operations:

        - "Remember that my <key> is <value>."
        - "What do you remember about my <key>?"

        Bare memory-summary requests continue to use the canonical
        knowledge-engine summary.
        """

        memory_hub = self._memory_hub

        if memory_hub is None:
            raise RuntimeError(
                "Canonical MemoryHub is required for memory target."
            )

        query = request.query_string.strip()
        normalized = " ".join(query.split())
        lowered = normalized.casefold()

        # --------------------------------------------------------
        # Conversational-only memory constraints override
        # --------------------------------------------------------
        conv_constraints = (
            "in our conversation",
            "in this conversation",
            "keep it in our conversation",
            "keep this in our conversation",
            "do not save a permanent note",
            "do not save a note",
            "don't save a note",
            "do not create a task",
            "don't create a task",
            "only for this session",
            "only in this chat",
            "just keep it in our conversation",
        )
        if any(c in lowered for c in conv_constraints):
            # User explicitly instructed to keep this within conversation only;
            # route to conversational loop without creating permanent records.
            return self._run_conversation(request)

        # --------------------------------------------------------
        # Explicit memory write
        # --------------------------------------------------------
        write_prefixes = (
            "remember that ",
            "remember this: ",
            "remember this ",
            "remember my ",
            "please remember ",
            "save that ",
            "save this: ",
            "save this ",
            "save my ",
            "store that ",
            "store this: ",
            "store this ",
            "store my ",
            "keep in mind that ",
        )

        for prefix in write_prefixes:
            if not lowered.startswith(prefix):
                continue

            statement = normalized[len(prefix):].strip()

            if not statement:
                raise ValueError(
                    "Memory write request does not contain a value."
                )

            match = re.match(
                r"^my\s+(.+?)\s+is\s+(.+?)[.!?]*$",
                statement,
                re.IGNORECASE,
            )

            if match:
                raw_key = match.group(1).strip()
                value = match.group(2).strip()

                key_text = re.sub(
                    r"[^a-z0-9]+",
                    " ",
                    raw_key.casefold(),
                ).strip()

                key_aliases = {
                    "preferred response style": "response_style",
                    "response style": "response_style",
                    "preferred style": "response_style",
                    "style": "response_style",
                    "likes": "likes",
                    "interests": "likes",
                    "name": "name",
                    "goal": "goal",
                    "job": "job",
                }

                key = key_aliases.get(
                    key_text,
                    key_text.replace(" ", "_"),
                )

                if key in {"name"}:
                    category = "personal"
                elif key in {"goal", "job"}:
                    category = "professional"
                else:
                    category = "preferences"

                if not key or not value:
                    raise ValueError(
                        "Memory write request contains an empty key or value."
                    )

                memory_hub.set_personal(
                    category,
                    key,
                    value,
                )

                return (
                    f"Remembered: {category}.{key} = {value}"
                )

            # ----------------------------------------------------
            # Fallback for explicit memory that does not match
            # the personal key/value form.
            # ----------------------------------------------------
            memory_hub.store(
                statement,
                {
                    "type": "explicit_memory",
                    "session_id": request.session_id,
                    "source": "runtime_dispatcher",
                },
            )

            return f"Remembered: {statement}"

        # --------------------------------------------------------
        # Explicit memory recall
        # --------------------------------------------------------
        recall_prefixes = (
            "what do you remember",
            "what have you remembered",
            "do you remember",
        )

        if any(
            lowered.startswith(prefix)
            for prefix in recall_prefixes
        ):
            topic = normalized

            topic = re.sub(
                r"^what\s+do\s+you\s+remember\s*(?:about\s+)?",
                "",
                topic,
                flags=re.IGNORECASE,
            )

            topic = re.sub(
                r"^what\s+have\s+you\s+remembered\s*(?:about\s+)?",
                "",
                topic,
                flags=re.IGNORECASE,
            )

            topic = re.sub(
                r"^do\s+you\s+remember\s*(?:about\s+)?",
                "",
                topic,
                flags=re.IGNORECASE,
            )

            topic = topic.strip(" ?.!").strip()

            topic = re.sub(
                r"^my\s+",
                "",
                topic,
                flags=re.IGNORECASE,
            )

            topic = re.sub(
                r"^the\s+",
                "",
                topic,
                flags=re.IGNORECASE,
            )

            normalized_topic = re.sub(
                r"[^a-z0-9]+",
                " ",
                topic.casefold(),
            ).strip()

            key_aliases = {
                "preferred response style": (
                    "preferences",
                    "response_style",
                ),
                "response style": (
                    "preferences",
                    "response_style",
                ),
                "preferred style": (
                    "preferences",
                    "response_style",
                ),
                "style": (
                    "preferences",
                    "response_style",
                ),
                "name": (
                    "personal",
                    "name",
                ),
                "goal": (
                    "professional",
                    "goal",
                ),
                "job": (
                    "professional",
                    "job",
                ),
                "likes": (
                    "preferences",
                    "likes",
                ),
                "interests": (
                    "preferences",
                    "likes",
                ),
            }

            personal_target = key_aliases.get(
                normalized_topic
            )

            if personal_target is not None:
                category, key = personal_target
                value = memory_hub.get_personal(
                    category,
                    key,
                )

                if value is None:
                    return (
                        f"I don't have a remembered value for "
                        f"{topic or 'that'}."
                    )

                return (
                    f"Remembered {topic or key}: {value}"
                )

            # For a broad recall request, return the canonical
            # combined memory context rather than inventing data.
            if not topic:
                return memory_hub.summarize()

            value = memory_hub.get_personal(
                "preferences",
                normalized_topic.replace(" ", "_"),
            )

            if value is not None:
                return (
                    f"Remembered {topic}: {value}"
                )

            recalled = memory_hub.recall(topic)

            if recalled:
                return recalled

            return (
                f"I don't have a remembered value for {topic}."
            )

        # --------------------------------------------------------
        # Explicit knowledge / memory summary requests
        # --------------------------------------------------------
        summary_triggers = (
            "summary",
            "summarize",
            "show memory",
            "list memory",
            "show knowledge",
            "list knowledge",
            "what do you know",
        )
        if any(trigger in lowered for trigger in summary_triggers):
            if self._knowledge_engine is not None:
                summarize = getattr(self._knowledge_engine, "summarize", None)
                if callable(summarize):
                    return summarize()
            return "No knowledge summary available."

        # If a memory command is unrecognized, do NOT dump raw internal knowledge!
        # Delegate to conversational loop so the assistant responds naturally.
        return self._run_conversation(request)

    def dispatch_task(
        self,
        request: CanonicalAPIRequest,
        execution_task_id: str,
    ) -> Any:
        """
        Execute an already-scheduled task directly through
        the canonical TaskEngine.

        This path intentionally bypasses DecisionEngine.
        """

        if not isinstance(
            request,
            CanonicalAPIRequest,
        ):
            raise TypeError(
                'request must be CanonicalAPIRequest.'
            )

        if not isinstance(
            execution_task_id,
            str,
        ):
            raise TypeError(
                'execution_task_id must be a string.'
            )

        if not execution_task_id.strip():
            raise ValueError(
                'execution_task_id must not be empty.'
            )

        return self._run_task_engine(
            request,
            execution_task_id=execution_task_id,
        )

    def execute_improvements(
        self,
        improvements: Any,
    ) -> Any:
        """
        Execute evolution improvements through the canonical
        Kernel runtime dispatch boundary.

        The ExecutionEngine is supplied by the composition root.
        RuntimeDispatcher does not construct or own its lifecycle.

        This is an internal control-plane operation used by
        CognitiveKernel.evolve().
        """

        if self._execution_engine is None:
            raise RuntimeError(
                "Canonical ExecutionEngine is not configured "
                "for governed evolution execution."
            )

        return self._execution_engine.execute_improvements(
            improvements
        )

    @staticmethod
    def _tool_response_data(result: Any) -> Any:
        """
        Normalize ToolExecutor responses without bypassing its authorization
        or registry boundary.
        """
        if isinstance(result, dict):
            if result.get("status") == "error":
                return result.get(
                    "output",
                    result.get(
                        "data",
                        result.get(
                            "result",
                            "[ERROR] Tool execution failed.",
                        ),
                    ),
                )

            return result.get(
                "data",
                result.get(
                    "output",
                    result.get("result", result),
                ),
            )

        return result

    def _run_tool(
        self,
        request: CanonicalAPIRequest,
    ) -> Any:
        """
        Execute explicit tools through the canonical ToolExecutor.

        File operations are normalized here into narrow AIFiles
        capability requests. Authorization remains inside ToolExecutor.
        """
        if self._tool_executor is None:
            raise RuntimeError(
                "Canonical ToolExecutor is not configured for tool target."
            )

        raw_text = request.query_string.strip()

        # ------------------------------------------------------------
        # Filesystem action parsing
        # ------------------------------------------------------------
        organization_intent = re.search(
            r"\b(organize|organise|organizing|organising|organization|organisation|sort|sorting|classify|classifying|categorize|categorizing|categorise|categorising|file away)\b",
            raw_text,
            flags=re.IGNORECASE,
        )
        organization_paths = []
        if organization_intent:
            path_pattern = re.compile(
                r'"(?P<quoted>[A-Za-z]:\\[^"\r\n]+\.[A-Za-z0-9]{1,8})"'
                r'|(?P<windows>[A-Za-z]:\\[^\r\n"<>;]+?\.[A-Za-z0-9]{1,8})(?=\s|$|[,;])'
                r'|(?P<quoted_posix>"/(?:[^"\r\n]+/)*[^"\r\n]+\.[A-Za-z0-9]{1,8}")'
    r'|(?P<posix>/(?:[^\s"<>;]+/)*[^\s"<>;]+\.[A-Za-z0-9]{1,8})(?=\s|$|[,;])',
                re.IGNORECASE,
            )
            for path_match in path_pattern.finditer(raw_text):
                candidate = (path_match.group("quoted") or path_match.group("windows") or path_match.group("quoted_posix") or path_match.group("posix") or "").strip().strip("\"'")
                if candidate and candidate not in organization_paths:
                    organization_paths.append(candidate)

        apply_trigger = re.search(
            r"\b(apply|execute|confirm|go ahead|move now|do it now|organize now|organise now)\b",
            raw_text,
            flags=re.IGNORECASE,
        )
        # Negation must target the apply/execute/confirm action, not an unrelated clause.
        apply_negation = re.search(
            r"\b(?:(?:do\s+not|don't|dont|never|cannot|can't|decline|reject|no|should\s+not|must\s+not|would\s+not|will\s+not|won't)\s+(?:(?:please|the|want(?:\s+you)?(?:\s+to)?|wish(?:\s+you)?(?:\s+to)?|need(?:\s+you)?(?:\s+to)?|allow(?:\s+me)?(?:\s+to)?|ever)\s+){0,3}(?:apply|execute|confirm|go ahead|move now|do it now|organize now|organise now)\b|cancel\s+(?:the\s+)?(?:apply|execution|confirmation|go ahead|move|organization|organisation)\b|without\s+(?:applying|executing|confirming)\b|not\s+(?:to\s+)?(?:apply|execute|confirm)\b)",
            raw_text,
            flags=re.IGNORECASE,
        )
        # Uncertain language defaults to preview rather than guessing at consent.
        apply_ambiguity = re.search(
            r"\b(?:maybe|perhaps|possibly|not sure whether|not sure if|don't know whether|dont know whether|unsure whether|uncertain whether|might|could consider)\b",
            raw_text,
            flags=re.IGNORECASE,
        )
        apply_requested = bool(apply_trigger and not apply_negation and not apply_ambiguity)
        organization_tool_input = None
        file_organization_context = bool(
            re.search(r"\b(file|folder|directory|image|photo|document|download|aifiles)\b", raw_text, flags=re.IGNORECASE)
        )
        if organization_intent and file_organization_context and not organization_paths:
            return (
                "[ERROR] AIFiles organization requires an absolute file path. "
                "Start with a preview, for example: organize a quoted absolute file path."
            )
        if organization_intent and organization_paths:
            if apply_requested and len(organization_paths) < 2:
                return (
                    "[ERROR] Applying AIFiles organization requires both the source path "
                    "and the exact destination path shown in the previous preview."
                )
            organization_tool_input = json.dumps(
                {
                    "operation": "apply" if apply_requested else "preview",
                    "path": organization_paths[0],
                    "expected_destination_path": organization_paths[1] if apply_requested else None,
                    "confirmed": apply_requested,
                },
                ensure_ascii=False,
            )

        if organization_tool_input is not None:
            tool_name = "aifiles_organize"
            tool_input = organization_tool_input
        else:
            tool_name = None
            tool_input = None

        create_match = re.match(
            r"^create\s+(?:a\s+)?file\s+(?:named\s+)?"
            r"(?P<path>.+?)\s+with\s+"
            r"(?:exactly\s+)?this\s+content:\s*"
            r"(?P<content>.*)$",
            raw_text,
            flags=re.IGNORECASE | re.DOTALL,
        )

        write_match = re.match(
            r"^write\s+(?P<content>.+?)\s+"
            r"(?:into|to)\s+(?:file\s+)?"
            r"(?P<path>.+)$",
            raw_text,
            flags=re.IGNORECASE | re.DOTALL,
        )

        read_match = re.match(
            r"^(?:read|cat)\s+(?:file\s+)?"
            r"(?P<path>.+)$",
            raw_text,
            flags=re.IGNORECASE | re.DOTALL,
        )

        def strip_quotes(value: str) -> str:
            value = value.strip()
            if len(value) >= 2:
                if (
                    value[0] == value[-1]
                    and value[0] in {'"', "'"}
                ):
                    return value[1:-1]
            return value

        description = raw_text

        if tool_name is None and create_match:
            file_path = strip_quotes(
                create_match.group("path")
            )
            content = create_match.group("content")

            tool_name = "aifiles_file_write"
            tool_input = json.dumps(
                {
                    "operation": "create",
                    "path": file_path,
                    "content": content,
                },
                ensure_ascii=False,
            )

        elif tool_name is None and write_match and re.search(
            r"\.[A-Za-z0-9]{1,8}(?:\s*)$",
            write_match.group("path").strip(),
        ):
            file_path = strip_quotes(
                write_match.group("path")
            )
            content = write_match.group("content")

            tool_name = "aifiles_file_write"
            tool_input = json.dumps(
                {
                    "operation": "write",
                    "path": file_path,
                    "content": content,
                },
                ensure_ascii=False,
            )

        elif tool_name is None and read_match:
            file_path = strip_quotes(
                read_match.group("path")
            )

            if re.search(
                r"\.[A-Za-z0-9]{1,8}(?:\s*)$",
                file_path,
            ):
                tool_name = "aifiles_file_read"
                tool_input = json.dumps(
                    {
                        "operation": "read",
                        "path": file_path,
                    },
                    ensure_ascii=False,
                )

        # ------------------------------------------------------------
        # Governed filesystem operation
        # ------------------------------------------------------------
        if tool_name is not None:
            capability = self._tool_registry.get_required_capability(
                tool_name
            )

            if capability is None:
                raise RuntimeError(
                    f"Tool provider has no declared capability: {tool_name}"
                )

            execution_runtime = self._execution_runtime

            if execution_runtime is None:
                raise RuntimeError(
                    "Canonical ExecutionRuntime is required for "
                    "filesystem tool execution."
                )

            execution_id = uuid.uuid4().hex

            execution_context = ExecutionContext(
                execution_id=execution_id,
                plan_id="kernel_file_action",
                step_id=execution_id,
                capability_type=capability,
                inputs={
                    "input_data": tool_input,
                    "description": description,
                },
                metadata={
                    "execution_path": "kernel_dispatcher",
                    "agent_name": "agent_loop",
                    "tool_name": tool_name,
                },
            )

            execution_runtime.register_context(
                execution_context
            )

            result = self._tool_executor.execute(
                tool_name,
                tool_input,
                description=description,
                execution_runtime=execution_runtime,
                execution_context=execution_context,
            )

            return self._tool_response_data(result)

        # ------------------------------------------------------------
        # Existing governed tool creation/use path
        # ------------------------------------------------------------
        text = raw_text.lower()

        creation_patterns = [
            "create tool",
            "build tool",
            "generate tool",
            "make tool",
            "create a tool",
            "build a tool",
            "generate a tool",
            "make a tool",
        ]

        if any(
            pattern in text
            for pattern in creation_patterns
        ):
            cleaned = text

            for pattern in creation_patterns:
                cleaned = cleaned.replace(
                    pattern,
                    "",
                ).strip()

            if not cleaned:
                return (
                    "[ERROR] Please describe what tool to create"
                )

            tool_name = re.sub(
                r"[^a-z0-9_]",
                "",
                cleaned
                .replace("that", "")
                .replace("which", "")
                .replace("for", "")
                .strip()
                .replace(" ", "_"),
            )[:40]

            description = cleaned.strip()

            improvement = ImprovementSpec.governed_tool_creation(
                improvement=description,
                tool_name=tool_name,
                description=description,
            )

            result = self.execute_improvements(
                [improvement.to_dict()]
            )

            return result

        if text.startswith("use tool"):
            parts = (
                text.replace(
                    "use tool",
                    "",
                    1,
                )
                .strip()
                .split(None, 1)
            )

            if not parts:
                return (
                    "[ERROR] Format: use tool <name> <input>"
                )

            tool_name = parts[0]

            original_parts = (
                raw_text.replace(
                    "use tool",
                    "",
                    1,
                )
                .strip()
                .split(None, 1)
            )

            tool_input = (
                original_parts[1]
                if len(original_parts) > 1
                else ""
            )

            capability = self._tool_registry.get_required_capability(
                tool_name
            )

            if capability is None:
                raise RuntimeError(
                    f"Tool provider has no declared capability: {tool_name}"
                )

            execution_runtime = self._execution_runtime

            if execution_runtime is None:
                raise RuntimeError(
                    "Canonical ExecutionRuntime is required for explicit "
                    "tool execution."
                )

            execution_id = uuid.uuid4().hex

            execution_context = ExecutionContext(
                execution_id=execution_id,
                plan_id="kernel_tool_action",
                step_id=execution_id,
                capability_type=capability,
                inputs={
                    "input_data": tool_input,
                    "description": raw_text,
                },
                metadata={
                    "execution_path": "kernel_dispatcher",
                    "agent_name": "agent_loop",
                    "tool_name": tool_name,
                },
            )

            execution_runtime.register_context(
                execution_context
            )

            result = self._tool_executor.execute(
                tool_name,
                tool_input,
                description=raw_text,
                execution_runtime=execution_runtime,
                execution_context=execution_context,
            )

            return self._tool_response_data(result)

        return "[ERROR] Invalid tool request"

    def _run_learning(
        self,
        request: CanonicalAPIRequest,
    ) -> str:
        """
        Canonical learning execution.

        Explicit URLs continue through the existing KnowledgeIngestor
        URL-learning path.

        Topic-only learning uses the canonical ToolExecutor to perform
        web_search, then hands the returned URLs to KnowledgeIngestor.

        RuntimeDispatcher owns only this bridge. It does not perform
        HTTP search and does not write directly to MemoryHub.
        """
        if self._knowledge_ingestor is None:
            raise RuntimeError(
                "Canonical KnowledgeIngestor is not configured "
                "for learning target."
            )

        ingest_from_text = getattr(
            self._knowledge_ingestor,
            "ingest_from_text",
            None,
        )

        if not callable(ingest_from_text):
            raise RuntimeError(
                "Canonical KnowledgeIngestor does not expose "
                "ingest_from_text()."
            )

        raw_query = request.query_string.strip()

        if not raw_query:
            return "[ERROR] Empty learning request"

        # ------------------------------------------------------------
        # Existing explicit-URL learning path.
        # ------------------------------------------------------------
        explicit_urls = self._knowledge_ingestor.extract_urls(
            raw_query
        )

        if explicit_urls:
            results = ingest_from_text(raw_query)

            if not results:
                return "[ERROR] No valid URLs found."

            success_count = sum(
                1
                for result in results
                if bool(getattr(result, "success", False))
            )

            skipped_count = sum(
                1
                for result in results
                if bool(getattr(result, "skipped", False))
            )

            messages = []

            for result in results:
                source = (
                    getattr(result, "source_url", "")
                    or "unknown source"
                )

                if bool(getattr(result, "success", False)):
                    messages.append(
                        f"✓ Learned from {source}"
                    )
                    continue

                error = (
                    getattr(result, "error", "")
                    or getattr(result, "skip_reason", "")
                    or "unknown error"
                )

                if bool(getattr(result, "skipped", False)):
                    messages.append(
                        f"↷ Skipped {source}: {error}"
                    )
                else:
                    messages.append(
                        f"? Failed learning from {source}: {error}"
                    )

            failed_count = (
                len(results)
                - success_count
                - skipped_count
            )

            return (
                "Learning Summary:\n"
                f"Successful: {success_count}\n"
                f"Skipped: {skipped_count}\n"
                f"Failed: {failed_count}\n"
                f"Processed: {len(results)}\n\n"
                + "\n".join(messages)
            )

        # ------------------------------------------------------------
        # Topic-learning bridge.
        # Search MUST cross the canonical ToolExecutor boundary.
        # ------------------------------------------------------------
        if self._tool_executor is None:
            raise RuntimeError(
                "Canonical ToolExecutor is not configured "
                "for topic learning."
            )

        if self._tool_registry is None:
            raise RuntimeError(
                "Canonical ToolRegistry is not configured "
                "for topic learning."
            )

        execution_runtime = self._execution_runtime

        if execution_runtime is None:
            raise RuntimeError(
                "Canonical ExecutionRuntime is required "
                "for topic learning."
            )

        tool_name = "web_search"

        capability = self._tool_registry.get_required_capability(
            tool_name
        )

        if not capability:
            raise RuntimeError(
                "Tool provider has no declared capability: "
                f"{tool_name}"
            )

        execution_id = uuid.uuid4().hex

        execution_context = ExecutionContext(
            execution_id=execution_id,
            plan_id="kernel_topic_learning",
            step_id=execution_id,
            capability_type=capability,
            inputs={
                "input_data": raw_query,
                "description": (
                    f"Topic learning search: {raw_query}"
                ),
            },
            metadata={
                "execution_path": "kernel_learning_bridge",
                "agent_name": "agent_loop",
                "tool_name": tool_name,
                "learning_bridge": True,
            },
        )

        execution_runtime.register_context(
            execution_context
        )

        search_result = self._tool_executor.execute(
            tool_name,
            raw_query,
            description=(
                f"Search for sources to learn about: {raw_query}"
            ),
            execution_runtime=execution_runtime,
            execution_context=execution_context,
        )

        if not isinstance(search_result, dict):
            return (
                "[ERROR] Topic search returned an invalid "
                "canonical tool response."
            )

        search_status = str(
            search_result.get("status", "")
        ).lower()

        search_output = str(
            search_result.get("output", "")
            or search_result.get("result", "")
            or ""
        ).strip()

        if search_status != "success":
            return (
                "[ERROR] Topic search failed: "
                f"{search_output or 'unknown search error'}"
            )

        if not search_output:
            return "[ERROR] Topic search returned no results."

        failure_markers = (
            "[ERROR]",
            "[AUTHORIZATION DENIED]",
            "[RESOURCE POLICY DENIED]",
            "[CONFIRMATION BLOCKED]",
            "[CONFIRMATION REQUIRED]",
            "Permission denied",
        )

        if any(
            marker.lower() in search_output.lower()
            for marker in failure_markers
        ):
            return (
                "[ERROR] Topic search failed: "
                f"{search_output}"
            )

        # ------------------------------------------------------------
        # KnowledgeIngestor remains the acquisition gateway.
        # ------------------------------------------------------------
        discovered_urls = self._knowledge_ingestor.extract_urls(
            search_output
        )

        if not discovered_urls:
            return (
                "[ERROR] Topic search returned no "
                "ingestible URLs."
            )

        results = ingest_from_text(search_output)

        if not results:
            return (
                "[ERROR] Topic search produced URLs, "
                "but no ingestion results were returned."
            )

        success_count = sum(
            1
            for result in results
            if bool(getattr(result, "success", False))
        )

        skipped_count = sum(
            1
            for result in results
            if bool(getattr(result, "skipped", False))
        )

        failed_count = (
            len(results)
            - success_count
            - skipped_count
        )

        messages = []

        for result in results:
            source = (
                getattr(result, "source_url", "")
                or "unknown source"
            )

            if bool(getattr(result, "success", False)):
                messages.append(
                    f"✓ Learned from {source}"
                )
                continue

            error = (
                getattr(result, "error", "")
                or getattr(result, "skip_reason", "")
                or "unknown error"
            )

            if bool(getattr(result, "skipped", False)):
                messages.append(
                    f"↷ Skipped {source}: {error}"
                )
            else:
                messages.append(
                    f"? Failed learning from {source}: {error}"
                )

        return (
            f"Topic Learning: {raw_query}\n"
            f"Search URLs discovered: {len(discovered_urls)}\n"
            f"Successful: {success_count}\n"
            f"Skipped: {skipped_count}\n"
            f"Failed: {failed_count}\n"
            f"Processed: {len(results)}\n\n"
            + "\n".join(messages)
        )


    def _run_system(
        self,
        request: CanonicalAPIRequest,
    ) -> Any:
        """
        Govern system command execution at the Kernel runtime boundary.

        The actual system_tool allowlist / shell=False / timeout behavior
        remains untouched.
        """
        if self._system_runner is None:
            raise RuntimeError(
                "Canonical system capability is not configured."
            )

        command = request.query_string.strip()

        for prefix in ("ps ", "cmd ", "open ", "run "):
            if command.lower().startswith(prefix):
                command = command[len(prefix):].strip()
                break

        if not command:
            return "[ERROR] Empty command"

        result = self._system_runner(command)

        if isinstance(result, dict):
            if result.get("status") == "success":
                return result.get("data", "")

            return (
                result.get(
                    "data",
                    result.get(
                        "output",
                        "[ERROR] System command failed.",
                    ),
                )
            )

        return result


    def _run_governance(
        self,
        request: CanonicalAPIRequest,
    ) -> TaskDispatchResult:
        """Execute explicit proposal governance operations.

        Review operations read or change proposal review state through
        ImprovementProposalStore. Execution requires a separately approved
        proposal and an explicitly issued execute command, then delegates
        execution to the canonical LearningUpgradeBridge.
        """
        store = self._improvement_proposal_store

        def _governance_result(
            success,
            output=None,
            error=None,
        ):
            return TaskDispatchResult(
                result={
                    "success": bool(success),
                    "output": output,
                    "error": error,
                },
                completion_contract_supplied=False,
                completion_verified=bool(success),
            )

        command = request.query_string.strip()

        # Candidate listing: list pending learning / pending candidates
        match = re.match(
            r"^(?:please\s+)?(?:list\s+(?:all\s+)?)?pending\s+(?:learning(?:\s+candidates)?|candidates)\s*$",
            command,
            re.IGNORECASE,
        )

        if match:
            if self._memory_hub is None:
                return _governance_result(
                    False,
                    "Memory hub service is not configured.",
                    "memory_hub_unavailable",
                )
            candidates = getattr(self._memory_hub, "pending_learning", [])
            pending_candidates = [
                c for c in candidates
                if isinstance(c, dict) and c.get("status") == "pending_review"
            ]
            return _governance_result(
                True,
                pending_candidates,
                None,
            )

        # Candidate approval: approve learning candidate <id>
        match = re.match(
            r"^(?:please\s+)?approve\s+(?:learning(?:\s+candidate)?|candidate)\s+([A-Za-z0-9_.:-]+)(?:\s+because\s+(.+))?\s*$",
            command,
            re.IGNORECASE,
        )

        if match:
            candidate_id = match.group(1)
            reason = (match.group(2) or "").strip()

            if self._learning_approval_service is not None:
                try:
                    res = self._learning_approval_service.approve_learning_candidates(
                        [candidate_id]
                    )
                    approved = res.get("approved", []) if isinstance(res, dict) else []
                    success = bool(approved)
                    return _governance_result(
                        success,
                        res,
                        None if success else f"candidate_not_approved:{candidate_id}",
                    )
                except Exception as exc:
                    return _governance_result(
                        False,
                        None,
                        f"learning_approval_error:{type(exc).__name__}:{exc}",
                    )
            elif self._memory_hub is not None:
                try:
                    approved = self._memory_hub.approve_learning_candidates(
                        [candidate_id]
                    )
                    success = bool(approved)
                    return _governance_result(
                        success,
                        {"approved": approved},
                        None if success else f"candidate_not_approved:{candidate_id}",
                    )
                except Exception as exc:
                    return _governance_result(
                        False,
                        None,
                        f"learning_approval_error:{type(exc).__name__}:{exc}",
                    )
            else:
                return _governance_result(
                    False,
                    "Learning approval service is not configured.",
                    "learning_approval_service_unavailable",
                )

        # Candidate rejection: reject learning candidate <id>
        match = re.match(
            r"^(?:please\s+)?reject\s+(?:learning(?:\s+candidate)?|candidate)\s+([A-Za-z0-9_.:-]+)(?:\s+because\s+(.+))?\s*$",
            command,
            re.IGNORECASE,
        )

        if match:
            candidate_id = match.group(1)
            reason = (match.group(2) or "").strip()

            if self._memory_hub is None:
                return _governance_result(
                    False,
                    "Memory hub service is not configured.",
                    "memory_hub_unavailable",
                )

            found = None
            for item in getattr(self._memory_hub, "pending_learning", []):
                if str(item.get("candidate_id") or "").strip() == candidate_id:
                    found = item
                    break

            if found is None:
                return _governance_result(
                    False,
                    None,
                    f"candidate_not_found:{candidate_id}",
                )

            if found.get("status") != "pending_review":
                return _governance_result(
                    False,
                    found,
                    f"candidate_not_pending_review:{candidate_id}:{found.get('status')}",
                )

            found["status"] = "rejected"
            if reason:
                found["rejection_reason"] = reason

            save_fn = getattr(self._memory_hub, "_save_pending_learning", None)
            if callable(save_fn):
                save_fn()

            return _governance_result(
                True,
                found,
                None,
            )

        if store is None:
            return _governance_result(
                False,
                "Proposal governance service is not configured.",
                "improvement_proposal_store_unavailable",
            )

        # Explicit, deterministic command parsing.
        match = re.match(
            r"^(?:please\s+)?list\s+(?:all\s+)?pending\s+proposals\s*$",
            command,
            re.IGNORECASE,
        )

        if match:
            proposals = store.list_pending()
            return _governance_result(
                True,
                proposals,
                None,
            )

        match = re.match(
            r"^(?:please\s+)?(?:show|review)\s+proposal\s+([A-Za-z0-9_.:-]+)\s*$",
            command,
            re.IGNORECASE,
        )

        if match:
            proposal_id = match.group(1)
            proposal = store.get(proposal_id)

            if proposal is None:
                return _governance_result(
                    False,
                    None,
                    f"proposal_not_found:{proposal_id}",
                )

            return _governance_result(
                True,
                proposal,
                None,
            )

        match = re.match(
            r"^(?:please\s+)?execute\s+(?:proposal|improvement\s+proposal)\s+([A-Za-z0-9_.:-]+)\s*$",
            command,
            re.IGNORECASE,
        )

        if match:
            proposal_id = match.group(1)
            proposal = store.get(proposal_id)

            if proposal is None:
                return _governance_result(
                    False,
                    None,
                    f"proposal_not_found:{proposal_id}",
                )

            if proposal.get("status") != "approved":
                return _governance_result(
                    False,
                    proposal,
                    (
                        "proposal_not_approved:"
                        f"{proposal_id}:"
                        f"{proposal.get('status')}"
                    ),
                )

            svc = self._proposal_execution_service
            bridge = self._learning_upgrade_bridge

            if svc is None and bridge is None:
                return _governance_result(
                    False,
                    None,
                    "learning_upgrade_bridge_unavailable",
                )

            try:
                if svc is not None:
                    execution = svc.execute_approved_proposal(proposal_id)
                else:
                    execution = bridge.execute_proposal(proposal)
            except Exception as exc:
                return _governance_result(
                    False,
                    None,
                    f"proposal_execution_error:{type(exc).__name__}:{exc}",
                )

            success = bool(
                isinstance(execution, dict)
                and execution.get("allowed") is True
            )

            return _governance_result(
                success,
                execution,
                None if success else "proposal_execution_not_allowed",
            )

        match = re.match(
            r"^(?:please\s+)?approve\s+(?:proposal|improvement\s+proposal)\s+([A-Za-z0-9_.:-]+)(?:\s+(?:with\s+verification|verification)\s+([A-Za-z0-9_.:-]+))?(?:\s+because\s+(.+))?\s*$",
            command,
            re.IGNORECASE,
        )

        if match:
            proposal_id = match.group(1)
            cmd_verification_id = match.group(2)
            reason = (match.group(3) or "").strip()

            current = store.get(proposal_id)

            if current is None:
                return _governance_result(
                    False,
                    None,
                    f"proposal_not_found:{proposal_id}",
                )

            if current.get("status") != "pending_review":
                return _governance_result(
                    False,
                    current,
                    (
                        "proposal_not_pending_review:"
                        f"{proposal_id}:"
                        f"{current.get('status')}"
                    ),
                )

            verification_id = (
                cmd_verification_id
                or current.get("verification_id")
                or "canary-safety-v2"
            )
            target_file = (
                current.get("target_file")
                or current.get("spec", {}).get("target_file")
                or "core/self_improvement/self_upgrade_canary.py"
            )

            svc = self._proposal_execution_service
            if svc is not None:
                proposal = svc.approve_proposal(
                    proposal_id=proposal_id,
                    reason=reason,
                    target_file=target_file,
                    verification_id=verification_id,
                )
            else:
                proposal = store.approve(
                    proposal_id=proposal_id,
                    reason=reason,
                    target_file=target_file,
                    verification_id=verification_id,
                )

            if proposal is None:
                return _governance_result(
                    False,
                    None,
                    f"proposal_not_found:{proposal_id}",
                )

            return _governance_result(
                True,
                proposal,
                None,
            )

        match = re.match(
            r"^(?:please\s+)?reject\s+(?:proposal|improvement\s+proposal)\s+([A-Za-z0-9_.:-]+)(?:\s+because\s+(.+))?\s*$",
            command,
            re.IGNORECASE,
        )

        if match:
            proposal_id = match.group(1)
            reason = (match.group(2) or "").strip()

            current = store.get(proposal_id)

            if current is None:
                return _governance_result(
                    False,
                    None,
                    f"proposal_not_found:{proposal_id}",
                )

            if current.get("status") != "pending_review":
                return _governance_result(
                    False,
                    current,
                    (
                        "proposal_not_pending_review:"
                        f"{proposal_id}:"
                        f"{current.get('status')}"
                    ),
                )

            proposal = store.reject(
                proposal_id=proposal_id,
                reason=reason,
            )

            if proposal is None:
                return _governance_result(
                    False,
                    None,
                    f"proposal_not_found:{proposal_id}",
                )

            return _governance_result(
                True,
                proposal,
                None,
            )

        return _governance_result(
            False,
            None,
            "unsupported_governance_command",
        )


    def dispatch(
        self,
        target: str,
        request: CanonicalAPIRequest,
        decision_payload: Any,
    ) -> Any:
        """
        Dispatch one canonical request to an existing runtime target.
        """

        if not isinstance(target, str):
            raise TypeError("target must be a string.")

        if not isinstance(request, CanonicalAPIRequest):
            raise TypeError(
                "request must be CanonicalAPIRequest."
            )

        if target == "conversation":
            return self._run_conversation(
                request,
            )

        if target == "memory":
            return self._run_memory(
                request,
            )

        if target == "task_engine":
            return self._run_task_engine(
                request,
            )

        if target == "tool":
            return self._run_tool(
                request,
            )

        if target == "learning":
            return self._run_learning(
                request,
            )

        if target == "governance":
            return self._run_governance(request)

        if target == "system":
            return self._run_system(
                request,
            )

        raise RuntimeError(
            f"Unsupported canonical runtime target: {target}"
        )
