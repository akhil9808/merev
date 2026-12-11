"""
Nexora AI OS — FileIntelligence / Metadata
===========================================
File type detection, content extraction, and metadata enrichment.

Responsibilities:
  - Detect MIME type and semantic file category from extension + content sniffing
  - Extract text content for LLM analysis (with size limits)
  - Extract embedded metadata (EXIF, PDF info, document properties)
  - Compute stable file hash for cache invalidation
  - Build structured FileMetadata object for the Analyzer pipeline

Integration:
  - Called first in Analyzer._stage_metadata()
  - Hash used as cache key in Analyzer result cache
  - Windows-compatible: no magic library dependency (uses extension + header sniff)
"""

import hashlib
import json
import mimetypes
import os
import re
import struct
import time
from dataclasses import dataclass, field
from typing import Optional

# Maximum bytes to read for content extraction (avoids RAM explosion on large files)
MAX_CONTENT_BYTES = 64_000       # ~16k tokens at 4 bytes/token — sufficient for LLM
MAX_CONTENT_WORDS = 3000         # Word limit enforced after extraction
# OCR ENGINE
# Lazy-loaded once globally to avoid repeated Paddle initialization
_OCR_ENGINE = None


def _get_ocr_engine():
    global _OCR_ENGINE

    if _OCR_ENGINE is None:
        try:
            from core.file_intelligence.ocr_engine import get_ocr_engine

            print("[Metadata] Initializing OCR engine...")
            _OCR_ENGINE = get_ocr_engine()
            print("[Metadata] OCR engine ready")
        except Exception as e:
            print(f"[Metadata] OCR initialization failed: {e}")
            _OCR_ENGINE = False

    return _OCR_ENGINE

# Byte signatures for content sniffing (no python-magic dependency)
_SIGNATURES: list[tuple[bytes, str]] = [
    (b"\x25\x50\x44\x46", "application/pdf"),
    (b"\x50\x4B\x03\x04", "application/zip"),
    (b"\xFF\xD8\xFF",      "image/jpeg"),
    (b"\x89\x50\x4E\x47", "image/png"),
    (b"\x47\x49\x46\x38", "image/gif"),
    (b"\x52\x49\x46\x46", "image/webp"),   # RIFF header (check offset 8 for WEBP)
    (b"\x49\x49\x2A\x00", "image/tiff"),   # Little-endian TIFF
    (b"\x4D\x4D\x00\x2A", "image/tiff"),   # Big-endian TIFF
    (b"\x1F\x8B",          "application/gzip"),
    (b"\x42\x5A\x68",      "application/x-bzip2"),
    (b"\x7F\x45\x4C\x46", "application/x-elf"),
    (b"\xD0\xCF\x11\xE0", "application/vnd.ms-office"),  # Legacy .doc/.xls/.ppt
    (b"\x00\x00\x01\x00", "image/x-icon"),
    (b"RIFF",              "audio/wav"),
    (b"\xFF\xFB",          "audio/mpeg"),
    (b"\x49\x44\x33",      "audio/mpeg"),   # ID3 tag
    (b"\x66\x74\x79\x70", "video/mp4"),    # ftyp box at offset 4
]

