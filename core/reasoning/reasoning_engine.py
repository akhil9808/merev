from core.reasoning.inference_builder import (
    InferenceBuilder
)

from core.reasoning.hypothesis_generator import (
    HypothesisGenerator
)

from core.reasoning.chain_of_thought import (
    ChainOfThought
)

from core.knowledge.entity_extractor import (
    EntityExtractor
)


class ReasoningEngine:

    def __init__(self):

        self.extractor = (
            EntityExtractor()
        )

        self.inference_builder = (
            InferenceBuilder()
        )

        self.hypothesis_generator = (
            HypothesisGenerator()
        )

        self.chain = (
            ChainOfThought()
        )

        print(
            "[ReasoningEngine] Ready"
        )

    # ---------------------------------------------------------
    # REASON
    # ---------------------------------------------------------

    def reason(
        self,
        query: str,
    ) -> dict:

        extracted = (
            self.extractor.extract(
                query
            )
        )

        concepts = extracted.get(
            "concepts",
            []
        )

        hypotheses = (
            self.hypothesis_generator.generate(
                query
            )
        )

        inferences = (
            self.inference_builder.build(
                concepts
            )
        )

        chain = (
            self.chain.build(
                query,
                hypotheses,
                inferences,
            )
        )

        return {
            "query": query,
            "concepts": concepts,
            "hypotheses": hypotheses,
            "inferences": inferences,
            "chain_of_thought": chain,
        }
