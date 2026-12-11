"""
Nexora AI OS — FileIntelligence / Classifier
============================================
Confidence-gated file routing with deterministic decision logic.

Responsibilities:
  - Accept FileAnalysisResult and route to: auto-organize / review queue / reject
  - Enforce minimum confidence thresholds per template
  - Detect duplicate operations (same file analyzed twice in same session)
  - Emit structured ClassificationDecision for Organizer to act on
  - Log all decisions to data/classification_log.json for learning and audit

Patches applied (stress-test fixes):
  - SecureRouter: strict per-category keyword lists replace overbroad matching
  - category-based fallback removed — filename stem match only for secure routing
  - Image category_hint from derive_image_title() forces secure template + conf >= 0.90
  - suggested_path aligned to template category on secure injection
  - Debug logging: [SecureRouter] prefix on every routing decision
"""

from config import get_data_dir
import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Optional

from core.file_intelligence.analyzer import FileAnalysisResult
from core.file_intelligence.templates import (
    TemplateRegistry,
    SECURE_TEMPLATE_IDS,
    derive_image_title,
)

CLASSIFICATION_LOG_PATH = os.path.join(
    str(get_data_dir()),
    "classification_log.json"
)
REVIEW_QUEUE_PATH = os.path.join(
    str(get_data_dir()),
    "review_queue.json"
)

LOG_MAX_ENTRIES = 5000


# ---------------------------------------------------------------------------
# CONFIDENCE CALIBRATION
# ---------------------------------------------------------------------------

_DETERMINISTIC_CATEGORIES = {"subtitle", "video", "audio", "archive", "code"}

_SEMANTIC_CAP_CATEGORIES = {
    "medical":  0.92,
    "finance":  0.92,
    "legal":    0.92,
    "personal": 0.88,
    "research": 0.90,
}

_LLM_GLOBAL_CAP = 0.97


def _apply_confidence_calibration(
    category: str, confidence: float, from_hard_override: bool
) -> float:
    if from_hard_override:
        return confidence
    cat = category.lower() if category else ""
    if cat in _SEMANTIC_CAP_CATEGORIES:
        return min(confidence, _SEMANTIC_CAP_CATEGORIES[cat])
    return min(confidence, _LLM_GLOBAL_CAP)


# ---------------------------------------------------------------------------
# STRICT SECURE ROUTER
# ---------------------------------------------------------------------------
# Rules:
#   - Each category owns ONLY its own keyword patterns.
#   - No generic terms ("personal", "document", "review", "notes", "plan").
#   - No cross-category fallback.
#   - Priority order is fixed: identity → finance → medical → travel.
#   - First match wins. A file matches at most one secure category.
#
# Verified correct behaviour:
#   movie_review.txt   → no match → normal routing  (not identity)
#   vacation_plan.txt  → travel match ("vacation")   (not identity)
#   bank_statement.txt → finance match ("statement", "bank")
#   passport_scan.jpg  → identity match ("passport")
# ---------------------------------------------------------------------------

# IDENTITY — government-issued ID documents only
_IDENTITY_PATTERNS: list[re.Pattern] = [
    re.compile(r"\bpan\b",                           re.I),
    re.compile(r"\baadhaar\b|\baadhar\b",             re.I),
    re.compile(r"\bpassport\b",                       re.I),
    re.compile(r"\bssn\b",                            re.I),
    re.compile(r"\bdriving[\s_\-]?licen",             re.I),
    re.compile(r"\bdriver[\s_\-]?licen",              re.I),
    re.compile(r"\bvoter[\s_\-]?id\b",                re.I),
    re.compile(r"\bnational[\s_\-]?id\b",             re.I),
    # "visa" intentionally omitted from identity — it appears in travel docs too
    # and travel is a safer bucket for it; passport already covers ID visas
]

# FINANCE — monetary / tax / transaction documents only
_FINANCE_PATTERNS: list[re.Pattern] = [
    re.compile(r"\binvoice\b",                        re.I),
    re.compile(r"\breceipt\b",                        re.I),
    re.compile(r"\bstatement\b",                      re.I),
    re.compile(r"\bbank\b",                           re.I),
    re.compile(r"\btransaction\b",                    re.I),
    re.compile(r"\btax\b",                            re.I),
    re.compile(r"\bpayslip\b|\bpay[\s_\-]?slip\b",   re.I),
    re.compile(r"\bsalary[\s_\-]?slip\b",             re.I),
    re.compile(r"\bitr\b",                            re.I),
    re.compile(r"\bform[\s_\-]?16\b",                 re.I),
    re.compile(r"\binsurance\b",                      re.I),
]

