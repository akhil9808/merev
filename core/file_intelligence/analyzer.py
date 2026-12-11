from config import get_data_dir
import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Optional

from core.file_intelligence.metadata import FileMetadata, extract_metadata
from core.file_intelligence.templates import (
    TemplateRegistry,
    FolderTemplate,
)
from core.file_intelligence.document_understanding import (
    DocumentUnderstandingEngine
)
from core.llm_wrapper import safe_llm_call


CACHE_PATH = os.path.join(
    str(get_data_dir()),
    "file_analysis_cache.json"
)

CACHE_MAX_ENTRIES = 2000


# ---------------------------------------------------------------------------
# HARD CATEGORY OVERRIDE TABLES
# ---------------------------------------------------------------------------

_SUBTITLE_EXTENSIONS = {
    ".srt",
    ".ass",
    ".vtt",
    ".sub",
    ".ssa",
    ".sbv",
}

_VIDEO_EXTENSIONS = {
    ".mkv",
    ".mp4",
    ".avi",
    ".mov",
    ".wmv",
    ".flv",
    ".webm",
    ".m4v",
    ".mpg",
    ".mpeg",
    ".3gp",
    ".ts",
    ".m2ts",
}

_AUDIO_EXTENSIONS = {
    ".mp3",
    ".wav",
    ".flac",
    ".aac",
    ".ogg",
    ".m4a",
    ".wma",
    ".opus",
    ".aiff",
    ".alac",
}

_ARCHIVE_EXTENSIONS = {
    ".zip",
    ".rar",
    ".7z",
    ".tar",
    ".gz",
    ".bz2",
    ".xz",
    ".tgz",
    ".tar.gz",
    ".tar.bz2",
    ".cab",
    ".iso",
}

_CODE_EXTENSIONS = {
    ".py",
    ".js",
    ".ts",
    ".java",
    ".cpp",
    ".c",
    ".cs",
    ".go",
    ".rs",
    ".html",
    ".css",
    ".php",
    ".rb",
    ".sh",
    ".bash",
    ".ps1",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".xml",
    ".sql",
    ".swift",
    ".kt",
    ".scala",
    ".r",
    ".jsx",
    ".tsx",
    ".vue",
    ".dart",
}

_CODE_LANGUAGE_MAP = {
    ".py": "python",
    ".js": "javascript",
    ".ts": "typescript",
    ".java": "java",
    ".cpp": "c++",
    ".c": "c",
    ".cs": "c#",
    ".go": "go",
    ".rs": "rust",
    ".html": "html",
    ".css": "css",
    ".php": "php",
    ".rb": "ruby",
    ".sh": "shell",
    ".bash": "shell",
    ".ps1": "powershell",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
    ".xml": "xml",
    ".sql": "sql",
    ".swift": "swift",
    ".kt": "kotlin",
    ".scala": "scala",
    ".r": "r",
    ".jsx": "javascript",
    ".tsx": "typescript",
    ".vue": "vue",
    ".dart": "dart",
}


# ---------------------------------------------------------------------------
# RESULT MODEL
# ---------------------------------------------------------------------------

@dataclass
class FileAnalysisResult:

    title: str = ""
    summary: str = ""
    main_topic: str = ""
    content_type: str = ""

    category: str = ""
    subcategories: list = field(default_factory=list)
    file_type_label: str = ""

    tags: list = field(default_factory=list)
    keywords: list = field(default_factory=list)
    date_relevant: str = ""
    people: list = field(default_factory=list)
    locations: list = field(default_factory=list)
    organizations: list = field(default_factory=list)

    suggested_path: str = ""
    suggested_filename: str = ""
    priority: str = "normal"
    confidence: float = 0.0

    selected_template_id: str = ""
    selected_template_name: str = ""
    template_confidence: float = 0.0

    project_context: str = ""
    session_context: str = ""
    related_files: list = field(default_factory=list)

    file_metadata: Optional[FileMetadata] = None

    stages_completed: int = 0
    stage_errors: list = field(default_factory=list)
    analysis_time_ms: int = 0
    cached: bool = False

    def to_dict(self):

        d = {
            k: v
            for k, v in self.__dict__.items()
            if k != "file_metadata"
        }

        if self.file_metadata:
            d["file_metadata"] = self.file_metadata.to_dict()

        return d

    def is_confident_enough(
        self,
        threshold: float = 0.75
    ):

        return self.confidence >= threshold

    def to_memory_entry(self):

        return {
            "title": self.title,
            "category": self.category,
            "tags": self.tags,
            "summary": self.summary,
            "suggested_path": self.suggested_path,
            "confidence": self.confidence,
            "template_id": self.selected_template_id,
        }