# Extension to semantic category mapping
_EXT_CATEGORY: dict[str, str] = {
    # Documents
    ".pdf": "document", ".doc": "document", ".docx": "document",
    ".odt": "document", ".rtf": "document", ".txt": "document",
    ".md": "document", ".rst": "document", ".tex": "document",
    # Spreadsheets
    ".xls": "spreadsheet", ".xlsx": "spreadsheet", ".csv": "spreadsheet",
    ".ods": "spreadsheet", ".tsv": "spreadsheet",
    # Presentations
    ".ppt": "presentation", ".pptx": "presentation", ".odp": "presentation",
    # Images
    ".jpg": "image", ".jpeg": "image", ".png": "image", ".gif": "image",
    ".webp": "image", ".bmp": "image", ".svg": "image", ".heic": "image",
    ".tiff": "image", ".tif": "image", ".ico": "image",
    # Audio
    ".mp3": "audio", ".wav": "audio", ".flac": "audio", ".aac": "audio",
    ".ogg": "audio", ".m4a": "audio", ".wma": "audio",
    # Video
    ".mp4": "video", ".avi": "video", ".mkv": "video", ".mov": "video",
    ".wmv": "video", ".flv": "video", ".webm": "video", ".m4v": "video",
    # Code
    ".py": "code", ".js": "code", ".ts": "code", ".go": "code",
    ".rs": "code", ".java": "code", ".cpp": "code", ".c": "code",
    ".cs": "code", ".rb": "code", ".php": "code", ".swift": "code",
    ".kt": "code", ".sh": "code", ".bash": "code", ".ps1": "code",
    ".ipynb": "notebook",
    # Data
    ".json": "data", ".xml": "data", ".yaml": "data", ".yml": "data",
    ".toml": "data", ".ini": "data", ".env": "data",
    # Archives
    ".zip": "archive", ".tar": "archive", ".gz": "archive",
    ".7z": "archive", ".rar": "archive", ".bz2": "archive",
    # Executables
    ".exe": "executable", ".msi": "executable", ".dmg": "executable",
    ".deb": "executable", ".rpm": "executable",
}

# Extensions that are safe to read as plain text for LLM analysis
_TEXT_READABLE = {
    ".txt", ".md", ".rst", ".csv", ".tsv", ".json", ".xml", ".yaml",
    ".yml", ".toml", ".ini", ".env", ".py", ".js", ".ts", ".go",
    ".rs", ".java", ".cpp", ".c", ".cs", ".rb", ".php", ".sh",
    ".bash", ".html", ".css", ".sql", ".log", ".conf", ".cfg",
    ".tex", ".rtf",
}


# ---------------------------------------------------------------------------
# DATA MODEL
# ---------------------------------------------------------------------------

@dataclass
class FileMetadata:
    # Identity
    file_path: str
    file_name: str
    extension: str
    file_size: int               # Bytes
    modified_at: str             # ISO timestamp
    created_at_approx: str       # Best available creation time
    file_hash: str               # SHA-256 of first 1MB (fast, stable cache key)

    # Type detection
    mime_type: str
    semantic_category: str       # document / image / code / archive / etc.
    is_text_readable: bool       # Can content be sent to LLM as text?

    # Content
    extracted_text: str = ""     # Cleaned text content (empty for binary)
    word_count: int = 0
    char_count: int = 0
    line_count: int = 0
    is_truncated: bool = False   # True if content was cut to MAX_CONTENT_WORDS

    # Embedded metadata (populated when available)
    embedded: dict = field(default_factory=dict)

    # Extraction quality
    extraction_error: str = ""
    extraction_time_ms: int = 0

    def to_dict(self) -> dict:
        return {
            "file_path": self.file_path,
            "file_name": self.file_name,
            "extension": self.extension,
            "file_size": self.file_size,
            "modified_at": self.modified_at,
            "created_at_approx": self.created_at_approx,
            "file_hash": self.file_hash,
            "mime_type": self.mime_type,
            "semantic_category": self.semantic_category,
            "is_text_readable": self.is_text_readable,
            "extracted_text": self.extracted_text[:500],  # Truncate for JSON storage
            "word_count": self.word_count,
            "char_count": self.char_count,
            "is_truncated": self.is_truncated,
            "embedded": self.embedded,
            "extraction_error": self.extraction_error,
        }


# ---------------------------------------------------------------------------
# MIME TYPE DETECTION
# ---------------------------------------------------------------------------

def detect_mime_type(file_path: str) -> str:
    """
    Detect MIME type using:
      1. File header sniffing (first 16 bytes)
      2. Python mimetypes module (extension-based)
      3. Fallback to application/octet-stream

    Windows-compatible — no libmagic dependency.
    """
    # Try header sniff first
    try:
        with open(file_path, "rb") as f:
            header = f.read(16)
        for signature, mime in _SIGNATURES:
            if header[:len(signature)] == signature:
                return mime
    except (OSError, IOError):
        pass

    # Extension-based fallback
    mime, _ = mimetypes.guess_type(file_path)
    return mime or "application/octet-stream"


