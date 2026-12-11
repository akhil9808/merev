from collections import defaultdict


class MemoryConsolidator:

    def __init__(self):

        print(
            "[MemoryConsolidator] Ready"
        )

    # ---------------------------------------------------------
    # CONSOLIDATE
    # ---------------------------------------------------------

    def consolidate(
        self,
        concepts: list,
    ) -> dict:

        clusters = defaultdict(
            lambda: {
                "count": 0,
                "importance": 0.0,
            }
        )

        for concept in concepts:

            if not concept:
                continue

            normalized = (
                str(concept)
                .strip()
            )

            if not normalized:
                continue

            clusters[
                normalized
            ]["count"] += 1

        # -------------------------------------------------
        # IMPORTANCE SCORING
        # -------------------------------------------------

        max_count = 1

        for data in clusters.values():

            if data["count"] > max_count:
                max_count = data["count"]

        for concept, data in clusters.items():

            data["importance"] = round(
                data["count"] / max_count,
                4,
            )

        return dict(clusters)

    # ---------------------------------------------------------
    # TOP CONCEPTS
    # ---------------------------------------------------------

    def top_concepts(
        self,
        clusters: dict,
        limit: int = 10,
    ) -> list:

        ordered = sorted(
            clusters.items(),
            key=lambda x:
                x[1]["importance"],
            reverse=True,
        )

        return ordered[:limit]

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "status": "ready"
        }