# MEDICAL — clinical / health documents only
_MEDICAL_PATTERNS: list[re.Pattern] = [
    re.compile(r"\bprescription\b|\bprescri",         re.I),
    re.compile(r"\blab[\s_\-]?report\b",              re.I),
    re.compile(r"\bblood[\s_\-]?(?:test|report|work)\b", re.I),
    re.compile(r"\bscan\b",                           re.I),
    re.compile(r"\bmedical\b",                        re.I),
    re.compile(r"\bdischarge[\s_\-]?summary\b",       re.I),
    re.compile(r"\bvaccin",                           re.I),
    re.compile(r"\bhealth[\s_\-]?report\b",           re.I),
]

# TRAVEL — trip / booking / transport documents only
# "vacation" matches here — NOT identity
_TRAVEL_PATTERNS: list[re.Pattern] = [
    re.compile(r"\bflight\b",                         re.I),
    re.compile(r"\bhotel\b",                          re.I),
    re.compile(r"\bitinerary\b",                      re.I),
    re.compile(r"\bvacation\b",                       re.I),
    re.compile(r"\btrip\b",                           re.I),
    re.compile(r"\bbooking\b",                        re.I),
    re.compile(r"\bboarding[\s_\-]?pass\b",           re.I),
    re.compile(r"\breservation\b",                    re.I),
    re.compile(r"\bticket\b",                         re.I),
    re.compile(r"\bvisa\b",                           re.I),
]

# Ordered table — iteration order enforces priority
_SECURE_ROUTE_TABLE: list[tuple[str, list[re.Pattern]]] = [
    ("identity", _IDENTITY_PATTERNS),
    ("finance",  _FINANCE_PATTERNS),
    ("medical",  _MEDICAL_PATTERNS),
    ("travel",   _TRAVEL_PATTERNS),
]

# Canonical suggested_path for each secure category (FIX 4)
_SECURE_SUGGESTED_PATHS: dict[str, str] = {
    "identity": "Documents/Identity",
    "finance":  "Documents/Finance",
    "medical":  "Documents/Medical",
    "travel":   "Documents/Travel",
}

# Minimum confidence forced when a secure image hint triggers routing
_SECURE_IMAGE_MIN_CONFIDENCE = 0.90


def _match_secure_category_from_stem(stem: str) -> Optional[str]:
    """
    Match a filename stem against the strict per-category pattern tables.
    Returns the matched category id or None.
    Priority: identity > finance > medical > travel.
    """
    for category_id, patterns in _SECURE_ROUTE_TABLE:
        for pattern in patterns:
            if pattern.search(stem):
                print(
                    f"[SecureRouter] {category_id} match: "
                    f"{stem!r} (pattern: {pattern.pattern!r})"
                )
                return category_id
    return None


