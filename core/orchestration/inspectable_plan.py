"""
MEREV Intelligence Core — Inspectable Plan Data Structures & Contracts.

Part of Phase 2 Deliverable:
Provides structured, transparent, inspectable plans containing goals,
subgoals, dependencies, preconditions, expected outcomes, risk levels,
recovery strategies, and verification criteria.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional


class StepRiskLevel(str, Enum):
    LOW = "low"            # Read-only inspection, deterministic arithmetic, memory read
    MEDIUM = "medium"      # File creation, local model reasoning, external web fetch
    HIGH = "high"          # File modification, script execution, specialist delegation
    CRITICAL = "critical"  # Protected system operations, sandbox promotion (requires human gate)


class StepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    VERIFIED = "verified"
    FAILED = "failed"
    SKIPPED = "skipped"
    RECOVERED = "recovered"


@dataclass
class InspectableStep:
    step_id: str
    goal: str
    subgoal: str
    tool: Optional[str] = None
    parameters: Dict[str, Any] = field(default_factory=dict)
    dependencies: List[str] = field(default_factory=list)
    preconditions: List[str] = field(default_factory=list)
    expected_outcome: str = ""
    risk_level: StepRiskLevel = StepRiskLevel.LOW
    verification_criterion: str = ""
    recovery_strategy: str = "abort_and_explain"
    status: StepStatus = StepStatus.PENDING
    observation: Optional[str] = None
    verification_result: Optional[bool] = None
    error_message: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "step_id": self.step_id,
            "goal": self.goal,
            "subgoal": self.subgoal,
            "tool": self.tool,
            "parameters": self.parameters,
            "dependencies": self.dependencies,
            "preconditions": self.preconditions,
            "expected_outcome": self.expected_outcome,
            "risk_level": self.risk_level.value,
            "verification_criterion": self.verification_criterion,
            "recovery_strategy": self.recovery_strategy,
            "status": self.status.value,
            "observation": self.observation,
            "verification_result": self.verification_result,
            "error_message": self.error_message,
        }


@dataclass
class InspectablePlan:
    plan_id: str
    user_goal: str
    intent: str
    complexity: str
    steps: List[InspectableStep] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    status: str = "pending"  # "pending" | "executing" | "completed" | "failed"
    
    # Transparent human-readable explanations required by Section 2.2
    what: str = ""           # What MEREV plans to do
    why: str = ""            # Why this strategy was selected
    tools_intended: List[str] = field(default_factory=list)  # Which tools it intends to use
    expected_result: str = "" # What it expects as the final outcome
    verification_method: str = "" # How it will verify completion
    potential_risks: str = "" # What can go wrong and how it recovers

    def to_dict(self) -> Dict[str, Any]:
        return {
            "plan_id": self.plan_id,
            "user_goal": self.user_goal,
            "intent": self.intent,
            "complexity": self.complexity,
            "created_at": self.created_at,
            "status": self.status,
            "explanations": {
                "what": self.what,
                "why": self.why,
                "tools_intended": self.tools_intended,
                "expected_result": self.expected_result,
                "verification_method": self.verification_method,
                "potential_risks": self.potential_risks,
            },
            "steps": [s.to_dict() for s in self.steps],
        }

    def generate_explanation_markdown(self) -> str:
        """Renders an inspectable plan into an observable, formatted Markdown summary."""
        lines = [
            f"### 📋 Inspectable Execution Plan (`{self.plan_id}`)",
            f"**Objective:** {self.user_goal}",
            f"**Complexity:** `{self.complexity}` | **Strategy Intent:** `{self.intent}`",
            "",
            "#### Plan Rationale & Safeguards:",
            f"- **What:** {self.what}",
            f"- **Why:** {self.why}",
            f"- **Tools Selected:** {', '.join(f'`{t}`' for t in self.tools_intended) if self.tools_intended else 'None (deterministic / cognitive)'}",
            f"- **Expected Outcome:** {self.expected_result}",
            f"- **Verification Criterion:** {self.verification_method}",
            f"- **Potential Risks & Failure Mitigations:** {self.potential_risks}",
            "",
            f"#### Subgoals & Step Breakdown ({len(self.steps)} steps):",
        ]

        for idx, s in enumerate(self.steps, 1):
            tool_str = f" [Tool: `{s.tool}`]" if s.tool else ""
            risk_badge = f"**[{s.risk_level.value.upper()}]**" if s.risk_level in (StepRiskLevel.HIGH, StepRiskLevel.CRITICAL) else f"[{s.risk_level.value}]"
            lines.append(f"{idx}. {risk_badge} **{s.subgoal}**{tool_str}")
            lines.append(f"   - *Preconditions:* {', '.join(s.preconditions) if s.preconditions else 'None'}")
            lines.append(f"   - *Expected:* {s.expected_outcome}")
            lines.append(f"   - *Verification:* {s.verification_criterion}")

        return "\n".join(lines)
