import copy

"""
Nexora AI OS Ã¢â‚¬â€ Unified MemoryHub

Combines:
- Knowledge memory
- Personal memory
- Vector memory

Future ready for:
- voice memory
- image memory
- behavioral learning
"""
from config import get_data_dir

# =========================================================
# CANONICAL MEMORY HUB
# =========================================================

__all__ = [
    "MemoryHub",
]

__version__ = "2.0.0"

MEMORY_HUB_OWNER = "MemoryHub"

MEMORY_HUB_PUBLIC_API = (
    "add_knowledge",
    "recall",
    "recall_records",
    "summarize",
    "store",
    "retrieve",
    "get_personal",
    "set_personal",
    "auto_extract",
    "get_personal_context",
    "store_voice",
    "store_image",
    "record_behavior",
    "store_history",
    "get",
    "set",
)

import json
import os
import time
from typing import Any

from core.memory.stores import (
    KnowledgeStore,
    PersonalStore,
    VectorStore,
)


# =========================================================
# PATHS
# =========================================================
_BASE = str(get_data_dir())

_KNOWLEDGE_PATH = os.path.join(_BASE, "knowledge.json")
_PERSONAL_PATH = os.path.join(_BASE, "memory.json")


def _ensure_dir(path: str):
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)


# =========================================================
# MEMORY HUB
# =========================================================
class MemoryHub:


    def _load_pending_learning(self):
        if not os.path.exists(
            self.pending_learning_path
        ):
            return []

        try:
            with open(
                self.pending_learning_path,
                "r",
                encoding="utf-8"
            ) as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except Exception:
            return []


    def _save_pending_learning(self):
        import json
        import os
        import tempfile
        from filelock import FileLock

        path = self.pending_learning_path
        lock_path = f"{path}.lock"

        lock = FileLock(lock_path)

        try:
            with lock:
                temp_fd, temp_path = tempfile.mkstemp(
                    dir=os.path.dirname(path),
                    suffix=".tmp"
                )

                try:
                    with os.fdopen(temp_fd, "w", encoding="utf-8") as f:
                        json.dump(
                            self.pending_learning,
                            f,
                            indent=2
                        )

                    os.replace(temp_path, path)

                finally:
                    if os.path.exists(temp_path):
                        os.remove(temp_path)

        except Exception as e:
            print(
                f"[MemoryHub] Critical save failure: {e}"
            )
            raise

    def stage_learning(
        self,
        item: dict,
    ) -> bool:
        """
        Canonical pending-learning staging boundary.

        Exact merge identity:
            normalized claim + non-empty content fingerprint

        Source locator is deliberately excluded from identity.

        Only existing pending_review records are mergeable.

        Rejected / approved / other states are never reused.

        Missing fingerprints never merge.

        Successful staging always remains pending_review.

        Save failure restores the exact pre-call state.
        """

        if not isinstance(
            item,
            dict,
        ):
            raise TypeError(
                "Learning item must be a dict."
            )

        # Never mutate caller-owned data.
        incoming = copy.deepcopy(
            item
        )

        incoming[
            "status"
        ] = "pending_review"

        # ---------------------------------------------------------
        # Local identity helpers intentionally live inside the
        # canonical method so this candidate has no hidden helper
        # dependency outside MemoryHub.
        # ---------------------------------------------------------

        def _normalize_claim(
            value,
        ):
            import re

            text = str(
                value or ""
            ).casefold()

            text = re.sub(
                r"[^\w\s]",
                " ",
                text,
            )

            return " ".join(
                text.split()
            )

        def _exact_identity_key(
            record,
        ):
            claim = _normalize_claim(
                record.get(
                    "claim"
                )
                or record.get(
                    "lesson"
                )
                or ""
            )

            fingerprint = str(
                record.get(
                    "content_fingerprint",
                    "",
                )
                or ""
            ).strip()

            if (
                not claim
                or not fingerprint
            ):
                return None

            return (
                claim,
                fingerprint,
            )

        snapshot = copy.deepcopy(
            self.pending_learning
        )

        try:

            incoming_key = (
                _exact_identity_key(
                    incoming
                )
            )

            # -----------------------------------------------------
            # EXISTING PENDING RECORD MERGE
            # -----------------------------------------------------

            if incoming_key is not None:

                for existing in (
                    self.pending_learning
                ):

                    if not isinstance(
                        existing,
                        dict,
                    ):
                        continue

                    if (
                        existing.get(
                            "status"
                        )
                        != "pending_review"
                    ):
                        continue

                    existing_key = (
                        _exact_identity_key(
                            existing
                        )
                    )

                    if (
                        existing_key is None
                        or existing_key
                        != incoming_key
                    ):
                        continue

                    # ------------------------------------------------
                    # Preserve primary identity.
                    # ------------------------------------------------

                    primary_candidate_id = (
                        existing.get(
                            "candidate_id"
                        )
                    )

                    # ------------------------------------------------
                    # Evidence ID union.
                    # ------------------------------------------------

                    existing_evidence_ids = list(
                        existing.get(
                            "evidence_ids",
                            [],
                        )
                        or []
                    )

                    incoming_evidence_ids = list(
                        incoming.get(
                            "evidence_ids",
                            [],
                        )
                        or []
                    )

                    merged_evidence_ids = []

                    for evidence_id in (
                        existing_evidence_ids
                        + incoming_evidence_ids
                    ):
                        if (
                            evidence_id
                            not in merged_evidence_ids
                        ):
                            merged_evidence_ids.append(
                                evidence_id
                            )

                    existing[
                        "evidence_ids"
                    ] = merged_evidence_ids

                    # ------------------------------------------------
                    # Evidence object union.
                    # ------------------------------------------------

                    existing_evidence = list(
                        existing.get(
                            "evidence",
                            [],
                        )
                        or []
                    )

                    incoming_evidence = list(
                        incoming.get(
                            "evidence",
                            [],
                        )
                        or []
                    )

                    seen_evidence = set()

                    for evidence in (
                        existing_evidence
                    ):
                        if isinstance(
                            evidence,
                            dict,
                        ):
                            value = evidence.get(
                                "evidence_id"
                            )
                        else:
                            value = evidence

                        if value is not None:
                            seen_evidence.add(
                                str(value)
                            )

                    for evidence in (
                        incoming_evidence
                    ):
                        if isinstance(
                            evidence,
                            dict,
                        ):
                            value = evidence.get(
                                "evidence_id"
                            )
                        else:
                            value = evidence

                        key = (
                            str(value)
                            if value is not None
                            else repr(evidence)
                        )

                        if key not in seen_evidence:
                            existing_evidence.append(
                                copy.deepcopy(
                                    evidence
                                )
                            )

                            seen_evidence.add(
                                key
                            )

                    existing[
                        "evidence"
                    ] = existing_evidence

                    # ------------------------------------------------
                    # Source provenance union.
                    # ------------------------------------------------

                    source_locators = []

                    for record in (
                        existing,
                        incoming,
                    ):
                        for field in (
                            "source_locator",
                            "source_url",
                        ):
                            value = record.get(
                                field
                            )

                            if (
                                value
                                and str(value)
                                not in source_locators
                            ):
                                source_locators.append(
                                    str(value)
                                )

                        provenance = record.get(
                            "provenance",
                            {},
                        )

                        if isinstance(
                            provenance,
                            dict,
                        ):
                            value = provenance.get(
                                "source_locator"
                            )

                            if (
                                value
                                and str(value)
                                not in source_locators
                            ):
                                source_locators.append(
                                    str(value)
                                )

                            values = provenance.get(
                                "source_locators",
                                [],
                            )

                            if isinstance(
                                values,
                                (list, tuple),
                            ):
                                for locator in values:
                                    if (
                                        locator
                                        and str(locator)
                                        not in source_locators
                                    ):
                                        source_locators.append(
                                            str(locator)
                                        )

                    if (
                        primary_candidate_id
                        is not None
                    ):
                        existing[
                            "candidate_id"
                        ] = primary_candidate_id

                    if source_locators:
                        existing[
                            "source_locators"
                        ] = source_locators

                    provenance = copy.deepcopy(
                        existing.get(
                            "provenance",
                            {},
                        )
                    )

                    if not isinstance(
                        provenance,
                        dict,
                    ):
                        provenance = {}

                    provenance[
                        "candidate_id"
                    ] = existing.get(
                        "candidate_id"
                    )

                    provenance[
                        "evidence_ids"
                    ] = list(
                        merged_evidence_ids
                    )

                    if source_locators:
                        provenance[
                            "source_locators"
                        ] = list(
                            source_locators
                        )

                    existing[
                        "provenance"
                    ] = provenance

                    # ------------------------------------------------
                    # Governance invariant.
                    # ------------------------------------------------

                    existing[
                        "status"
                    ] = "pending_review"

                    self._save_pending_learning()

                    return True

            # -----------------------------------------------------
            # BRAND-NEW PENDING RECORD
            # -----------------------------------------------------

            self.pending_learning.append(
                incoming
            )

            self.pending_learning[
                -1
            ][
                "status"
            ] = "pending_review"

            self._save_pending_learning()

            return True

        except Exception as exc:

            self.pending_learning = (
                snapshot
            )

            print(
                "[MemoryHub] stage_learning rollback:",
                exc,
            )

            return False
    def approve_learning(
        self,
        min_confidence=70,
    ):
        approved = []
        remaining = []

        for item in self.pending_learning:

            try:
                confidence_score = float(
                    item.get("confidence_score", 0)
                )
            except (TypeError, ValueError):
                confidence_score = 0

            if confidence_score < min_confidence:
                item["status"] = "rejected"
                remaining.append(item)
                continue

            stored = self._promote_knowledge(
                item
            )

            if stored:
                item["status"] = "approved"
                approved.append(item)
            else:
                item["status"] = "rejected"
                remaining.append(item)

        self.pending_learning = remaining
        self._save_pending_learning()

        # Approval mutates the same dictionary object that was
        # inserted into KnowledgeStore by _promote_knowledge().
        # KnowledgeStore.add() persists before this status mutation,
        # so persist the final approved/rejected state after the
        # complete approval pass.
        self._knowledge._save()

        print(
            f"[MemoryHub] Approved {len(approved)} learnings"
        )

        return approved

    def approve_learning_candidates(
        self,
        candidate_ids,
        min_confidence=70,
    ):
        """
        Promote only explicitly selected, evaluator-accepted candidates.

        This is the targeted counterpart to approve_learning(). It is
        intentionally scoped to candidate IDs produced by one learning
        pipeline execution so automatic completion cannot approve unrelated
        pending learning.

        Governance remains unchanged:
        - candidate must be pending_review;
        - evaluator decision must be explicitly accepted;
        - confidence must meet min_confidence;
        - persistence still flows through _promote_knowledge();
        - KnowledgeStore.add() remains the final storage gate.

        Candidates that are missing, already resolved, needs_review, below
        the confidence threshold, or rejected by KnowledgeStore remain in
        pending_learning unchanged.
        """
        if candidate_ids is None:
            return []

        if isinstance(candidate_ids, str):
            candidate_ids = [candidate_ids]

        try:
            requested_ids = {
                str(candidate_id).strip()
                for candidate_id in candidate_ids
                if str(candidate_id).strip()
            }
        except TypeError:
            return []

        if not requested_ids:
            return []

        try:
            threshold = float(min_confidence)
        except (TypeError, ValueError):
            threshold = 70.0

        approved = []
        remaining = []
        changed = False

        for item in self.pending_learning:
            candidate_id = str(
                item.get("candidate_id") or ""
            ).strip()

            # This record does not belong to the targeted approval set.
            if candidate_id not in requested_ids:
                remaining.append(item)
                continue

            # Only pending-review records can cross this boundary.
            if item.get("status") != "pending_review":
                remaining.append(item)
                continue

            # Automatic promotion requires explicit evaluator acceptance.
            if item.get("evaluation_decision") != "accepted":
                remaining.append(item)
                continue

            try:
                confidence_score = float(
                    item.get("confidence_score", 0)
                )
            except (TypeError, ValueError):
                confidence_score = 0.0

            if confidence_score < threshold:
                remaining.append(item)
                continue

            stored = self._promote_knowledge(item)

            if stored:
                item["status"] = "approved"
                approved.append(item)
                changed = True
            else:
                remaining.append(item)

        if changed:
            self.pending_learning = remaining
            self._save_pending_learning()
            self._knowledge._save()

        return approved

    _instance = None
    _initialized = False

    def __new__(cls, *args, **kwargs):
        """
        Return the canonical MemoryHub instance.

        MemoryHub historically used only an initialization guard,
        which allowed Python to create additional uninitialized
        objects. __new__ now guarantees that every MemoryHub()
        construction returns the same canonical instance.
        """
        if cls._instance is None:
            cls._instance = super().__new__(cls)

        return cls._instance

    def __init__(
        self,
        knowledge_path=_KNOWLEDGE_PATH,
        personal_path=_PERSONAL_PATH,
        storage_root=None
    ):
        if self._initialized:
            if storage_root is None or os.path.abspath(os.fspath(storage_root)) == getattr(self, "_storage_root", None):
                return

        if storage_root is None:
            storage_root = os.path.dirname(
                os.path.abspath(knowledge_path)
            )
        else:
            storage_root = os.path.abspath(
                os.fspath(storage_root)
            )

            # When storage_root is explicitly supplied, redirect
            # only the default persistent-store paths into that root.
            # Explicit caller-provided paths remain authoritative.
            if knowledge_path == _KNOWLEDGE_PATH:
                knowledge_path = os.path.join(
                    storage_root,
                    "knowledge.json"
                )

            if personal_path == _PERSONAL_PATH:
                personal_path = os.path.join(
                    storage_root,
                    "memory.json"
                )

        storage_root = os.path.abspath(
            os.fspath(storage_root)
        )

        self._storage_root = storage_root

        self._knowledge = KnowledgeStore(
            knowledge_path
        )
        self._personal = PersonalStore(
            personal_path
        )
        self._vector = VectorStore(
            os.path.join(
                storage_root,
                "chroma"
            )
        )
        # Modern semantic-learning projection is lazy so the historical
        # MemoryHub startup path remains lightweight.
        self._semantic_indexer = None

        self.pending_learning_path = os.path.join(
            storage_root,
            "pending_learning.json"
        )

        self.pending_learning = self._load_pending_learning()

        self.learned_sources_path = os.path.join(
            storage_root,
            "learned_sources.json"
        )

        self.learned_sources = self._load_learned_sources()
        self._initialized = True

        print(
            "[MemoryHub] Ready\n"
            f"  Lessons   : {len(self._knowledge._entries)}\n"
            f"  Documents : {self._vector.count()}\n"
            f"  Pending   : {len(self.pending_learning)}"
        )

    def _load_learned_sources(self):
        import os
        import json

        if not os.path.exists(self.learned_sources_path):
            return set()

        try:
            with open(
                self.learned_sources_path,
                "r",
                encoding="utf-8"
            ) as f:
                return set(json.load(f))
        except:
            return set()

    def save_learned_source(self, source):
        import tempfile
        import os
        import json

        self.learned_sources.add(source)

        temp_fd, temp_path = tempfile.mkstemp(
            dir=os.path.dirname(self.learned_sources_path),
            suffix=".tmp"
        )

        try:
            with os.fdopen(
                temp_fd,
                "w",
                encoding="utf-8"
            ) as f:
                json.dump(
                    list(self.learned_sources),
                    f,
                    indent=2
                )

            os.replace(
                temp_path,
                self.learned_sources_path
            )

        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
    # -----------------------------
    # Knowledge API
    # -----------------------------
    def recall(self, query):
        return self._knowledge.recall(query)

    def recall_records(
        self,
        query: str,
        min_confidence: float = 0.7,
        limit: int | None = 10,
    ) -> list[dict]:
        """
        Identity-preserving retrieval API with deterministic relevance scoring.
        Delegates to internal KnowledgeStore.
        """
        return self._knowledge.recall_records(
            query,
            min_confidence=min_confidence,
            limit=limit,
        )

    def lessons_count(self) -> int:
        """Return the exact count of approved knowledge lessons."""
        if hasattr(self, "_knowledge") and hasattr(self._knowledge, "_entries"):
            return len(self._knowledge._entries)
        return 0

    def documents_count(self) -> int:
        """Return the exact count of indexed vector documents."""
        if hasattr(self, "_vector") and hasattr(self._vector, "count"):
            try:
                return int(self._vector.count())
            except Exception:
                return 0
        return 0

    def pending_count(self) -> int:
        """Return the count of pending learning candidates."""
        if hasattr(self, "pending_learning"):
            return len(self.pending_learning)
        return 0

    def get_all_lessons(self) -> list[dict]:
        """Return all approved knowledge lessons as dictionaries."""
        if hasattr(self, "_knowledge") and hasattr(self._knowledge, "_entries"):
            return [dict(e) for e in self._knowledge._entries]
        return []

    def _apply_experience_artifact_outcome(
        self,
        *,
        artifact,
        memory_use,
        experience,
    ):
        """
        Apply a validated experience outcome to an approved persisted
        LearningArtifact and persist only application feedback.

        Historical evidence from artifact creation remains unchanged.
        The persisted canonical artifact is authoritative; the caller's
        artifact counters are not trusted as the persistence base.
        """
        from core.learning.learning_artifacts import LearningArtifact
        from core.learning.memory_use_tracker import MemoryUseTracker

        if not isinstance(artifact, LearningArtifact):
            raise TypeError("artifact must be a LearningArtifact")

        if artifact.status != "approved":
            raise ValueError("artifact must be approved")

        artifact_id = str(getattr(artifact, "artifact_id", "") or "").strip()
        if not artifact_id:
            raise ValueError("artifact must have a non-empty artifact_id")

        memory_use_artifact_id = str(
            getattr(memory_use, "artifact_id", "") or ""
        ).strip()

        if memory_use_artifact_id != artifact_id:
            raise ValueError(
                "memory_use artifact_id must match artifact artifact_id"
            )

        experience_id = getattr(memory_use, "experience_id", None)
        if experience_id is None or str(experience_id).strip() == "":
            raise ValueError(
                "memory_use must be attached to an experience before outcome application"
            )

        entries = list(getattr(self._knowledge, "_entries", []) or [])

        matches = []

        for entry in entries:
            if not isinstance(entry, dict):
                continue

            if entry.get("type") != "experience_lesson":
                continue

            nested_artifact = entry.get("learning_artifact")

            if not isinstance(nested_artifact, dict):
                continue

            stored_artifact_id = str(
                nested_artifact.get("artifact_id", "") or ""
            ).strip()

            if stored_artifact_id == artifact_id:
                matches.append(entry)

        if not matches:
            raise KeyError(
                f"Approved experience artifact not found: {artifact_id}"
            )

        if len(matches) > 1:
            raise ValueError(
                f"Multiple persisted experience artifacts found: {artifact_id}"
            )

        persisted_entry = matches[0]

        if persisted_entry.get("status") != "approved":
            raise ValueError(
                "stored experience_lesson is not approved"
            )

        persisted_artifact_data = persisted_entry.get("learning_artifact")

        if not isinstance(persisted_artifact_data, dict):
            raise ValueError(
                "stored experience_lesson has invalid learning_artifact metadata"
            )

        persisted_artifact = LearningArtifact.from_dict(
            persisted_artifact_data
        )

        if persisted_artifact.status != "approved":
            raise ValueError(
                "persisted LearningArtifact is not approved"
            )

        if persisted_artifact.artifact_id != artifact_id:
            raise ValueError(
                "persisted LearningArtifact identity mismatch"
            )

        tracker = MemoryUseTracker()

        updated_artifact = tracker.apply_experience_outcome(
            artifact=persisted_artifact,
            memory_use=memory_use,
            experience=experience,
        )

        outcome = getattr(experience, "outcome", None)

        if outcome is None:
            raise ValueError(
                "experience must contain an outcome"
            )

        outcome_status = str(
            getattr(outcome, "status", "") or ""
        ).strip().lower()

        if outcome_status in {"success", "failure"}:
            empirical_utility = updated_artifact.empirical_success_rate

            if empirical_utility is not None:
                updated_artifact = updated_artifact._replace(
                    utility=empirical_utility
                )

        self._knowledge.replace_approved_experience_artifact(
            updated_artifact
        )

        return updated_artifact

    def get_approved_experience_lessons(self) -> list[dict]:
        """Return approved episodic lessons without mutation."""
        return [
            dict(entry)
            for entry in self._knowledge._entries
            if (
                isinstance(entry, dict)
                and entry.get("type") == "experience_lesson"
                and entry.get("status") == "approved"
            )
        ]

    def _get_semantic_indexer(self):
        """
        Lazily construct the canonical modern semantic indexer bound to
        this MemoryHub's storage root.
        """
        if self._semantic_indexer is None:
            from core.memory.embedding_engine import EmbeddingEngine
            from core.memory.memory_indexer import MemoryIndexer
            from core.memory.vector_store import VectorStore as SemanticVectorStore

            semantic_root = os.path.abspath(
                self._storage_root
            )

            self._semantic_indexer = MemoryIndexer(
                db_path=os.path.join(
                    semantic_root,
                    "nexora_memory.db",
                ),
                embedding_engine=EmbeddingEngine(),
                vector_store=SemanticVectorStore(
                    chroma_dir=os.path.join(
                        semantic_root,
                        "chroma",
                    )
                ),
            )

        return self._semantic_indexer

    def _promote_knowledge(self, entry):
        """
        Internal promotion boundary used only by approve_learning().

        Governance remains owned by KnowledgeStore.add(). After governed
        persistence succeeds, create a retrieval-only projection in the
        modern semantic index.

        The projection is deliberately best-effort: governed knowledge
        remains retrievable through KnowledgeStore/MemoryHub even if the
        semantic projection encounters a runtime dependency failure.
        """
        try:
            stored = bool(
                self._knowledge.add(
                    entry
                )
            )

            if not stored:
                return False

            try:
                projection_entry = dict(entry)

                # approve_learning() owns the final status transition. The
                # semantic projection must nevertheless never be indexed
                # with a pending_review status.
                projection_entry["status"] = "approved"

                projection = (
                    self._get_semantic_indexer()
                    .index_knowledge(
                        projection_entry
                    )
                )

                if not projection.success and not projection.skipped:
                    print(
                        "[MemoryHub] Semantic knowledge projection "
                        f"failed: {projection.errors}"
                    )
                else:
                    print(
                        "[MemoryHub] Governed knowledge projected "
                        "into semantic index"
                    )

            except Exception as projection_error:
                print(
                    "[MemoryHub] Semantic knowledge projection "
                    f"unavailable: {projection_error}"
                )

            return True

        except Exception as e:
            print(
                f"[MemoryHub] knowledge promotion failed: {e}"
            )
            return False

    def add_knowledge(self, entry):
        try:
            return bool(
                self._knowledge.add(
                    entry
                )
            )
        except Exception as e:
            print(
                f"[MemoryHub] add_knowledge failed: {e}"
            )
            return False

    def summarize(self):
        knowledge = self._knowledge.summarize()

        personal_context = (
            self._personal.as_context_string()
        )

        if personal_context:
            return (
                f"Personal context:\n"
                f"{personal_context}\n\n"
                f"Recent knowledge:\n"
                f"{knowledge}"
            )

        return knowledge

    # -----------------------------
    # Vector API
    # -----------------------------
    def store(self, text, metadata=None):
        try:
            self._vector.store(
                text,
                metadata or {}
            )
        except Exception as e:
            print(
                f"[MemoryHub] store failed: {e}"
            )

    def retrieve(self, query):
        """
        Compatibility retrieval across episodic vector memory and
        governed knowledge memory.

        The legacy vector store remains the source for existing
        conversational/episodic memory. Approved semantic-learning
        records are additionally retrieved through KnowledgeStore.recall()
        so promoted learning is visible through the MemoryHub retrieval
        contract used by the agent loop.
        """
        results = []

        try:
            vector_text = self._vector.retrieve(query)
            if vector_text:
                results.append(vector_text)
        except Exception as exc:
            print(
                f"[MemoryHub] Vector retrieval failed: {exc}"
            )

        try:
            knowledge_text = self._knowledge.recall(query)
            if knowledge_text:
                results.append(knowledge_text)
        except Exception as exc:
            print(
                f"[MemoryHub] Knowledge recall failed: {exc}"
            )

        # Preserve deterministic output while avoiding exact duplicates.
        return "\n".join(dict.fromkeys(results))

    # -----------------------------
    # Personal API
    # -----------------------------
    def get_personal(
        self,
        category,
        key=None
    ) -> Any:
        return self._personal.get(
            category,
            key
        )

    def set_personal(
        self,
        category,
        key,
        value
    ):
        try:
            self._personal.set(
                category,
                key,
                value
            )
        except Exception as e:
            print(
                f"[MemoryHub] set_personal failed: {e}"
            )

    def auto_extract(self, text):
        try:
            self._personal.auto_extract(text)
        except Exception as e:
            print(
                f"[MemoryHub] auto_extract failed: {e}"
            )

    def capture_conversational_memory(self, text: str, project_scope: str | None = None) -> dict:
        """Selectively captures durable conversational facts/preferences via PersonalStore."""
        try:
            return self._personal.capture_natural(text, project_scope=project_scope)
        except Exception as e:
            print(f"[MemoryHub] capture_conversational_memory failed: {e}")
            return {"saved": [], "updated": [], "skipped_duplicates": [], "rejected_reason": "error"}

    def get_relevant_personal_context(self, query: str, limit: int = 5) -> str:
        """Returns compact, relevance-filtered personal context for a query."""
        try:
            return self._personal.get_relevant_context(query, limit=limit)
        except Exception as e:
            print(f"[MemoryHub] get_relevant_personal_context failed: {e}")
            return ""

    def forget_personal(self, target: str) -> dict:
        """Removes matching personal memories by user request."""
        try:
            return self._personal.forget(target)
        except Exception as e:
            print(f"[MemoryHub] forget_personal failed: {e}")
            return {"removed": []}

    def assemble_context_dossier(
        self,
        query: str,
        *,
        include_history: bool = False,
        project_scope: str | None = None,
        max_items_per_category: int = 4,
        max_chars: int = 1200,
    ) -> dict:
        """
        Assembles a bounded, provenance-preserving context dossier from existing
        PersonalStore and KnowledgeStore records without invoking VectorStore or LLMs.
        """
        import re as _re

        def _norm(s: str) -> str:
            return _re.sub(r"\W+", " ", (s or "").lower()).strip()

        _dup_stop = {
            "a", "an", "and", "are", "as", "at", "be", "by", "decision", "decided",
            "for", "from", "i", "in", "is", "it", "my", "of", "on", "or", "the",
            "this", "to", "use", "we", "with",
        }

        def _is_dup(candidate_text: str, seen_norms: list[set[str]]) -> bool:
            raw_tokens = set(_norm(candidate_text).split())
            c_tokens = (raw_tokens - _dup_stop) or raw_tokens
            if not c_tokens:
                return True
            for s_tokens in seen_norms:
                if c_tokens == s_tokens:
                    return True
                jaccard = len(c_tokens & s_tokens) / len(c_tokens | s_tokens)
                if jaccard >= 0.75:
                    return True
            seen_norms.append(c_tokens)
            return False

        categories: dict[str, list[dict]] = {
            "confirmed_facts": [],
            "preferences": [],
            "project_context": [],
            "decisions": [],
            "research_findings": [],
            "prior_work": [],
            "historical": [],
        }
        sources: list[dict] = []
        seen_norms: list[set[str]] = []
        slot_values: dict[tuple[str, str], list[str]] = {}

        # 1. PersonalStore (facts, preferences, projects, scoped project_context, decisions, history)
        if getattr(self, "_personal", None) is not None and hasattr(self._personal, "get_dossier_items"):
            try:
                p_items = self._personal.get_dossier_items(
                    query,
                    include_history=include_history,
                    project_scope=project_scope,
                    limit=12,
                )
            except Exception:
                p_items = []
            for item in p_items:
                txt = item.get("content", "")
                if _is_dup(txt, seen_norms):
                    continue
                cat = item.get("category", "personal_fact")
                bucket = (
                    "historical" if cat == "historical"
                    else "decisions" if cat == "decision"
                    else "preferences" if cat == "preference"
                    else "project_context" if cat in ("project", "project_context")
                    else "confirmed_facts"
                )
                if len(categories[bucket]) < max_items_per_category:
                    categories[bucket].append(item)
                if item.get("status", "active") == "active" and item.get("slot_key"):
                    key = (item.get("scope", "global"), str(item["slot_key"]))
                    slot_values.setdefault(key, []).append(txt)

        # 2. KnowledgeStore (research findings with source provenance + operational lessons)
        if getattr(self, "_knowledge", None) is not None and hasattr(self._knowledge, "recall_records"):
            try:
                k_records = self._knowledge.recall_records(query, min_confidence=0.65, limit=6)
            except Exception:
                k_records = []
            seen_urls: set[str] = set()
            for rec in k_records:
                lesson = str(rec.get("lesson") or "").strip()
                if not lesson or _is_dup(lesson, seen_norms):
                    continue
                src = rec.get("source") if isinstance(rec.get("source"), dict) else {}
                url = str(src.get("url") or "").strip()
                title = str(src.get("title") or "").strip()
                domain = str(src.get("domain") or "").strip()
                learned_at = str(rec.get("learned_at") or "").strip()
                conf = rec.get("confidence", 0.0)
                if rec.get("type") == "factual_research" or url:
                    if len(categories["research_findings"]) < max_items_per_category:
                        categories["research_findings"].append({
                            "content": lesson,
                            "topic": rec.get("topic") or rec.get("goal") or "",
                            "confidence": conf,
                            "source_url": url,
                            "source_title": title or domain or url,
                            "domain": domain,
                            "learned_at": learned_at,
                        })
                    if url and url not in seen_urls:
                        seen_urls.add(url)
                        sources.append({
                            "title": title or domain or url,
                            "url": url,
                            "domain": domain,
                            "learned_at": learned_at,
                        })
                else:
                    if len(categories["prior_work"]) < max_items_per_category:
                        categories["prior_work"].append({
                            "content": lesson,
                            "goal": rec.get("goal", ""),
                            "confidence": conf,
                        })

        # 3. Conflict detection (active entries in same scope+slot with differing values)
        conflicts = [
            f"Conflict in {sc}.{sk}: {' vs '.join(vals)}"
            for (sc, sk), vals in slot_values.items()
            if len(vals) > 1
        ]

        non_empty = {k: v for k, v in categories.items() if v}
        if not non_empty:
            return {
                "needed": False,
                "missing": True,
                "query": query,
                "categories": {},
                "sources": [],
                "conflicts": [],
                "rendered": "",
                "char_count": 0,
            }

        lines: list[str] = ["[Context Dossier — Current user instructions override retrieved context]"]
        label_map = [
            ("confirmed_facts", "Confirmed Facts"),
            ("preferences", "Preferences"),
            ("project_context", "Project Context"),
            ("decisions", "Decisions"),
            ("research_findings", "Research Findings (Source-Backed)"),
            ("prior_work", "Prior Lessons"),
            ("historical", "Historical (Superseded)"),
        ]
        for key, title_lbl in label_map:
            entries = non_empty.get(key)
            if not entries:
                continue
            lines.append(f"{title_lbl}:")
            for e in entries:
                line = f"- {e['content']}"
                if key == "preferences" and e.get("scope", "global") != "global":
                    line += f" ({e['scope']})"
                elif key == "research_findings" and e.get("source_url"):
                    line += f" [Source: {e.get('source_title')} ({e['source_url']})]"
                lines.append(line)
        if conflicts:
            lines.append("Unresolved Conflicts: " + "; ".join(conflicts))

        rendered = "\n".join(lines)[:max_chars]
        return {
            "needed": True,
            "missing": False,
            "query": query,
            "categories": non_empty,
            "sources": sources,
            "conflicts": conflicts,
            "rendered": rendered,
            "char_count": len(rendered),
        }

    def get_personal_context(self):
        return self._personal.as_context_string()

    def retrieve_relevant_lessons(
        self,
        query: str,
        limit: int = 5,
        min_confidence: float = 0.7,
    ) -> list[dict]:
        """
        Retrieve approved, governance-verified lessons relevant to a query.
        Reuses KnowledgeStore.recall_records so callers never see unapproved/pending items.
        """
        try:
            records = self._knowledge.recall_records(
                query,
                min_confidence=min_confidence,
                limit=limit,
            )
            results: list[dict] = []
            for rec in records:
                summary = rec.get("lesson") or rec.get("claim") or rec.get("goal") or ""
                results.append({**rec, "summary": summary})
            return results
        except Exception:
            return []

    def list_lessons(self, limit: int = 50) -> list[dict]:
        """Return approved lessons from the canonical KnowledgeStore."""
        try:
            all_lessons = self._knowledge.get_recent_entries(n=max(1, int(limit)))
            return [
                rec
                for rec in all_lessons
                if rec.get("status") in (None, "approved")
            ]
        except Exception:
            return []

    # -----------------------------
    # Future multimodal APIs
    # -----------------------------
    def store_voice(
        self,
        transcript,
        audio_ref=None
    ):
        self.store(
            transcript,
            {
                "modality": "voice",
                "audio_ref": audio_ref or "",
                "type": "voice"
            }
        )

    def store_image(
        self,
        caption,
        image_ref=None
    ):
        self.store(
            caption,
            {
                "modality": "image",
                "image_ref": image_ref or "",
                "type": "image"
            }
        )

    def record_behavior(
        self,
        action,
        context=""
    ):
        try:
            existing = (
                self._personal.get(
                    "_behavioral",
                    "events"
                ) or []
            )

            if not isinstance(existing, list):
                existing = []

            existing.append({
                "action": action,
                "context": context,
                "ts": time.strftime(
                    "%Y-%m-%dT%H:%M:%S"
                )
            })

            self._personal.set(
                "_behavioral",
                "events",
                existing[-200:]
            )

        except Exception:
            pass

    # -----------------------------
    # Episodic history API
    # -----------------------------
    def store_history(self, action, context=""):
        try:
            existing = (
                self._personal.get(
                    "_history",
                    "events"
                ) or []
            )

            if not isinstance(existing, list):
                existing = []

            existing.append({
                "action": action,
                "context": context,
                "timestamp": time.strftime(
                    "%Y-%m-%dT%H:%M:%S"
                )
            })

            self._personal.set(
                "_history",
                "events",
                existing[-500:]
            )

            print(
                f"[MemoryHub] History stored: {action}"
            )

        except Exception as e:
            print(
                f"[MemoryHub] History storage failed: {e}"
            )

    # -----------------------------
    # GENERIC STATE API (NEW)
    # -----------------------------
    def get(self, key):
        try:
            data = self._personal._load()
            return data.get("_state", {}).get(key)
        except Exception:
            return None

    def set(self, key, value):
        try:
            data = self._personal._load()

            if "_state" not in data:
                data["_state"] = {}

            data["_state"][key] = value
            self._personal._save(data)

        except Exception as e:
            print(f"[MemoryHub] state set failed: {e}")
