from datetime import datetime


class TimelineBuilder:

    def __init__(self):

        print(
            "[TimelineBuilder] Ready"
        )

    # ---------------------------------------------------------
    # BUILD
    # ---------------------------------------------------------

    def build(
        self,
        episodes: list,
    ) -> list:

        sorted_episodes = sorted(
            episodes,
            key=lambda x:
                x.get(
                    "timestamp",
                    0,
                )
        )

        timeline = []

        for episode in sorted_episodes:

            dt = datetime.fromtimestamp(
                episode.get(
                    "timestamp",
                    0,
                )
            )

            timeline.append({
                "date":
                    dt.strftime(
                        "%Y-%m-%d %H:%M:%S"
                    ),

                "title":
                    episode.get(
                        "title",
                        ""
                    ),

                "outcome":
                    episode.get(
                        "outcome",
                        ""
                    ),

                "importance":
                    episode.get(
                        "importance",
                        ""
                    ),
            })

        return timeline

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "status":
                "ready"
        }