"""
Canonical Bootstrap Entry Point

This module owns the startup sequence of Nexora.

The bootstrap is the application composition root.

Responsibilities:
-----------------
1. Create the canonical ServiceContainer.
2. Construct and register kernel services.
3. Create the CognitiveKernel using the prepared container.
4. Return the initialized kernel.

Service construction must not be duplicated inside
CognitiveKernel.

The module-level boot() function is idempotent for the
lifetime of the current Python process. Repeated calls return
the same canonical CognitiveKernel and service graph.
"""

from core.kernel.service_container import (
    ServiceContainer
)

from core.kernel.cognitive_kernel import (
    CognitiveKernel
)

from core.kernel.bootstrap.service_registration import (
    register_services
)


class Bootstrap:

    """
    Canonical bootstrap controller.
    """

    def __init__(
        self,
    ):

        self.kernel = None
        self.container = None

    def boot(
        self,
    ):

        """
        Build the service graph and initialize the kernel.

        Repeated calls on the same Bootstrap instance return
        the already initialized kernel.
        """

        if self.kernel is not None:
            return self.kernel

        self.container = (
            ServiceContainer()
        )

        register_services(
            self.container
        )

        self.kernel = (
            CognitiveKernel(
                container=self.container
            )
        )

        # ---------------------------------------------------------
        # START SCHEDULER LIFECYCLE
        #
        # RuntimeKernel scheduler polling is started only after
        # the complete canonical service graph has been assembled.
        # ---------------------------------------------------------

        runtime_kernel = (
            self.container.get(
                "runtime_kernel"
            )
        )

        if runtime_kernel is not None:
            started = (
                runtime_kernel.start_scheduler_lifecycle()
            )

            if started:
                print(
                    "[Bootstrap] "
                    "Scheduler lifecycle started"
                )

        return self.kernel


# ---------------------------------------------------------
# CANONICAL PROCESS BOOTSTRAP
# ---------------------------------------------------------

_bootstrap = (
    Bootstrap()
)


def boot():

    """
    Return the canonical process-level CognitiveKernel.

    The module-level Bootstrap instance owns the canonical
    service graph, so repeated boot() calls in the same Python
    process return the same kernel and services.
    """

    return _bootstrap.boot()