import re
"""
Nexora AI OS — Memory / MemoryQueryEngine
==========================================
Performs structured text search over the MemoryIndexer's record store.

Scoring strategy (revised)
--------------------------
The original implementation ran SequenceMatcher on the full combined-text
string.  This caused two problems:
  1. Records with long summaries / OCR text always scored higher because
     the fuzzy ratio was skewed by string length, not relevance.
  2. Token hits in the filename were weighted the same as token hits buried
     deep in OCR text.

Revised scoring:
  - Fields are scored independently with field-weight multipliers.
  - Fuzzy match runs only on the short, high-signal fields (file_name,
    category, summary) using a capped character window — not on full OCR text.
  - OCR text contributes token hits only (no fuzzy), avoiding length bias.
  - The MemoryRanker is the single authority for category boost / penalty
    logic.  MemoryQueryEngine no longer duplicates that logic.
"""

from typing import List
from difflib import SequenceMatcher

from core.memory.memory_indexer import MemoryIndexer


# ---------------------------------------------------------------------------
# FIELD WEIGHTS
# ---------------------------------------------------------------------------
# These determine how much each field contributes to the relevance score.
# Tuned so that a strong file_name match beats a weak summary match.

_FIELD_WEIGHTS = {
    "file_name":    3.0,   # Most precise signal
    "category":     2.5,   # Structured label — very reliable
    "title":        2.0,   # Explicit title assigned during analysis
    "summary":      1.5,   # Analyst summary — informative
    "keywords":     1.5,   # Keyword list from analysis
    "tags":         1.2,   # Tag list from analysis
    "ocr_text":     0.8,   # Raw OCR — noisy, so lower weight
    "text_content": 0.5,   # Raw file content — lowest signal
}

# Maximum characters to fuzzy-match against per field.
# Prevents long-field bias on SequenceMatcher ratio.
_FUZZY_FIELD_CAP = 200


