import json
import os
import time


_SESSION_MEMORY_PATH = os.path.join(
    "data",
    "session_memory.json"
)


class SessionMemory:

    def __init__(self):

        os.makedirs(
            os.path.dirname(
                _SESSION_MEMORY_PATH
            ),
            exist_ok=True,
        )

        self.data = self._load()

        print(
            "[SessionMemory] Ready"
        )

    # ---------------------------------------------------------
    # LOAD
    # ---------------------------------------------------------

    def _load(self) -> dict:

        if not os.path.exists(
            _SESSION_MEMORY_PATH
        ):

            return {
                "recent_queries": [],
                "recent_thoughts": [],
                "recent_concepts": [],
                "updated_at": 0,
            }

        try:

            with open(
                _SESSION_MEMORY_PATH,
                "r",
                encoding="utf-8",
            ) as f:

                return json.load(f)

        except Exception as e:

            print(
                "[SessionMemory] Load failed:",
                e,
            )

            return {
                "recent_queries": [],
                "recent_thoughts": [],
                "recent_concepts": [],
                "updated_at": 0,
            }

    # ---------------------------------------------------------
    # SAVE
    # ---------------------------------------------------------

    def _save(self):

        self.data["updated_at"] = (
            time.time()
        )

        with open(
            _SESSION_MEMORY_PATH,
            "w",
            encoding="utf-8",
        ) as f:

            json.dump(
                self.data,
                f,
                indent=2,
            )

    # ---------------------------------------------------------
    # ADD QUERY
    # ---------------------------------------------------------

    def add_query(
        self,
        query: str,
    ):

        self.data[
            "recent_queries"
        ].append(query)

        self.data[
            "recent_queries"
        ] = self.data[
            "recent_queries"
        ][-25:]

        self._save()

    # ---------------------------------------------------------
    # ADD THOUGHT
    # ---------------------------------------------------------

    def add_thought(
        self,
        thought: str,
    ):

        self.data[
            "recent_thoughts"
        ].append(thought)

        self.data[
            "recent_thoughts"
        ] = self.data[
            "recent_thoughts"
        ][-25:]

        self._save()

    # ---------------------------------------------------------
    # ADD CONCEPTS
    # ---------------------------------------------------------

    def add_concepts(
        self,
        concepts: list,
    ):

        existing = set(
            self.data.get(
                "recent_concepts",
                []
            )
        )

        for concept in concepts:

            existing.add(
                str(concept)
            )

        self.data[
            "recent_concepts"
        ] = sorted(
            list(existing)
        )[-100:]

        self._save()

    # ---------------------------------------------------------
    # GET CONTEXT
    # ---------------------------------------------------------

    def get_context(self) -> dict:

        return {
            "queries":
                self.data.get(
                    "recent_queries",
                    []
                )[-10:],

            "thoughts":
                self.data.get(
                    "recent_thoughts",
                    []
                )[-10:],

            "concepts":
                self.data.get(
                    "recent_concepts",
                    []
                )[-50:],
        }

    # ---------------------------------------------------------
    # CLEAR
    # ---------------------------------------------------------

    def clear(self):

        self.data = {
            "recent_queries": [],
            "recent_thoughts": [],
            "recent_concepts": [],
            "updated_at": 0,
        }

        self._save()

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "queries":
                len(
                    self.data.get(
                        "recent_queries",
                        []
                    )
                ),

            "thoughts":
                len(
                    self.data.get(
                        "recent_thoughts",
                        []
                    )
                ),

            "concepts":
                len(
                    self.data.get(
                        "recent_concepts",
                        []
                    )
                ),
        }