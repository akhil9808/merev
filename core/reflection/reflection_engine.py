from dataclasses import dataclass
from core.session.session_memory import (
    SessionMemory
)

from core.reflection.memory_consolidator import (
    MemoryConsolidator
)

from core.reflection.pattern_detector import (
    PatternDetector
)

from core.reflection.insight_generator import (
    InsightGenerator
)


@dataclass(frozen=True)
class QualityScore:
    """
    Immutable canonical execution quality score.

    Reflection owns evaluation only. This contract does not
    execute tools, modify plans, or alter runtime state.
    """

    overall_score: float
    confidence_score: float
    usefulness_score: float
    efficiency_score: float
    schema_compliance_score: float


@dataclass(frozen=True)
class FailureAnalysis:
    """
    Immutable canonical failure attribution.

    pipeline_stage identifies the canonical stage responsible
    for the failure: reasoning, planning, discovery, or
    execution.
    """

    error_code: str
    pipeline_stage: str
    root_cause: str
    recoverable: bool


@dataclass(frozen=True)
class ReflectionRecord:
    """
    Immutable canonical post-execution reflection record.
    """

    trace_id: str
    quality_score: QualityScore
    failure_analysis: FailureAnalysis | None
    goal_satisfied: bool
    confidence_verified: bool
    observations: tuple[str, ...]
    capability_type: str | None = None
    tool_id: str | None = None