class MemoryQueryEngine:

    def __init__(
        self,
        indexer=None,
    ):

        self.indexer = (
            indexer
            if indexer is not None
            else MemoryIndexer()
        )

        print("[MemoryQueryEngine] Ready")

    # ---------------------------------------------------------
    # SCORE FIELD
    # ---------------------------------------------------------

    def _score_field(
        self,
        query: str,
        field_text: str,
        weight: float,
    ) -> float:
        """
        Score a single field against the query.

        Scoring components per field:
          1. Exact phrase match  → large bonus
          2. Token overlap       → proportional to fraction of tokens matched
          3. Fuzzy ratio         → only on a capped substring to avoid length bias

        The fuzzy component is intentionally conservative: it adds a small
        bonus for near-matches (typos, inflection) but cannot dominate the
        score the way the old full-string SequenceMatcher did.
        """
        if not field_text or not query:
            return 0.0

        query_norm = query.lower().strip()
        field_norm = field_text.lower()

        # R33:
        # Normalize possessives before tokenization.
        #
        # today's -> today
        # Akhil's -> Akhil
        # Nexora's -> Nexora
        #
        # This prevents the possessive fragment "s" from becoming
        # an accidental relevance signal.
        query_norm = re.sub(
            r"(?i)([a-z0-9_]+)'s\b",
            r"\1",
            query_norm,
        )
        field_norm = re.sub(
            r"(?i)([a-z0-9_]+)'s\b",
            r"\1",
            field_norm,
        )

        score = 0.0

        # 1. Token-boundary exact phrase match
        #
        # Exact phrase matching must operate on complete tokens.
        # Raw substring matching caused numeric queries such as "75"
        # and "4" to match arbitrary characters inside filenames.
        stopwords = {
            "a", "an", "and", "are", "as", "at", "be", "by",
            "for", "from", "how", "i", "in", "is", "it", "me",
            "my", "of", "on", "or", "that", "the", "this", "to",
            "was", "what", "when", "where", "which", "who",
            "with", "you", "your"
        }

        query_tokens = re.findall(
            r"[a-z0-9_]+",
            query_norm,
        )

        field_token_list = re.findall(
            r"[a-z0-9_]+",
            field_norm,
        )

        field_tokens = set(field_token_list)

        meaningful_query_tokens = [
            token
            for token in query_tokens
            if token not in stopwords
        ]

        phrase_match = False

        if meaningful_query_tokens:
            phrase_length = len(
                meaningful_query_tokens
            )

            for start in range(
                0,
                max(
                    0,
                    len(field_token_list) - phrase_length + 1,
                ),
            ):
                if (
                    field_token_list[
                        start:start + phrase_length
                    ]
                    == meaningful_query_tokens
                ):
                    phrase_match = True
                    break

        if phrase_match:
            score += 5.0

        # 2. Normalized token overlap
        matched = 0

        if meaningful_query_tokens:
            matched = sum(
                1
                for token in meaningful_query_tokens
                if token in field_tokens
            )

            overlap_ratio = matched / len(
                meaningful_query_tokens
            )

            score += overlap_ratio * 3.0

        # 3. Existing proven fuzzy gate
        if matched > 0:
            capped = field_norm[:_FUZZY_FIELD_CAP]
            fuzzy = SequenceMatcher(
                None,
                query_norm,
                capped,
            ).ratio()

            score += fuzzy * 0.8

        return round(score * weight, 4)

    # ---------------------------------------------------------
    # SCORE RECORD
    # ---------------------------------------------------------

    def _score_record(
        self,
        query: str,
        record,
    ) -> float:
        """
        Aggregate relevance score for a record across all scored fields.

        Each field is scored independently and multiplied by its weight.
        This replaces the old single-combined-string approach, which lost
        field-level signal and was biased by text length.
        """
        total = 0.0

        field_map = {
            "file_name":    getattr(record, "file_name",    ""),
            "category":     getattr(record, "category",     ""),
            "title":        getattr(record, "title",        ""),
            "summary":      getattr(record, "summary",      ""),
            "keywords":     " ".join(getattr(record, "keywords", []) or []),
            "tags":         " ".join(getattr(record, "tags", []) or []),
            "ocr_text":     getattr(record, "ocr_text",     ""),
            "text_content": getattr(record, "text_content", ""),
        }

        for field_name, field_value in field_map.items():

            weight = _FIELD_WEIGHTS.get(field_name, 0.5)

            total += self._score_field(
                query,
                str(field_value),
                weight,
            )

        return round(total, 4)

    # ---------------------------------------------------------
    # SEARCH
    # ---------------------------------------------------------

    def search(
        self,
        query: str,
        limit: int = 5,
    ):
        """
        Search all indexed records and return the top-scoring matches.

        Returns a list of dicts:
            [{"score": float, "record": MemoryRecord}, ...]

        NOTE: scores here are raw field-weighted totals.  The MemoryRanker
        applies the category boost/penalty layer on top when called from
        MemoryReasoner or the query API.  Do not duplicate that logic here.
        """
        results = []

        records = self.indexer.list_records()

        for record in records:

            score = self._score_record(query, record)

            if score <= 0:
                continue

            results.append(
                {
                    "score": score,
                    "record": record,
                }
            )

        results.sort(
            key=lambda x: x["score"],
            reverse=True,
        )

        return results[:limit]

    # ---------------------------------------------------------
    # SEARCH TEXT
    # ---------------------------------------------------------

    def search_text(
        self,
        query: str,
        limit: int = 5,
    ):
        """
        Search and return formatted dicts for display / downstream ranking.

        Field names are canonical across all Nexora memory modules:
            score, file_name, category, summary, path

        The MemoryRanker expects this exact shape — do not rename fields.
        """
        results = self.search(
            query=query,
            limit=limit,
        )

        formatted = []

        for item in results:

            record = item["record"]

            formatted.append(
                {
                    "score":     item["score"],
                    "file_name": record.file_name,
                    "category":  record.category,
                    "summary":   record.summary,
                    "path":      record.file_path,
                    # Include keywords/tags for downstream MemoryRanker use
                    "keywords":  getattr(record, "keywords", []) or [],
                    "tags":      getattr(record, "tags", []) or [],
                }
            )

        return formatted

    # ---------------------------------------------------------
    # CATEGORY SEARCH
    # ---------------------------------------------------------

    def search_category(
        self,
        category: str,
    ):
        """
        Exact-match filter by category label.

        Returns raw MemoryRecord objects (not formatted dicts) so the caller
        can access any field directly.
        """
        category = category.lower()

        matches = []

        records = self.indexer.list_records()

        for record in records:

            if str(record.category).lower() == category:

                matches.append(record)

        return matches

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self):

        records = self.indexer.list_records()

        return {
            "records": len(records),
        }
