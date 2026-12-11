from core.episodic.episode_store import (
    EpisodeStore
)

from core.episodic.experience_encoder import (
    ExperienceEncoder
)

from core.episodic.experience_learning_synthesizer import (
    ExperienceLearningSynthesizer
)

from core.episodic.experience_query import (
    ExperienceQuery
)

from core.episodic.timeline_builder import (
    TimelineBuilder
)


class EpisodicEngine:

    def __init__(self):

        self.store = (
            EpisodeStore()
        )

        self.encoder = (
            ExperienceEncoder()
        )

        self.timeline_builder = (
            TimelineBuilder()
        )


        self.learning_synthesizer = (
            ExperienceLearningSynthesizer()
        )

        print(
            "[EpisodicEngine] Ready"
        )

    # ---------------------------------------------------------
    # REMEMBER
    # ---------------------------------------------------------

    def remember(
        self,
        title: str,
        description: str,
        concepts: list = None,
        outcome: str = "",
        importance: str = "normal",
        *,
        experience_id=None,
        parent_experience_id=None,
        root_experience_id=None,
        initiator=None,
        goal=None,
        evidence=None,
        context=None,
        decision=None,
        action=None,
        capability=None,
        tool_id=None,
        execution_location=None,
        actual_result=None,
        uncertainty=None,
        learned=None,
        reflection=None,
        provenance=None,
        experience_status="created",
    ) -> dict:

        encoded = (
            self.encoder.encode(
                title=title,
                description=description,
                concepts=concepts,
                outcome=outcome,
                importance=importance,
                experience_id=experience_id,
                parent_experience_id=parent_experience_id,
                root_experience_id=root_experience_id,
                initiator=initiator,
                goal=goal,
                evidence=evidence,
                context=context,
                decision=decision,
                action=action,
                execution_location=execution_location,
                actual_result=actual_result,
                uncertainty=uncertainty,
                learned=learned,
                reflection=reflection,
                capability=capability,
                tool_id=tool_id,
                provenance=provenance,
                experience_status=experience_status,
            )
        )

        stored = (
            self.store.add_episode(
                encoded
            )
        )

        return stored

    # ---------------------------------------------------------
    # FIND OPEN EXPERIENCE
    # ---------------------------------------------------------

    # ---------------------------------------------------------
    # FIND EXPERIENCE
    # ---------------------------------------------------------

    def find_experience(
        self,
        task_id: str,
        correlation_id: str,
    ) -> dict | None:

        for episode in reversed(
            self.store.get_all()
        ):

            context = (
                episode.get(
                    "context"
                )
                or {}
            )

            provenance = (
                episode.get(
                    "provenance"
                )
                or {}
            )

            if (
                context.get(
                    "task_id"
                )
                == str(task_id)
                and provenance.get(
                    "correlation_id"
                )
                == str(correlation_id)
            ):
                return episode

        return None

    # ---------------------------------------------------------
    # FIND OPEN EXPERIENCE
    # ---------------------------------------------------------

    def find_open_experience(
        self,
        task_id: str,
        correlation_id: str,
    ) -> dict | None:

        episode = self.find_experience(
            task_id,
            correlation_id,
        )

        if (
            episode is not None
            and episode.get(
                "experience_status"
            ) == "started"
        ):
            return episode

        return None

    def update_experience(
        self,
        experience_id: str,
        updates: dict,
    ) -> dict:

        return self.store.update_episode(
            experience_id,
            updates,
        )

    # ---------------------------------------------------------
    # TIMELINE
    # ---------------------------------------------------------

    def timeline(
        self,
    ) -> list:

        return (
            self.timeline_builder.build(
                self.store.get_all()
            )
        )

    # ---------------------------------------------------------
    # REFLECT
    # ---------------------------------------------------------

    def reflect(
        self,
    ) -> dict:

        episodes = (
            self.store.get_all()
        )

        important = [
            e for e in episodes
            if e.get(
                "importance"
            ) == "high"
        ]

        concepts = []

        for episode in episodes:

            concepts.extend(
                episode.get(
                    "concepts",
                    []
                )
            )

        unique = sorted(
            list(set(concepts))
        )

        return {
            "total_episodes":
                len(episodes),

            "important_episodes":
                len(important),

            "known_concepts":
                unique,
        }

    # ---------------------------------------------------------
    # CLEAR
    # ---------------------------------------------------------

    def clear(self):

        self.store.clear()

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    # ---------------------------------------------------------
    # QUERY EXPERIENCES
    # ---------------------------------------------------------

    def query_experiences(
        self,
    ) -> ExperienceQuery:

        return ExperienceQuery(
            self.store.get_all()
        )

    def experience_summary(
        self,
    ) -> dict:

        return self.query_experiences().summary()

    # ---------------------------------------------------------
    # SYNTHESIZE LESSON CANDIDATE
    # ---------------------------------------------------------


    # ---------------------------------------------------------
    # STAGE LESSON CANDIDATE
    # ---------------------------------------------------------

    # ---------------------------------------------------------
    # STAGE LESSON CANDIDATE
    # ---------------------------------------------------------

    def stage_lesson_candidate(
        self,
        candidate: dict,
        memory_hub,
    ) -> dict:

        if not isinstance(candidate, dict):
            raise TypeError(
                "candidate must be a dict."
            )

        if not hasattr(memory_hub, "stage_learning"):
            raise TypeError(
                "memory_hub must expose stage_learning()."
            )

        candidate_id = str(
            candidate.get("candidate_id") or ""
        ).strip()

        if not candidate_id:
            raise ValueError(
                "candidate_id is required."
            )

        supporting_ids = list(
            candidate.get(
                "supporting_experience_ids",
                [],
            )
            or []
        )

        try:
            confidence = float(
                candidate.get("confidence", 0.0)
            )
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "candidate confidence must be numeric."
            ) from exc

        confidence = max(
            0.0,
            min(1.0, confidence),
        )

        staged = {
            "type": "experience_lesson",
            "candidate_id": candidate_id,
            "lesson": str(
                candidate.get("claim", "")
            ),
            "subject": candidate.get("subject"),
            "supporting_experience_ids": [
                str(item)
                for item in supporting_ids
            ],
            "success_count": int(
                candidate.get("success_count", 0)
            ),
            "failure_count": int(
                candidate.get("failure_count", 0)
            ),
            "sample_size": int(
                candidate.get("sample_size", 0)
            ),
            "success_rate": float(
                candidate.get("success_rate", 0.0)
            ),
            "confidence": confidence,
            "confidence_score": round(
                confidence * 100
            ),
            "content_fingerprint": str(
                candidate.get("content_fingerprint") or ""
            ),
            "status": "pending_review",
            "source": "episodic_experience",
        }

        memory_hub.stage_learning(
            staged
        )

        return staged

    def synthesize_lesson_candidate(
        self,
        *,
        capability: str | None = None,
        tool_id: str | None = None,
        concept: str | None = None,
        min_samples: int | None = None,
    ) -> dict | None:

        episodes = self.query_experiences()

        synthesizer = self.learning_synthesizer

        if min_samples is not None:
            synthesizer = ExperienceLearningSynthesizer(
                min_samples=min_samples
            )

        return synthesizer.synthesize(
            episodes.all(),
            capability=capability,
            tool_id=tool_id,
            concept=concept,
        )

    def summary(self) -> dict:

        return {
            "episodes":
                len(
                    self.store.get_all()
                )
        }
