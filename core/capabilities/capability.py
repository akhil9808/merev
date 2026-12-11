from __future__ import annotations

from dataclasses import dataclass, field
from typing import FrozenSet


@dataclass(frozen=True, slots=True)
class Capability:
    """
    Canonical definition of a worker capability.

    Examples
    --------
    retrieval
    embedding
    python
    planning
    browser
    """

    id: str
    name: str
    description: str = ""

    aliases: FrozenSet[str] = field(default_factory=frozenset)

    parents: FrozenSet[str] = field(default_factory=frozenset)

    children: FrozenSet[str] = field(default_factory=frozenset)

    version: str = "1.0"

    def matches(self, value: str) -> bool:
        value = value.lower().strip()

        return (
            value == self.id.lower()
            or value == self.name.lower()
            or value in {a.lower() for a in self.aliases}
        )

    def to_dict(self):

        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "aliases": sorted(self.aliases),
            "parents": sorted(self.parents),
            "children": sorted(self.children),
            "version": self.version,
        }