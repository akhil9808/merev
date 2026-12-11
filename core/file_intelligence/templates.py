"""
Nexora AI OS — FileIntelligence / Templates
============================================
Python-native port of AIFiles' FolderTemplate system.

Responsibilities:
  - Define and validate folder organization templates
  - Provide naming structure rendering with placeholder substitution
  - Apply file name casing rules
  - Persist user-defined templates to data/file_templates.json
  - Supply built-in templates for common file categories

Integration:
  - Used by Organizer to compute destination paths
  - Used by Classifier to match files to templates
  - Templates stored in MemoryHub personal store under "file_templates"
"""

from config import get_data_dir
import json
import os
import re
import time
from dataclasses import dataclass, field, asdict
from typing import Optional

TEMPLATES_PATH = os.path.join(
    str(get_data_dir()),
    "file_templates.json"
)

# Valid casing modes — mirrors AIFiles FileNameCase type
VALID_CASES = {"snake", "kebab", "camel", "pascal", "upper_snake", "lower_snake"}


# ---------------------------------------------------------------------------
# DATA MODEL
# ---------------------------------------------------------------------------

@dataclass
class FolderTemplate:
    id: str
    name: str
    description: str
    base_path: str                      # Root folder for this template
    naming_structure: str               # e.g. "{category}/{year}/{file_title}"
    file_name_case: str = "snake"       # How to case the final filename
    auto_organize: bool = True          # Auto-move on classification
    watch_for_changes: bool = True      # Include in watcher daemon
    extensions: list = field(default_factory=list)   # Allowed extensions (empty = all)
    min_confidence: float = 0.75        # Minimum classifier confidence to auto-move
    created_at: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%S"))
    updated_at: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%S"))
    memory_priority: int = 5
    allow_embeddings: bool = True
    sensitive: bool = False
    retention_days: int = 3650
    duplicate_policy: str = "keep_newest"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "FolderTemplate":
        # Strip unknown keys for forward-compat
        known = {f.name for f in cls.__dataclass_fields__.values()}  # noqa
        clean = {k: v for k, v in d.items() if k in known}
        return cls(**clean)


# ---------------------------------------------------------------------------
# CASE TRANSFORMERS
# ---------------------------------------------------------------------------

def _to_snake(text: str) -> str:
    text = re.sub(r"[\s\-]+", "_", text.strip().lower())
    return re.sub(r"[^\w_]", "", text)


def _to_kebab(text: str) -> str:
    text = re.sub(r"[\s_]+", "-", text.strip().lower())
    return re.sub(r"[^\w\-]", "", text)


def _to_camel(text: str) -> str:
    parts = re.split(r"[\s_\-]+", text.strip())
    if not parts:
        return ""
    return parts[0].lower() + "".join(p.capitalize() for p in parts[1:])


def _to_pascal(text: str) -> str:
    parts = re.split(r"[\s_\-]+", text.strip())
    return "".join(p.capitalize() for p in parts)


def _to_upper_snake(text: str) -> str:
    return _to_snake(text).upper()


def _to_lower_snake(text: str) -> str:
    return _to_snake(text)


_CASE_FNS = {
    "snake":       _to_snake,
    "kebab":       _to_kebab,
    "camel":       _to_camel,
    "pascal":      _to_pascal,
    "upper_snake": _to_upper_snake,
    "lower_snake": _to_lower_snake,
}


def apply_case(text: str, case: str) -> str:
    """Apply naming case to a string. Falls back to snake on unknown case."""
    fn = _CASE_FNS.get(case, _to_snake)
    return fn(text)


# ---------------------------------------------------------------------------
# NAMING STRUCTURE RENDERER
# ---------------------------------------------------------------------------

