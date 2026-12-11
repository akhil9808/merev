class PatternDetector:

    def __init__(self):

        self.rules = [
            {
                "keywords": [
                    "AI Agent",
                    "agent",
                    "multi-agent",
                    "autonomous",
                ],
                "message":
                    "Frequent AI-agent research detected",
            },

            {
                "keywords": [
                    "RAG",
                    "vector",
                    "embedding",
                    "retrieval",
                ],
                "message":
                    "Strong focus on retrieval systems detected",
            },

            {
                "keywords": [
                    "LangChain",
                    "OpenAI",
                    "LLM",
                    "Anthropic",
                ],
                "message":
                    "Persistent large-language-model ecosystem interest detected",
            },

            {
                "keywords": [
                    "memory",
                    "knowledge",
                    "graph",
                    "ontology",
                ],
                "message":
                    "Knowledge architecture research patterns detected",
            },

            {
                "keywords": [
                    "Nexora",
                    "cognition",
                    "reasoning",
                    "reflection",
                ],
                "message":
                    "Long-term cognitive architecture evolution detected",
            },
        ]

        print(
            "[PatternDetector] Ready"
        )

    # ---------------------------------------------------------
    # DETECT
    # ---------------------------------------------------------

    def detect(
        self,
        concepts: list,
    ) -> list:

        found_patterns = []

        lowered = [
            str(c).lower()
            for c in concepts
        ]

        for rule in self.rules:

            score = 0

            for keyword in rule[
                "keywords"
            ]:

                keyword_lower = (
                    keyword.lower()
                )

                for concept in lowered:

                    if keyword_lower in concept:
                        score += 1

            # threshold
            if score >= 2:

                found_patterns.append(
                    rule["message"]
                )

        return list(
            set(found_patterns)
        )

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "rules":
                len(self.rules)
        }