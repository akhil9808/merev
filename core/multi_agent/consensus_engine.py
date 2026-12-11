class ConsensusEngine:

    def __init__(self):

        print(
            "[ConsensusEngine] Ready"
        )

    def resolve(
        self,
        proposals: list,
    ) -> str:

        if not proposals:
            return "no_consensus"

        return proposals[0]
