from pprint import pprint

from core.ai_os.persistent_runtime import (
    PersistentRuntime
)


print(
    "STARTING AI OS TEST"
)

runtime = PersistentRuntime()

result = runtime.run(
    "improve autonomous cognition"
)

print()
pprint(result)
