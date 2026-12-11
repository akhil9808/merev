from dataclasses import dataclass
from typing import Optional


@dataclass(slots=True)
class MatchingResult:

    worker_name: Optional[str]

    score: float

    matched_capabilities: list[str]

    missing_capabilities: list[str]

    success: bool

    reason: str = ""