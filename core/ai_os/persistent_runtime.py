from core.kernel.cognitive_kernel import (
    CognitiveKernel
)

from core.ai_os.lifecycle_manager import (
    LifecycleManager
)

from core.ai_os.autonomous_scheduler import (
    AutonomousScheduler
)

from core.ai_os.system_supervisor import (
    SystemSupervisor
)


class PersistentRuntime:

    def __init__(self):

        self.kernel = (
            CognitiveKernel()
        )

        self.lifecycle = (
            LifecycleManager()
        )

        self.scheduler = (
            AutonomousScheduler()
        )

        self.supervisor = (
            SystemSupervisor()
        )

        print(
            "[PersistentRuntime] Ready"
        )

    def run(
        self,
        query: str,
    ) -> dict:

        thought = (
            self.kernel.think(
                query
            )
        )

        status = (
            self.supervisor.supervise()
        )

        return {
            "thought": thought,
            "system_status": status,
            "lifecycle": self.lifecycle.status(),
        }