# ---------------------------------------------------------------------------
# STAGE RESULT
# ---------------------------------------------------------------------------

@dataclass
class StageResult:

    success: bool
    data: dict
    confidence: float
    error: str = ""


def _verify_stage(
    raw: str,
    required_fields: list[str],
    stage_name: str
):

    if not raw or "[LLM ERROR]" in raw:

        return StageResult(
            False,
            {},
            0.0,
            f"{stage_name}: LLM returned error"
        )

    cleaned = re.sub(
        r"```(?:json)?\s*",
        "",
        raw
    ).replace(
        "```",
        ""
    ).strip()

    match = re.search(
        r"\{.*\}",
        cleaned,
        re.DOTALL
    )

    if not match:

        return StageResult(
            False,
            {},
            0.0,
            f"{stage_name}: no JSON object found"
        )

    try:

        data = json.loads(match.group())

    except json.JSONDecodeError as e:

        return StageResult(
            False,
            {},
            0.0,
            f"{stage_name}: JSON parse error: {e}"
        )

    missing = [
        f
        for f in required_fields
        if not data.get(f)
    ]

    if missing:

        filled = len(required_fields) - len(missing)

        confidence = (
            filled / len(required_fields)
            if required_fields else 0.0
        )

        return StageResult(
            filled > 0,
            data,
            confidence,
            f"{stage_name}: missing fields {missing}"
        )

    return StageResult(
        True,
        data,
        1.0
    )


# ---------------------------------------------------------------------------
# CACHE
# ---------------------------------------------------------------------------

class _AnalysisCache:

    def __init__(
        self,
        path: str = CACHE_PATH
    ):

        self._path = path

        os.makedirs(
            os.path.dirname(path),
            exist_ok=True
        )

        self._cache = self._load()

    def _load(self):

        if not os.path.exists(self._path):
            return {}

        try:

            with open(
                self._path,
                "r",
                encoding="utf-8"
            ) as f:

                return json.load(f)

        except Exception:
            return {}

    def _save(self):

        try:

            if len(self._cache) > CACHE_MAX_ENTRIES:

                keys = list(self._cache.keys())

                for k in keys[
                    :len(keys) - CACHE_MAX_ENTRIES
                ]:
                    del self._cache[k]

            with open(
                self._path,
                "w",
                encoding="utf-8"
            ) as f:

                json.dump(
                    self._cache,
                    f,
                    indent=2
                )

        except Exception as e:

            print(
                f"[AnalysisCache] Save failed: {e}"
            )

    def _cache_key(
        self,
        file_path: str,
        mtime: str,
        file_hash: str
    ):

        return (
            f"{file_path}|"
            f"{mtime}|"
            f"{file_hash[:16]}"
        )

    def get(
        self,
        file_path: str,
        mtime: str,
        file_hash: str
    ):

        key = self._cache_key(
            file_path,
            mtime,
            file_hash
        )

        return self._cache.get(key)

    def set(
        self,
        file_path: str,
        mtime: str,
        file_hash: str,
        result: dict
    ):

        key = self._cache_key(
            file_path,
            mtime,
            file_hash
        )

        self._cache[key] = result

        self._save()

    def invalidate(
        self,
        file_path: str
    ):

        keys_to_remove = [
            k for k in self._cache
            if k.startswith(f"{file_path}|")
        ]

        for k in keys_to_remove:
            del self._cache[k]

        if keys_to_remove:
            self._save()


# ---------------------------------------------------------------------------
# CODE TAG EXTRACTION
# ---------------------------------------------------------------------------

