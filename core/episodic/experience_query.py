from __future__ import annotations

from typing import Iterable


class ExperienceQuery:

    def __init__(
        self,
        episodes: Iterable[dict],
    ) -> None:

        self._episodes = tuple(
            episodes or ()
        )

    # ---------------------------------------------------------
    # ALL
    # ---------------------------------------------------------

    def all(self) -> list[dict]:

        return list(
            self._episodes
        )

    # ---------------------------------------------------------
    # STATUS
    # ---------------------------------------------------------

    def successful(self) -> list[dict]:

        return [
            episode
            for episode in self._episodes
            if (
                episode.get(
                    "experience_status"
                )
                == "completed"
                or episode.get(
                    "outcome"
                )
                == "completed"
            )
        ]

    def failed(self) -> list[dict]:

        return [
            episode
            for episode in self._episodes
            if (
                episode.get(
                    "experience_status"
                )
                == "failed"
                or episode.get(
                    "outcome"
                )
                == "failed"
            )
        ]

    def reflected(self) -> list[dict]:

        return [
            episode
            for episode in self._episodes
            if episode.get(
                "reflection"
            ) is not None
        ]

    # ---------------------------------------------------------
    # CAPABILITY / TOOL
    # ---------------------------------------------------------

    def by_capability(
        self,
        capability: str,
    ) -> list[dict]:

        target = str(
            capability
        ).strip().lower()

        return [
            episode
            for episode in self._episodes
            if self._contains_text(
                episode,
                target,
                keys=(
                    "capability",
                    "capability_type",
                ),
            )
        ]

    def by_tool(
        self,
        tool_id: str,
    ) -> list[dict]:

        target = str(
            tool_id
        ).strip().lower()

        return [
            episode
            for episode in self._episodes
            if self._contains_text(
                episode,
                target,
                keys=(
                    "tool_id",
                    "tool",
                ),
            )
        ]

    # ---------------------------------------------------------
    # TEXT / CONCEPT
    # ---------------------------------------------------------

    def search(
        self,
        query: str,
    ) -> list[dict]:

        target = str(
            query
        ).strip().lower()

        if not target:
            return []

        matches = []

        for episode in self._episodes:

            searchable = (
                episode.get("title", ""),
                episode.get("description", ""),
                episode.get("outcome", ""),
                episode.get("goal", ""),
                episode.get("action", ""),
                " ".join(
                    str(item)
                    for item in (
                        episode.get(
                            "concepts",
                            [],
                        )
                        or []
                    )
                ),
            )

            haystack = " ".join(
                str(item)
                for item in searchable
            ).lower()

            if target in haystack:
                matches.append(
                    episode
                )

        return matches

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        total = len(
            self._episodes
        )

        successful = len(
            self.successful()
        )

        failed = len(
            self.failed()
        )

        reflected = len(
            self.reflected()
        )

        return {
            "total": total,
            "successful": successful,
            "failed": failed,
            "reflected": reflected,
        }

    # ---------------------------------------------------------
    # HELPERS
    # ---------------------------------------------------------

    @staticmethod
    def _contains_text(
        episode: dict,
        target: str,
        *,
        keys: tuple[str, ...],
    ) -> bool:

        if not target:
            return False

        for key in keys:

            value = episode.get(
                key
            )

            if (
                value is not None
                and target
                in str(
                    value
                ).lower()
            ):
                return True

        return False