"""
MEREV Intelligence Core — Unified Request Understanding & Intent Classifier.

Part of Phase 2 Deliverable:
Determines the user intent, execution strategy, and complexity of incoming
requests. Prioritizes deterministic routing where possible, minimizing
unnecessary LLM inference while properly classifying multi-step reasoning,
research, and specialist tasks.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class RequestIntent(str, Enum):
    DIRECT_RESPONSE = "direct_response"                  # Simple conversational chat, greeting, clarification
    DETERMINISTIC_OPERATION = "deterministic_operation"  # Math, storage audit, daily briefing, task/note list
    TOOL_EXECUTION = "tool_execution"                    # Single or bounded tool execution (file read, system probe)
    MULTI_STEP_PLANNING = "multi_step_planning"          # Requires structured task decomposition and planning
    AUTONOMOUS_RESEARCH = "autonomous_research"          # Open-ended evidence gathering, claims analysis, web investigation
    SPECIALIST_DELEGATION = "specialist_delegation"      # Requires specialized agent (e.g. REA reverse engineering)
    BACKGROUND_JOB = "background_job"                    # Long-running task requested for asynchronous durable execution


class ComplexityLevel(str, Enum):
    TRIVIAL = "trivial"      # Direct instant answer, 0 tools
    LOW = "low"              # Single deterministic tool or simple chat
    MODERATE = "moderate"    # 2-3 bounded steps, simple plan
    COMPLEX = "complex"      # Multi-step reasoning, research, or specialist execution


@dataclass
class ClassificationResult:
    intent: RequestIntent
    complexity: ComplexityLevel
    target_capability: str
    requires_planning: bool
    requires_research: bool
    requires_specialist: Optional[str] = None
    deterministic_handler: Optional[str] = None
    extracted_parameters: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 1.0
    rationale: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "intent": self.intent.value,
            "complexity": self.complexity.value,
            "target_capability": self.target_capability,
            "requires_planning": self.requires_planning,
            "requires_research": self.requires_research,
            "requires_specialist": self.requires_specialist,
            "deterministic_handler": self.deterministic_handler,
            "extracted_parameters": self.extracted_parameters,
            "confidence": self.confidence,
            "rationale": self.rationale,
        }


class RequestClassifier:
    """
    Classifies user queries into distinct execution intents and complexity tiers.
    Applies deterministic heuristics first (0ms latency, zero LLM tokens).
    """

    @classmethod
    def classify(cls, query: str, context: Optional[Dict[str, Any]] = None) -> ClassificationResult:
        raw = (query or "").strip()
        lower = raw.lower()
        context = context or {}

        # 1. Background job intent check
        if context.get("run_in_background") or context.get("job_type") == "extended" or any(
            lower.startswith(p) for p in ("run in background", "background task", "execute job", "start job", "run asynchronously")
        ):
            return ClassificationResult(
                intent=RequestIntent.BACKGROUND_JOB,
                complexity=ComplexityLevel.COMPLEX,
                target_capability="durable_job",
                requires_planning=True,
                requires_research=False,
                rationale="User explicitly designated this request for durable background execution.",
            )

        # 2. Reverse engineering / REA Specialist check
        rea_keywords = [
            "reverse engineer", "disassemble", "decompile", "demangle",
            "inspect binary", "binary analysis", "native instruction",
            "elf header", "pe header", "mach-o", "apk analysis", "bytecode inspection"
        ]
        if any(k in lower for k in rea_keywords):
            return ClassificationResult(
                intent=RequestIntent.SPECIALIST_DELEGATION,
                complexity=ComplexityLevel.COMPLEX,
                target_capability="reverse_engineering",
                requires_planning=True,
                requires_research=False,
                requires_specialist="rea",
                rationale="Identified reverse-engineering domain requiring REA specialist adapter.",
            )

        # 3. Autonomous research intent check
        research_keywords = [
            "research ", "deep research", "investigate ", "find sources for",
            "gather evidence on", "compare claims on", "state of the art in",
            "comprehensive report on", "technical survey of", "what does the evidence say about",
            "compare three", "compare frameworks", "comparative survey", "compare open-source", "compare local"
        ]
        if any(lower.startswith(k) or f" {k}" in lower for k in research_keywords) or (
            "research" in lower and len(raw.split()) > 4 and not any(k in lower for k in ("my tasks", "my notes"))
        ):
            return ClassificationResult(
                intent=RequestIntent.AUTONOMOUS_RESEARCH,
                complexity=ComplexityLevel.COMPLEX,
                target_capability="autonomous_research",
                requires_planning=True,
                requires_research=True,
                rationale="Request requires structured multi-source investigation and claim synthesis.",
            )

        # 4. Deterministic Storage Audit & Verification
        audit_patterns = [
            "audit", "inspect storage", "check storage", "examine storage",
            "how many tasks", "how many notes", "count tasks", "count notes",
            "duplicate task", "repeated task", "storage path", "records calculated",
            "verify claims", "source data"
        ]
        if any(k in lower for k in audit_patterns) or (
            "daily briefing" in lower and any(k in lower for k in ("audit", "verify", "inspect", "source", "evidence", "check", "support"))
        ):
            return ClassificationResult(
                intent=RequestIntent.DETERMINISTIC_OPERATION,
                complexity=ComplexityLevel.LOW,
                target_capability="storage_audit",
                requires_planning=False,
                requires_research=False,
                deterministic_handler="storage_auditor",
                rationale="Deterministic inspection of local personal tasks or notes storage.",
            )

        # 5. Deterministic Personal Notes Listing
        notes_patterns = ["my notes", "list notes", "show notes", "what are my notes", "get notes", "view notes"]
        if lower in ("notes", "personal notes") or any(k in lower for k in notes_patterns):
            return ClassificationResult(
                intent=RequestIntent.DETERMINISTIC_OPERATION,
                complexity=ComplexityLevel.LOW,
                target_capability="personal_notes",
                requires_planning=False,
                requires_research=False,
                deterministic_handler="personal_notes_manager",
                rationale="Deterministic retrieval of local personal notes index.",
            )

        # 6. Deterministic Daily Briefing Synthesis
        briefing_patterns = ["daily briefing", "morning brief", "plan my day", "daily plan", "today's briefing"]
        if any(k in lower for k in briefing_patterns):
            return ClassificationResult(
                intent=RequestIntent.DETERMINISTIC_OPERATION,
                complexity=ComplexityLevel.LOW,
                target_capability="daily_briefing",
                requires_planning=False,
                requires_research=False,
                deterministic_handler="daily_planner",
                rationale="Deterministic synthesis of morning daily briefing.",
            )

        # 7. Deterministic Personal Tasks Listing
        task_patterns = ["my tasks", "list tasks", "show tasks", "what are my tasks", "pending tasks", "tasks"]
        if lower in task_patterns or any(lower.startswith(p) for p in ("show my tasks", "list my tasks", "show pending tasks", "list pending tasks")):
            return ClassificationResult(
                intent=RequestIntent.DETERMINISTIC_OPERATION,
                complexity=ComplexityLevel.LOW,
                target_capability="personal_tasks",
                requires_planning=False,
                requires_research=False,
                deterministic_handler="task_manager",
                rationale="Deterministic retrieval of local pending tasks queue.",
            )

        # 8. Deterministic Calculator Math
        if any(lower.startswith(p) for p in ("what is ", "calculate ", "compute ", "math ")) and any(op in lower for op in ("+", "-", "*", "/", "^")):
            math_expr = lower
            for p in ("what is ", "calculate ", "compute ", "math "):
                if math_expr.startswith(p):
                    math_expr = math_expr[len(p):].rstrip("?")
                    break
            return ClassificationResult(
                intent=RequestIntent.DETERMINISTIC_OPERATION,
                complexity=ComplexityLevel.TRIVIAL,
                target_capability="calculator",
                requires_planning=False,
                requires_research=False,
                deterministic_handler="calculator_tool",
                extracted_parameters={"expression": math_expr.strip()},
                rationale="Deterministic arithmetic calculation.",
            )

        # 9. Multi-Step Planning vs Direct Conversation
        planning_signals = [
            "plan", "step by step", "how to implement", "architect",
            "refactor", "diagnose and fix", "strategy for", "roadmap"
        ]
        word_count = len(raw.split())
        has_planning_signal = any(s in lower for s in planning_signals)
        is_long_complex = word_count >= 30 and (" and " in lower or " then " in lower)

        if has_planning_signal or is_long_complex:
            return ClassificationResult(
                intent=RequestIntent.MULTI_STEP_PLANNING,
                complexity=ComplexityLevel.COMPLEX if word_count > 40 else ComplexityLevel.MODERATE,
                target_capability="reasoning_and_planning",
                requires_planning=True,
                requires_research=False,
                rationale="Request involves multi-step reasoning, architectural planning, or complex instructions.",
            )

        # 10. Simple direct conversational or general single-turn inquiry
        complexity = ComplexityLevel.LOW if word_count > 15 else ComplexityLevel.TRIVIAL
        return ClassificationResult(
            intent=RequestIntent.DIRECT_RESPONSE,
            complexity=complexity,
            target_capability="fast_chat",
            requires_planning=False,
            requires_research=False,
            rationale="Standard conversational query or direct informational response.",
        )
