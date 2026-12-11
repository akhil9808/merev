import re
from dataclasses import dataclass, field

CATEGORY_NORMALIZATION = {
    "Identification Document": "identity",
    "Passport Information": "identity",
    "Financial Statement": "finance",
    "Medical": "medical",
    "movie review": "entertainment",
}


# -------------------------------------------------------------------
# DOCUMENT UNDERSTANDING RESULT
# -------------------------------------------------------------------

@dataclass
class DocumentUnderstandingResult:

    category: str = ""
    confidence: float = 0.0

    title: str = ""

    entities: dict = field(default_factory=dict)

    matched_patterns: list = field(default_factory=list)

    reasoning: str = ""

    def to_dict(self):

        return {
            "category": self.category,
            "confidence": self.confidence,
            "title": self.title,
            "entities": self.entities,
            "matched_patterns": self.matched_patterns,
            "reasoning": self.reasoning,
        }


# -------------------------------------------------------------------
# DOCUMENT UNDERSTANDING ENGINE
# -------------------------------------------------------------------

class DocumentUnderstandingEngine:

    def __init__(self):

        self.identity_patterns = [
            r"passport",
            r"nationality",
            r"date of birth",
            r"given names",
            r"surname",
            r"aadhaar",
            r"pan card",
            r"driving license",
            r"identity",
        ]

        self.finance_patterns = [
            r"account statement",
            r"account number",
            r"balance",
            r"bank",
            r"transaction",
            r"paid in",
            r"paid out",
            r"invoice",
            r"payment",
            r"credit",
            r"debit",
        ]

        self.travel_patterns = [
            r"boarding pass",
            r"flight",
            r"departure",
            r"arrival",
            r"boarding time",
            r"seat",
            r"gate",
            r"airline",
            r"destination",
            r"passenger",
        ]

        self.medical_patterns = [
            r"prescription",
            r"doctor",
            r"hospital",
            r"tablet",
            r"capsule",
            r"mg",
            r"diagnosis",
            r"symptoms",
            r"medicine",
            r"patient",
        ]

    # -------------------------------------------------------------------

    def analyze(self, text: str):

        if not text:

            return DocumentUnderstandingResult()

        lower = text.lower()

        identity_score = self._count_matches(
            lower,
            self.identity_patterns
        )

        finance_score = self._count_matches(
            lower,
            self.finance_patterns
        )

        travel_score = self._count_matches(
            lower,
            self.travel_patterns
        )

        medical_score = self._count_matches(
            lower,
            self.medical_patterns
        )

        scores = {
            "identity": identity_score,
            "finance": finance_score,
            "travel": travel_score,
            "medical": medical_score,
        }

        best_category = max(
            scores,
            key=scores.get
        )

        best_score = scores[best_category]
        best_category = CATEGORY_NORMALIZATION.get(
            best_category,
            best_category
        )

        if best_score <= 0:
            return DocumentUnderstandingResult()

        confidence = min(
            1.0,
            0.55 + (best_score * 0.08)
        )

        entities = self._extract_entities(
            lower
        )

        title = self._generate_title(
            best_category,
            entities
        )

        return DocumentUnderstandingResult(
            category=best_category,
            confidence=confidence,
            title=title,
            entities=entities,
            matched_patterns=self._matched_patterns(
                lower,
                self._patterns_for_category(best_category)
            ),
            reasoning=f"{best_category} document detected from OCR content"
        )

    # -------------------------------------------------------------------

    def _count_matches(
        self,
        text,
        patterns
    ):

        score = 0

        for pattern in patterns:

            if re.search(
                pattern,
                text,
                re.I
            ):
                score += 1

        return score

    # -------------------------------------------------------------------

    def _matched_patterns(
        self,
        text,
        patterns
    ):

        matches = []

        for pattern in patterns:

            if re.search(
                pattern,
                text,
                re.I
            ):
                matches.append(pattern)

        return matches

    # -------------------------------------------------------------------

    def _patterns_for_category(
        self,
        category
    ):

        if category == "identity":
            return self.identity_patterns

        if category == "finance":
            return self.finance_patterns

        if category == "travel":
            return self.travel_patterns

        if category == "medical":
            return self.medical_patterns

        return []

    # -------------------------------------------------------------------

    def _extract_entities(
        self,
        text
    ):

        entities = {}

        passport_match = re.search(
            r"[A-Z0-9]{6,12}",
            text,
            re.I
        )

        if passport_match:
            entities["document_number"] = passport_match.group(0)

        date_match = re.search(
            r"\d{1,2}[/-]\d{1,2}[/-]\d{2,4}",
            text
        )

        if date_match:
            entities["date"] = date_match.group(0)

        flight_match = re.search(
            r"[A-Z]{1,3}\s?\d{2,5}",
            text
        )

        if flight_match:
            entities["flight_number"] = flight_match.group(0)

        account_match = re.search(
            r"\d{3}[- ]?\d{3}[- ]?\d{3,6}",
            text
        )

        if account_match:
            entities["account_number"] = account_match.group(0)

        return entities

    # -------------------------------------------------------------------

    def _generate_title(
        self,
        category,
        entities
    ):

        if category == "identity":
            return "Identity Document"

        if category == "finance":
            return "Financial Statement"

        if category == "travel":
            return "Travel Ticket"

        if category == "medical":
            return "Medical Prescription"

        return "Document"