import os
import sys
import time

sys.path.insert(
    0,
    os.path.abspath(
        os.path.join(
            os.path.dirname(__file__),
            "..",
            ".."
        )
    )
)

from core.runtime.runtime_executor import (
    RuntimeExecutor
)

from core.runtime.runtime_kernel import (
    RuntimeKernel
)


print("STARTING EXECUTOR TEST")

kernel = RuntimeKernel()

kernel.boot()

executor = RuntimeExecutor(
    kernel
)


# ---------------------------------------------------------
# SUCCESS TASK
# ---------------------------------------------------------

def successful_task(runtime):

    print("\nTASK RUNNING")
    print(runtime.to_dict())

    time.sleep(1)

    return {
        "message": "task completed"
    }


# ---------------------------------------------------------
# FAILED TASK
# ---------------------------------------------------------

def failed_task(runtime):

    print("\nFAILING TASK")

    time.sleep(1)

    raise Exception(
        "Intentional failure"
    )


# ---------------------------------------------------------
# RUN SUCCESS
# ---------------------------------------------------------

success_result = executor.execute(
    "semantic_agent",
    successful_task,
    metadata={
        "source": "executor_test"
    }
)

print("\nSUCCESS RESULT")
print(success_result)


# ---------------------------------------------------------
# RUN FAILURE
# ---------------------------------------------------------

failure_result = executor.execute(
    "broken_agent",
    failed_task,
    metadata={
        "source": "executor_test"
    }
)

print("\nFAILURE RESULT")
print(failure_result)