def render_naming_structure(
    template: FolderTemplate,
    placeholders: dict,
    extension: str = ""
) -> str:
    """
    Substitute {placeholder} tokens in naming_structure with values from
    the placeholders dict. Applies file_name_case to the final filename
    segment only (last component after final /). Returns a full relative path.

    Example:
      template.naming_structure = "{category}/{year}/{file_title}"
      placeholders = {"category": "Research", "year": "2025", "file_title": "Machine Learning Notes"}
      extension = ".pdf"
      → "Research/2025/machine_learning_notes.pdf"
    """
    structure = template.naming_structure

    # Replace each {token} with the corresponding value
    def _replace(match):
        key = match.group(1)
        value = str(placeholders.get(key, key))
        return value

    path = re.sub(r"\{(\w+)\}", _replace, structure)

    # Split into directory and filename
    parts = path.split("/")
    if len(parts) > 1:
        directories = "/".join(parts[:-1])
        filename = parts[-1]
    else:
        directories = ""
        filename = parts[0]

    # Apply casing to the filename only
    filename = apply_case(filename, template.file_name_case)

    # Append extension if provided
    if extension:
        ext = extension if extension.startswith(".") else f".{extension}"
        filename = f"{filename}{ext}"

    return f"{directories}/{filename}" if directories else filename


# ---------------------------------------------------------------------------
# BUILT-IN TEMPLATES
# ---------------------------------------------------------------------------

def _builtin_base() -> str:
    """Return home directory as default base."""
    return os.path.expanduser("~")