def _extract_code_tags(
    file_path: str,
    ext: str
):

    tags = [
        _CODE_LANGUAGE_MAP.get(
            ext,
            "code"
        )
    ]

    try:

        with open(
            file_path,
            "r",
            encoding="utf-8",
            errors="replace"
        ) as f:

            content = f.read(8000)

        for m in re.findall(
            r"^(?:import|from)\s+([\w\.]+)",
            content,
            re.MULTILINE
        ):

            tags.append(
                m.split(".")[0]
            )

        for m in re.findall(
            r"""(?:import|require)\s*\(?['"]([^'"]+)['"]""",
            content
        ):

            parts = m.strip("./").split("/")

            if parts[0]:
                tags.append(parts[0])

        for m in re.findall(
            r"^class\s+(\w+)",
            content,
            re.MULTILINE
        ):

            tags.append(m)

        for m in re.findall(
            r"^(?:def|function|func|fn)\s+(\w+)",
            content,
            re.MULTILINE
        )[:8]:

            tags.append(m)

    except Exception:
        pass

    seen = set()

    result = []

    for t in tags:

        t_lower = t.lower()

        if (
            len(t_lower) >= 2
            and t_lower not in seen
        ):

            seen.add(t_lower)

            result.append(t_lower)

    return result[:15]


# ---------------------------------------------------------------------------
# IMAGE TITLE HEURISTICS
# ---------------------------------------------------------------------------

_IMAGE_FILENAME_HEURISTICS = [

    (
        re.compile(r"\bpan\b", re.I),
        "PAN Card",
        "identity"
    ),

    (
        re.compile(
            r"\baadhaar\b|\baadhar\b",
            re.I
        ),
        "Aadhaar Card",
        "identity"
    ),

    (
        re.compile(r"\bpassport\b", re.I),
        "Passport",
        "identity"
    ),

    (
        re.compile(
            r"\bdl\b|driver.?licen",
            re.I
        ),
        "Driver License",
        "identity"
    ),

    (
        re.compile(r"\binvoice\b", re.I),
        "Invoice",
        "finance"
    ),

    (
        re.compile(r"\breceipt\b", re.I),
        "Receipt",
        "finance"
    ),

    (
        re.compile(
            r"\bbank.?state?ment\b",
            re.I
        ),
        "Bank Statement",
        "finance"
    ),

    (
        re.compile(
            r"\bprescription\b|\bmedical\b",
            re.I
        ),
        "Medical Prescription",
        "medical"
    ),

    (
        re.compile(r"\bticket\b", re.I),
        "Ticket",
        "travel"
    ),

    (
        re.compile(r"\bboarding\b", re.I),
        "Boarding Pass",
        "travel"
    ),
]


def _enhance_image_title(
    file_path: str
):

    name = os.path.splitext(
        os.path.basename(file_path)
    )[0]

    for (
        pattern,
        title,
        template_id
    ) in _IMAGE_FILENAME_HEURISTICS:

        if pattern.search(name):

            return (
                title,
                template_id
            )

    clean = re.sub(
        r"[_\-\.]+",
        " ",
        name
    ).strip()

    return (
        clean if clean else name,
        "images"
    )


# ---------------------------------------------------------------------------
# HARD OVERRIDE
# ---------------------------------------------------------------------------

def _detect_hard_category_override(
    file_path: str,
    metadata: FileMetadata,
):

    ext = metadata.extension.lower()

    stem = os.path.splitext(
        metadata.file_name
    )[0]

    clean_title = re.sub(
        r"[_\.\-]+",
        " ",
        stem
    ).strip() or stem

    if ext in _SUBTITLE_EXTENSIONS:

        return {
            "category": "subtitle",
            "content_type": "subtitle",
            "confidence": 1.0,
            "title": metadata.file_name,
            "summary": "Subtitle file",
            "tags": ["subtitle"],
            "keywords": ["subtitle"],
            "suggested_path": "Media/Subtitles",
            "suggested_filename": stem,
            "selected_template_id": "media",
            "skip_llm": True,
        }

    if ext in _VIDEO_EXTENSIONS:

        return {
            "category": "video",
            "content_type": "video",
            "confidence": 1.0,
            "title": clean_title,
            "summary": "Video file",
            "tags": ["video"],
            "keywords": ["video"],
            "suggested_path": "Media/Video",
            "suggested_filename": stem,
            "selected_template_id": "media",
            "skip_llm": True,
        }

    if ext in _AUDIO_EXTENSIONS:

        return {
            "category": "audio",
            "content_type": "audio",
            "confidence": 1.0,
            "title": clean_title,
            "summary": "Audio file",
            "tags": ["audio"],
            "keywords": ["audio"],
            "suggested_path": "Media/Audio",
            "suggested_filename": stem,
            "selected_template_id": "media",
            "skip_llm": True,
        }

    if ext in _ARCHIVE_EXTENSIONS:

        return {
            "category": "archive",
            "content_type": "archive",
            "confidence": 1.0,
            "title": clean_title,
            "summary": "Archive file",
            "tags": ["archive"],
            "keywords": ["archive"],
            "suggested_path": "Archives",
            "suggested_filename": stem,
            "selected_template_id": "archives",
            "skip_llm": True,
        }

    if ext in _CODE_EXTENSIONS:

        lang = _CODE_LANGUAGE_MAP.get(
            ext,
            "code"
        )

        tags = _extract_code_tags(
            file_path,
            ext
        )

        return {
            "category": "code",
            "content_type": "source_code",
            "confidence": 0.98,
            "title": clean_title,
            "summary": f"{lang} source file",
            "tags": tags,
            "keywords": [lang],
            "suggested_path": f"Projects/{lang}",
            "suggested_filename": stem,
            "selected_template_id": "code_projects",
            "skip_llm": True,
        }

    return None


