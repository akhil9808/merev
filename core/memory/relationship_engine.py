"""
Nexora AI OS — Memory / RelationshipEngine
============================================
Builds and persists semantic edges between MemoryRecords.

Phase 1 scope (implemented here)
---------------------------------
  - Similar content detection       (embedding cosine similarity)
  - Temporal cluster detection      (files from the same date window)
  - Shared entity detection         (same person / location / organisation)
  - Project context grouping        (matching project_context field)

Phase 2 hooks (architecture scaffolded, not yet populated)
----------------------------------------------------------
  - Trip grouping                   (travel + location + date clustering)
  - Cross-file entity linking       (NER disambiguation)
  - Hierarchical project trees      (parent / child documents)

All relationships are stored in the SQLite `relationships` table owned by
MemoryIndexer.  The engine reads MemoryRecords from SQLite — it never reads
ChromaDB directly (that is SemanticSearch's responsibility).

Design rules
------------
* Pure computation — no I/O except reading/writing to SQLite.
* Deterministic: given the same records, the same edges are always produced.
* Additive: building relationships never deletes existing records.
* Relationships are directional but symmetric: if A→B is created, B→A is too.
"""

from __future__ import annotations

import sqlite3
import time
from typing import Optional

from core.memory.memory_models import (
    MemoryRecord,
    Relationship,
    RelationshipType,
)
from core.memory.semantic_search import SemanticSearch
from core.knowledge.entity_extractor import (
    EntityExtractor
)

from core.knowledge.concept_mapper import (
    ConceptMapper
)
from config import get_config


# ---------------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------------

# Minimum embedding similarity to create a SIMILAR_CONTENT edge
SIMILARITY_THRESHOLD = get_config().memory.relationship_similarity_threshold

# Temporal window for TEMPORAL_CLUSTER (days)
TEMPORAL_WINDOW_DAYS = get_config().memory.relationship_temporal_window_days

# Minimum entity overlap to create a SAME_ENTITY edge (shared items / total)
ENTITY_OVERLAP_THRESHOLD = get_config().memory.relationship_entity_overlap_threshold


# ---------------------------------------------------------------------------
# RELATIONSHIP ENGINE
# ---------------------------------------------------------------------------