BUILTIN_TEMPLATES: list[FolderTemplate] = [
    FolderTemplate(
        id="documents",
        name="Documents",
        description="PDFs, Word docs, spreadsheets, presentations",
        base_path=os.path.join(_builtin_base(), "Documents"),
        naming_structure="{category}/{year}/{file_title}",
        file_name_case="snake",
        extensions=[".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".md"],
        min_confidence=0.75,
    ),

    FolderTemplate(
        id="personal",
        name="Personal",
        description=(
            "Personal notes, journals, reviews, "
            "life documents, reflections, and misc personal content"
        ),
        base_path=os.path.join(
            _builtin_base(),
            "Documents",
            "Personal"
        ),
        naming_structure="{year}/{file_title}",
        file_name_case="snake",
        extensions=[
            ".txt",
            ".md",
            ".docx",
            ".pdf",
        ],
        min_confidence=0.70,
        auto_organize=True,
        watch_for_changes=True,
    ),

    FolderTemplate(
        id="music",
        name="Music",
        description=(
            "Songs, albums, OSTs, podcasts, and audio collections"
        ),
        base_path=os.path.join(
            _builtin_base(),
            "Music"
        ),
        naming_structure="{artist}/{album}/{file_title}",
        file_name_case="snake",
        extensions=[
            ".mp3",
            ".wav",
            ".flac",
            ".aac",
            ".ogg",
            ".m4a",
        ],
        min_confidence=0.72,
        auto_organize=True,
        watch_for_changes=True,
    ),
    FolderTemplate(
        id="screenshots",
        name="Screenshots",
        description=(
            "Screenshots from mobile and desktop devices"
        ),
        base_path=os.path.join(
            _builtin_base(),
            "Pictures",
            "Screenshots"
        ),
        naming_structure="{year}/{month}/{file_title}",
        file_name_case="snake",
        extensions=[
            ".jpg",
            ".jpeg",
            ".png",
            ".webp",
        ],
        min_confidence=0.68,
        auto_organize=True,
        watch_for_changes=True,
    ),

    FolderTemplate(
        id="communications",
        name="Communications",
        description=(
            "Chats, emails, exported conversations, "
            "meeting logs, communication archives"
        ),
        base_path=os.path.join(
            _builtin_base(),
            "Documents",
            "Communications"
        ),
        naming_structure="{year}/{month}/{file_title}",
        file_name_case="snake",
        extensions=[
            ".txt",
            ".json",
            ".html",
            ".eml",
            ".md",
        ],
        min_confidence=0.72,
        auto_organize=True,
        watch_for_changes=True,
    ),

    FolderTemplate(
        id="projects",
        name="Projects",
        description=(
            "Project-related files, specs, notes, assets, "
            "design docs, implementation plans"
        ),
        base_path=os.path.join(
            _builtin_base(),
            "Projects"
        ),
        naming_structure="{project_name}/{year}/{file_title}",
        file_name_case="snake",
        extensions=[],
        min_confidence=0.75,
        auto_organize=True,
        watch_for_changes=True,
    ),

    FolderTemplate(
        id="downloads_inbox",
        name="Downloads Inbox",
        description="Unprocessed downloads — staging area before organization",
        base_path=os.path.join(_builtin_base(), "Downloads"),
        naming_structure="{date_received}/{file_title}",
        file_name_case="snake",
        auto_organize=False,      # Manual review before moving
        watch_for_changes=True,
        min_confidence=0.0,       # Always capture, never auto-move
    ),
    FolderTemplate(
        id="images",
        name="Images",
        description="Photos, screenshots, graphics, illustrations",
        base_path=os.path.join(_builtin_base(), "Pictures"),
        naming_structure="{year}/{month}/{file_title}",
        file_name_case="snake",
        extensions=[".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg", ".heic"],
        min_confidence=0.70,
    ),
    FolderTemplate(
        id="code_projects",
        name="Code Projects",
        description="Source code, scripts, notebooks, config files",
        base_path=os.path.join(_builtin_base(), "Projects"),
        naming_structure="{project_name}/{file_title}",
        file_name_case="snake",
        extensions=[".py", ".js", ".ts", ".go", ".rs", ".java", ".cpp", ".c", ".sh", ".ipynb"],
        min_confidence=0.80,
    ),
    FolderTemplate(
        id="media",
        name="Media",
        description="Audio, video, and subtitle files",
        base_path=os.path.join(_builtin_base(), "Videos"),
        naming_structure="{content_type}/{year}/{file_title}",
        file_name_case="snake",
        extensions=[
            ".mp4", ".mp3", ".wav", ".avi", ".mkv", ".mov", ".flac", ".m4a",
            ".srt", ".ass", ".vtt", ".sub", ".ssa",
        ],
        min_confidence=0.72,
    ),
    FolderTemplate(
        id="archives",
        name="Archives",
        description="Compressed files and backups",
        base_path=os.path.join(_builtin_base(), "Archives"),
        naming_structure="{year}/{file_title}",
        file_name_case="snake",
        extensions=[".zip", ".tar", ".gz", ".7z", ".rar", ".bz2"],
        min_confidence=0.78,
    ),
    FolderTemplate(
        id="research",
        name="Research",
        description="Academic papers, articles, research materials",
        base_path=os.path.join(_builtin_base(), "Documents", "Research"),
        naming_structure="{topic}/{year}/{authors}_{file_title}",
        file_name_case="snake",
        extensions=[".pdf"],
        min_confidence=0.80,
    ),

    # ── SECURE PERSONAL TEMPLATES ──────────────────────────────────────
    # These templates MUST be used for sensitive personal documents.
    # PAN cards, Aadhaar, passports, bank statements, medical docs, etc.
    # must NEVER default to Downloads, Desktop, or Temp locations.
    # ───────────────────────────────────────────────────────────────────

    FolderTemplate(
        id="identity",
        name="Identity Documents",
        description=(
            "Identity documents: PAN card, Aadhaar, passport, driver license"
        ),
        base_path=os.path.join(
            _builtin_base(),
            "Documents",
            "Identity"
        ),
        naming_structure="{year}/identity_docs/{file_title}",
        file_name_case="snake",
        extensions=[".pdf", ".jpg", ".jpeg", ".png", ".webp"],
        min_confidence=0.70,
        auto_organize=True,
        watch_for_changes=True,
    ),
    FolderTemplate(
        id="finance",
        name="Finance Documents",
        description=(
            "Financial documents: bank statements, salary slips, tax returns, "
            "invoices, receipts, investment statements, insurance policies"
        ),
        base_path=os.path.join(_builtin_base(), "Documents", "Finance"),
        naming_structure="{year}/statements/{file_title}",
        file_name_case="snake",
        extensions=[".pdf", ".xlsx", ".xls", ".csv", ".jpg", ".jpeg", ".png"],
        min_confidence=0.72,
        auto_organize=True,
        watch_for_changes=True,
    ),
    FolderTemplate(
        id="travel",
        name="Travel Documents",
        description=(
            "Travel documents: flight tickets, boarding passes, hotel bookings, "
            "visa documents, travel insurance, itineraries"
        ),
        base_path=os.path.join(_builtin_base(), "Documents", "Travel"),
        naming_structure="{year}/tickets/{file_title}",
        file_name_case="snake",
        extensions=[".pdf", ".jpg", ".jpeg", ".png", ".eml", ".html"],
        min_confidence=0.72,
        auto_organize=True,
        watch_for_changes=True,
    ),
    FolderTemplate(
        id="medical",
        name="Medical Documents",
        description=(
            "Medical documents: prescriptions, lab reports, health insurance, "
            "discharge summaries, vaccination records, medical bills"
        ),
        base_path=os.path.join(_builtin_base(), "Documents", "Medical"),
        naming_structure="{year}/records/{file_title}",
        file_name_case="snake",
        extensions=[".pdf", ".jpg", ".jpeg", ".png", ".docx"],
        min_confidence=0.72,
        auto_organize=True,
        watch_for_changes=True,
    ),
]

# Set of secure template IDs — used by Classifier to prevent
# secure files from falling back to downloads_inbox
SECURE_TEMPLATE_IDS = {"identity", "finance", "travel", "medical"}


# ---------------------------------------------------------------------------
# TEMPLATE REGISTRY
# ---------------------------------------------------------------------------

class TemplateRegistry:
    """
    Manages the active set of folder templates.

    Priority: user-defined templates override built-ins with the same id.
    Persisted to data/file_templates.json.
    Loaded by Organizer and Classifier at startup.
    """

    def __init__(self, path: str = TEMPLATES_PATH):
        self._path = path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self._templates: dict[str, FolderTemplate] = {}
        self._load_builtins()
        self._load_user_templates()

    # ------------------------------------------------------------------
    # LOADING
    # ------------------------------------------------------------------

    def _load_builtins(self):
        for t in BUILTIN_TEMPLATES:
            self._templates[t.id] = t

    def _load_user_templates(self):
        if not os.path.exists(self._path):
            return
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                data = json.load(f)
            for raw in data:
                t = FolderTemplate.from_dict(raw)
                self._templates[t.id] = t   # User template overrides builtin
        except Exception as e:
            print(f"[TemplateRegistry] Load failed: {e}")

    def _save(self):
        """Persist only user-defined templates (builtins are code-defined)."""
        builtin_ids = {t.id for t in BUILTIN_TEMPLATES}
        user_templates = [
            t.to_dict()
            for t in self._templates.values()
            if t.id not in builtin_ids
        ]
        try:
            with open(self._path, "w", encoding="utf-8") as f:
                json.dump(user_templates, f, indent=2)
        except Exception as e:
            print(f"[TemplateRegistry] Save failed: {e}")

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    def register(self, template: FolderTemplate) -> bool:
        """Add or update a template. Returns True on success."""
        error = validate_template(template)
        if error:
            print(f"[TemplateRegistry] Validation failed: {error}")
            return False
        template.updated_at = time.strftime("%Y-%m-%dT%H:%M:%S")
        self._templates[template.id] = template
        self._save()
        print(f"[TemplateRegistry] Registered template: {template.id}")
        return True

    def get(self, template_id: str) -> Optional[FolderTemplate]:
        return self._templates.get(template_id)

    def delete(self, template_id: str) -> bool:
        builtin_ids = {t.id for t in BUILTIN_TEMPLATES}
        if template_id in builtin_ids:
            print(f"[TemplateRegistry] Cannot delete built-in template: {template_id}")
            return False
        removed = self._templates.pop(template_id, None)
        if removed:
            self._save()
        return removed is not None

    def list_all(self) -> list[FolderTemplate]:
        return list(self._templates.values())

    def list_watchable(self) -> list[FolderTemplate]:
        """Return templates that should be watched by the watcher daemon."""
        return [t for t in self._templates.values() if t.watch_for_changes]

    def find_by_extension(self, ext: str) -> list[FolderTemplate]:
        """Return templates that accept files with this extension."""
        ext_lower = ext.lower() if ext.startswith(".") else f".{ext.lower()}"
        matches = []
        for t in self._templates.values():
            if not t.extensions or ext_lower in t.extensions:
                matches.append(t)
        return matches

    def find_by_category(self, category: str) -> Optional[FolderTemplate]:
        """Return best template for a classified category string."""
        category_lower = category.lower()
        # Exact id match first
        if category_lower in self._templates:
            return self._templates[category_lower]
        # Name substring match
        for t in self._templates.values():
            if category_lower in t.name.lower() or category_lower in t.description.lower():
                return t
        return None

    def is_secure_template(self, template_id: str) -> bool:
        """Returns True if this template is a secure personal document location."""
        return template_id in SECURE_TEMPLATE_IDS

    def summary(self) -> str:
        lines = [f"Templates ({len(self._templates)}):"]
        for t in self._templates.values():
            secure_flag = " 🔒" if t.id in SECURE_TEMPLATE_IDS else ""
            lines.append(f"  [{t.id}] {t.name}{secure_flag} → {t.base_path}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# VALIDATION
# ---------------------------------------------------------------------------

def validate_template(template: FolderTemplate) -> str:
    """
    Returns an error string if invalid, empty string if valid.
    Mirrors AIFiles validateTemplate() logic in Python.
    """
    if not template.id or not template.id.strip():
        return "Template 'id' is required"
    if not re.fullmatch(r"[a-z0-9_]{1,64}", template.id):
        return f"Template id must be lowercase alphanumeric+underscore: {template.id!r}"
    if not template.name or not template.name.strip():
        return "Template 'name' is required"
    if not template.base_path or not template.base_path.strip():
        return "Template 'base_path' is required"
    if not template.naming_structure or not template.naming_structure.strip():
        return "Template 'naming_structure' is required"
    if "{" not in template.naming_structure:
        return "naming_structure must include at least one placeholder e.g. {file_title}"
    if template.file_name_case not in VALID_CASES:
        return f"file_name_case must be one of {VALID_CASES}, got {template.file_name_case!r}"
    if not (0.0 <= template.min_confidence <= 1.0):
        return f"min_confidence must be between 0.0 and 1.0, got {template.min_confidence}"
    return ""
# ---------------------------------------------------------------------------
# IMAGE TITLE DERIVATION
# ---------------------------------------------------------------------------
_IMAGE_TITLE_PATTERNS = [
    (r"\bpassport\b", ("Passport Scan", "identity")),
    (r"\bpan\b", ("PAN Card", "identity")),
    (r"\baadhaar\b", ("Aadhaar Card", "identity")),
    (r"\blicense\b", ("Driving License", "identity")),
    (r"\binvoice\b", ("Invoice", "finance")),
    (r"\breceipt\b", ("Receipt", "finance")),
    (r"\bbank\b", ("Bank Document", "finance")),
    (r"\bstatement\b", ("Bank Statement", "finance")),
    (r"\bticket\b", ("Travel Ticket", "travel")),
    (r"\bflight\b", ("Flight Ticket", "travel")),
    (r"\bhotel\b", ("Hotel Booking", "travel")),
    (r"\bmedical\b", ("Medical Record", "medical")),
    (r"\bprescription\b", ("Prescription", "medical")),
]


def derive_image_title(filename: str):

    stem = os.path.splitext(
        os.path.basename(filename)
    )[0].lower()

    stem_clean = re.sub(
        r"[_\-.]+",
        " ",
        stem
    ).strip()

    patterns = [
        (r"\bpassport\b", "Passport Scan", "identity"),
        (r"\bpan\b", "PAN Card", "identity"),
        (r"\baadhaar\b", "Aadhaar Card", "identity"),
        (r"\bdriver\b", "Driver License", "identity"),
        (r"\blicense\b", "Driver License", "identity"),
        (r"\binvoice\b", "Invoice", "finance"),
        (r"\breceipt\b", "Receipt", "finance"),
        (r"\bbank\b", "Bank Statement", "finance"),
        (r"\bstatement\b", "Bank Statement", "finance"),
        (r"\bmedical\b", "Medical Record", "medical"),
        (r"\bprescription\b", "Medical Prescription", "medical"),
        (r"\bflight\b", "Flight Ticket", "travel"),
        (r"\bticket\b", "Travel Ticket", "travel"),
        (r"\bhotel\b", "Hotel Booking", "travel"),
        (r"\bvacation\b", "Vacation Plan", "travel"),
    ]

    for pattern, title, category in patterns:

        if re.search(pattern, stem_clean, re.I):

            return title, category

    pretty = stem_clean.title()

    return pretty, None