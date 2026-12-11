from core.kernel.shared_state import (
    SharedState
)

from core.kernel.cognition_bus import (
    CognitionBus
)

from core.kernel.dependency_registry import (
    DependencyRegistry
)


class KernelRuntime:

    def __init__(self):

        self.state = (
            SharedState()
        )

        self.bus = (
            CognitionBus()
        )

        self.registry = (
            DependencyRegistry()
        )

        print(
            "[KernelRuntime] Ready"
        )

    # ---------------------------------------------------------
    # REGISTER DEPENDENCY
    # ---------------------------------------------------------

    def register_dependency(
        self,
        name: str,
        dependency,
    ):

        self.registry.register(
            name,
            dependency,
        )

    # ---------------------------------------------------------
    # GET DEPENDENCY
    # ---------------------------------------------------------

    def get_dependency(
        self,
        name: str,
    ):

        return self.registry.get(
            name
        )

    # ---------------------------------------------------------
    # PUBLISH EVENT
    # ---------------------------------------------------------

    def publish_event(
        self,
        event_name: str,
        payload: dict,
    ):

        self.state.add_event({

            "event":
                event_name,

            "payload":
                payload,
        })

        self.bus.publish(
            event_name,
            payload,
        )

    # ---------------------------------------------------------
    # STATUS
    # ---------------------------------------------------------

    def status(
        self,
    ) -> dict:

        return {

            "state":
                self.state.snapshot(),

            "dependencies":
                self.registry.summary(),

            "events":
                len(
                    self.bus.get_history()
                ),
        }