# ---------------------------------------------------------------------------
# APPLY OVERRIDE
# ---------------------------------------------------------------------------

def _apply_override_to_result(
    result: FileAnalysisResult,
    override: dict,
    meta: FileMetadata,
    registry: TemplateRegistry,
    start_ms: int,
):

    result.title = override.get(
        "title",
        meta.file_name
    )

    result.summary = override.get(
        "summary",
        ""
    )

    result.main_topic = override.get(
        "category",
        ""
    )

    result.content_type = override.get(
        "content_type",
        ""
    )

    result.category = override.get(
        "category",
        ""
    )

    result.tags = override.get(
        "tags",
        []
    )

    result.keywords = override.get(
        "keywords",
        []
    )

    result.suggested_path = override.get(
        "suggested_path",
        ""
    )

    result.suggested_filename = override.get(
        "suggested_filename",
        ""
    )

    result.confidence = override.get(
        "confidence",
        1.0
    )

    template_id = override.get(
        "selected_template_id",
        ""
    )

    template = (
        registry.get(template_id)
        if template_id else None
    )

    if template:

        result.selected_template_id = template.id

        result.selected_template_name = template.name

        result.template_confidence = 0.95

    result.analysis_time_ms = (
        int(time.time() * 1000) - start_ms
    )

    return result

def _clean_suggested_filename(name: str) -> str:

    if not name:
        return "file"

    stem = os.path.splitext(name)[0]

    stem = stem.replace(".", " ")
    stem = stem.replace("_", " ")
    stem = stem.replace("-", " ")

    stem = re.sub(
        r"\s+",
        "_",
        stem
    )

    stem = stem.strip("_ ")

    return stem.lower()

# ---------------------------------------------------------------------------
# MAIN ANALYZER
# ---------------------------------------------------------------------------

