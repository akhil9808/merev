"""
Canonical Knowledge Store

Internal persistence component used by MemoryHub.

Responsibilities
----------------
- Persist reusable knowledge entries.
- Reject low-quality knowledge.
- Prevent exact and semantic duplicates.
- Recall relevant knowledge.
- Summarize recent knowledge.

This module is internal to the memory subsystem.
External callers should use MemoryHub instead.
"""

import hashlib
import json
import re
import os
import time


def _ensure_dir(path: str) -> None:
    folder = os.path.dirname(path)

    if folder:
        os.makedirs(folder, exist_ok=True)


def _entry_hash(entry: dict) -> str:
    key = (
        entry.get("goal", "")
        + "|"
        + entry.get("lesson", "")
    ).lower().strip()

    return hashlib.md5(key.encode()).hexdigest()


class KnowledgeStore:
    """
    Internal persistent store for reusable knowledge.

    This class is owned by MemoryHub and is not part of
    Nexora's public memory API.
    """

    def __init__(self, path: str):
        self.path = path

        _ensure_dir(path)

        self._entries = self._load()

        self._hashes = {
            _entry_hash(entry)
            for entry in self._entries
            if entry.get("lesson")
        }

    def _load(self):
        if not os.path.exists(self.path):
            return []

        try:
            with open(
                self.path,
                "r",
                encoding="utf-8",
            ) as file:
                data = json.load(file)

                return data if isinstance(data, list) else []

        except Exception:
            return []

    def _save(self):
        try:
            with open(
                self.path,
                "w",
                encoding="utf-8",
            ) as file:
                json.dump(
                    self._entries,
                    file,
                    indent=2,
                )

        except Exception as exc:
            print(
                f"[MemoryHub] Knowledge save failed: {exc}"
            )

    def add(self, entry: dict):
        """
        Store only high-quality reusable knowledge.

        Prevents memory pollution.
        """

        lesson = entry.get(
            "lesson",
            "",
        ).strip()

        goal = entry.get(
            "goal",
            "",
        ).strip().lower()

        if not lesson:
            print(
                "[MemoryHub] Rejected empty lesson"
            )
            return False

        lesson_lower = lesson.lower()

        blocked_phrases = [
            "i apologize",
            "i cannot access",
            "unable to analyze",
            "not enough information",
            "without additional context",
            "based on the provided content",
            "failed fetching",
            "could not retrieve",
            "tool failed",
            "cannot provide accurately",
            "this appears to be",
            "repository appears",
        ]

        if any(
            phrase in lesson_lower
            for phrase in blocked_phrases
        ):
            print(
                "[MemoryHub] Rejected low-quality learning"
            )
            return False

        if len(lesson) > 3000:
            print(
                "[MemoryHub] Rejected oversized learning dump"
            )
            return False


        # -------------------------------------------------
        # GOVERNED EXPERIENCE LESSON
        # -------------------------------------------------

        is_experience_lesson = (
            entry.get("type")
            == "experience_lesson"
        )

        if is_experience_lesson:
            try:
                sample_size = int(
                    entry.get("sample_size", 0)
                )
                success_count = int(
                    entry.get("success_count", 0)
                )
                failure_count = int(
                    entry.get("failure_count", 0)
                )
                confidence_score = float(
                    entry.get("confidence_score", 0)
                )
                success_rate = float(
                    entry.get("success_rate", 0.0)
                )
            except (TypeError, ValueError) as exc:
                print(
                    "[MemoryHub] Rejected malformed experience lesson"
                )
                return False

            supporting_ids = entry.get(
                "supporting_experience_ids",
                [],
            )

            if not isinstance(
                supporting_ids,
                list,
            ):
                print(
                    "[MemoryHub] Rejected experience lesson evidence"
                )
                return False

            if (
                sample_size < 3
                or success_count < 0
                or failure_count < 0
                or success_count + failure_count
                != sample_size
                or len(supporting_ids)
                != sample_size
                or not 0.0 <= success_rate <= 1.0
                or not 0.0 <= confidence_score <= 100.0
                or confidence_score < 70.0
            ):
                print(
                    "[MemoryHub] Rejected insufficient experience lesson evidence"
                )
                return False

            # Experience lessons are evidence-backed and may
            # legitimately have no legacy goal field.
            # Give them a direct quality pass while retaining
            # the existing duplicate protection below.
            score = 3
        else:
            score = 0

        # -------------------------------------------------
        # GOVERNED SEMANTIC KNOWLEDGE
        # -------------------------------------------------
        #
        # New semantic-learning records have already passed the
        # dedicated evaluator. Their eligibility must not depend
        # on the legacy keyword heuristic.
        #
        # The storage gate still requires:
        #   - explicit evaluator acceptance
        #   - confidence_score >= 70 on the 0-100 scale
        #   - a claim/lesson
        #   - evidence
        #   - a content fingerprint
        #
        # Existing blocked-phrase, size and duplicate protections
        # continue below.

        semantic_approved = (
            entry.get("evaluation_decision") == "accepted"
        )

        try:
            semantic_confidence = float(
                entry.get("confidence_score", 0)
            )
        except (TypeError, ValueError):
            semantic_confidence = 0.0

        semantic_claim = str(
            entry.get("claim")
            or entry.get("lesson")
            or ""
        ).strip()

        evidence_ids = entry.get(
            "evidence_ids",
            [],
        )

        evidence = entry.get(
            "evidence",
            [],
        )

        semantic_evidence_present = (
            isinstance(evidence_ids, list)
            and bool(evidence_ids)
        ) or (
            isinstance(evidence, list)
            and bool(evidence)
        )

        semantic_fingerprint = str(
            entry.get("content_fingerprint")
            or ""
        ).strip()

        governed_semantic_knowledge = (
            not is_experience_lesson
            and semantic_approved
            and semantic_confidence >= 70.0
            and bool(semantic_claim)
            and semantic_evidence_present
            and bool(semantic_fingerprint)
        )

        if governed_semantic_knowledge:
            score = 3

        quality_keywords = [
            "architecture",
            "workflow",
            "automation",
            "tool",
            "memory",
            "agent",
            "orchestration",
            "deployment",
            "integration",
            "optimization",
            "pattern",
            "reusable",
        ]

        for keyword in quality_keywords:
            if keyword in lesson_lower:
                score += 1

        if len(lesson) < 400:
            score += 1

        if goal:
            score += 1

        if entry.get("type") == "factual_research" and isinstance(entry.get("source"), dict) and entry["source"].get("url"):
            score += 1

        if score < 3:
            print(
                "[MemoryHub] Rejected low-value knowledge"
            )
            return False

        entry_hash = _entry_hash(entry)

        if entry_hash in self._hashes:
            print(
                "[MemoryHub] Duplicate knowledge skipped"
            )
            return False

        for existing in self._entries[-20:]:
            existing_lesson = existing.get(
                "lesson",
                "",
            ).lower()

            overlap = len(
                set(lesson_lower.split())
                & set(existing_lesson.split())
            )

            if overlap > 40:
                print(
                    "[MemoryHub] Semantic duplicate skipped"
                )
                return False

        self._hashes.add(entry_hash)

        entry.setdefault(
            "stored_at",
            time.strftime(
                "%Y-%m-%dT%H:%M:%S"
            ),
        )

        if len(self._entries) >= 5000:
            self._entries = self._entries[-4500:]

        self._entries.append(entry)

        self._save()

        print(
            f"[MemoryHub] Stored clean knowledge "
            f"(Total: {len(self._entries)})"
        )
        return True

    def replace_approved_experience_artifact(
        self,
        artifact,
    ) -> bool:
        """
        Replace the persisted canonical learning artifact inside
        an existing approved experience_lesson entry.

        This is a controlled replacement operation, not an append.
        Legacy historical evidence and the approved lesson record
        remain intact; only the canonical nested artifact is
        replaced.
        """
        from copy import deepcopy

        from core.learning.learning_artifacts import (
            LearningArtifact,
        )
        from core.learning.experience_lesson_adapter import (
            ExperienceLessonAdapter,
        )

        if not isinstance(artifact, LearningArtifact):
            raise TypeError(
                "artifact must be a LearningArtifact"
            )

        if artifact.status != "approved":
            raise ValueError(
                "only approved learning artifacts can be replaced"
            )

        artifact_id = str(artifact.artifact_id).strip()
        if not artifact_id:
            raise ValueError(
                "artifact_id must not be empty"
            )

        matching_index = None

        for index, entry in enumerate(self._entries):
            if not isinstance(entry, dict):
                continue

            if entry.get("type") != "experience_lesson":
                continue

            nested = entry.get("learning_artifact")
            if not isinstance(nested, dict):
                continue

            if str(nested.get("artifact_id", "")).strip() != artifact_id:
                continue

            if entry.get("status") != "approved":
                raise ValueError(
                    "stored experience_lesson is not approved: "
                    f"{artifact_id}"
                )

            matching_index = index
            break

        if matching_index is None:
            raise KeyError(
                f"approved learning artifact not found: {artifact_id}"
            )

        replacement_metadata = (
            ExperienceLessonAdapter()
            ._learning_artifact_metadata(artifact)
        )

        original_entries = deepcopy(self._entries)
        original_hashes = set(self._hashes)

        try:
            updated_entry = deepcopy(
                self._entries[matching_index]
            )

            updated_entry["learning_artifact"] = (
                deepcopy(replacement_metadata)
            )

            self._entries[matching_index] = updated_entry

            self._hashes = {
                _entry_hash(entry)
                for entry in self._entries
                if (
                    isinstance(entry, dict)
                    and entry.get("lesson")
                )
            }

            self._save()

            return True

        except Exception:
            self._entries = original_entries
            self._hashes = original_hashes
            raise

    def recall_records(
        self,
        query: str,
        min_confidence=0.7,
        limit: int | None = 10,
    ) -> list[dict]:
        """
        Identity-preserving retrieval API with deterministic relevance scoring.

        Returns complete approved matching knowledge records ordered by
        relevance score rather than raw insertion order. Stopwords are filtered
        to prevent false-positive matching across common English particles.

        Searchable fields:
        - lesson, goal, subject
        - nested learning_artifact fields (strategy, principle, task_class, conditions, applicability)

        Backward compatible with legacy un-limited calls.
        """
        if not self._entries:
            return []

        query_str = str(query or "").strip().lower()
        if not query_str:
            return []

        stopwords = {
            "a", "an", "and", "are", "as", "at", "be", "by",
            "for", "from", "how", "i", "in", "is", "it", "me",
            "my", "of", "on", "or", "research", "that", "the", "this", "to",
            "was", "what", "when", "where", "which", "who",
            "with", "you", "your",
        }

        all_query_tokens = re.findall(r"[a-z0-9_]+", query_str)
        if not all_query_tokens:
            return []

        meaningful_tokens = [t for t in all_query_tokens if t not in stopwords]
        # If the query consists solely of stopwords (e.g. "what is it"), fallback to all tokens
        tokens_to_match = set(meaningful_tokens) if meaningful_tokens else set(all_query_tokens)

        scored_results = []

        for item in self._entries:
            if not isinstance(item, dict):
                continue

            status = item.get("status")
            if status is not None and status != "approved":
                continue

            confidence_value = item.get("confidence")
            if confidence_value is None:
                try:
                    confidence = (
                        float(
                            item.get(
                                "confidence_score",
                                0,
                            )
                        )
                        / 100.0
                    )
                except (TypeError, ValueError):
                    confidence = 0.0
            else:
                try:
                    confidence = float(confidence_value)
                except (TypeError, ValueError):
                    continue

            if confidence < min_confidence:
                continue

            goal = str(item.get("goal") or "").lower()
            lesson = str(item.get("lesson") or "").lower()
            subject = str(item.get("subject") or "").lower()
            topic = str(item.get("topic") or "").lower()

            artifact = item.get("learning_artifact")
            artifact_text = ""
            if isinstance(artifact, dict):
                strategy = str(artifact.get("strategy") or "").lower()
                principle = str(artifact.get("principle") or "").lower()
                task_class = str(artifact.get("task_class") or "").lower()
                conditions = " ".join(str(c).lower() for c in artifact.get("conditions") or [])
                applicability = " ".join(str(a).lower() for a in artifact.get("applicability") or [])
                artifact_text = f"{strategy} {principle} {task_class} {conditions} {applicability}"

            goal_tokens = set(re.findall(r"[a-z0-9_]+", goal))
            lesson_tokens = set(re.findall(r"[a-z0-9_]+", lesson))
            subject_tokens = set(re.findall(r"[a-z0-9_]+", subject))
            topic_tokens = set(re.findall(r"[a-z0-9_]+", topic))
            artifact_tokens = set(re.findall(r"[a-z0-9_]+", artifact_text))

            searchable = goal_tokens | lesson_tokens | subject_tokens | topic_tokens | artifact_tokens

            matched_tokens = tokens_to_match & searchable
            if not matched_tokens:
                continue

            # Overlap ratio relative to query tokens
            overlap_ratio = len(matched_tokens) / len(tokens_to_match)
            base_score = overlap_ratio * 4.0

            # Field bonuses
            field_bonus = 0.0
            if tokens_to_match & goal_tokens:
                field_bonus += 1.5
            if tokens_to_match & artifact_tokens:
                field_bonus += 1.2
            if tokens_to_match & lesson_tokens:
                field_bonus += 1.0
            if tokens_to_match & subject_tokens:
                field_bonus += 0.8

            # Exact phrase match bonus
            combined_text = f"{goal} {lesson} {subject} {artifact_text}"
            phrase_bonus = 0.0
            if query_str in combined_text or (meaningful_tokens and " ".join(meaningful_tokens) in combined_text):
                phrase_bonus = 3.0

            total_score = round((base_score + field_bonus + phrase_bonus) * confidence, 4)
            if total_score > 0:
                scored_results.append((total_score, item))

        # Sort by relevance score descending. For equal scores, preserve recency (reverse chronological).
        scored_results.reverse()
        scored_results.sort(key=lambda x: x[0], reverse=True)

        if limit is not None and limit > 0:
            scored_results = scored_results[:limit]

        return [dict(item) for _, item in scored_results]

    def recall(
        self,
        query: str,
        min_confidence=0.7,
        limit: int | None = 10,
    ):
        records = self.recall_records(
            query,
            min_confidence=min_confidence,
            limit=limit,
        )

        if not records:
            return ""

        return json.dumps(
            records,
            ensure_ascii=False,
        )
    def get_recent_entries(self, n=5) -> list:
        """Return raw internal knowledge entries for internal consumers."""
        return list(self._entries[-n:])

    def summarize(self, n=5) -> str:
        """Return a clean, human-readable textual summary of approved knowledge entries."""
        if not self._entries:
            return "No knowledge available."

        recent = self._entries[-n:]
        lines = [f"Summary of {len(recent)} recent knowledge entries:"]
        for idx, entry in enumerate(recent, 1):
            if isinstance(entry, dict):
                entry_type = entry.get("type", "knowledge")
                lesson = entry.get("lesson") or entry.get("content") or entry.get("subject") or entry.get("description")
                if lesson:
                    lines.append(f"{idx}. [{entry_type}] {lesson}")
                else:
                    lines.append(f"{idx}. [{entry_type}] Knowledge record")
            else:
                lines.append(f"{idx}. {str(entry)[:100]}")
        return "\n".join(lines)

