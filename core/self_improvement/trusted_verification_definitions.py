"""
System-owned trusted verification definitions.

Verification IDs and completion criteria are supplied only by system
composition. Proposal generation and LLM-generated content do not
receive a registration API.
"""

from __future__ import annotations

from core.completion.contracts import CompletionContract


CANARY_SAFETY_V2 = CompletionContract(
    objective="canary safety",
    verification_methods=(
        "canary-safety-v2",
    ),
    success_criteria=(
        "v2-status-standard",
        "v2-status-isolated",
        "v2-static-standard",
        "v2-static-isolated",
        "v2-behavior-standard",
        "v2-behavior-isolated",
    ),
    evidence_requirements=(
        "v2-status-standard",
        "v2-status-isolated",
        "v2-static-standard",
        "v2-static-isolated",
        "v2-behavior-standard",
        "v2-behavior-isolated",
    ),
)


TRUSTED_VERIFICATION_DEFINITIONS = {
    "canary-safety-v2": CANARY_SAFETY_V2,
}
