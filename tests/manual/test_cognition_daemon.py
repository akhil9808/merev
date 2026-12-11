from pprint import pprint

from core.daemon.cognition_daemon import (
    CognitionDaemon
)


print(
    "STARTING COGNITION DAEMON TEST"
)

daemon = CognitionDaemon()

result = daemon.run_cycle(

    query=
    "improve autonomous semantic cognition",

    goals=[
        "Build Nexora AI OS",
        "Improve persistent cognition",
    ]
)

print()
pprint(result)