class ReflectionEngine:

    def __init__(
        self,
        session_memory=None,
    ):

        self.session_memory = (
            session_memory
            if session_memory is not None
            else SessionMemory()
        )

        self.consolidator = (
            MemoryConsolidator()
        )

        self.detector = (
            PatternDetector()
        )

        self.generator = (
            InsightGenerator()
        )

        print(
            "[ReflectionEngine] Ready"
        )

    # ---------------------------------------------------------
    # REFLECT
    # ---------------------------------------------------------

    # ---------------------------------------------------------
    # CANONICAL TRACE EVALUATION
    # ---------------------------------------------------------

    def evaluate_trace(
        self,
        trace,
    ) -> ReflectionRecord:
        """
        Evaluate a completed execution trace and return an
        immutable canonical ReflectionRecord.

        Reflection remains observational. This method does not
        execute tools, retry work, modify plans, or mutate the
        supplied trace.
        """

        def read_signal(
            name: str,
            default=None,
        ):
            if trace is None:
                return default

            if isinstance(
                trace,
                dict,
            ):
                return trace.get(
                    name,
                    default,
                )

            return getattr(
                trace,
                name,
                default,
            )

        trace_id = read_signal(
            "trace_id",
            "",
        )

        if trace_id is None:
            trace_id = ""

        trace_id = str(
            trace_id
        ).strip()

        if not trace_id:
            raise ValueError(
                "trace must provide a non-empty trace_id"
            )

        quality_score = (
            self.compute_quality_score(
                trace
            )
        )

        success = bool(
            read_signal(
                "success",
                True,
            )
        )

        error_code = read_signal(
            "error_code",
            None,
        )

        failure_analysis = None

        if (
            not success
            or error_code
        ):
            normalized_error_code = (
                str(
                    error_code
                    or "EXECUTION_FAILURE"
                )
                .strip()
            )

            failure_analysis = (
                self.analyze_failure(
                    normalized_error_code,
                    trace,
                )
            )

        goal_satisfied = bool(
            read_signal(
                "goal_satisfied",
                success,
            )
        )

        confidence_verified = bool(
            read_signal(
                "confidence_verified",
                (
                    quality_score
                    .confidence_score
                    >= 0.5
                ),
            )
        )

        capability_type = read_signal(
            "capability_type",
            None,
        )

        if capability_type is not None:
            capability_type = str(
                capability_type
            ).strip() or None

        tool_id = read_signal(
            "tool_id",
            None,
        )

        if tool_id is not None:
            tool_id = str(
                tool_id
            ).strip() or None

        raw_observations = read_signal(
            "observations",
            (),
        )

        if raw_observations is None:
            observations = ()

        elif isinstance(
            raw_observations,
            str,
        ):
            observations = (
                raw_observations,
            )

        else:
            try:
                observations = tuple(
                    str(item)
                    for item in raw_observations
                )

            except TypeError:
                observations = (
                    str(
                        raw_observations
                    ),
                )

        return ReflectionRecord(
            trace_id=trace_id,
            quality_score=quality_score,
            failure_analysis=failure_analysis,
            goal_satisfied=goal_satisfied,
            confidence_verified=(
                confidence_verified
            ),
            observations=observations,
            capability_type=capability_type,
            tool_id=tool_id,
        )

    # ---------------------------------------------------------
    # CANONICAL QUALITY SCORING
    # ---------------------------------------------------------

    def compute_quality_score(
        self,
        trace,
    ) -> QualityScore:
        """
        Compute a deterministic canonical quality score.

        The method accepts trace-like dictionaries or objects.
        Missing signals use conservative neutral defaults.
        All component scores are clamped to the range 0.0-1.0.
        """

        def read_signal(
            name: str,
            default,
        ):
            if trace is None:
                return default

            if isinstance(
                trace,
                dict,
            ):
                return trace.get(
                    name,
                    default,
                )

            return getattr(
                trace,
                name,
                default,
            )

        def clamp(
            value,
        ) -> float:
            try:
                numeric = float(
                    value
                )

            except (
                TypeError,
                ValueError,
            ):
                return 0.5

            return max(
                0.0,
                min(
                    1.0,
                    numeric,
                ),
            )

        success = bool(
            read_signal(
                "success",
                True,
            )
        )

        confidence_score = clamp(
            read_signal(
                "confidence",
                0.5,
            )
        )

        usefulness_score = clamp(
            read_signal(
                "usefulness",
                (
                    1.0
                    if success
                    else 0.0
                ),
            )
        )

        schema_compliance_score = clamp(
            read_signal(
                "schema_compliance",
                (
                    1.0
                    if success
                    else 0.0
                ),
            )
        )

        retry_count = read_signal(
            "retry_count",
            0,
        )

        try:
            retry_count = max(
                0,
                int(
                    retry_count
                ),
            )

        except (
            TypeError,
            ValueError,
        ):
            retry_count = 0

        efficiency_score = max(
            0.0,
            1.0 - (
                min(
                    retry_count,
                    4,
                )
                * 0.25
            ),
        )

        overall_score = (
            (
                confidence_score
                + usefulness_score
                + efficiency_score
                + schema_compliance_score
            )
            / 4.0
        )

        return QualityScore(
            overall_score=round(
                overall_score,
                4,
            ),
            confidence_score=round(
                confidence_score,
                4,
            ),
            usefulness_score=round(
                usefulness_score,
                4,
            ),
            efficiency_score=round(
                efficiency_score,
                4,
            ),
            schema_compliance_score=round(
                schema_compliance_score,
                4,
            ),
        )

    # ---------------------------------------------------------
    # CANONICAL FAILURE ANALYSIS
    # ---------------------------------------------------------

    def analyze_failure(
        self,
        error_code: str,
        trace,
    ) -> FailureAnalysis:
        """
        Deterministically attribute an execution failure to
        its canonical pipeline stage.

        Reflection performs analysis only. It does not retry,
        re-plan, invoke tools, or modify execution state.
        """

        if not isinstance(
            error_code,
            str,
        ):
            raise TypeError(
                "error_code must be a string"
            )

        normalized_code = (
            error_code
            .strip()
            .upper()
        )

        if not normalized_code:
            raise ValueError(
                "error_code must not be empty"
            )

        stage_prefixes = (
            (
                "REASON",
                "reasoning",
            ),
            (
                "INTENT",
                "reasoning",
            ),
            (
                "DECISION",
                "reasoning",
            ),
            (
                "PLAN",
                "planning",
            ),
            (
                "GOAL",
                "planning",
            ),
            (
                "DISCOVERY",
                "discovery",
            ),
            (
                "CAPABILITY",
                "discovery",
            ),
            (
                "RESOLUTION",
                "discovery",
            ),
            (
                "TOOL",
                "execution",
            ),
            (
                "EXECUTION",
                "execution",
            ),
            (
                "RUNTIME",
                "execution",
            ),
            (
                "TIMEOUT",
                "execution",
            ),
            (
                "PROVIDER",
                "execution",
            ),
        )

        pipeline_stage = "execution"

        for (
            prefix,
            stage,
        ) in stage_prefixes:

            if normalized_code.startswith(
                prefix
            ):
                pipeline_stage = stage
                break

        recoverable_codes = (
            "TIMEOUT",
            "PROVIDER",
            "RUNTIME",
            "TOOL",
            "DISCOVERY",
            "CAPABILITY",
            "RESOLUTION",
        )

        recoverable = any(
            normalized_code.startswith(
                prefix
            )
            for prefix in recoverable_codes
        )

        root_cause = (
            normalized_code
            .replace(
                "_",
                " ",
            )
            .strip()
            .lower()
        )

        if not root_cause:
            root_cause = (
                "unknown execution failure"
            )

        return FailureAnalysis(
            error_code=normalized_code,
            pipeline_stage=pipeline_stage,
            root_cause=root_cause,
            recoverable=recoverable,
        )

    def reflect(
        self,
    ) -> dict:

        # -------------------------------------------------
        # SESSION CONTEXT
        # -------------------------------------------------

        context = (
            self.session_memory
            .get_context()
        )

        concepts = context.get(
            "concepts",
            []
        )

        thoughts = context.get(
            "thoughts",
            []
        )

        # -------------------------------------------------
        # CONSOLIDATION
        # -------------------------------------------------

        concept_clusters = (
            self.consolidator
            .consolidate(
                concepts
            )
        )

        # -------------------------------------------------
        # PATTERN DETECTION
        # -------------------------------------------------

        patterns = (
            self.detector.detect(
                concepts
            )
        )

        # -------------------------------------------------
        # INSIGHT GENERATION
        # -------------------------------------------------

        insights = (
            self.generator.generate(
                concept_clusters,
                patterns,
            )
        )

        return {
            "concept_clusters":
                concept_clusters,

            "patterns":
                patterns,

            "insights":
                insights,

            "thought_count":
                len(thoughts),

            "concept_count":
                len(concepts),
        }

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "status": "ready",
            "systems": [
                "memory_consolidator",
                "pattern_detector",
                "insight_generator",
            ],
        }
