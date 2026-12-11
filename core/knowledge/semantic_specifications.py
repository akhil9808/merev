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
                        r"\bgit\s+repository\b",
                        r"\bgit\s+repo\b",
                        r"\brepository\b",
                    ),
                    negative_patterns=(
                        r"\bnot\s+a\s+git\s+repository\b",
                        r"\bnot\s+a\s+repository\b",
                    ),
                ),
                SemanticFactSpec(
                    name="operation",
                    positive_patterns=(
                        r"\bstores?\s+commits?\b",
                        r"\bmaintains?\s+commits?\b",
                        r"\bcontains?\s+commits?\b",
                        r"\bmaintains?\s+a\s+repository\s+of\s+commits?\b",
                        r"\brepository\s+of\s+commits?\b",
            r"\bcommits?\s+(?:are|is)\s+stored\s+in\s+(?:a\s+)?repository\b",
            r"\bcommits?\s+(?:are|is)\s+maintained\s+in\s+(?:a\s+)?repository\b",
                    ),
                    negative_patterns=(
                        r"\bdoes\s+not\s+store\s+commits?\b",
                        r"\bdoesn't\s+store\s+commits?\b",
                        r"\bnever\s+stores?\s+commits?\b",
                    ),
                ),
                SemanticFactSpec(
                    name="identity",
                    positive_patterns=(
                        r"\bcommit\s+identity\b",
                        r"\bcommit\s+id(?:entifier)?\b",
                        r"\bcommit\s+hash\b",
                        r"\bcommit\s+sha\b",
                        r"\beach\s+commit\s+identified\s+by\s+(?:its\s+)?hash\b",
                        r"\bcommit(?:s)?\s+identified\s+by\s+(?:its\s+)?hash\b",
            r"\bcommit(?:s)?\s+(?:are|is)\s+identified\s+by\s+(?:a\s+)?(?:commit\s+)?hash\b",
            r"\beach\s+commit\s+has\s+(?:a\s+)?commit\s+hash\b",
            r"\bidentifies?\s+each\s+commit\s+by\s+(?:its\s+)?hash\b",
                    ),
                    negative_patterns=(
                        r"\bcommit(?:s)?\s+(?:do\s+not|don't)\s+have\s+(?:a\s+)?(?:hash|sha|identifier)\b",
                        r"\bno\s+commit\s+(?:hash|sha|identifier)\b",
            r"\bcommit(?:s)?\s+(?:are|is)\s+not\s+identified\s+by\s+(?:a\s+)?(?:commit\s+)?hash\b",
            r"\bcommit(?:s)?\s+(?:are|is)\s+not\s+identified\s+by\s+(?:its\s+)?hash\b",
            r"\bcommit(?:s)?\s+(?:do\s+not|don\'t)\s+have\s+(?:a\s+)?commit\s+hash\b",
                    ),
                ),
                SemanticFactSpec(
                    name="parent_relationship",
                    positive_patterns=(
                        r"\bparent\s+commit\b",
                        r"\bparent\s+relationship\b",
                        r"\bparent\s+relationships\b",
                        r"\bparent\s+references?\b",
                        r"\bprevious\s+commit\b",
                        r"\blink(?:s|ed)?\s+to\s+(?:its\s+)?previous\s+commit\b",
                        r"\brecords?\s+parent\s+relationships?\b",
            r"\blinks?\s+commits?\s+through\s+parent\s+references?\b",
                    ),
                    negative_patterns=(
                        r"\bcommits?\s+(?:do\s+not|don't)\s+have\s+(?:parent|parent\s+relationships?)\b",
                        r"\bno\s+parent\s+relationships?\b",
                        r"\bdoes\s+not\s+describe\s+(?:the\s+)?parent\s+relationships?\b",
                        r"\bdoes\s+not\s+mention\s+(?:the\s+)?parent\s+relationships?\b",
                        r"\bomits?\s+(?:the\s+)?parent\s+relationships?\b",
            r"\bdoes\s+not\s+preserve\s+(?:the\s+)?parent\s+relationships?\b",
            r"\bdoes\s+not\s+preserve\s+(?:any\s+)?parent\s+relationships?\b",
            r"\bdoesn\'t\s+preserve\s+(?:the\s+)?parent\s+relationships?\b",
            r"\bdoesn\'t\s+preserve\s+(?:any\s+)?parent\s+relationships?\b",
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
                        r"\bresearch\s+study\b",
                        r"\bstudy\b",
                        r"\bexperiment\b",
                    ),
                    negative_patterns=(
                        r"\bnot\s+a\s+research\s+study\b",
                    ),
                ),
                SemanticFactSpec(
                    name="hypothesis",
                    positive_patterns=(
                        r"\bhypothesis\b",
                        r"\bproposed\s+hypothesis\b",
                        r"\btested\s+(?:the\s+)?hypothesis\b",
                    ),
                    negative_patterns=(
                        r"\bno\s+hypothesis\b",
                        r"\b(?:does\s+not|doesn't)\s+(?:state|have|propose)\s+(?:a\s+)?hypothesis\b",
                    ),
                ),
                SemanticFactSpec(
                    name="methodology",
                    positive_patterns=(
                        r"\bmethodology\b",
                        r"\bmethod\b",
                        r"\bexperimental\s+method\b",
                        r"\btested\s+using\b",
                        r"\bhow\s+(?:the\s+)?(?:study|experiment)\s+was\s+conducted\b",
                        '\\bhow\\s+(?:it|the\\s+experiment|the\\s+study)\\s+was\\s+conducted\\b',
                    ),
                    negative_patterns=(
                        r"\b(?:does\s+not|doesn't)\s+(?:describe|explain)\s+(?:the\s+)?(?:methodology|method)\b",
                        r"\bno\s+methodology\b",
                    ),
                ),
                SemanticFactSpec(
                    name="results",
                    positive_patterns=(
                        r"\bresults?\b",
                        r"\bfindings?\b",
                        r"\bshowed\b",
                        r"\bobserved\b",
                    ),
                    negative_patterns=(
                        r"\b(?:no|without)\s+(?:reported\s+)?results?\b",
                        r"\b(?:does\s+not|doesn't)\s+report\s+results?\b",
                    ),
                ),
                SemanticFactSpec(
                    name="limitations",
                    positive_patterns=(
                        r"\blimitations?\b",
                        r"\blimit\b",
                        r"\bconstraints?\b",
                        r"\bdiscusses?\s+(?:its\s+)?limitations?\b",
                    ),
                    negative_patterns=(
                        r"\bno\s+limitations?\b",
                        r"\b(?:has|have)\s+no\s+limitations?\b",
                        r"\bwithout\s+limitations?\b",
                        r"\b(?:does\s+not|doesn't)\s+discuss\s+limitations?\b",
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
                        r"\bsubject\b",
                        r"\btopic\b",
                        r"\bexplains?\b",
                        '\\bdiscuss(?:es)?\\s+(?:the\\s+)?(?:system|topic|subject)\\b',
                    ),
                ),
                SemanticFactSpec(
                    name="claim_or_mechanism",
                    positive_patterns=(
                        r"\bclaim\b",
                        r"\bmechanism\b",
                        r"\bhow\b",
                        r"\bexplains?\b",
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
                        r"\bsubject\b",
                        r"\btopic\b",
                        r"\babout\b",
                        '\\bexplains?\\s+(?:the\\s+)?(?:system|topic|subject)\\b',
                        '\\bdiscuss(?:es)?\\s+(?:the\\s+)?(?:system|topic|subject)\\b',
                    ),
                ),
                SemanticFactSpec(
                    name="claim_or_behavior",
                    positive_patterns=(
                        r"\bclaim\b",
                        r"\bbehavior\b",
                        r"\bbehaviour\b",
                        r"\bdoes\b",
                        r"\bprovides?\b",
                    ),
                ),
            ),
        ),
    )
)
