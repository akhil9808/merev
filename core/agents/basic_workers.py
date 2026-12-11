from core.execution.execution_context import (
    ExecutionContext
)


# ---------------------------------------------------------
# RESEARCH WORKER
# ---------------------------------------------------------



def _retrieved_context_findings(task_context):
    """Expose retrieved cognitive context to workers as usable evidence.

    This helper does not retrieve, persist, evaluate, promote, or call an LLM.
    It only consumes memory_context already transported by ExecutionContext.
    """
    if task_context is None:
        return []

    memory_context = (
        getattr(task_context, "memory_context", None)
        or {}
    )

    if not isinstance(memory_context, dict):
        return []

    findings = []

    def append_item(label, item):
        if item is None:
            return

        if isinstance(item, dict):
            value = (
                item.get("claim")
                or item.get("lesson")
                or item.get("content")
                or item.get("text")
                or item.get("summary")
                or item.get("title")
            )

            if value:
                findings.append(
                    f"{label}: {value}"
                )
            else:
                findings.append(
                    f"{label}: {item}"
                )
        else:
            value = str(item).strip()
            if value:
                findings.append(
                    f"{label}: {value}"
                )

    memories = memory_context.get(
        "relevant_memories"
    ) or []

    knowledge = memory_context.get(
        "knowledge"
    ) or []

    relationships = memory_context.get(
        "relationships"
    ) or []

    if isinstance(memories, (list, tuple)):
        for item in memories[:5]:
            append_item(
                "Retrieved memory",
                item,
            )

    if isinstance(knowledge, (list, tuple)):
        for item in knowledge[:5]:
            append_item(
                "Retrieved knowledge",
                item,
            )

    if isinstance(relationships, (list, tuple)):
        for item in relationships[:5]:
            append_item(
                "Retrieved relationship",
                item,
            )

    return findings

def research_worker(
    runtime,
    query: str = "",
    task_context: ExecutionContext = None,
):
    if task_context:
        query = task_context.inputs.get(
            "query",
            query,
        )

    print(
        f"[research_worker] Researching: {query}"
    )

    retrieved_findings = _retrieved_context_findings(
        task_context
    )

    findings = list(retrieved_findings)

    # Preserve existing deterministic baseline findings.
    findings.extend([
        "Vector databases improve semantic retrieval",
        "Long-term memory requires ranking",
        "Reflection improves reasoning quality",
    ])

    return {
        "worker": "research_worker",
        "query": query,
        "findings": findings,
        "status": "completed",
        "retrieved_context_consumed": bool(
            retrieved_findings
        ),
        "execution_context": (
            task_context.to_dict()
            if task_context
            else {}
        ),
    }


# ---------------------------------------------------------
# SUMMARY WORKER
# ---------------------------------------------------------

def summary_worker(
    runtime,
    findings=None,
    task_context: ExecutionContext = None,
):

    findings = findings or []

    # -----------------------------------------------------
    # EXECUTION CONTEXT INPUT OVERRIDE
    # -----------------------------------------------------

    if task_context:

        findings = (
            task_context.inputs.get(
                "findings",
                findings
            )
        )

    summary = (
        " | ".join(findings)
    )

    print(
        "[summary_worker] "
        "Generated summary"
    )

    return {
        "worker": "summary_worker",
        "summary": summary,
        "status": "completed",
        "execution_context": (
            task_context.to_dict()
            if task_context
            else {}
        ),
    }


# ---------------------------------------------------------
# ANALYSIS WORKER
# ---------------------------------------------------------

def analysis_worker(
    runtime,
    findings=None,
    analysis_input=None,
    execution_context=None,
    task_context=None,
):

    findings = findings or []

    if analysis_input is None:

        analysis_input = (
            " ".join(findings)
        )

    print(
        "[analysis_worker] "
        "Analyzing content"
    )

    return {
        "worker": "analysis_worker",
        "analysis": {
            "length": len(
                analysis_input
            ),
            "finding_count": len(
                findings
            ),
            "contains_ai": (
                "ai"
                in analysis_input.lower()
            ),
            "contains_memory": (
                "memory"
                in analysis_input.lower()
            ),
        },
        "status": "completed",
        "execution_context": (
            execution_context
        ),
        "task_context": (
            task_context
        ),
    }