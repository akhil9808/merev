from functools import lru_cache

from api.http.adapter import HTTPAdapter
from core.kernel.bootstrap.bootstrap import boot


@lru_cache
def get_kernel():
    """
    Return the canonical process-level CognitiveKernel.

    The HTTP dependency layer must consume the canonical bootstrap
    service graph and must not construct a second RuntimeKernel.
    """

    return boot()


@lru_cache
def get_pipeline():
    """
    Return the canonical CognitivePipeline from the bootstrap
    service container.

    HTTP composition must consume the already-created canonical
    pipeline rather than constructing another pipeline.
    """

    kernel = get_kernel()

    pipeline = kernel.container.get(
        "cognitive_pipeline"
    )

    if pipeline is None:
        raise RuntimeError(
            "Canonical cognitive_pipeline is unavailable "
            "from the canonical bootstrap container."
        )

    return pipeline


@lru_cache
def get_http_adapter():
    """
    Return the HTTP adapter over the canonical Nexora service graph.

    The HTTP layer is an application-facing adapter and must not
    construct duplicate runtime, memory, planning, cognitive,
    agent, or tool services.
    """

    kernel = get_kernel()

    kernel_interface = kernel.container.get(
        "kernel_interface"
    )

    if kernel_interface is None:
        raise RuntimeError(
            "Canonical kernel_interface is unavailable "
            "from the canonical bootstrap container."
        )

    return HTTPAdapter(
        kernel_interface=kernel_interface,
    )
