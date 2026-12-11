from core.execution.bounded_react import (
    BoundedReActController,
    ReActObservation,
)


def test_success_stops_without_retry():
    calls = []

    def executor(context):
        calls.append(dict(context))
        return {
            "success": True,
            "retryable": False,
            "output": "verified",
            "execution_state": "COMPLETED",
            "execution_id": "exec-1",
        }

    controller = BoundedReActController(max_attempts=2)

    result = controller.run(
        executor=executor,
        retry_decider=lambda observation: True,
        initial_context={"planned_step_id": "step-1"},
    )

    assert result.success is True
    assert result.attempts == 1
    assert len(calls) == 1
    assert calls[0]["planned_step_id"] == "step-1"


def test_retry_is_bounded_and_receives_previous_observation():
    calls = []

    def executor(context):
        calls.append(dict(context))

        if len(calls) == 1:
            return {
                "success": False,
                "retryable": True,
                "output": "temporary failure",
                "execution_state": "FAILED",
                "execution_id": "exec-1",
            }

        return {
            "success": True,
            "retryable": False,
            "output": "recovered",
            "execution_state": "COMPLETED",
            "execution_id": "exec-2",
        }

    controller = BoundedReActController(max_attempts=2)

    result = controller.run(
        executor=executor,
        retry_decider=lambda observation: observation.retryable,
        initial_context={
            "planned_step_id": "step-1",
            "capability": "file_read",
        },
    )

    assert result.success is True
    assert result.attempts == 2
    assert len(calls) == 2

    assert calls[1]["planned_step_id"] == "step-1"
    assert calls[1]["capability"] == "file_read"
    assert calls[1]["previous_observation"]["attempt"] == 1
    assert calls[1]["previous_observation"]["success"] is False


def test_non_retryable_failure_does_not_retry():
    calls = []

    def executor(context):
        calls.append(dict(context))
        return {
            "success": False,
            "retryable": False,
            "output": "authorization denied",
            "execution_state": "POLICY_REJECTED",
        }

    controller = BoundedReActController(max_attempts=5)

    result = controller.run(
        executor=executor,
        retry_decider=lambda observation: True,
    )

    assert result.success is False
    assert result.attempts == 1
    assert len(calls) == 1


def test_retry_decider_can_stop_retry():
    calls = []

    def executor(context):
        calls.append(dict(context))
        return {
            "success": False,
            "retryable": True,
            "output": "not recoverable by this policy",
        }

    controller = BoundedReActController(max_attempts=5)

    result = controller.run(
        executor=executor,
        retry_decider=lambda observation: False,
    )

    assert result.success is False
    assert result.attempts == 1
    assert len(calls) == 1


def test_max_attempts_is_hard_bound():
    calls = []

    def executor(context):
        calls.append(dict(context))
        return {
            "success": False,
            "retryable": True,
            "output": f"failure-{len(calls)}",
        }

    controller = BoundedReActController(max_attempts=2)

    result = controller.run(
        executor=executor,
        retry_decider=lambda observation: True,
    )

    assert result.success is False
    assert result.attempts == 2
    assert len(calls) == 2


def test_observation_contract_is_structured():
    observation = ReActObservation(
        attempt=1,
        success=False,
        retryable=True,
        output="observe me",
        execution_state="FAILED",
        execution_id="exec-1",
        metadata={
            "tool": "aifiles_file_read",
        },
    )

    assert observation.attempt == 1
    assert observation.success is False
    assert observation.retryable is True
    assert observation.output == "observe me"
    assert observation.execution_state == "FAILED"
    assert observation.execution_id == "exec-1"
    assert observation.metadata["tool"] == "aifiles_file_read"
