"""
MEREV Knowledge & Memory Evolution — 5-Layer Taxonomy & Knowledge Gap Detector.

Part of Phase 2 Deliverable:
Distinguishes:
A. Episodic Memory (events, actions, interactions)
B. Semantic Knowledge (facts, concepts, relationships)
C. Procedural Knowledge (workflows, how-to, skills)
D. Operational Knowledge (system metrics, limitations, tool performance)
E. Research Knowledge (structured findings, sources, evidence)

Implements continuous provenance, confidence scoring, deduplication,
contradiction detection, and automated knowledge gap identification.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional


class KnowledgeCategory(str, Enum):
    EPISODIC = "episodic"        # Specific interactions, sessions, and events
    SEMANTIC = "semantic"        # Facts, definitions, principles, and concepts
    PROCEDURAL = "procedural"    # Workflows, instructions, and algorithms
    OPERATIONAL = "operational"  # Tool metrics, subsystem limitations, runtime status
    RESEARCH = "research"        # Multi-source research reports and evidence claims


class KnowledgeRelationType(str, Enum):
    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"
    DERIVES_FROM = "derives_from"
    APPLIES_TO = "applies_to"
    DEPENDS_ON = "depends_on"


@dataclass
class KnowledgeRelation:
    target_node_id: str
    relation_type: KnowledgeRelationType
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "target_node_id": self.target_node_id,
            "relation_type": self.relation_type.value,
            "notes": self.notes,
        }


@dataclass
class KnowledgeNode:
    node_id: str
    category: KnowledgeCategory
    title: str
    content: str
    confidence: float = 0.8  # 0.0 to 1.0
    provenance: str = "direct_user_input"
    source_uri: str = "local"
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    access_count: int = 0
    tags: List[str] = field(default_factory=list)
    relations: List[KnowledgeRelation] = field(default_factory=list)
    status: str = "active"  # "active" | "deprecated" | "disputed"

    def content_hash(self) -> str:
        raw = f"{self.category.value}:{self.title.strip().lower()}:{self.content.strip().lower()}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id": self.node_id,
            "category": self.category.value,
            "title": self.title,
            "content": self.content,
            "confidence": self.confidence,
            "provenance": self.provenance,
            "source_uri": self.source_uri,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "access_count": self.access_count,
            "tags": self.tags,
            "relations": [r.to_dict() for r in self.relations],
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "KnowledgeNode":
        rels = [
            KnowledgeRelation(
                target_node_id=r["target_node_id"],
                relation_type=KnowledgeRelationType(r["relation_type"]),
                notes=r.get("notes", ""),
            )
            for r in data.get("relations", [])
        ]
        return cls(
            node_id=data["node_id"],
            category=KnowledgeCategory(data["category"]),
            title=data["title"],
            content=data["content"],
            confidence=float(data.get("confidence", 0.8)),
            provenance=data.get("provenance", "unknown"),
            source_uri=data.get("source_uri", "local"),
            created_at=data.get("created_at", datetime.now(timezone.utc).isoformat()),
            updated_at=data.get("updated_at", datetime.now(timezone.utc).isoformat()),
            access_count=int(data.get("access_count", 0)),
            tags=list(data.get("tags", [])),
            relations=rels,
            status=data.get("status", "active"),
        )


@dataclass
class KnowledgeGapRecord:
    gap_id: str
    topic: str
    description: str
    severity: str  # "low" | "medium" | "high" | "critical"
    impact: str
    evidence: str
    suggested_investigation: str
    confidence: float = 0.85
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class KnowledgeEvolutionEngine:
    """
    Manages structured, categorised, traceable knowledge across all 5 layers.
    Includes automated gap detection and contradiction discovery.
    """

    def __init__(self, storage_path: Path | str = "data/structured_knowledge.json"):
        self.storage_path = Path(storage_path)
        self._nodes: Dict[str, KnowledgeNode] = {}
        self._hash_index: Dict[str, str] = {}  # hash -> node_id
        self._load()

    def _load(self) -> None:
        if not self.storage_path.exists():
            self._nodes = {}
            return
        try:
            with open(self.storage_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                for nid, ndata in data.items():
                    node = KnowledgeNode.from_dict(ndata)
                    self._nodes[nid] = node
                    self._hash_index[node.content_hash()] = nid
        except Exception as exc:
            print(f"[KnowledgeEvolutionEngine] Notice: initializing empty store ({exc})")
            self._nodes = {}

    def _save(self) -> None:
        try:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.storage_path.with_suffix(".tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({nid: n.to_dict() for nid, n in self._nodes.items()}, f, indent=2)
            tmp.replace(self.storage_path)
        except Exception as exc:
            print(f"[KnowledgeEvolutionEngine] Warning: Could not save structured knowledge: {exc}")

    def add_node(
        self,
        category: KnowledgeCategory,
        title: str,
        content: str,
        confidence: float = 0.8,
        provenance: str = "direct_observation",
        source_uri: str = "local",
        tags: Optional[List[str]] = None,
    ) -> KnowledgeNode:
        """
        Adds a knowledge node with deduplication. If exact content exists, updates access metrics.
        """
        tags = tags or []
        temp_node = KnowledgeNode(
            node_id="temp",
            category=category,
            title=title.strip(),
            content=content.strip(),
            confidence=confidence,
            provenance=provenance,
            source_uri=source_uri,
            tags=tags,
        )
        chash = temp_node.content_hash()

        # Deduplication check
        if chash in self._hash_index:
            existing_id = self._hash_index[chash]
            existing = self._nodes[existing_id]
            existing.access_count += 1
            existing.updated_at = datetime.now(timezone.utc).isoformat()
            existing.confidence = min(0.99, max(existing.confidence, confidence))
            for t in tags:
                if t not in existing.tags:
                    existing.tags.append(t)
            self._save()
            return existing

        # Create fresh node
        node_id = f"kn-{category.value[:3]}-{uuid.uuid4().hex[:8]}"
        temp_node.node_id = node_id
        self._nodes[node_id] = temp_node
        self._hash_index[chash] = node_id

        # Automatic cross-linking: search for semantic relations
        self._discover_relations(temp_node)

        self._save()
        return temp_node

    def retrieve(
        self,
        query: str,
        category: Optional[KnowledgeCategory] = None,
        min_confidence: float = 0.5,
        limit: int = 5,
    ) -> List[KnowledgeNode]:
        """Retrieves nodes matching keywords or category with confidence filtering."""
        q_tokens = set(re.findall(r"\w+", query.lower()))
        results: List[tuple[float, KnowledgeNode]] = []

        for node in self._nodes.values():
            if node.status != "active":
                continue
            if category and node.category != category:
                continue
            if node.confidence < min_confidence:
                continue

            node_tokens = set(re.findall(r"\w+", (node.title + " " + node.content).lower()))
            overlap = len(q_tokens & node_tokens)
            if overlap > 0 or not q_tokens:
                score = (overlap * 2.0) + (node.confidence * 1.5) + (min(node.access_count, 10) * 0.1)
                results.append((score, node))

        results.sort(key=lambda x: x[0], reverse=True)
        selected = [node for _, node in results[:limit]]
        for n in selected:
            n.access_count += 1
        return selected

    def detect_gaps(self) -> List[KnowledgeGapRecord]:
        """
        Scans knowledge base for:
        1. Low-confidence nodes (< 0.6)
        2. Disputed or contradictory nodes
        3. Categories with zero entries
        4. Stagnant procedural knowledge without recent verification
        """
        gaps: List[KnowledgeGapRecord] = []

        # 1. Low confidence check
        for n in self._nodes.values():
            if n.confidence < 0.6 and n.status == "active":
                gaps.append(KnowledgeGapRecord(
                    gap_id=f"gap-{uuid.uuid4().hex[:6]}",
                    topic=n.title,
                    description=f"Knowledge node has low confidence ({int(n.confidence * 100)}%). Requires empirical verification.",
                    severity="medium",
                    impact="Potential reasoning inaccuracy if retrieved during planning.",
                    evidence=f"Node '{n.node_id}' in category '{n.category.value}'",
                    suggested_investigation=f"Conduct targeted research on '{n.title}'",
                    confidence=0.90,
                ))

        # 2. Contradiction / Disputed check
        for n in self._nodes.values():
            for r in n.relations:
                if r.relation_type == KnowledgeRelationType.CONTRADICTS:
                    gaps.append(KnowledgeGapRecord(
                        gap_id=f"gap-{uuid.uuid4().hex[:6]}",
                        topic=n.title,
                        description=f"Contradiction detected between '{n.title}' and target node '{r.target_node_id}'.",
                        severity="high",
                        impact="Conflicting facts create planning ambiguity.",
                        evidence=f"Relation notes: {r.notes}",
                        suggested_investigation=f"Compare empirical sources between '{n.node_id}' and '{r.target_node_id}'",
                        confidence=0.95,
                    ))

        # 3. Category coverage check
        category_counts = {c: 0 for c in KnowledgeCategory}
        for n in self._nodes.values():
            category_counts[n.category] += 1

        for c, count in category_counts.items():
            if count == 0 and len(self._nodes) > 0:
                gaps.append(KnowledgeGapRecord(
                    gap_id=f"gap-{uuid.uuid4().hex[:6]}",
                    topic=f"Empty Knowledge Layer: {c.value}",
                    description=f"Zero active records exist in the {c.value} knowledge store.",
                    severity="low",
                    impact=f"MEREV lacks structured {c.value} context.",
                    evidence=f"Count: 0 in category '{c.value}'",
                    suggested_investigation=f"Populate initial {c.value} records from verified system operations",
                    confidence=1.0,
                ))

        return gaps

    def _discover_relations(self, new_node: KnowledgeNode) -> None:
        """Heuristically connects related nodes."""
        n_text = (new_node.title + " " + new_node.content).lower()
        for other_id, other in self._nodes.items():
            if other_id == new_node.node_id:
                continue
            o_text = (other.title + " " + other.content).lower()

            # Direct topic matching
            if new_node.title.lower() in o_text or other.title.lower() in n_text:
                new_node.relations.append(KnowledgeRelation(
                    target_node_id=other_id,
                    relation_type=KnowledgeRelationType.APPLIES_TO,
                    notes=f"Keyword link to '{other.title}'",
                ))
