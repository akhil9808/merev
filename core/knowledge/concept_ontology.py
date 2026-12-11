class ConceptOntology:

    def __init__(self):

        # -------------------------------------------------
        # CANONICAL CONCEPT MAP
        # -------------------------------------------------

        self.alias_map = {

            # AI
            "llm": "Large Language Model",
            "llms": "Large Language Model",
            "gpt": "Large Language Model",
            "chatgpt": "Large Language Model",

            # Retrieval
            "rag": "Retrieval Augmented Generation",
            "vector db": "Vector Database",
            "vectordb": "Vector Database",
            "embeddings": "Embeddings",

            # Agents
            "agent": "AI Agent",
            "agents": "AI Agent",
            "multi-agent": "Multi-Agent System",
            "multiagent": "Multi-Agent System",

            # Frameworks
            "langchain": "LangChain",
            "langgraph": "LangGraph",

            # Companies
            "openai": "OpenAI",
            "anthropic": "Anthropic",
            "google deepmind": "DeepMind",

            # Architecture
            "ai os": "AI Operating System",
            "ai operating system": "AI Operating System",

            # Nexora
            "nexora": "Nexora",
        }

        # -------------------------------------------------
        # RELATIONSHIP GRAPH
        # -------------------------------------------------

        self.relationships = {

            "LangChain": [
                "AI Agent",
                "Large Language Model",
                "Retrieval Augmented Generation",
            ],

            "LangGraph": [
                "LangChain",
                "Multi-Agent System",
            ],

            "Large Language Model": [
                "Embeddings",
                "AI Agent",
                "OpenAI",
                "Anthropic",
            ],

            "AI Operating System": [
                "AI Agent",
                "Memory System",
                "Knowledge Graph",
            ],

            "Nexora": [
                "AI Operating System",
                "Memory System",
                "Knowledge Graph",
            ],
        }

        print(
            "[ConceptOntology] Ready"
        )

    # ---------------------------------------------------------
    # NORMALIZE
    # ---------------------------------------------------------

    def normalize(
        self,
        concept: str,
    ) -> str:

        if not concept:
            return ""

        cleaned = (
            concept
            .strip()
            .lower()
        )

        return self.alias_map.get(
            cleaned,
            concept.strip(),
        )

    # ---------------------------------------------------------
    # RELATED CONCEPTS
    # ---------------------------------------------------------

    def get_related(
        self,
        concept: str,
    ) -> list:

        normalized = self.normalize(
            concept
        )

        return self.relationships.get(
            normalized,
            [],
        )

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "aliases": len(
                self.alias_map
            ),
            "relationships": len(
                self.relationships
            ),
        }