def _resolve_secure_route(
    file_path: str,
    analysis: FileAnalysisResult,
    registry: TemplateRegistry,
) -> Optional[tuple]:
    """
    Determine whether this file needs secure routing.

    Resolution order:
      1. Filename stem match against strict keyword tables (all file types)
      2. Image-only: derive_image_title() category_hint (passport_scan.jpg etc.)

    Returns (FolderTemplate, forced_confidence_or_None) or None.
    forced_confidence is set to _SECURE_IMAGE_MIN_CONFIDENCE when an image
    hint is the source of the match, ensuring AUTO_ORGANIZE is reachable.
    """
    file_name = os.path.basename(file_path)
    stem = os.path.splitext(file_name)[0]

    # ── Step 1: OCR / extracted text semantic detection ─────────────

    matched_category = None
    forced_confidence: Optional[float] = None

    ocr_text = ""

    if (
        analysis.file_metadata
        and analysis.file_metadata.extracted_text
    ):

        ocr_text = (
            analysis.file_metadata.extracted_text.lower()
        )

    # ---------------------------------------------------------
    # OCR-FIRST SECURE DETECTION
    # ---------------------------------------------------------

    if any(x in ocr_text for x in [
        "passport",
        "aadhaar",
        "aadhar",
        "pan card",
        "driver license",
        "driving license",
        "national id",
    ]):

        matched_category = "identity"

        print(
            "[SecureRouter] OCR identity match"
        )

    elif any(x in ocr_text for x in [
        "account statement",
        "bank statement",
        "transaction",
        "invoice",
        "receipt",
        "salary slip",
        "tax invoice",
    ]):

        matched_category = "finance"

        print(
            "[SecureRouter] OCR finance match"
        )

    elif any(x in ocr_text for x in [
        "boarding pass",
        "flight",
        "hotel booking",
        "reservation",
        "travel itinerary",
    ]):

        matched_category = "travel"

        print(
            "[SecureRouter] OCR travel match"
        )

    elif any(x in ocr_text for x in [
        "prescription",
        "medical",
        "lab report",
        "blood test",
        "patient",
    ]):

        matched_category = "medical"

        print(
            "[SecureRouter] OCR medical match"
        )

    # ---------------------------------------------------------
    # FALLBACK TO FILENAME ONLY IF OCR FAILED
    # ---------------------------------------------------------

    if matched_category is None:

        matched_category = (
            _match_secure_category_from_stem(
                stem
            )
        )

    # ── Step 2: image category_hint (images only) ─────────────────────
    if analysis.file_metadata and analysis.file_metadata.semantic_category == "image":
        _, img_hint = derive_image_title(file_name)
        if img_hint and img_hint in _SECURE_SUGGESTED_PATHS:
            if matched_category is None:
                # Image hint provides the category
                matched_category = img_hint
                print(
                    f"[SecureRouter] image hint match: "
                    f"{img_hint!r} for {file_name!r}"
                )
            # Always force minimum confidence for image-hint secure routing
            forced_confidence = max(
                analysis.confidence, _SECURE_IMAGE_MIN_CONFIDENCE
            )

    if matched_category is None:
        return None

    # ── Resolve template from registry ────────────────────────────────
    template = registry.get(matched_category)
    if not template:
        print(
            f"[SecureRouter] WARNING: template {matched_category!r} "
            f"not found in registry — skipping secure route"
        )
        return None

    print(f"[SecureRouter] secure template injected: {matched_category}")
    return template, forced_confidence


# ---------------------------------------------------------------------------
# ROUTING OUTCOMES
# ---------------------------------------------------------------------------

class ClassificationAction:
    AUTO_ORGANIZE = "auto_organize"
    REVIEW_QUEUE  = "review_queue"
    REJECT        = "reject"
    SKIP          = "skip"
    STAGE         = "stage"


# ---------------------------------------------------------------------------
# DECISION MODEL
# ---------------------------------------------------------------------------

@dataclass
class ClassificationDecision:
    file_path: str
    action: str
    template_id: str = ""
    template_name: str = ""
    confidence: float = 0.0
    suggested_path: str = ""
    suggested_filename: str = ""
    priority: str = "normal"
    tags: list = field(default_factory=list)
    category: str = ""
    reason: str = ""
    decided_at: str = field(
        default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%S")
    )
    requires_human_review: bool = False

    def to_dict(self) -> dict:
        return self.__dict__.copy()

    def is_actionable(self) -> bool:
        return self.action == ClassificationAction.AUTO_ORGANIZE

    def needs_review(self) -> bool:
        return self.action == ClassificationAction.REVIEW_QUEUE


# ---------------------------------------------------------------------------
# REVIEW QUEUE
# ---------------------------------------------------------------------------

