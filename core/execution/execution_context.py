from dataclasses import (
    dataclass,
    field,
)

from typing import (
    Any,
    Dict,
    List,
)

import time


@dataclass
class ExecutionContext:

    # ---------------------------------------------------------
    # CORE
    # ---------------------------------------------------------

    execution_id: str = ""

    worker_name: str = ""

    intent: str = ""

    goal: str = ""

    # ---------------------------------------------------------
    # ORIGINAL USER QUERY
    # ---------------------------------------------------------

    original_query: str = ""

    # ---------------------------------------------------------
    # INPUTS
    # ---------------------------------------------------------

    inputs: Dict[str, Any] = field(
        default_factory=dict
    )

    # ---------------------------------------------------------
    # MEMORY
    # ---------------------------------------------------------

    memory_context: Dict[
        str,
        Any
    ] = field(
        default_factory=dict
    )

    # ---------------------------------------------------------
    # DEPENDENCIES
    # ---------------------------------------------------------

    dependency_outputs: Dict[
        str,
        Any
    ] = field(
        default_factory=dict
    )

    # ---------------------------------------------------------
    # METADATA
    # ---------------------------------------------------------

    metadata: Dict[
        str,
        Any
    ] = field(
        default_factory=dict
    )

    # ---------------------------------------------------------
    # TIMING
    # ---------------------------------------------------------

    created_at: float = field(
        default_factory=time.time
    )

    # ---------------------------------------------------------
    # SERIALIZATION
    # ---------------------------------------------------------

    def to_dict(self):

        return {
            "execution_id":
                self.execution_id,

            "worker_name":
                self.worker_name,

            "intent":
                self.intent,

            "goal":
                self.goal,

            "original_query":
                self.original_query,

            "inputs":
                self.inputs,

            "memory_context":
                self.memory_context,

            "dependency_outputs":
                self.dependency_outputs,

            "metadata":
                self.metadata,

            "created_at":
                self.created_at,
        }