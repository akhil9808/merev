from core.daemon.heartbeat import (
    Heartbeat
)

from core.daemon.cycle_manager import (
    CycleManager
)

from core.daemon.runtime_watchdog import (
    RuntimeWatchdog
)

from core.daemon.thought_logger import (
    ThoughtLogger
)

from core.daemon.state_persister import (
    StatePersister
)

from core.daemon.autonomous_cycle import (
    AutonomousCycle
)


class CognitionDaemon:

    def __init__(

        self,

        autonomous_cycle=None,
    ):

        self.heartbeat = (
            Heartbeat()
        )

        self.cycle_manager = (
            CycleManager()
        )

        self.watchdog = (
            RuntimeWatchdog()
        )

        self.logger = (
            ThoughtLogger()
        )

        self.state = (
            StatePersister()
        )

        self.autonomous_cycle = (
            autonomous_cycle
            if autonomous_cycle
            else AutonomousCycle()
        )

        print(
            "[CognitionDaemon] Ready"
        )

    # ---------------------------------------------------------
    # RUN CYCLE
    # ---------------------------------------------------------

    def run_cycle(
        self,
        query: str,
        goals: list,
    ) -> dict:

        pulse = (
            self.heartbeat.pulse()
        )

        cognition = (
            self.autonomous_cycle.run(
                query=query,
                goals=goals,
            )
        )

        health = (
            self.watchdog.check(
                cognition
            )
        )

        self.logger.log(
            cognition
        )

        self.state.save(
            "last_cognition",
            cognition,
        )

        return {
            "pulse": pulse,
            "health": health,
            "cognition": cognition,
            "logs": self.logger.summary(),
        }