"""
MEREV Intelligence Core — Goal Decomposer & Plan Synthesizer.

Part of Phase 2 Deliverable:
Decomposes user objectives into structured, bounded, inspectable plans
with goals, subgoals, dependencies, risk levels, and verification criteria.
"""

from __future__ import annotations

import json
import uuid
from typing import Any, Dict, List, Optional

from core.orchestration.inspectable_plan import (
    InspectablePlan,
    InspectableStep,
    StepRiskLevel,
    StepStatus,
)
from core.orchestration.request_classifier import ClassificationResult, RequestIntent


class GoalDecomposer:
    """
    Decomposes requests into inspectable execution plans.
    Guarantees:
    - Bounded plan size (maximum 5 steps per plan to prevent infinite planning loops).
    - Explicit preconditions, expected outcomes, and verification criteria for each step.
    - Transparent explanations ("what", "why", "expected", "risks", "verification").
    """

    MAX_PLAN_STEPS = 5

    @classmethod
    def decompose(
        cls,
        user_goal: str,
        classification: ClassificationResult,
        context: Optional[Dict[str, Any]] = None,
    ) -> InspectablePlan:
        plan_id = f"plan-{uuid.uuid4().hex[:8]}"
        lower = user_goal.lower()

        # 1. Reverse engineering task plan
        if classification.intent == RequestIntent.SPECIALIST_DELEGATION and classification.requires_specialist == "rea":
            steps = [
                InspectableStep(
                    step_id="step-1",
                    goal=user_goal,
                    subgoal="Verify specialist availability and permission gate",
                    tool="mcp_bridge",
                    parameters={"server": "rea", "action": "health_check"},
                    preconditions=["MCP Bridge active", "User permission granted"],
                    expected_outcome="Confirmed REA MCP server status and tool availability",
                    risk_level=StepRiskLevel.LOW,
                    verification_criterion="REA server reports initialized and responsive",
                    recovery_strategy="explain_specialist_unavailable",
                ),
                InspectableStep(
                    step_id="step-2",
                    goal=user_goal,
                    subgoal="Stage target binary within isolated workspace",
                    tool="file_tool",
                    parameters={"action": "verify_target_binary"},
                    dependencies=["step-1"],
                    preconditions=["Binary file exists on local disk"],
                    expected_outcome="Binary path validated and staged for inspection",
                    risk_level=StepRiskLevel.MEDIUM,
                    verification_criterion="Target binary readable and format recognized (ELF/PE/Mach-O)",
                    recovery_strategy="request_target_binary_path",
                ),
                InspectableStep(
                    step_id="step-3",
                    goal=user_goal,
                    subgoal="Execute targeted reverse engineering tool over MCP Bridge",
                    tool="rea_specialist",
                    parameters={"goal": user_goal},
                    dependencies=["step-2"],
                    preconditions=["Specialist ready", "Binary staged"],
                    expected_outcome="Recovered disassembly, symbols, or decompiled structures",
                    risk_level=StepRiskLevel.HIGH,
                    verification_criterion="Structured tool output without execution error",
                    recovery_strategy="fallback_to_string_extraction",
                ),
                InspectableStep(
                    step_id="step-4",
                    goal=user_goal,
                    subgoal="Synthesize technical findings and present evidence",
                    tool="cognitive_synthesizer",
                    parameters={},
                    dependencies=["step-3"],
                    preconditions=["Step 3 output captured"],
                    expected_outcome="Structured reverse-engineering analysis report",
                    risk_level=StepRiskLevel.LOW,
                    verification_criterion="Report contains verified source evidence and findings",
                    recovery_strategy="format_raw_findings",
                ),
            ]
            return InspectablePlan(
                plan_id=plan_id,
                user_goal=user_goal,
                intent=classification.intent.value,
                complexity=classification.complexity.value,
                steps=steps,
                what="Execute safe, isolated reverse engineering analysis using the REA MCP specialist adapter.",
                why="Target binary inspection requires deep native disassembly and demangling capabilities beyond standard tools.",
                tools_intended=["mcp_bridge", "file_tool", "rea_specialist", "cognitive_synthesizer"],
                expected_result="Verified technical analysis of the targeted binary structure, functions, and symbols.",
                verification_method="Step-by-step output contract verification and evidence provenance matching.",
                potential_risks="Binary format incompatibility or missing symbol table. Mitigated by falling back to static string and header extraction.",
            )

        # 2. Autonomous research task plan
        if classification.intent == RequestIntent.AUTONOMOUS_RESEARCH:
            steps = [
                InspectableStep(
                    step_id="step-1",
                    goal=user_goal,
                    subgoal="Analyze research question and generate bounded subquestions",
                    tool="research_decomposer",
                    parameters={"query": user_goal},
                    preconditions=["Query string non-empty"],
                    expected_outcome="2-3 specific, orthogonal research subquestions",
                    risk_level=StepRiskLevel.LOW,
                    verification_criterion="Subquestions cover the primary user intent without duplicate focus",
                    recovery_strategy="use_original_query_directly",
                ),
                InspectableStep(
                    step_id="step-2",
                    goal=user_goal,
                    subgoal="Gather source evidence across local memory and approved sources",
                    tool="web_search",
                    parameters={"subquestions": "from_step_1"},
                    dependencies=["step-1"],
                    preconditions=["Subquestions established"],
                    expected_outcome="Extracted factual claims with source provenance",
                    risk_level=StepRiskLevel.LOW,
                    verification_criterion="At least 1 verifiable source per subquestion retrieved",
                    recovery_strategy="broaden_search_terms",
                ),
                InspectableStep(
                    step_id="step-3",
                    goal=user_goal,
                    subgoal="Cross-evaluate claims, credibility, and identify contradictions",
                    tool="claim_analyzer",
                    parameters={},
                    dependencies=["step-2"],
                    preconditions=["Source evidence gathered"],
                    expected_outcome="Cross-validated claims with confidence scoring and identified gaps",
                    risk_level=StepRiskLevel.LOW,
                    verification_criterion="Distinct classification of verified facts vs hypotheses vs opinions",
                    recovery_strategy="flag_unverified_claims",
                ),
                InspectableStep(
                    step_id="step-4",
                    goal=user_goal,
                    subgoal="Synthesize structured research report with citations",
                    tool="report_synthesizer",
                    parameters={},
                    dependencies=["step-3"],
                    preconditions=["Claims verified"],
                    expected_outcome="Complete Markdown research report with findings and recommendations",
                    risk_level=StepRiskLevel.LOW,
                    verification_criterion="Report contains zero unverified claims and clear confidence ratings",
                    recovery_strategy="produce_basic_summary",
                ),
            ]
            return InspectablePlan(
                plan_id=plan_id,
                user_goal=user_goal,
                intent=classification.intent.value,
                complexity=classification.complexity.value,
                steps=steps,
                what="Conduct multi-step autonomous research, extracting and cross-evaluating claims across verified sources.",
                why="Single-shot queries cannot reliably cross-examine sources or detect contradictions.",
                tools_intended=["research_decomposer", "web_search", "claim_analyzer", "report_synthesizer"],
                expected_result="Structured research report with source citations, confidence metrics, and knowledge gaps.",
                verification_method="Every major claim is validated against its source snippet before final report inclusion.",
                potential_risks="Source unreachability or contradictory assertions. Mitigated by explicit confidence scoring and noting gaps.",
            )

        # 3. Multi-Step Reasoning / General Plan
        steps = [
            InspectableStep(
                step_id="step-1",
                goal=user_goal,
                subgoal="Retrieve relevant domain context and active memory lessons",
                tool="memory_hub",
                parameters={"query": user_goal},
                preconditions=["MemoryHub active"],
                expected_outcome="Relevant lessons and prior experiences recalled",
                risk_level=StepRiskLevel.LOW,
                verification_criterion="Context extracted or confirmed empty",
                recovery_strategy="proceed_without_lessons",
            ),
            InspectableStep(
                step_id="step-2",
                goal=user_goal,
                subgoal="Execute primary analysis and logical problem decomposition",
                tool="reasoning_engine",
                parameters={"query": user_goal},
                dependencies=["step-1"],
                preconditions=["Context prepared"],
                expected_outcome="Structured intermediate reasoning steps and conclusions",
                risk_level=StepRiskLevel.LOW,
                verification_criterion="Logical coherence of intermediate deductions",
                recovery_strategy="re_prompt_with_simplified_constraints",
            ),
            InspectableStep(
                step_id="step-3",
                goal=user_goal,
                subgoal="Critique deductions and verify against constraints",
                tool="outcome_verifier",
                parameters={},
                dependencies=["step-2"],
                preconditions=["Reasoning steps produced"],
                expected_outcome="Verified solution free from logical inconsistencies or hallucinations",
                risk_level=StepRiskLevel.LOW,
                verification_criterion="All specified constraints satisfied",
                recovery_strategy="highlight_unresolved_constraints",
            ),
            InspectableStep(
                step_id="step-4",
                goal=user_goal,
                subgoal="Synthesize concise, actionable final response",
                tool="response_synthesizer",
                parameters={},
                dependencies=["step-3"],
                preconditions=["Solution verified"],
                expected_outcome="Clear, structured response addressing the user's objective",
                risk_level=StepRiskLevel.LOW,
                verification_criterion="Answer directly addresses original goal",
                recovery_strategy="produce_fallback_summary",
            ),
        ]

        return InspectablePlan(
            plan_id=plan_id,
            user_goal=user_goal,
            intent=classification.intent.value,
            complexity=classification.complexity.value,
            steps=steps,
            what="Break problem into logical stages: context recall, deductive reasoning, critique, and synthesis.",
            why="Decomposing complex queries into inspectable stages prevents logical gaps and improves determinism.",
            tools_intended=["memory_hub", "reasoning_engine", "outcome_verifier", "response_synthesizer"],
            expected_result="Rigorous, verified answer satisfying all stated preconditions and constraints.",
            verification_method="Outcome verifier checks that deductions address the goal without constraint violations.",
            potential_risks="Model reasoning latency or ambiguity in query terms. Mitigated by explicit clarification where needed.",
        )
