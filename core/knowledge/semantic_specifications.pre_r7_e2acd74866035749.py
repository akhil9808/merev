from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence


@dataclass(frozen=True)
class SemanticFactSpec:
    name: str
    positive_patterns: tuple[str, ...]
    negative_patterns: tuple[str, ...] = ()
    weight: float = 1.0


@dataclass(frozen=True)
class SemanticSpecification:
    name: str
    source_types: tuple[str, ...]
    facts: tuple[SemanticFactSpec, ...]
    priority: int = 0

    def matches(self, source_type: str) -> bool:
        return source_type.lower() in {
            value.lower() for value in self.source_types
        }


class SemanticSpecificationRegistry:
    def __init__(self, specifications: Iterable[SemanticSpecification] = ()):
        self.specifications = tuple(specifications)

    def select(self, source_type: str) -> SemanticSpecification | None:
        matches = [
            spec
            for spec in self.specifications
            if spec.matches(source_type)
        ]

        if not matches:
            return None

        return sorted(
            matches,
            key=lambda spec: spec.priority,
            reverse=True,
        )[0]


DEFAULT_SEMANTIC_SPECIFICATION_REGISTRY = SemanticSpecificationRegistry(
    specifications=(
        SemanticSpecification(
            name="git.commit",
            source_types=("github",),
            priority=100,
            facts=(
                SemanticFactSpec(
                    name="subject",
                    positive_patterns=(
                        r"git\s+repository",
                        r"git\s+repo",
                        r"repository",
                    ),
                    negative_patterns=(
                        r"not\s+a\s+git\s+repository",
                        r"not\s+a\s+repository",
                    ),
                ),
                SemanticFactSpec(
                    name="operation",
                    positive_patterns=(
                        r"stores?\s+commits?",
                        r"maintains?\s+commits?",
                        r"contains?\s+commits?",
                        r"maintains?\s+a\s+repository\s+of\s+commits?",
                        r"repository\s+of\s+commits?",
                    ),
                    negative_patterns=(
                        r"does\s+not\s+store\s+commits?",
                        r"doesn't\s+store\s+commits?",
                        r"never\s+stores?\s+commits?",
                    ),
                ),
                SemanticFactSpec(
                    name="identity",
                    positive_patterns=(
                        r"commit\s+identity",
                        r"commit\s+id(?:entifier)?",
                        r"commit\s+hash",
                        r"commit\s+sha",
                        r"each\s+commit\s+identified\s+by\s+(?:its\s+)?hash",
                        r"commit(?:s)?\s+identified\s+by\s+(?:its\s+)?hash",
                    ),
                    negative_patterns=(
                        r"commit(?:s)?\s+(?:do\s+not|don't)\s+have\s+(?:a\s+)?(?:hash|sha|identifier)",
                        r"no\s+commit\s+(?:hash|sha|identifier)",
                    ),
                ),
                SemanticFactSpec(
                    name="parent_relationship",
                    positive_patterns=(
                        r"parent\s+commit",
                        r"parent\s+relationship",
                        r"parent\s+relationships",
                        r"parent\s+references?",
                        r"previous\s+commit",
                        r"link(?:s|ed)?\s+to\s+(?:its\s+)?previous\s+commit",
                        r"records?\s+parent\s+relationships?",
                    ),
                    negative_patterns=(
                        r"commits?\s+(?:do\s+not|don't)\s+have\s+(?:parent|parent\s+relationships?)",
                        r"no\s+parent\s+relationships?",
                        r"does\s+not\s+describe\s+(?:the\s+)?parent\s+relationships?",
                        r"does\s+not\s+mention\s+(?:the\s+)?parent\s+relationships?",
                        r"omits?\s+(?:the\s+)?parent\s+relationships?",
                    ),
                ),
            ),
        ),

        SemanticSpecification(
            name="research.knowledge",
            source_types=("research", "paper"),
            priority=60,
            facts=(
                SemanticFactSpec(
                    name="subject",
                    positive_patterns=(
                        r"research\s+study",
                        r"study",
                        r"experiment",
                    ),
                    negative_patterns=(
                        r"not\s+a\s+research\s+study",
                    ),
                ),
                SemanticFactSpec(
                    name="hypothesis",
                    positive_patterns=(
                        r"hypothesis",
                        r"proposed\s+hypothesis",
                        r"tested\s+(?:the\s+)?hypothesis",
                    ),
                    negative_patterns=(
                        r"no\s+hypothesis",
                        r"(?:does\s+not|doesn't)\s+(?:state|have|propose)\s+(?:a\s+)?hypothesis",
                    ),
                ),
                SemanticFactSpec(
                    name="methodology",
                    positive_patterns=(
                        r"methodology",
                        r"method",
                        r"experimental\s+method",
                        r"tested\s+using",
                        r"how\s+(?:the\s+)?(?:study|experiment)\s+was\s+conducted",
                    ),
                    negative_patterns=(
                        r"(?:does\s+not|doesn't)\s+(?:describe|explain)\s+(?:the\s+)?(?:methodology|method)",
                        r"no\s+methodology",
                    ),
                ),
                SemanticFactSpec(
                    name="results",
                    positive_patterns=(
                        r"results?",
                        r"findings?",
                        r"showed",
                        r"observed",
                    ),
                    negative_patterns=(
                        r"(?:no|without)\s+(?:reported\s+)?results?",
                        r"(?:does\s+not|doesn't)\s+report\s+results?",
                    ),
                ),
                SemanticFactSpec(
                    name="limitations",
                    positive_patterns=(
                        r"limitations?",
                        r"limit",
                        r"constraints?",
                        r"discusses?\s+(?:its\s+)?limitations?",
                    ),
                    negative_patterns=(
                        r"no\s+limitations?",
                        r"(?:has|have)\s+no\s+limitations?",
                        r"without\s+limitations?",
                        r"(?:does\s+not|doesn't)\s+discuss\s+limitations?",
                    ),
                ),
            ),
        ),

        # Preserve the currently validated Web/YouTube specifications.
        SemanticSpecification(
            name="youtube.knowledge",
            source_types=("youtube",),
            priority=50,
            facts=(
                SemanticFactSpec(
                    name="subject",
                    positive_patterns=(
                        r"subject",
                        r"topic",
                        r"explains?",
                    ),
                ),
                SemanticFactSpec(
                    name="claim_or_mechanism",
                    positive_patterns=(
                        r"claim",
                        r"mechanism",
                        r"how",
                        r"explains?",
                    ),
                ),
            ),
        ),

        SemanticSpecification(
            name="web.knowledge",
            source_types=("web",),
            priority=50,
            facts=(
                SemanticFactSpec(
                    name="subject",
                    positive_patterns=(
                        r"subject",
                        r"topic",
                        r"about",
                    ),
                ),
                SemanticFactSpec(
                    name="claim_or_behavior",
                    positive_patterns=(
                        r"claim",
                        r"behavior",
                        r"behaviour",
                        r"does",
                        r"provides?",
                    ),
                ),
            ),
        ),
    )
)
