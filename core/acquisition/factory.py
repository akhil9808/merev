"""
Extractor Factory

Creates the canonical extractor registry.
"""

from __future__ import annotations

from core.acquisition.registry import (
    ExtractorRegistry,
)

from core.acquisition.extractors.document import (
    DocumentExtractor,
)


class ExtractorFactory:

    @staticmethod
    def create():

        registry = ExtractorRegistry()

        registry.register(
            DocumentExtractor()
        )

        return registry