def get_semantic_category(file_path: str, mime_type: str) -> str:
    """
    Return semantic category string from extension map, with MIME fallback.
    """
    ext = os.path.splitext(file_path)[1].lower()
    if ext in _EXT_CATEGORY:
        return _EXT_CATEGORY[ext]

    # MIME-based fallback
    if mime_type.startswith("image/"):
        return "image"
    if mime_type.startswith("audio/"):
        return "audio"
    if mime_type.startswith("video/"):
        return "video"
    if mime_type in ("application/pdf",):
        return "document"
    if mime_type in ("application/zip", "application/gzip", "application/x-bzip2"):
        return "archive"
    if mime_type.startswith("text/"):
        return "document"

    return "other"


# ---------------------------------------------------------------------------
# CONTENT EXTRACTION
# ---------------------------------------------------------------------------

def _extract_text_file(file_path: str) -> tuple[str, bool]:
    """
    Read text-readable files with size limits.
    Supports plain text + DOCX.
    Returns (text, was_truncated).
    """

    try:
        ext = os.path.splitext(file_path)[1].lower()

        # --------------------------------------------------------------
        # DOCX SUPPORT
        # --------------------------------------------------------------
        if ext == ".docx":
            try:
                from docx import Document

                doc = Document(file_path)

                paragraphs = []

                for para in doc.paragraphs:
                    text = para.text.strip()
                    if text:
                        paragraphs.append(text)

                raw = "\n".join(paragraphs)

            except Exception as e:
                return f"[DOCX extraction error: {e}]", False

        # --------------------------------------------------------------
        # STANDARD TEXT FILES
        # --------------------------------------------------------------
        else:
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                raw = f.read(MAX_CONTENT_BYTES)

        # --------------------------------------------------------------
        # WORD LIMIT
        # --------------------------------------------------------------
        words = raw.split()

        if len(words) > MAX_CONTENT_WORDS:
            raw = " ".join(words[:MAX_CONTENT_WORDS])
            return raw, True

        return raw, False

    except Exception as e:
        return f"[Extraction error: {e}]", False

def _extract_text_via_ocr(file_path: str) -> tuple[str, bool]:
    """
    OCR extraction for images and scanned PDFs.

    Returns:
        (text, truncated)
    """

    try:
        ocr = _get_ocr_engine()

        if not ocr:
            return "", False

        if not ocr.supports_file(file_path):
            return "", False

        result = ocr.extract_text(file_path)

        if not result.success:
            return "", False

        text = result.text.strip()

        if not text:
            return "", False

        words = text.split()

        truncated = False

        if len(words) > MAX_CONTENT_WORDS:
            words = words[:MAX_CONTENT_WORDS]
            truncated = True

        text = " ".join(words)

        return text, truncated

    except Exception as e:
        print(f"[Metadata] OCR extraction failed: {e}")
        return "", False
    
def _extract_pdf_text(file_path: str) -> tuple[str, bool]:
    """
    Extract text from PDF without pdfminer/PyPDF dependency at module level.
    Uses pypdf if available, falls back to raw byte scanning for ASCII text.
    """
    # Try pypdf (optional dependency)
    try:
        from pypdf import PdfReader
        reader = PdfReader(file_path)
        pages = []
        word_count = 0
        for page in reader.pages:
            if word_count >= MAX_CONTENT_WORDS:
                return "\n".join(pages), True
            text = page.extract_text() or ""
            pages.append(text)
            word_count += len(text.split())
        combined = "\n".join(pages)
        words = combined.split()
        if len(words) > MAX_CONTENT_WORDS:
            return " ".join(words[:MAX_CONTENT_WORDS]), True
        return combined, False
    except ImportError:
        pass
    except Exception:
        pass

    # Fallback: scan for ASCII text patterns in PDF binary
    try:
        with open(file_path, "rb") as f:
            data = f.read(MAX_CONTENT_BYTES)
        # Extract printable ASCII runs ≥ 4 chars
        matches = re.findall(rb"[\x20-\x7E]{4,}", data)
        text = " ".join(m.decode("ascii", errors="ignore") for m in matches[:500])
        return text[:8000], len(text) > 8000
    except Exception as e:
        return f"[PDF extraction unavailable: {e}]", False