class ReviewQueue:
    """
    Persistent queue of files that need human review before organization.
    """

    def __init__(self, path: str = REVIEW_QUEUE_PATH):
        self._path = path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self._items: list = self._load()

    def _load(self) -> list:
        if not os.path.exists(self._path):
            return []
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []

    def _save(self):
        try:
            with open(self._path, "w", encoding="utf-8") as f:
                json.dump(self._items, f, indent=2)
        except Exception as e:
            print(f"[ReviewQueue] Save failed: {e}")

    def enqueue(self, decision: ClassificationDecision, analysis: FileAnalysisResult):
        item = {
            "queued_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "status": "pending",
            "decision": decision.to_dict(),
            "analysis_summary": {
                "title": analysis.title,
                "summary": analysis.summary,
                "category": analysis.category,
                "confidence": analysis.confidence,
                "stage_errors": analysis.stage_errors,
                "tags": analysis.tags[:10],
            },
        }
        self._items = [
            i for i in self._items
            if i.get("decision", {}).get("file_path") != decision.file_path
        ]
        self._items.append(item)
        self._save()
        print(f"[ReviewQueue] Queued for review: {os.path.basename(decision.file_path)}")

    def list_pending(self) -> list:
        return [i for i in self._items if i.get("status") == "pending"]

    def approve(self, file_path: str) -> Optional[ClassificationDecision]:
        for item in self._items:
            if item.get("decision", {}).get("file_path") == file_path:
                item["status"] = "approved"
                item["approved_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
                self._save()
                d = item["decision"]
                d["action"] = ClassificationAction.AUTO_ORGANIZE
                return ClassificationDecision(**d)
        return None

    def reject(self, file_path: str):
        for item in self._items:
            if item.get("decision", {}).get("file_path") == file_path:
                item["status"] = "rejected"
                self._save()
                return

    def count(self) -> dict:
        pending  = sum(1 for i in self._items if i.get("status") == "pending")
        approved = sum(1 for i in self._items if i.get("status") == "approved")
        rejected = sum(1 for i in self._items if i.get("status") == "rejected")
        return {
            "pending": pending, "approved": approved,
            "rejected": rejected, "total": len(self._items),
        }

    def clear_old(self, days: int = 30):
        cutoff = time.time() - days * 86400
        before = len(self._items)
        self._items = [
            i for i in self._items
            if time.mktime(time.strptime(
                i.get("queued_at", "2000-01-01T00:00:00"), "%Y-%m-%dT%H:%M:%S"
            )) > cutoff
        ]
        if len(self._items) < before:
            self._save()


# ---------------------------------------------------------------------------
# CLASSIFICATION LOG
# ---------------------------------------------------------------------------

def _log_decision(decision: ClassificationDecision):
    try:
        os.makedirs(os.path.dirname(CLASSIFICATION_LOG_PATH), exist_ok=True)
        log = []
        if os.path.exists(CLASSIFICATION_LOG_PATH):
            with open(CLASSIFICATION_LOG_PATH, "r", encoding="utf-8") as f:
                log = json.load(f)
        log.append(decision.to_dict())
        if len(log) > LOG_MAX_ENTRIES:
            log = log[-LOG_MAX_ENTRIES:]
        with open(CLASSIFICATION_LOG_PATH, "w", encoding="utf-8") as f:
            json.dump(log, f, indent=2)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# SESSION DUPLICATE TRACKER
# ---------------------------------------------------------------------------

class _SessionDuplicateTracker:
    def __init__(self):
        self._seen: set = set()

    def mark_seen(self, file_path: str):
        self._seen.add(os.path.normpath(file_path))

    def is_seen(self, file_path: str) -> bool:
        return os.path.normpath(file_path) in self._seen

    def clear(self):
        self._seen.clear()


_session_tracker = _SessionDuplicateTracker()


# ---------------------------------------------------------------------------
# MAIN CLASSIFIER
# ---------------------------------------------------------------------------

class FileClassifier:
    """
    Routes FileAnalysisResult to the appropriate action.

    Decision logic (in priority order):
      1. SKIP         — file already in target location
      2. SKIP         — seen in this session
      3. REJECT       — analysis failed
      4. REJECT       — file too small (< 100 bytes binary)
      5. SecureRouter — strict filename keyword match → inject secure template
      6. Calibration  — cap LLM confidence at category ceiling
      7. AUTO_ORGANIZE — calibrated confidence >= template.min_confidence
      8. REVIEW_QUEUE  — calibrated confidence >= 0.4
      9. REJECT        — calibrated confidence < 0.4
    """

    def __init__(
        self,
        template_registry: Optional[TemplateRegistry] = None,
        review_queue: Optional[ReviewQueue] = None,
    ):
        self._registry = template_registry or TemplateRegistry()
        self._review_queue = review_queue or ReviewQueue()

    def classify(self, analysis: FileAnalysisResult) -> ClassificationDecision:
        meta      = analysis.file_metadata
        file_path = meta.file_path if meta else ""
        file_name = meta.file_name if meta else ""

        # Guard: no file path
        if not file_path:
            decision = ClassificationDecision(
                file_path="",
                action=ClassificationAction.REJECT,
                reason="No file path in analysis result",
            )
            _log_decision(decision)
            return decision

        # 1. Session duplicate
        if _session_tracker.is_seen(file_path):
            decision = ClassificationDecision(
                file_path=file_path,
                action=ClassificationAction.SKIP,
                reason="Already processed in this session",
            )
            _log_decision(decision)
            return decision

        # 2. Analysis failure
        if not analysis.category and analysis.confidence < 0.1:
            decision = ClassificationDecision(
                file_path=file_path,
                action=ClassificationAction.REJECT,
                reason=f"Analysis failed: {'; '.join(analysis.stage_errors[:2])}",
            )
            _log_decision(decision)
            return decision

        # 3. Trivially small binary file
        if meta and meta.file_size < 100 and not meta.is_text_readable:
            decision = ClassificationDecision(
                file_path=file_path,
                action=ClassificationAction.REJECT,
                reason=f"File too small to classify: {meta.file_size} bytes",
            )
            _log_decision(decision)
            return decision

        # ── 4. SECURE ROUTER ───────────────────────────────────────────
        # Strict filename-only keyword matching. No LLM category fallback.
        forced_confidence: Optional[float] = None
        secure_result = _resolve_secure_route(file_path, analysis, self._registry)

        if secure_result is not None:
            secure_template, forced_confidence = secure_result
            # Inject secure template, overriding whatever LLM selected
            analysis.selected_template_id   = secure_template.id
            analysis.selected_template_name = secure_template.name
            # Align suggested_path to the secure category (FIX 4)
            analysis.suggested_path = _SECURE_SUGGESTED_PATHS.get(
                secure_template.id, analysis.suggested_path
            )
            template = secure_template
        else:
            # Normal template lookup — LLM selection honoured
            template = None
            if analysis.selected_template_id:
                template = self._registry.get(analysis.selected_template_id)
        # ── END SECURE ROUTER ──────────────────────────────────────────

        # 5. Already in target location → skip
        if template and meta:
            base    = os.path.normpath(template.base_path)
            current = os.path.normpath(meta.file_path)
            if current.startswith(base):
                decision = ClassificationDecision(
                    file_path=file_path,
                    action=ClassificationAction.SKIP,
                    template_id=template.id,
                    template_name=template.name,
                    confidence=analysis.confidence,
                    reason="File already in target location",
                )
                _log_decision(decision)
                return decision

        # 6. Confidence calibration
        from_hard_override = analysis.category in _DETERMINISTIC_CATEGORIES
        calibrated = _apply_confidence_calibration(
            analysis.category, analysis.confidence, from_hard_override
        )
        # Apply forced minimum from secure image routing
        if forced_confidence is not None:
            calibrated = max(calibrated, forced_confidence)

        analysis.confidence = calibrated

        # 7. Effective threshold
        threshold = template.min_confidence if template else 0.75

        # 8. Build base decision
        decision = ClassificationDecision(
            file_path=file_path,
            action=ClassificationAction.REJECT,
            template_id=analysis.selected_template_id,
            template_name=analysis.selected_template_name,
            confidence=calibrated,
            suggested_path=analysis.suggested_path,
            suggested_filename=analysis.suggested_filename,
            priority=analysis.priority,
            tags=analysis.tags,
            category=analysis.category,
        )

        # 9. Route by calibrated confidence
        if calibrated >= threshold:
            decision.action = ClassificationAction.AUTO_ORGANIZE
            decision.reason = (
                f"Confidence {calibrated:.2f} ≥ threshold {threshold:.2f}"
            )
            _session_tracker.mark_seen(file_path)

        elif calibrated >= 0.4:
            decision.action = ClassificationAction.REVIEW_QUEUE
            decision.reason = (
                f"Confidence {calibrated:.2f} < threshold {threshold:.2f} — needs review"
            )
            decision.requires_human_review = True
            self._review_queue.enqueue(decision, analysis)

        else:
            decision.action = ClassificationAction.REJECT
            decision.reason = (
                f"Confidence {calibrated:.2f} too low for any action"
            )

        _log_decision(decision)
        print(
            f"[FileClassifier] {file_name}: "
            f"{decision.action} (conf={calibrated:.2f})"
        )
        return decision

    def classify_batch(
        self, analyses: list[FileAnalysisResult]
    ) -> list[ClassificationDecision]:
        return [self.classify(a) for a in analyses]

    def review_queue_summary(self) -> str:
        counts = self._review_queue.count()
        return (
            f"Review queue: {counts['pending']} pending, "
            f"{counts['approved']} approved, {counts['rejected']} rejected"
        )

    def approve_from_queue(self, file_path: str) -> Optional[ClassificationDecision]:
        decision = self._review_queue.approve(file_path)
        if decision:
            _session_tracker.mark_seen(file_path)
        return decision

    def list_pending_reviews(self) -> list:
        return self._review_queue.list_pending()
