from core.autonomy.weakness_observer import (
    WeaknessObserver
)

from core.autonomy.solution_researcher import (
    SolutionResearcher
)

from core.autonomy.architecture_learner import (
    ArchitectureLearner
)

from core.autonomy.approach_comparator import (
    ApproachComparator
)

from core.autonomy.upgrade_proposer import (
    UpgradeProposer
)

from core.autonomy.safe_executor import (
    SafeExecutor
)

from core.autonomy.outcome_analyzer import (
    OutcomeAnalyzer
)

from core.autonomy.reflection_cycle import (
    ReflectionCycle
)


class RecursiveImprover:

    def __init__(self):

        self.observer = (
            WeaknessObserver()
        )

        self.researcher = (
            SolutionResearcher()
        )

        self.learner = (
            ArchitectureLearner()
        )

        self.comparator = (
            ApproachComparator()
        )

        self.proposer = (
            UpgradeProposer()
        )

        self.executor = (
            SafeExecutor()
        )

        self.analyzer = (
            OutcomeAnalyzer()
        )

        self.reflection = (
            ReflectionCycle()
        )

        print(
            "[RecursiveImprover] Ready"
        )

    def improve(
        self,
        issues: list,
    ) -> dict:

        observed = (
            self.observer.observe(
                issues
            )
        )

        research = (
            self.researcher.research(
                observed[
                    "weaknesses"
                ]
            )
        )

        learnings = (
            self.learner.learn(
                research
            )
        )

        comparison = (
            self.comparator.compare(
                learnings
            )
        )

        proposals = (
            self.proposer.propose(
                comparison
            )
        )

        execution = (
            self.executor.execute(
                proposals
            )
        )

        outcomes = (
            self.analyzer.analyze(
                execution
            )
        )

        reflections = (
            self.reflection.reflect(
                outcomes
            )
        )

        return {
            "observed": observed,
            "research": research,
            "learnings": learnings,
            "comparison": comparison,
            "proposals": proposals,
            "execution": execution,
            "outcomes": outcomes,
            "reflections": reflections,
        }