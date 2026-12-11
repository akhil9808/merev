from fastapi import APIRouter

from server.dependencies import (
    get_kernel
)

from core.observability.serialization import (
    safe_serialize
)

router = APIRouter()


@router.get("/active")
def active_runtimes():

    kernel = get_kernel()

    runtimes = []

    active = (
        kernel.active_runtimes()
    )

    for runtime in active:

        runtimes.append(
            safe_serialize(runtime)
        )

    return runtimes