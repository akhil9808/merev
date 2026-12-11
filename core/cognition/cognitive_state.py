from dataclasses import dataclass, field
from typing import Any, Dict, List
import time


@dataclass
class CognitiveState:

    # ---------------------------------------------------------
    # CORE INPUT
    # ---------------------------------------------------------

    user_input: str = ""

    goal: str = ""

    intent: str = ""

    # ---------------------------------------------------------
    # REASONING
    # ---------------------------------------------------------

    reasoning_output: Dict[str, Any] = field(
        default_factory=dict
    )

    # ---------------------------------------------------------
    # PLANNING
    # ---------------------------------------------------------

    execution_plan: List[Dict[str, Any]] = field(
        default_factory=list
    )

    # ---------------------------------------------------------
    # EXECUTION
    # ---------------------------------------------------------

    execution_results: List[Dict[str, Any]] = field(
        default_factory=list
    )

    # ---------------------------------------------------------
    # REFLECTION
    # ---------------------------------------------------------

    reflection_output: Dict[str, Any] = field(
        default_factory=dict
    )

    # ---------------------------------------------------------
    # MEMORY
    # ---------------------------------------------------------

    memory_updates: List[Dict[str, Any]] = field(
        default_factory=list
    )

    # ---------------------------------------------------------
    # PIPELINE STATE
    # ---------------------------------------------------------

    current_stage: str = "initialized"

    success: bool = False

    errors: List[str] = field(
        default_factory=list
    )

    created_at: float = field(
        default_factory=time.time
    )

    updated_at: float = field(
        default_factory=time.time
    )

    # ---------------------------------------------------------
    # UPDATE STAGE
    # ---------------------------------------------------------

    def set_stage(
        self,
        stage: str,
    ):

        self.current_stage = stage

        self.updated_at = time.time()

    # ---------------------------------------------------------
    # ADD ERROR
    # ---------------------------------------------------------

    def add_error(
        self,
        error: str,
    ):

        self.errors.append(error)

        self.updated_at = time.time()

    # ---------------------------------------------------------
    # MARK SUCCESS
    # ---------------------------------------------------------

    def mark_success(self):

        self.success = True

        self.updated_at = time.time()

    # ---------------------------------------------------------
    # SERIALIZE
    # ---------------------------------------------------------

    def to_dict(self):

        return {
            "user_input": self.user_input,
            "goal": self.goal,
            "intent": self.intent,
            "reasoning_output": self.reasoning_output,
            "execution_plan": self.execution_plan,
            "execution_results": self.execution_results,
            "reflection_output": self.reflection_output,
            "memory_updates": self.memory_updates,
            "current_stage": self.current_stage,
            "success": self.success,
            "errors": self.errors,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }