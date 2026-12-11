from pprint import pprint

from core.autonomy.recursive_improver import (
    RecursiveImprover
)


print(
    "STARTING RECURSIVE IMPROVER TEST"
)

engine = RecursiveImprover()

result = engine.improve([

    "Memory retrieval quality is low",

    "Semantic extraction depth is weak",
])

print()
pprint(result)