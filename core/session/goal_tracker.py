import json
import os
import time


_GOAL_PATH = os.path.join(
    "data",
    "goal_memory.json"
)


class GoalTracker:

    def __init__(self):

        os.makedirs(
            os.path.dirname(
                _GOAL_PATH
            ),
            exist_ok=True,
        )

        self.data = self._load()

        print(
            "[GoalTracker] Ready"
        )

    # ---------------------------------------------------------
    # LOAD
    # ---------------------------------------------------------

    def _load(self) -> dict:

        if not os.path.exists(
            _GOAL_PATH
        ):

            return {
                "active_goals": [],
                "completed_goals": [],
                "updated_at": 0,
            }

        try:

            with open(
                _GOAL_PATH,
                "r",
                encoding="utf-8",
            ) as f:

                return json.load(f)

        except Exception as e:

            print(
                "[GoalTracker] Load failed:",
                e,
            )

            return {
                "active_goals": [],
                "completed_goals": [],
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
            _GOAL_PATH,
            "w",
            encoding="utf-8",
        ) as f:

            json.dump(
                self.data,
                f,
                indent=2,
            )

    # ---------------------------------------------------------
    # ADD GOAL
    # ---------------------------------------------------------

    def add_goal(
        self,
        goal: str,
        priority: str = "normal",
    ):

        existing = [
            g["goal"]
            for g in self.data[
                "active_goals"
            ]
        ]

        if goal in existing:
            return

        self.data[
            "active_goals"
        ].append({
            "goal": goal,
            "priority": priority,
            "created_at": time.time(),
            "status": "active",
        })

        self._save()

    # ---------------------------------------------------------
    # COMPLETE GOAL
    # ---------------------------------------------------------

    def complete_goal(
        self,
        goal: str,
    ):

        remaining = []

        for item in self.data[
            "active_goals"
        ]:

            if item["goal"] == goal:

                item["status"] = (
                    "completed"
                )

                item[
                    "completed_at"
                ] = time.time()

                self.data[
                    "completed_goals"
                ].append(item)

            else:

                remaining.append(
                    item
                )

        self.data[
            "active_goals"
        ] = remaining

        self._save()

    # ---------------------------------------------------------
    # GET ACTIVE GOALS
    # ---------------------------------------------------------

    def get_active_goals(
        self,
    ) -> list:

        return sorted(
            self.data.get(
                "active_goals",
                []
            ),
            key=lambda x:
                x.get(
                    "priority",
                    "normal"
                ),
            reverse=True,
        )

    # ---------------------------------------------------------
    # GET CONTEXT
    # ---------------------------------------------------------

    def get_context(
        self,
    ) -> dict:

        return {
            "active_goals":
                self.get_active_goals(),

            "completed_count":
                len(
                    self.data.get(
                        "completed_goals",
                        []
                    )
                ),
        }

    # ---------------------------------------------------------
    # CLEAR
    # ---------------------------------------------------------

    def clear(self):

        self.data = {
            "active_goals": [],
            "completed_goals": [],
            "updated_at": 0,
        }

        self._save()

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "active_goals":
                len(
                    self.data.get(
                        "active_goals",
                        []
                    )
                ),

            "completed_goals":
                len(
                    self.data.get(
                        "completed_goals",
                        []
                    )
                ),
        }