class RelationshipEngine:
    """
    Discovers and stores semantic relationships between indexed files.

    Usage
    -----
        engine = RelationshipEngine(db_conn=indexer._conn, search=search)

        # After indexing a new file:
        engine.build_relationships_for(record)

        # Retrieve all edges for a file:
        edges = engine.get_relationships(record.record_id)
    """

    def __init__(
        self,
        db_conn: sqlite3.Connection,
        search:  Optional[SemanticSearch] = None,
    ):
        self._conn   = db_conn
        self._search = search
        self._extractor = EntityExtractor()
        self._mapper = ConceptMapper()
        self._init_schema()

    # ------------------------------------------------------------------
    # SCHEMA
    # ------------------------------------------------------------------

    def _init_schema(self):
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS relationships (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id           TEXT NOT NULL,
                target_id           TEXT NOT NULL,
                relationship_type   TEXT NOT NULL,
                strength            REAL DEFAULT 0.0,
                metadata            TEXT DEFAULT '{}',
                created_at          REAL NOT NULL,
                UNIQUE(source_id, target_id, relationship_type)
            )
        """)
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_rel_source ON relationships(source_id)"
        )
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_rel_target ON relationships(target_id)"
        )
        self._conn.commit()

    # ------------------------------------------------------------------
    # PUBLIC API
    # ------------------------------------------------------------------

    def build_relationships_for(self, record: MemoryRecord):
        """
        Discover and persist all relationship types for a given record.
        Called by MemoryPipeline after a file is successfully indexed.
        """
        print(f"[RelationshipEngine] Building edges for: {record.file_name}")

        self._detect_similar_content(record)
        self._detect_project_group(record)
        self._detect_shared_entities(record)
        self._detect_shared_concepts(record)
        self._detect_temporal_cluster(record)

    def get_relationships(
        self,
        record_id:         str,
        relationship_type: Optional[RelationshipType] = None,
        min_strength:      float = 0.0,
    ) -> list[Relationship]:
        """
        Return all edges where record_id is source or target.
        Optionally filtered by type and minimum strength.
        """
        conditions = ["(source_id = ? OR target_id = ?)"]
        params: list = [record_id, record_id]

        if relationship_type:
            conditions.append("relationship_type = ?")
            params.append(relationship_type.value)

        if min_strength > 0.0:
            conditions.append("strength >= ?")
            params.append(min_strength)

        where = " AND ".join(conditions)
        rows = self._conn.execute(
            f"SELECT * FROM relationships WHERE {where} ORDER BY strength DESC",
            params,
        ).fetchall()

        return [_row_to_relationship(dict(row)) for row in rows]

    # ---------------------------------------------------------
    # COMPATIBILITY WRAPPER
    # ---------------------------------------------------------

    def build_relationships(
        self,
        analysis_result,
    ):

        if isinstance(
            analysis_result,
            str
        ):
            return

        record = getattr(
            analysis_result,
            "record",
            analysis_result
        )

        if not hasattr(
            record,
            "file_name"
        ):
            return

        return self.build_relationships_for(
            record
        )

    def get_related_record_ids(
        self,
        record_id:    str,
        rel_type:     Optional[RelationshipType] = None,
        min_strength: float = 0.0,
        limit:        int = 20,
    ) -> list[str]:
        """
        Return record_ids of files related to the given record.
        Flattens direction: returns the OTHER end of each edge.
        """
        edges = self.get_relationships(record_id, rel_type, min_strength)
        related = set()
        for edge in edges:
            if edge.source_id == record_id:
                related.add(edge.target_id)
            else:
                related.add(edge.source_id)
        return list(related)[:limit]

    def delete_relationships_for(self, record_id: str):
        """Remove all edges involving this record (called on file deletion)."""
        self._conn.execute(
            "DELETE FROM relationships WHERE source_id = ? OR target_id = ?",
            (record_id, record_id)
        )
        self._conn.commit()

    # ------------------------------------------------------------------
    # SIMILAR CONTENT
    # ------------------------------------------------------------------

    def _detect_similar_content(self, record: MemoryRecord):
        """Create SIMILAR_CONTENT edges using SemanticSearch.find_similar()."""
        if self._search is None:
            return

        try:
            similar = self._search.find_similar(
                record.record_id,
                top_k=5,
                min_similarity=SIMILARITY_THRESHOLD,
            )
            for sr in similar:
                self._upsert_relationship(Relationship(
                    source_id=record.record_id,
                    target_id=sr.record.record_id,
                    relationship_type=RelationshipType.SIMILAR_CONTENT,
                    strength=sr.similarity,
                    metadata={"similarity": sr.similarity},
                ))
        except Exception as e:
            print(f"[RelationshipEngine] similar_content error: {e}")

    # ------------------------------------------------------------------
    # PROJECT GROUPING
    # ------------------------------------------------------------------

    def _detect_project_group(self, record: MemoryRecord):
        """Link files sharing the same project_context field."""
        if not record.project_context:
            return

        rows = self._conn.execute(
            """
            SELECT record_id FROM memory_records
            WHERE project_context = ?
              AND record_id != ?
              AND status = 'indexed'
            LIMIT 50
            """,
            (record.project_context, record.record_id)
        ).fetchall()

        for row in rows:
            self._upsert_relationship(Relationship(
                source_id=record.record_id,
                target_id=row["record_id"],
                relationship_type=RelationshipType.SAME_PROJECT,
                strength=1.0,
                metadata={"project": record.project_context},
            ))

    # ------------------------------------------------------------------
    # SHARED ENTITIES
    # ------------------------------------------------------------------

    def _detect_shared_entities(self, record: MemoryRecord):
        """
        Create SAME_ENTITY edges when two files share people, locations,
        or organisations above the overlap threshold.
        """
        all_entities = (
            set(record.people)
            | set(record.locations)
            | set(record.organizations)
        )
        if not all_entities:
            return

        # Fetch all indexed records in same category for efficiency
        rows = self._conn.execute(
            """
            SELECT record_id, people, locations, organizations
            FROM memory_records
            WHERE record_id != ?
              AND status = 'indexed'
            LIMIT 500
            """,
            (record.record_id,)
        ).fetchall()

        import json

        for row in rows:
            other_entities = set()
            for field in ("people", "locations", "organizations"):
                try:
                    val = row[field]
                    if isinstance(val, str):
                        other_entities.update(json.loads(val))
                    elif isinstance(val, list):
                        other_entities.update(val)
                except Exception:
                    pass

            intersection = all_entities & other_entities
            union        = all_entities | other_entities

            if not union:
                continue

            overlap = len(intersection) / len(union)

            if overlap >= ENTITY_OVERLAP_THRESHOLD:
                self._upsert_relationship(Relationship(
                    source_id=record.record_id,
                    target_id=row["record_id"],
                    relationship_type=RelationshipType.SAME_ENTITY,
                    strength=overlap,
                    metadata={"shared_entities": list(intersection)[:10]},
                ))

    # ------------------------------------------------------------------
    # TEMPORAL CLUSTER
    # ------------------------------------------------------------------

    def _detect_temporal_cluster(self, record: MemoryRecord):
        """
        Link files with similar modification times (within TEMPORAL_WINDOW_DAYS).
        Useful for grouping burst-uploads from the same event.
        """
        if not record.modified_at:
            return

        window_sec = TEMPORAL_WINDOW_DAYS * 86400
        lower = record.modified_at - window_sec
        upper = record.modified_at + window_sec

        rows = self._conn.execute(
            """
            SELECT record_id, modified_at FROM memory_records
            WHERE record_id != ?
              AND modified_at BETWEEN ? AND ?
              AND status = 'indexed'
            LIMIT 50
            """,
            (record.record_id, lower, upper)
        ).fetchall()

        for row in rows:
            diff_days = abs(record.modified_at - row["modified_at"]) / 86400
            # Strength decays linearly with time difference
            strength = max(0.0, 1.0 - (diff_days / TEMPORAL_WINDOW_DAYS))
            if strength < 0.3:
                continue

            self._upsert_relationship(Relationship(
                source_id=record.record_id,
                target_id=row["record_id"],
                relationship_type=RelationshipType.TEMPORAL_CLUSTER,
                strength=strength,
                metadata={"diff_days": round(diff_days, 2)},
            ))

    # ------------------------------------------------------------------
    # SHARED CONCEPTS
    # ------------------------------------------------------------------

    def _detect_shared_concepts(
        self,
        record: MemoryRecord,
    ):
        """
        Create SHARED_CONCEPT edges using semantic concept overlap.

        This is the beginning of cognitive memory graphing:
        memories become linked by meaning, not only similarity.
        """

        source_text = " ".join([
            record.title or "",
            record.summary or "",
            " ".join(record.keywords or []),
            " ".join(record.tags or []),
        ])

        extracted = self._extractor.extract(
            source_text
        )

        source_concepts = set(
            self._mapper.expand_concepts(
                self._mapper.normalize_list(
                    extracted.get(
                        "concepts",
                        []
                    )
                )
            )
        )

        if not source_concepts:
            return

        rows = self._conn.execute(
            """
            SELECT
                record_id,
                title,
                summary,
                keywords,
                tags
            FROM memory_records
            WHERE record_id != ?
              AND status = 'indexed'
            LIMIT 500
            """,
            (record.record_id,)
        ).fetchall()

        import json

        for row in rows:

            text_parts = [
                row["title"] or "",
                row["summary"] or "",
            ]

            try:
                keywords = json.loads(
                    row["keywords"]
                )

                if isinstance(
                    keywords,
                    list
                ):
                    text_parts.extend(
                        keywords
                    )

            except Exception:
                pass

            try:
                tags = json.loads(
                    row["tags"]
                )

                if isinstance(
                    tags,
                    list
                ):
                    text_parts.extend(
                        tags
                    )

            except Exception:
                pass

            combined = " ".join(
                text_parts
            )

            extracted_other = (
                self._extractor.extract(
                    combined
                )
            )

            other_concepts = set(
                self._mapper.expand_concepts(
                    self._mapper.normalize_list(
                        extracted_other.get(
                            "concepts",
                            []
                        )
                    )
                )
            )

            if not other_concepts:
                continue

            shared = (
                source_concepts
                & other_concepts
            )

            if not shared:
                continue

            union = (
                source_concepts
                | other_concepts
            )

            strength = (
                len(shared)
                / max(len(union), 1)
            )

            if strength < 0.15:
                continue

            self._upsert_relationship(
                Relationship(
                    source_id=record.record_id,
                    target_id=row["record_id"],
                    relationship_type=RelationshipType.SHARED_CONCEPT,
                    strength=float(
                        round(strength, 4)
                    ),
                    metadata={
                        "shared_concepts":
                            sorted(
                                list(shared)
                            )[:20]
                    },
                )
            )

    # ------------------------------------------------------------------
    # PHASE 2 HOOKS (scaffolded)
    # ------------------------------------------------------------------

    def detect_trip_group(self, records: list[MemoryRecord]):
        """
        [Phase 2] Group travel documents into trips using location + date clustering.

        Architecture:
            1. Filter records where category == "travel"
            2. Extract location strings and date_relevant
            3. DBSCAN cluster on (location_embedding, timestamp)
            4. Create SAME_TRIP edges within each cluster
        """
        # TODO: Phase 2 implementation
        pass

    def link_entities_cross_file(self, records: list[MemoryRecord]):
        """
        [Phase 2] Disambiguate and link named entities across files
        using fuzzy string matching and embedding similarity.

        Architecture:
            1. Build entity index from all records
            2. Fuzzy-match entity strings (e.g. "Dr Sharma" == "Dr. Sharma")
            3. Create SAME_ENTITY edges for disambiguated matches
        """
        # TODO: Phase 2 implementation
        pass

    # ------------------------------------------------------------------
    # PERSISTENCE HELPER
    # ------------------------------------------------------------------

    def _upsert_relationship(self, rel: Relationship):
        """
        Write a relationship edge to SQLite.
        ON CONFLICT UPDATE strength (keep stronger match if re-detected).
        Also writes the reverse edge for symmetric retrieval.
        """
        import json
        now = time.time()
        meta_str = json.dumps(rel.metadata)

        def _write(src: str, tgt: str):
            self._conn.execute(
                """
                INSERT INTO relationships
                    (source_id, target_id, relationship_type, strength, metadata, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_id, target_id, relationship_type)
                DO UPDATE SET
                    strength   = MAX(strength, excluded.strength),
                    metadata   = excluded.metadata
                """,
                (src, tgt, rel.relationship_type.value,
                 rel.strength, meta_str, now)
            )

        _write(rel.source_id, rel.target_id)
        _write(rel.target_id, rel.source_id)  # symmetric
        self._conn.commit()


# ---------------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------------

def _row_to_relationship(row: dict) -> Relationship:
    import json
    metadata = {}
    try:
        metadata = json.loads(row.get("metadata", "{}"))
    except Exception:
        pass

    return Relationship(
        source_id=row["source_id"],
        target_id=row["target_id"],
        relationship_type=RelationshipType(row["relationship_type"]),
        strength=float(row.get("strength", 0.0)),
        metadata=metadata,
        created_at=float(row.get("created_at", 0.0)),
    )
