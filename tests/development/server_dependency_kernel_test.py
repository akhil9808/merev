"""
Regression test for canonical server RuntimeKernel sharing.

Validates that:
- get_kernel() returns the cached RuntimeKernel
- get_pipeline() returns the cached CognitivePipeline
- CognitivePipeline uses the same RuntimeKernel instance
"""

from server.dependencies import (
    get_kernel,
    get_pipeline,
)


def run_test():

    kernel_1 = get_kernel()
    kernel_2 = get_kernel()

    pipeline_1 = get_pipeline()
    pipeline_2 = get_pipeline()

    assert (
        kernel_1 is kernel_2
    ), "get_kernel() did not return the cached RuntimeKernel."

    assert (
        pipeline_1 is pipeline_2
    ), "get_pipeline() did not return the cached CognitivePipeline."

    assert (
        pipeline_1.kernel is kernel_1
    ), (
        "CognitivePipeline is not using "
        "the canonical server RuntimeKernel."
    )

    print(
        "PASS: server dependency RuntimeKernel "
        "is shared with CognitivePipeline."
    )


if __name__ == "__main__":
    run_test()