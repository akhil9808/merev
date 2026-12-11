import json
import os
import time
import uuid


_STORE_PATH = (
    "data/episodic_memory.json"
)


class EpisodeStore:

    def __init__(self):

        os.makedirs(
            "data",
            exist_ok=True,
        )

        self.path = _STORE_PATH

        self.episodes = []

        self._load()

        print(
            "[EpisodeStore] Ready"
        )

    # ---------------------------------------------------------
    # LOAD
    # ---------------------------------------------------------

    def _load(self):

        if not os.path.exists(
            self.path
        ):

            self._save()

            return

        try:

            with open(
                self.path,
                "r",
                encoding="utf-8",
            ) as f:

                self.episodes = (
                    json.load(f)
                )

        except Exception:

            self.episodes = []

    # ---------------------------------------------------------
    # SAVE
    # ---------------------------------------------------------

    def _save(self):

        with open(
            self.path,
            "w",
            encoding="utf-8",
        ) as f:

            json.dump(
                self.episodes,
                f,
                indent=2,
            )

    # ---------------------------------------------------------
    # ADD EPISODE / EXPERIENCE
    # ---------------------------------------------------------

    def add_episode(
        self,
        episode: dict,
    ) -> dict:

        if not episode.get(
            "experience_id"
        ):
            episode["experience_id"] = (
                str(uuid.uuid4())
            )

        episode["episode_id"] = (
            str(uuid.uuid4())
        )

        episode["timestamp"] = (
            time.time()
        )

        self.episodes.append(
            episode
        )

        self._save()

        return episode

    # ---------------------------------------------------------
    # UPDATE EXPERIENCE
    # ---------------------------------------------------------

    def update_episode(
        self,
        experience_id: str,
        updates: dict,
    ) -> dict:

        for episode in self.episodes:

            if (
                episode.get("experience_id")
                == experience_id
            ):
                episode.update(
                    updates
                )

                self._save()

                return episode

        raise KeyError(
            f"Unknown experience_id: {experience_id}"
        )

    # ---------------------------------------------------------
    # GET ALL
    # ---------------------------------------------------------

    def get_all(
        self,
    ) -> list:

        return self.episodes

    # ---------------------------------------------------------
    # CLEAR
    # ---------------------------------------------------------

    def clear(self):

        self.episodes = []

        self._save()

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "episodes":
                len(self.episodes)
        }
