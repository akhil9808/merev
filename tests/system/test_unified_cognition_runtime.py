from pprint import pprint

from core.runtime.runtime_brain import (
    RuntimeBrain
)

from core.autonomy.autonomous_thinker import (
    AutonomousThinker
)

from core.daemon.autonomous_cycle import (
    AutonomousCycle
)

from core.daemon.cognition_daemon import (
    CognitionDaemon
)

from core.kernel.kernel_runtime import (
    KernelRuntime
)


print(
    "STARTING UNIFIED COGNITION RUNTIME TEST"
)

# =========================================================
# SHARED KERNEL
# =========================================================

kernel = (
    KernelRuntime()
)

# =========================================================
# SHARED BRAIN
# =========================================================

brain = (
    RuntimeBrain()
)

kernel.register_dependency(
    "runtime_brain",
    brain,
)

# =========================================================
# SHARED THINKER
# =========================================================

thinker = (
    AutonomousThinker(
        brain=brain
    )
)

# =========================================================
# SHARED CYCLE
# =========================================================

cycle = (
    AutonomousCycle(
        thinker=thinker
    )
)

# =========================================================
# DAEMON
# =========================================================

daemon = (
    CognitionDaemon(
        autonomous_cycle=cycle
    )
)

# =========================================================
# RUN
# =========================================================

result = daemon.run_cycle(

    query=
    "improve autonomous cognition",

    goals=[
        "Build Nexora AI OS"
    ]
)

print()
pprint(result)

print()
print(
    "KERNEL STATUS"
)

pprint(
    kernel.status()
)