def _extract_notebook_text(file_path: str) -> tuple[str, bool]:
    """Extract source cells from Jupyter notebook JSON."""
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            nb = json.load(f)
        cells = nb.get("cells", [])
        parts = []
        for cell in cells:
            source = cell.get("source", [])
            if isinstance(source, list):
                source = "".join(source)
            parts.append(source)
        combined = "\n\n".join(parts)
        words = combined.split()
        if len(words) > MAX_CONTENT_WORDS:
            return " ".join(words[:MAX_CONTENT_WORDS]), True
        return combined, False
    except Exception as e:
        return f"[Notebook extraction error: {e}]", False


def extract_content(file_path: str, mime_type: str, semantic_category: str) -> tuple[str, bool]:
    """
    Route to appropriate content extractor.
    Returns (extracted_text, was_truncated).
    Always returns a string — never raises.
    """
    ext = os.path.splitext(file_path)[1].lower()

    try:
        # Jupyter notebooks (JSON-structured)
        if ext == ".ipynb":
            return _extract_notebook_text(file_path)

        # PDF
        if mime_type == "application/pdf" or ext == ".pdf":
            return _extract_pdf_text(file_path)
        # DOCX files
        if ext == ".docx":
            return _extract_text_file(file_path)

        # Text-readable files
        if ext in _TEXT_READABLE or mime_type.startswith("text/"):
            return _extract_text_file(file_path)

        # Binary files (images, audio, video, archives, executables)
        return "", False

    except Exception as e:
        return f"[Extraction error: {e}]", False


# ---------------------------------------------------------------------------
# HASH COMPUTATION
# ---------------------------------------------------------------------------

def compute_file_hash(file_path: str, sample_bytes: int = 1_048_576) -> str:
    """
    Compute SHA-256 of first sample_bytes of file for cache keying.
    Fast even on large files. Returns hex string.
    """
    h = hashlib.sha256()
    try:
        with open(file_path, "rb") as f:
            h.update(f.read(sample_bytes))
    except Exception:
        h.update(file_path.encode())
    return h.hexdigest()


# ---------------------------------------------------------------------------
# TIMESTAMP HELPERS
# ---------------------------------------------------------------------------

def _iso(ts: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(ts))


def get_file_times(file_path: str) -> tuple[str, str]:
    """Returns (modified_at_iso, created_at_approx_iso)."""
    try:
        stat = os.stat(file_path)
        modified = _iso(stat.st_mtime)
        # Windows: st_ctime = creation time; Unix: st_ctime = metadata change time
        created = _iso(stat.st_ctime)
        return modified, created
    except Exception:
        now = time.strftime("%Y-%m-%dT%H:%M:%S")
        return now, now


# ---------------------------------------------------------------------------
# MAIN ENTRY POINT
# ---------------------------------------------------------------------------

