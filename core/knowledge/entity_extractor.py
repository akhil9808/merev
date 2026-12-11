import re


class EntityExtractor:

    def __init__(self):

        self.patterns = {
            "email": r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+",
            "url": r"https?://[^\s]+",
            "date": r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b",
        }

        # -------------------------------------------------
        # TECHNICAL CONCEPTS
        # -------------------------------------------------

        self.known_concepts = {

            # AI
            "llm",
            "llms",
            "gpt",
            "chatgpt",
            "openai",
            "anthropic",
            "gemini",
            "deepmind",

            # Retrieval
            "rag",
            "embedding",
            "embeddings",
            "vector",
            "vectordb",
            "vector database",

            # Agents
            "agent",
            "agents",
            "multi-agent",
            "multiagent",

            # Frameworks
            "langchain",
            "langgraph",
            "autogen",
            "crewai",

            # Architecture
            "architecture",
            "memory",
            "knowledge graph",
            "reasoning",
            "semantic search",

            # Nexora
            "nexora",
        }

        # -------------------------------------------------
        # STOPWORDS
        # -------------------------------------------------

        self.stopwords = {
            "the",
            "this",
            "that",
            "these",
            "those",
            "new",
            "los",
            "angeles",
            "john",
            "doe",
        }

        print(
            "[EntityExtractor] Ready"
        )

    # ---------------------------------------------------------
    # EXTRACT
    # ---------------------------------------------------------

    def extract(
        self,
        text: str,
    ) -> dict:

        results = {}

        # -------------------------------------------------
        # REGEX ENTITIES
        # -------------------------------------------------

        for entity_type, pattern in self.patterns.items():

            matches = re.findall(
                pattern,
                text,
            )

            results[entity_type] = list(
                set(matches)
            )

        # -------------------------------------------------
        # TOKENIZE
        # -------------------------------------------------

        lowered = text.lower()

        raw_tokens = re.findall(
            r"\b[a-zA-Z0-9\-\+\.]{2,}\b",
            lowered,
        )

        concepts = set()

        # -------------------------------------------------
        # KNOWN CONCEPT DETECTION
        # -------------------------------------------------

        for concept in self.known_concepts:

            if concept in lowered:
                concepts.add(concept)

        # -------------------------------------------------
        # CAPITALIZED CONCEPTS
        # -------------------------------------------------

        capitalized = re.findall(
            r"\b[A-Z][a-zA-Z]{2,}\b",
            text,
        )

        for word in capitalized:

            clean = word.strip()

            if (
                clean.lower()
                not in self.stopwords
            ):
                concepts.add(clean)

        # -------------------------------------------------
        # TOKEN FILTERING
        # -------------------------------------------------

        for token in raw_tokens:

            token = token.strip()

            if len(token) < 3:
                continue

            if token in self.stopwords:
                continue

            # AI-ish technical signals
            if (
                "ai" in token
                or "llm" in token
                or "agent" in token
                or "graph" in token
                or "vector" in token
                or "embed" in token
            ):
                concepts.add(token)

        results["concepts"] = sorted(
            list(concepts)
        )

        return results