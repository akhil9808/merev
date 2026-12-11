from core.kernel.service_container import (
    ServiceContainer
)

from core.kernel.runtime_state import (
    RuntimeState
)


class CognitiveKernel:

    def __init__(
        self,
        container=None,
    ):

        self.container = (
            container
            if container is not None
            else ServiceContainer()
        )

        self.state = (
            RuntimeState()
        )

        print(
            "[CognitiveKernel] Ready"
        )

    # ---------------------------------------------------------
    # THINK
    # ---------------------------------------------------------

    def think(
        self,
        query: str,
    ) -> dict:

        runtime = (
            self.container.get(
                "runtime_brain"
            )
        )

        result = (
            runtime.think(
                query
            )
        )

        self.state.update(
            query,
            result,
        )

        return result

    # ---------------------------------------------------------
    # REFLECT
    # ---------------------------------------------------------

    def reflect(
        self,
    ) -> dict:

        reflection = (
            self.container.get(
                "reflection_engine"
            )
        )

        return reflection.reflect()

    # ---------------------------------------------------------
    # EVOLVE
    # ---------------------------------------------------------

    def evolve(
        self,
        state: dict,
    ) -> dict:

        evolution = (
            self.container.get(
                "evolution_engine"
            )
        )

        runtime_dispatcher = (
            self.container.get(
                "runtime_dispatcher"
            )
        )

        if runtime_dispatcher is None:
            raise RuntimeError(
                "Canonical RuntimeDispatcher is unavailable "
                "for governed evolution execution."
            )

        evo_result = (
            evolution.evolve(
                state
            )
        )

        execution_result = (
            runtime_dispatcher.execute_improvements(
                evo_result[
                    "improvements"
                ]
        )
        )

        return {
            "evolution":
                evo_result,

            "execution":
                execution_result,
        }

    # ---------------------------------------------------------
    # STATUS
    # ---------------------------------------------------------

    def status(
        self,
    ) -> dict:

        return {
            "runtime":
                self.state.snapshot(),

            "services":
                self.container.summary(),
        }

    # ---------------------------------------------------------
    # SHUTDOWN
    # ---------------------------------------------------------

    def shutdown(
        self,
        *,
        timeout=None,
    ) -> bool:
        """
        Stop runtime-owned background lifecycle work cleanly.

        Stops RuntimeKernel scheduler poller and EventBus worker threads.
        Returns True only if all managed subsystems shut down cleanly.
        """
        rk_ok = True
        runtime_kernel = self.container.get("runtime_kernel")
        if runtime_kernel is not None:
            rk_ok = bool(runtime_kernel.shutdown(timeout=timeout))

        eb_ok = True
        event_bus = self.container.get("event_bus")
        if event_bus is not None and callable(getattr(event_bus, "shutdown", None)):
            eb_ok = bool(event_bus.shutdown(timeout=timeout))

        return rk_ok and eb_ok
