from core.task_engine import StepExecutionRecord


def test_step_execution_record_is_structured():
    record = StepExecutionRecord(
        step_id="step-1",
        step="Create file nexora_demo.txt",
        original_query="Create a file named nexora_demo.txt",
        capability="file_write",
        dependencies=(),
        execution_id="execution-1",
        state="completed",
        success=True,
        output="File created and verified.",
        tool="aifiles_file_write",
        metadata={
            "score_success": True,
        },
    )

    dependency_output = record.as_dependency_output()

    assert dependency_output["step_id"] == "step-1"
    assert dependency_output["step"] == "Create file nexora_demo.txt"
    assert dependency_output["original_query"] == (
        "Create a file named nexora_demo.txt"
    )
    assert dependency_output["capability"] == "file_write"
    assert dependency_output["success"] is True
    assert dependency_output["state"] == "completed"
    assert dependency_output["tool"] == "aifiles_file_write"
    assert dependency_output["output"] == (
        "File created and verified."
    )


def test_dependency_output_is_bounded():
    record = StepExecutionRecord(
        step_id="step-1",
        step="Create file",
        original_query="Create file",
        capability="file_write",
        dependencies=(),
        execution_id="execution-1",
        state="completed",
        success=True,
        output="created",
        tool="aifiles_file_write",
        metadata={
            "internal_only": "should remain metadata",
        },
    )

    output = record.as_dependency_output()

    assert set(output.keys()) == {
        "step_id",
        "step",
        "original_query",
        "capability",
        "dependencies",
        "execution_id",
        "state",
        "success",
        "output",
        "tool",
        "metadata",
    }

    assert output["metadata"]["internal_only"] == (
        "should remain metadata"
    )


def test_dependency_chain_can_reference_prior_step():
    first = StepExecutionRecord(
        step_id="step-1",
        step="Create file",
        original_query="Create then read a file",
        capability="file_write",
        dependencies=(),
        execution_id="execution-1",
        state="completed",
        success=True,
        output=r"D:\Projects\Nexora\nexora_demo.txt",
        tool="aifiles_file_write",
    )

    second = StepExecutionRecord(
        step_id="step-2",
        step="Read file",
        original_query="Create then read a file",
        capability="file_read",
        dependencies=("step-1",),
        execution_id="execution-2",
        state="completed",
        success=True,
        output="Hello from Nexora",
        tool="aifiles_file_read",
    )

    dependency_outputs = {
        first.step_id: first.as_dependency_output(),
    }

    selected = {
        dependency_id: dependency_outputs[dependency_id]
        for dependency_id in second.dependencies
        if dependency_id in dependency_outputs
    }

    assert list(selected.keys()) == ["step-1"]
    assert selected["step-1"]["success"] is True
    assert selected["step-1"]["capability"] == "file_write"
    assert selected["step-1"]["output"].endswith(
        "nexora_demo.txt"
    )


def test_failed_step_does_not_look_successful():
    record = StepExecutionRecord(
        step_id="step-1",
        step="Read missing file",
        original_query="Read a missing file",
        capability="file_read",
        dependencies=(),
        execution_id="execution-1",
        state="failed",
        success=False,
        output="[ERROR] file not found",
        tool="aifiles_file_read",
    )

    output = record.as_dependency_output()

    assert output["success"] is False
    assert output["state"] == "failed"
    assert output["output"] == "[ERROR] file not found"


def test_only_declared_dependencies_are_selected():
    dependency_outputs = {
        "step-1": {
            "step_id": "step-1",
            "success": True,
            "output": "first",
        },
        "step-2": {
            "step_id": "step-2",
            "success": True,
            "output": "second",
        },
        "step-3": {
            "step_id": "step-3",
            "success": True,
            "output": "third",
        },
    }

    declared_dependencies = ("step-1", "step-3")

    selected = {
        dependency_id: dependency_outputs[dependency_id]
        for dependency_id in declared_dependencies
        if dependency_id in dependency_outputs
    }

    assert list(selected.keys()) == [
        "step-1",
        "step-3",
    ]

    assert "step-2" not in selected
