from pprint import pprint

from core.autonomy.autonomous_thinker import (
    AutonomousThinker
)


print(
    "STARTING AUTONOMY RUNTIME TEST"
)

system = AutonomousThinker()

result = system.think_cycle(

    query=
    "improve autonomous memory cognition",

    goals=[
        "Build Nexora AI OS",
        "Improve autonomous reasoning",
    ]
)

print()
pprint(result)