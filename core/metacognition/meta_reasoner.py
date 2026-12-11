from core.metacognition.knowledge_gap_analyzer import (
    KnowledgeGapAnalyzer
)

from core.metacognition.research_strategy import (
    ResearchStrategy
)

from core.metacognition.curiosity_engine import (
    CuriosityEngine
)

from core.metacognition.self_awareness import (
    SelfAwareness
)

from core.metacognition.capability_forecaster import (
    CapabilityForecaster
)


class MetaReasoner:

    def __init__(self):

        self.gap_analyzer = (
            KnowledgeGapAnalyzer()
        )

        self.strategy = (
            ResearchStrategy()
        )

        self.curiosity = (
            CuriosityEngine()
        )

        self.self_awareness = (
            SelfAwareness()
        )

        self.forecaster = (
            CapabilityForecaster()
        )

        print(
            "[MetaReasoner] Ready"
        )

    # ---------------------------------------------------------
    # REASON
    # ---------------------------------------------------------

    def reason(
        self,
        cognition_result: dict,
        capabilities: list,
    ) -> dict:

        gaps = (
            self.gap_analyzer.analyze(
                cognition_result
            )
        )

        strategy = (
            self.strategy.build(
                gaps
            )
        )

        curiosity = (
            self.curiosity.generate(
                gaps
            )
        )

        awareness = (
            self.self_awareness.status()
        )

        forecast = (
            self.forecaster.forecast(
                capabilities
            )
        )

        return {
            "knowledge_gaps": gaps,
            "research_strategy": strategy,
            "curiosity_questions": curiosity,
            "self_awareness": awareness,
            "forecast": forecast,
        }