def extract_metadata(file_path: str) -> FileMetadata:
    """
    Full metadata extraction pipeline for a single file.
    Always returns a FileMetadata object — errors are captured in .extraction_error.
    Called by Analyzer as the first stage of analysis.
    """
    start_ms = int(time.time() * 1000)

    # Normalize path
    file_path = os.path.abspath(file_path)
    file_name = os.path.basename(file_path)
    extension = os.path.splitext(file_name)[1].lower()

    # Existence check
    if not os.path.exists(file_path):
        return FileMetadata(
            file_path=file_path,
            file_name=file_name,
            extension=extension,
            file_size=0,
            modified_at="",
            created_at_approx="",
            file_hash="",
            mime_type="unknown",
            semantic_category="unknown",
            is_text_readable=False,
            extraction_error=f"File not found: {file_path}",
        )

    # Basic stats
    try:
        file_size = os.path.getsize(file_path)
    except Exception:
        file_size = 0

    modified_at, created_at = get_file_times(file_path)
    file_hash = compute_file_hash(file_path)

    # Type detection
    mime_type = detect_mime_type(file_path)
    semantic_category = get_semantic_category(file_path, mime_type)

    # -------------------------------------------------------
    # CONTENT EXTRACTION
    # -------------------------------------------------------

    extraction_error = ""

    extracted_text = ""
    is_truncated = False
    is_text_readable = False

    try:

        # ---------------------------------------------------
        # STANDARD EXTRACTION
        # ---------------------------------------------------

        extracted_text, is_truncated = extract_content(
            file_path,
            mime_type,
            semantic_category
        )

        # ---------------------------------------------------
        # DIRECT OCR FOR IMAGES
        # ---------------------------------------------------

        if semantic_category in {
            "image",
            "photo",
            "scan",
        }:

            print(
                f"[Metadata] Running OCR: "
                f"{os.path.basename(file_path)}"
            )

            ocr_text, ocr_truncated = (
                _extract_text_via_ocr(file_path)
            )

            if ocr_text.strip():

                extracted_text = ocr_text
                is_truncated = ocr_truncated

                print(
                    f"[Metadata] OCR extracted "
                    f"{len(ocr_text)} chars"
                )

        # ---------------------------------------------------
        # FALLBACK OCR
        # ---------------------------------------------------

        if (
            not extracted_text.strip()
            and semantic_category in {
                "document",
                "image",
            }
        ):

            print(
                f"[Metadata] Attempting OCR fallback: "
                f"{os.path.basename(file_path)}"
            )

            ocr_text, ocr_truncated = (
                _extract_text_via_ocr(file_path)
            )

            if ocr_text.strip():

                extracted_text = ocr_text
                is_truncated = ocr_truncated

                print(
                    "[Metadata] OCR fallback succeeded"
                )

        is_text_readable = bool(
            extracted_text.strip()
        )

    except Exception as e:

        extraction_error = str(e)

        extracted_text = ""
        is_truncated = False
        is_text_readable = False

        print(
            f"[Metadata] Extraction failed: {e}"
        )

    # Text statistics
    word_count = len(extracted_text.split()) if extracted_text else 0
    char_count = len(extracted_text)
    line_count = extracted_text.count("\n") if extracted_text else 0

    elapsed_ms = int(time.time() * 1000) - start_ms

    return FileMetadata(
        file_path=file_path,
        file_name=file_name,
        extension=extension,
        file_size=file_size,
        modified_at=modified_at,
        created_at_approx=created_at,
        file_hash=file_hash,
        mime_type=mime_type,
        semantic_category=semantic_category,
        is_text_readable=is_text_readable,
        extracted_text=extracted_text,
        word_count=word_count,
        char_count=char_count,
        line_count=line_count,
        is_truncated=is_truncated,
        embedded={},
        extraction_error=extraction_error,
        extraction_time_ms=elapsed_ms,
    )
# ============================================================================
# Compatibility Wrapper
# Keeps older Nexora integrations working
# ============================================================================

class MetadataExtractor:
    """
    Backward compatibility wrapper.

    Older Analyzer versions expect:
        extractor = MetadataExtractor()
        meta = extractor.extract(path)

    The regenerated metadata.py architecture exposes module-level extraction
    helpers instead of the old class-based API.

    This wrapper restores the expected interface safely.
    """

    def extract(self, file_path: str):
        # Try modern pipeline first
        if "extract_metadata" in globals():
            return extract_metadata(file_path)

        # Fallback to legacy helper names
        if "build_metadata" in globals():
            return build_metadata(file_path)

        if "analyze_file_metadata" in globals():
            return analyze_file_metadata(file_path)

        raise RuntimeError(
            "No compatible metadata extraction function found in metadata.py"
        )