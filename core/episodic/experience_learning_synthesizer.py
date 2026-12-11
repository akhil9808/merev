from __future__ import annotations

from collections.abc import Iterable


class ExperienceLearningSynthesizer:

    def __init__(
        self,
        min_samples: int = 3,
    ) -> None:

        if min_samples < 1:
            raise ValueError(
                "min_samples must be >= 1"
            )

        self.min_samples = int(
            min_samples
        )

    # ---------------------------------------------------------
    # SYNTHESIZE
    # ---------------------------------------------------------

    def synthesize(
        self,
        episodes: Iterable[dict],
        *,
        capability: str | None = None,
        tool_id: str | None = None,
        concept: str | None = None,
    ) -> dict | None:

        candidates = [
            episode
            for episode in (
                episodes or ()
            )
            if isinstance(
                episode,
                dict,
            )
        ]

        if capability:
            target = str(
                capability
            ).strip().lower()

            candidates = [
                episode
                for episode in candidates
                if self._matches_value(
                    episode,
                    target,
                    (
                        "capability",
                        "capability_type",
                    ),
                )
            ]

        if tool_id:
            target = str(
                tool_id
            ).strip().lower()

            candidates = [
                episode
                for episode in candidates
                if self._matches_value(
                    episode,
                    target,
                    (
                        "tool_id",
                        "tool",
                    ),
                )
            ]

        if concept:
            target = str(
                concept
            ).strip().lower()

            candidates = [
                episode
                for episode in candidates
                if self._matches_concept(
                    episode,
                    target,
                )
            ]

        if len(candidates) < self.min_samples:
            return None

        successful = [
            episode
            for episode in candidates
            if self._is_success(
                episode
            )
        ]

        failed = [
            episode
            for episode in candidates
            if self._is_failure(
                episode
            )
        ]

        observed = successful + failed

        if len(observed) < self.min_samples:
            return None

        success_count = len(
            successful
        )

        failure_count = len(
            failed
        )

        sample_size = len(
            observed
        )

        success_rate = (
            success_count
            / sample_size
        )

        confidence = round(
            success_rate,
            4,
        )

        subject = self._subject(
            capability=capability,
            tool_id=tool_id,
            concept=concept,
        )

        return {
            "candidate_id": self._candidate_id(
                subject,
                [
                    str(
                        episode.get(
                            "experience_id"
                        )
                        or episode.get(
                            "episode_id"
                        )
                        or ""
                    )
                    for episode in observed
                ],
            ),
            "content_fingerprint": self._content_fingerprint(
                subject,
                (
                    f"Observed success rate for "
                    f"{subject} is "
                    f"{success_rate * 100:.1f}% "
                    f"across {sample_size} "
                    f"experiences."
                ),
                [
                    str(
                        episode.get("experience_id")
                        or episode.get("episode_id")
                        or ""
                    )
                    for episode in observed
                ],
            ),
            "kind": "experience_lesson",
            "claim": (
                f"Observed success rate for "
                f"{subject} is "
                f"{success_rate * 100:.1f}% "
                f"across {sample_size} "
                f"experiences."
            ),
            "subject": subject,
            "supporting_experience_ids": [
                str(
                    episode.get(
                        "experience_id"
                    )
                    or episode.get(
                        "episode_id"
                    )
                )
                for episode in observed
            ],
            "success_count": success_count,
            "failure_count": failure_count,
            "sample_size": sample_size,
            "success_rate": round(
                success_rate,
                4,
            ),
            "confidence": confidence,
            "status": "candidate",
        }

    # ---------------------------------------------------------
    # HELPERS
    # ---------------------------------------------------------

    @staticmethod
    def _is_success(
        episode: dict,
    ) -> bool:

        return (
            episode.get(
                "experience_status"
            )
            == "completed"
            or episode.get(
                "outcome"
            )
            == "completed"
        )

    @staticmethod
    def _is_failure(
        episode: dict,
    ) -> bool:

        return (
            episode.get(
                "experience_status"
            )
            == "failed"
            or episode.get(
                "outcome"
            )
            == "failed"
        )

    @staticmethod
    def _matches_value(
        episode: dict,
        target: str,
        keys: tuple[str, ...],
    ) -> bool:

        for key in keys:

            value = episode.get(
                key
            )

            if (
                value is not None
                and str(value).strip().lower()
                == target
            ):
                return True

        return False

    @staticmethod
    def _matches_concept(
        episode: dict,
        target: str,
    ) -> bool:

        concepts = (
            episode.get(
                "concepts",
                []
            )
            or []
        )

        return any(
            target
            == str(
                item
            ).strip().lower()
            for item in concepts
        )

    @staticmethod
    def _subject(
        *,
        capability: str | None,
        tool_id: str | None,
        concept: str | None,
    ) -> str:

        if capability:
            return (
                f"capability '{str(capability).strip()}'"
            )

        if tool_id:
            return (
                f"tool '{str(tool_id).strip()}'"
            )

        if concept:
            return (
                f"concept '{str(concept).strip()}'"
            )

        return "the observed experience set"

    @staticmethod
    def _content_fingerprint(
        subject: str,
        claim: str,
        experience_ids: list[str],
    ) -> str:
        """Return a deterministic identity for an episodic lesson.

        The identity is based on the normalized lesson subject,
        normalized claim, and supporting Experience IDs. Sorting the
        Experience IDs makes the fingerprint independent of evidence
        ordering while keeping different evidence sets distinct.
        """
        normalized_subject = " ".join(
            str(subject or "").strip().casefold().split()
        )
        normalized_claim = " ".join(
            str(claim or "").strip().casefold().split()
        )
        normalized_ids = "|".join(
            sorted(
                str(experience_id).strip()
                for experience_id in experience_ids
                if str(experience_id).strip()
            )
        )

        material = (
            normalized_subject
            + "|"
            + normalized_claim
            + "|"
            + normalized_ids
        )

        import hashlib

        return hashlib.sha256(
            material.encode("utf-8")
        ).hexdigest()
    @staticmethod
    def _candidate_id(
        subject: str,
        experience_ids: list[str],
    ) -> str:

        normalized_subject = (
            subject.strip().lower()
        )

        normalized_ids = "|".join(
            sorted(
                experience_ids
            )
        )

        import hashlib

        digest = hashlib.sha256(
            (
                normalized_subject
                + "|"
                + normalized_ids
            ).encode(
                "utf-8"
            )
        ).hexdigest()[:16]

        return (
            f"lesson-candidate-{digest}"
        )
