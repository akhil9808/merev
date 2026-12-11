from pprint import pprint

from core.metacognition.meta_reasoner import (
    MetaReasoner
)


print(
    "STARTING METACOGNITION TEST"
)

reasoner = (
    MetaReasoner()
)

result = reasoner.reason(

    cognition_result={

        "thought": {

            "memory_results": [],

            "query_concepts": [],

            "synthesis": {
                "concepts": [],
            }
        }
    },

    capabilities=[
        "persistent cognition",
        "autonomous reflection",
    ]
)

print()
pprint(result)