class FileAnalyzer:

    def __init__(
        self,
        template_registry: Optional[
            TemplateRegistry
        ] = None
    ):

        self._cache = _AnalysisCache()

        self._registry = (
            template_registry
            or TemplateRegistry()
        )

        self._document_understanding = (
            DocumentUnderstandingEngine()
        )

    def analyze(
        self,
        file_path: str,
        context: Optional[dict] = None,
        force_reanalysis: bool = False
    ):

        start_ms = int(
            time.time() * 1000
        )

        meta = extract_metadata(file_path)

        # ---------------------------------------------------------
        # DOCUMENT UNDERSTANDING
        # ---------------------------------------------------------

        document_understanding = None
        semantic_conf = 0.0

        if (
            meta
            and meta.extracted_text
            and len(meta.extracted_text.strip()) > 20
        ):

            try:

                document_understanding = (
                    self._document_understanding.analyze(
                        meta.extracted_text
                    )
                )

                if (
                    document_understanding
                    and document_understanding.category
                ):

                    print(
                        "[DocumentUnderstanding] "
                        f"{os.path.basename(file_path)} "
                        f"→ {document_understanding.category} "
                        f"(conf={document_understanding.confidence:.2f})"
                    )

            except Exception as e:

                print(
                    "[DocumentUnderstanding] failed: "
                    f"{e}"
                )

        if (
            meta.extraction_error
            and not meta.file_size
        ):

            result = FileAnalysisResult(
                stage_errors=[
                    meta.extraction_error
                ]
            )

            result.file_metadata = meta

            return result

        if not force_reanalysis:

            cached_dict = self._cache.get(
                meta.file_path,
                meta.modified_at,
                meta.file_hash
            )

            if cached_dict:

                result = self._from_dict(
                    cached_dict
                )

                result.cached = True

                result.file_metadata = meta

                print(
                    f"[FileAnalyzer] Cache hit: "
                    f"{meta.file_name}"
                )

                return result

        override = _detect_hard_category_override(
            file_path,
            meta
        )

        if override:

            print(
                f"[FileAnalyzer] Hard override: "
                f"{override['category']}"
            )

            result = FileAnalysisResult(
                file_metadata=meta
            )

            result = _apply_override_to_result(
                result,
                override,
                meta,
                self._registry,
                start_ms
            )

            print(
                f"[FileAnalyzer] "
                f"{meta.file_name} → "
                f"cat={result.category} "
                f"conf={result.confidence:.2f}"
            )

            result_dict = result.to_dict()

            result_dict.pop(
                "file_metadata",
                None
            )

            self._cache.set(
                meta.file_path,
                meta.modified_at,
                meta.file_hash,
                result_dict
            )

            return result

        _image_exts = {
            ".jpg",
            ".jpeg",
            ".png",
            ".gif",
            ".webp",
            ".bmp",
            ".heic",
        }

        _image_title_hint = ""

        _image_template_hint = ""

        if meta.extension.lower() in _image_exts:

            (
                _image_title_hint,
                _image_template_hint
            ) = _enhance_image_title(
                file_path
            )

        result = FileAnalysisResult(
            file_metadata=meta
        )

        context = context or {}

        # Filename hints disabled intentionally.
        # Real-world backups contain random filenames
        # like IMG_20260509.jpg and should rely on
        # OCR + semantic understanding instead.

        content_snippet = (
            meta.extracted_text[:6000]
            if meta.extracted_text else ""
        )

        if not content_snippet:

            content_snippet = (
                f"[Binary file: "
                f"{meta.mime_type}, "
                f"{meta.file_size} bytes]"
            )

        self._stage1_understanding(
            result,
            meta,
            content_snippet,
            context
        )

        self._stage2_category(
            result,
            meta,
            content_snippet
        )

        # ---------------------------------------------------------
        # OCR / SEMANTIC OVERRIDE
        # ---------------------------------------------------------

        if (
            document_understanding
            and document_understanding.category
        ):

            semantic_conf = getattr(
                document_understanding,
                "confidence",
                0.0
            )

            existing_conf = (
                result.confidence or 0.0
            )

            if (
                (
                    semantic_conf >= existing_conf
                    and semantic_conf > 0
                )
                or not result.category
            ):

                result.category = getattr(
                    document_understanding,
                    "category",
                    result.category
                )

                semantic_title = getattr(
                    document_understanding,
                    "title",
                    ""
                )

                semantic_summary = getattr(
                    document_understanding,
                    "summary",
                    ""
                )

                if semantic_title:
                    result.title = semantic_title

                if semantic_summary:
                    result.summary = semantic_summary

                result.confidence = max(
                    result.confidence,
                    semantic_conf
                )

                       
        # ---------------------------------------------
        # CATEGORY NORMALIZATION
        # ---------------------------------------------

        category_lower = (
            result.category or ""
        ).strip().lower()

        CATEGORY_ALIASES = {

            # -------------------------------------------------
            # IDENTITY
            # -------------------------------------------------

            "passport": "identity",
            "id/document": "identity",
            "passport scan": "identity",
            "passport information": "identity",
            "passport document": "identity",

            "identification": "identity",
            "identification document": "identity",

            "aadhaar": "identity",
            "aadhaar card": "identity",

            "aadhar": "identity",
            "aadhar card": "identity",

            "pan": "identity",
            "pan card": "identity",

            "driver license": "identity",
            "driving license": "identity",

            # -------------------------------------------------
            # FINANCE
            # -------------------------------------------------

            "bank statement": "finance",
            "financial statement": "finance",
            "invoice": "finance",
            "receipt": "finance",

            # -------------------------------------------------
            # TRAVEL
            # -------------------------------------------------

            "boarding pass": "travel",
            "flight ticket": "travel",
            "air ticket": "travel",

            # -------------------------------------------------
            # MEDICAL
            # -------------------------------------------------

            "medical prescription": "medical",
            "prescription": "medical",
            "medical": "medical",
            "healthcare": "medical",
            "health care": "medical",

            # -------------------------------------------------
            # GENERIC
            # -------------------------------------------------

            "image": "image",
            "photo": "image",
        }

        result.category = CATEGORY_ALIASES.get(
            category_lower,
            category_lower
        )
        

        self._stage3_metadata(
            result,
            meta,
            content_snippet
        )

        self._stage4_organization(
            result,
            meta,
            context
        )

        self._stage5_template(
            result,
            meta
        )

        self._stage6_context(
            result,
            context
        )

        # ---------------------------------------------------------
        # FINAL CONFIDENCE CALCULATION
        # ---------------------------------------------------------

        semantic_categories = {
            "travel",
            "finance",
            "personal",
            "medical",
            "identity",
        }

        if (
            result.category in semantic_categories
            and result.confidence < 0.75
        ):

            semantic_text = (
                meta.extracted_text or ""
            ).lower()

            if result.category == "travel":

                if any(
                    x in semantic_text
                    for x in [
                        "trip",
                        "vacation",
                        "flight",
                        "boarding",
                        "hotel",
                        "travel",
                        "japan",
                    ]
                ):

                    result.confidence = 0.88

            elif result.category == "personal":

                if any(
                    x in semantic_text
                    for x in [
                        "movie",
                        "review",
                        "music",
                        "song",
                        "personal",
                        "amazing",
                    ]
                ):

                    result.confidence = 0.84

            elif result.category == "finance":

                if any(
                    x in semantic_text
                    for x in [
                        "bank",
                        "statement",
                        "account",
                        "invoice",
                        "payment",
                    ]
                ):

                    result.confidence = 0.92

        result.confidence = (
            self._compute_confidence(result)
        )

        result.analysis_time_ms = (
            int(time.time() * 1000)
            - start_ms
        )

        print(
            f"[FileAnalyzer] "
            f"{meta.file_name} → "
            f"cat={result.category} "
            f"conf={result.confidence:.2f} "
            f"({result.stages_completed}/6 stages)"
        )

        result_dict = result.to_dict()

        result_dict.pop(
            "file_metadata",
            None
        )

        self._cache.set(
            meta.file_path,
            meta.modified_at,
            meta.file_hash,
            result_dict
        )

        return result
    # ------------------------------------------------------------------

    def _stage1_understanding(
        self,
        result,
        meta,
        content,
        context=None,
    ):

        context = context or {}

        
        prompt = (
            f"Analyze this file.\n\n"
            f"FILE NAME: {meta.file_name}\n"
            f"CONTENT:\n{content[:3000]}\n\n"
            "Return JSON with:\n"
            "{\n"
            '"title":"",\n'
            '"summary":"",\n'
            '"main_topic":"",\n'
            '"content_type":""\n'
            "}"
        )

        try:

            raw = safe_llm_call(prompt)

            stage = _verify_stage(
                raw,
                [
                    "title",
                    "summary",
                    "main_topic",
                    "content_type"
                ],
                "Stage1"
            )

            if stage.success:

                result.title = stage.data.get(
                    "title",
                    meta.file_name
                )

                result.summary = stage.data.get(
                    "summary",
                    ""
                )

                result.main_topic = stage.data.get(
                    "main_topic",
                    ""
                )

                result.content_type = stage.data.get(
                    "content_type",
                    meta.semantic_category
                )

                result.stages_completed += 1

            else:

                result.title = (
                    os.path.splitext(
                        meta.file_name
                    )[0]
                    .replace("_", " ")
                    .replace("-", " ")
                    .title()
                )

                result.summary = (
                    content[:120]
                    if content else meta.file_name
                )

                result.main_topic = (
                    result.title
                )

                result.content_type = (
                    meta.semantic_category
                )

                result.stage_errors.append(
                    stage.error
                )
        except Exception as e:

            result.stage_errors.append(
                f"Stage1 exception: {e}"
            )

    # ------------------------------------------------------------------

    def _stage2_category(
        self,
        result,
        meta,
        content
    ):

        prompt = (
            f"Classify this file.\n\n"
            f"FILE: {meta.file_name}\n"
            f"SUMMARY: {result.summary}\n"
            f"CONTENT:\n{content[:2000]}\n\n"
            "Return JSON:\n"
            "{\n"
            '"category":"",\n'
            '"subcategories":[],\n'
            '"file_type_label":""\n'
            "}"
        )

        try:

            raw = safe_llm_call(prompt)

            stage = _verify_stage(
                raw,
                [
                    "category",
                    "file_type_label"
                ],
                "Stage2"
            )

            if stage.success:

                llm_category = (
                    stage.data.get(
                        "category",
                        ""
                    ) or ""
                ).strip()

                if llm_category:

                    result.category = llm_category

                else:

                    lowered = content.lower()

                    if any(
                        x in lowered
                        for x in [
                            "trip",
                            "vacation",
                            "flight",
                            "hotel",
                            "travel",
                            "boarding",
                        ]
                    ):

                        result.category = "travel"

                        result.confidence = max(
                            result.confidence,
                            0.78
                        )
                        print(
                            "[Analyzer] Semantic override → "
                            f"{result.category} "
                            f"(conf={semantic_conf:.2f})"
                        )
                    elif any(
                        x in lowered
                        for x in [
                            "movie",
                            "review",
                            "music",
                            "song",
                            "personal",
                        ]
                    ):

                        result.category = "personal"

                        result.confidence = max(
                            result.confidence,
                            0.74
                        )

                    elif any(
                        x in lowered
                        for x in [
                            "account",
                            "bank",
                            "statement",
                            "invoice",
                            "payment",
                        ]
                    ):

                        result.category = "finance"

                        result.confidence = max(
                            result.confidence,
                            0.82
                        )

                    else:

                        result.category = (
                            meta.semantic_category
                            or "document"
                        )

                        result.confidence = max(
                            result.confidence,
                            0.60
                        )
                result.subcategories = stage.data.get(
                    "subcategories",
                    []
                )

                result.file_type_label = stage.data.get(
                    "file_type_label",
                    ""
                )

                result.stages_completed += 1
            else:

                lowered = content.lower()

                if any(
                    x in lowered
                    for x in [
                        "trip",
                        "vacation",
                        "flight",
                        "hotel",
                    ]
                ):

                    result.category = "travel"

                elif any(
                    x in lowered
                    for x in [
                        "movie",
                        "review",
                        "music",
                    ]
                ):

                    result.category = "personal"

                else:

                    result.category = (
                        meta.semantic_category
                        or "document"
                    )                

        except Exception as e:

            result.stage_errors.append(
                f"Stage2 exception: {e}"
            )

    # ------------------------------------------------------------------

    def _stage3_metadata(
        self,
        result,
        meta,
        content
    ):

        prompt = (
            f"Extract metadata.\n\n"
            f"FILE: {meta.file_name}\n"
            f"CONTENT:\n{content[:2500]}\n\n"
            "Return JSON:\n"
            "{\n"
            '"tags":[],\n'
            '"keywords":[],\n'
            '"date_relevant":"",\n'
            '"people":[],\n'
            '"locations":[],\n'
            '"organizations":[]\n'
            "}"
        )

        try:

            raw = safe_llm_call(prompt)

            stage = _verify_stage(
                raw,
                [
                    "tags",
                    "keywords"
                ],
                "Stage3"
            )

            if stage.success:

                result.tags = stage.data.get(
                    "tags",
                    []
                )

                result.keywords = stage.data.get(
                    "keywords",
                    []
                )

                result.date_relevant = stage.data.get(
                    "date_relevant",
                    ""
                )

                result.people = stage.data.get(
                    "people",
                    []
                )

                result.locations = stage.data.get(
                    "locations",
                    []
                )

                result.organizations = stage.data.get(
                    "organizations",
                    []
                )

                result.stages_completed += 1

        except Exception as e:

            result.stage_errors.append(
                f"Stage3 exception: {e}"
            )

    # ------------------------------------------------------------------

    def _stage4_organization(
        self,
        result,
        meta,
        context
    ):

        prompt = (
            f"Organize this file.\n\n"
            f"FILE: {meta.file_name}\n"
            f"CATEGORY: {result.category}\n"
            f"TITLE: {result.title}\n\n"
            "Return JSON:\n"
            "{\n"
            '"suggested_path":"",\n'
            '"suggested_filename":"",\n'
            '"priority":"normal",\n'
            '"confidence":0.0\n'
            "}"
        )

        try:

            raw = safe_llm_call(prompt)

            stage = _verify_stage(
                raw,
                [
                    "suggested_path",
                    "suggested_filename",
                    "confidence"
                ],
                "Stage4"
            )

            if stage.success:

                result.suggested_path = (
                    stage.data.get(
                        "suggested_path",
                        ""
                    )
                )

                raw_filename = stage.data.get(
                    "suggested_filename",
                    ""
                )

                result.suggested_filename = (
                    _clean_suggested_filename(
                        raw_filename
                        or meta.file_name
                    )
                )

                result.priority = (
                    stage.data.get(
                        "priority",
                        "normal"
                    )
                )

                stage_confidence = float(
                    stage.data.get(
                        "confidence",
                        0.5
                    )
                )

                result.confidence = max(
                    result.confidence,
                    stage_confidence
                )

                result.stages_completed += 1

        except Exception as e:

            result.stage_errors.append(
                f"Stage4 exception: {e}"
            )

    # ------------------------------------------------------------------

    def _stage5_template(
        self,
        result,
        meta
    ):

        candidates = (
            self._registry.find_by_extension(
                meta.extension
            )
        )

        if candidates:

            template = candidates[0]

            result.selected_template_id = (
                template.id
            )

            result.selected_template_name = (
                template.name
            )

            result.template_confidence = 0.9

            result.stages_completed += 1

            return

        template = (
            self._registry.find_by_category(
                result.category
            )
        )

        if template:

            result.selected_template_id = (
                template.id
            )

            result.selected_template_name = (
                template.name
            )

            result.template_confidence = 0.7

            result.stages_completed += 1

            return

        result.selected_template_id = (
            "downloads_inbox"
        )

        result.selected_template_name = (
            "Downloads Inbox"
        )

        result.template_confidence = 0.3

        result.stages_completed += 1

    # ------------------------------------------------------------------

    def _stage6_context(
        self,
        result,
        context
    ):

        result.project_context = context.get(
            "active_project",
            ""
        )

        result.session_context = context.get(
            "session_summary",
            ""
        )

        result.related_files = context.get(
            "related_files",
            []
        )

        result.stages_completed += 1

    # ------------------------------------------------------------------

    def _compute_confidence(
        self,
        result
    ):

        if result.confidence > 0:

            base = result.confidence

        else:

            base = 0.4

            meta = result.file_metadata

            if meta:

                image_exts = {
                    ".jpg",
                    ".jpeg",
                    ".png",
                    ".webp",
                    ".bmp",
                    ".heic",
                }

                if meta.extension.lower() in image_exts:

                    base = 0.65

        stage_bonus = min(
            result.stages_completed * 0.033,
            0.2
        )

        error_penalty = min(
            len(result.stage_errors) * 0.05,
            0.2
        )

        final = (
            base
            + stage_bonus
            - error_penalty
        )

        return round(
            max(0.0, min(1.0, final)),
            3
        )

    # ------------------------------------------------------------------

    def _from_dict(
        self,
        d
    ):

        result = FileAnalysisResult()

        for key, value in d.items():

            if key == "file_metadata":
                continue

            if hasattr(result, key):
                setattr(result, key, value)

        return result

    def invalidate_cache(
        self,
        file_path: str
    ):

        self._cache.invalidate(file_path)

    def bulk_analyze(
        self,
        file_paths,
        context=None
    ):

        results = []

        for path in file_paths:

            try:

                result = self.analyze(
                    path,
                    context=context
                )

                results.append(result)

            except Exception as e:

                print(
                    f"[FileAnalyzer] "
                    f"bulk_analyze error on "
                    f"{path}: {e}"
                )

                err_result = (
                    FileAnalysisResult(
                        stage_errors=[
                            f"bulk_analyze exception: {e}"
                        ]
                    )
                )

                results.append(err_result)

        return results