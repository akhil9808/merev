"""
Canonical extraction models.

Every extractor inside Nexora returns the same object.

No extractor should return raw dictionaries.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class ExtractionResult:
    """
    Canonical extraction result.

    Every extractor returns this object.
    """

    # ---------- identity ----------

    path: str

    type: str

    extension: str

    mime_type: str = ""

    # ---------- filesystem ----------

    size: int = 0

    created: float = 0.0

    modified: float = 0.0

    sha256: str = ""

    # ---------- extracted content ----------

    text: str = ""

    title: str = ""

    language: str = ""

    # ---------- structure ----------

    pages: int = 0

    duration: float = 0.0

    width: int = 0

    height: int = 0

    # ---------- processing ----------

    needs_ocr: bool = False

    has_images: bool = False

    has_audio: bool = False

    embedding_ready: bool = False

    # ---------- metadata ----------

    metadata: dict[str, Any] = field(
        default_factory=dict
    )

    # ---------- diagnostics ----------

    warnings: list[str] = field(
        default_factory=list
    )

    errors: list[str] = field(
        default_factory=list
    )