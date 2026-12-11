"""
Extractor Registry

Owns every extractor available inside Nexora.
"""

from __future__ import annotations


class ExtractorRegistry:

    def __init__(self):

        self._registry = {}

    def register(
        self,
        extractor,
    ):

        for extension in extractor.supported_extensions:

            self._registry[
                extension.lower()
            ] = extractor

    def get(
        self,
        extension,
    ):

        return self._registry.get(
            extension.lower()
        )

    def extensions(self):

        return sorted(
            self._registry.keys()
        )