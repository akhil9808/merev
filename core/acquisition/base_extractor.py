"""
Nexora AI OS

Base Extractor

Every extractor inherits from this class.
"""

from __future__ import annotations

from abc import ABC
from abc import abstractmethod


class BaseExtractor(ABC):

    @property
    @abstractmethod
    def supported_extensions(self):

        raise NotImplementedError

    @abstractmethod
    def extract(
        self,
        path: str,
    ) -> dict:

        raise NotImplementedError