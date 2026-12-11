"""
Nexora AI OS — Memory / MemoryReasoner
========================================
Translates natural-language questions into structured memory queries
and returns ranked, context-aware results.

Changes from original
---------------------
1. INTENT EXTRACTION (was: naive word stripping)
   The original _extract_query stripped words like "what", "show", "find"
   and returned the remainder.  This produced broken queries:
     "What travel documents do I have?" → "travel  do i  "
   The new implementation extracts meaningful intent tokens and reassembles
   a clean semantic query, delegating stop-word filtering to the same logic
   used by MemoryRanker._intent_tokens.

2. RANKER INTEGRATION
   The original returned raw MemoryQueryEngine results without any ranking.
   The new pipeline passes those results through MemoryRanker so that
   category-aware boosts and penalties are applied before returning results.
   This ensures the combined system behaves consistently:
     MemoryQueryEngine → field-weighted scoring
     MemoryRanker      → category intent alignment
     MemoryReasoner    → orchestration + response shaping

3. RICHER RESPONSE FORMAT
   The response dict now includes a "category_hint" field so callers can
   understand what category the reasoner inferred from the query.  This is
   useful for UI layers that want to show a category filter badge.

4. SUMMARIZE
   Now shows score in the summary line to help with transparency/debugging.
"""

from core.memory.memory_query_engine import MemoryQueryEngine
from core.memory.memory_ranker import MemoryRanker


# ---------------------------------------------------------------------------
# STOP WORDS
# ---------------------------------------------------------------------------
# Shared with MemoryRanker._intent_tokens for consistency.
# Defined here to keep MemoryReasoner self-contained for test imports.

_STOP_WORDS = {
    "what", "which", "show", "find", "retrieve", "get", "do",
    "i", "have", "my", "me", "the", "a", "an", "is", "are",
    "files", "documents", "file", "document", "for", "from",
    "in", "on", "of", "to", "at", "or", "and", "any", "?",
}


class MemoryReasoner:

    def __init__(self):

        self.query_engine = MemoryQueryEngine()
        self.ranker        = MemoryRanker()

        print("[MemoryReasoner] Ready")

    # ---------------------------------------------------------
    # EXTRACT QUERY
    # ---------------------------------------------------------

    def _extract_query(self, user_input: str) -> str:
        """
        Extract a clean semantic query from a natural-language question.

        Removes stop words and punctuation, preserving meaningful intent
        tokens.  The result is a space-joined string suitable for passing
        to MemoryQueryEngine.search_text().

        Examples
        --------
        "What travel documents do I have?"  → "travel"
        "Find bank files"                   → "bank"
        "Show finance documents"            → "finance"
        "Retrieve my passport"              → "passport"
        "Do I have any medical records?"    → "medical records"
        """
        text = user_input.lower().strip()

        # Remove punctuation characters
        for ch in ("?", "!", ".", ",", "'", '"'):
            text = text.replace(ch, " ")

        tokens = [
            t for t in text.split()
            if t not in _STOP_WORDS and len(t) > 1
        ]

        # Deduplicate while preserving order
        seen = set()
        clean_tokens = []
        for t in tokens:
            if t not in seen:
                seen.add(t)
                clean_tokens.append(t)

        return " ".join(clean_tokens).strip()

    # ---------------------------------------------------------
    # INFER CATEGORY HINT
    # ---------------------------------------------------------

    def _infer_category_hint(self, query: str) -> str:
        """
        Infer the most likely category the user is asking about.
        Returns an empty string if no strong signal is detected.

        Used purely for response metadata — does not affect ranking.
        """
        _CATEGORY_KEYWORDS = {
            "finance":  ["bank", "finance", "money", "statement", "invoice",
                         "receipt", "payment", "salary", "account"],
            "travel":   ["travel", "flight", "ticket", "boarding", "hotel",
                         "trip", "vacation", "itinerary"],
            "identity": ["passport", "aadhaar", "aadhar", "pan", "license",
                         "id", "identity"],
            "medical":  ["medical", "health", "prescription", "doctor",
                         "hospital", "medicine"],
            "code":     ["code", "script", "program", "python", "source"],
        }

        query_lower = query.lower()

        for category, keywords in _CATEGORY_KEYWORDS.items():
            for kw in keywords:
                if kw in query_lower:
                    return category

        return ""

    # ---------------------------------------------------------
    # ASK
    # ---------------------------------------------------------

    def ask(
        self,
        user_input: str,
        limit: int = 5,
    ) -> dict:
        """
        Ask a natural-language question against the memory index.

        Pipeline:
          1. Extract clean semantic query from user input
          2. Retrieve candidates via MemoryQueryEngine (field-weighted scoring)
          3. Re-rank candidates via MemoryRanker (category intent alignment)
          4. Return a structured response dict

        Parameters
        ----------
        user_input : str
            Natural language question from the user.
        limit : int
            Maximum number of results to return (default 5).

        Returns
        -------
        dict with keys:
            question       : original user input
            semantic_query : cleaned query used for retrieval
            category_hint  : inferred category (may be empty string)
            matches        : list of ranked result dicts
            match_count    : number of results returned
        """
        semantic_query = self._extract_query(user_input)

        # Fallback: if extraction strips everything, use original input
        if not semantic_query:
            semantic_query = user_input.lower().strip()

        # Step 1: Retrieve candidates from the query engine
        candidates = self.query_engine.search_text(
            semantic_query,
            # Fetch extra candidates so the ranker has room to reorder
            limit=limit * 3,
        )

        # Step 2: Re-rank with category-aware boosts/penalties
        # Use the original user_input for intent detection (it has more
        # context than the stripped semantic_query).
        ranked = self.ranker.rank(
            query=user_input,
            memories=candidates,
        )

        # Trim to requested limit after re-ranking
        results = ranked[:limit]

        category_hint = self._infer_category_hint(user_input)

        return {
            "question":      user_input,
            "semantic_query": semantic_query,
            "category_hint":  category_hint,
            "matches":        results,
            "match_count":    len(results),
        }

    # ---------------------------------------------------------
    # SUMMARIZE RESULTS
    # ---------------------------------------------------------

    def summarize(self, response: dict) -> str:
        """
        Produce a human-readable summary of an ask() response.

        Includes the score in each line to aid transparency.
        """
        if response["match_count"] == 0:
            return "No matching memories found."

        lines = [
            f"Found {response['match_count']} matching "
            f"memor{'y' if response['match_count'] == 1 else 'ies'}:"
        ]

        if response.get("category_hint"):
            lines.append(
                f"  Category hint: {response['category_hint']}"
            )

        for item in response["matches"]:
            score_str = f"{item.get('score', 0):.2f}"
            lines.append(
                f"  - {item['file_name']} "
                f"[{item['category']}]  score={score_str}"
            )

        return "\n".join(lines)
