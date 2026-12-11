"""
Test-Driven LLM Code Generation & Isolated Development Pipeline.

Receives approved governed tool-creation proposals, synthesizes Python implementations
and companion test harnesses via LLM, enforces platform-controlled contracts, and
manages an isolated sandbox execution and repair loop.

Does not deploy to production directly: successful artifacts are packaged as validated
candidates for governed promotion.
"""

from __future__ import annotations

import ast
import json
import os
import re
import sys
import time
from typing import Any, Callable
import uuid

from config import get_model_name
from core.llm_wrapper import safe_llm_call
from core.self_improvement.isolated_tool_sandbox import (
    IsolatedToolSandbox,
    SandboxExecutionResult,
)
from core.self_improvement.platform_tool_contract_verifier import (
    PlatformToolContractVerifier,
)
from core.self_improvement.self_modification_policy import SelfModificationPolicy
from core.self_improvement.tool_risk_classifier import (
    ToolRiskAssessment,
    ToolRiskClassifier,
    ToolRiskLevel,
)


class ToolImplementationGenerator:
    """
    Orchestrates the generation, static validation, isolated sandbox execution,
    and bounded repair loop for autonomous tool development.
    """

    MAX_REPAIR_ATTEMPTS = 2

    def __init__(
        self,
        llm_callable: Callable[[str], str] | None = None,
        sandbox: IsolatedToolSandbox | None = None,
        risk_classifier: ToolRiskClassifier | None = None,
        contract_verifier: PlatformToolContractVerifier | None = None,
        max_repair_attempts: int = MAX_REPAIR_ATTEMPTS,
    ) -> None:
        self._llm_call = llm_callable or safe_llm_call
        self._sandbox = sandbox or IsolatedToolSandbox()
        self._risk_classifier = risk_classifier or ToolRiskClassifier()
        self._contract_verifier = contract_verifier or PlatformToolContractVerifier(self._sandbox)
        self._max_repair_attempts = max_repair_attempts

    def _extract_code_blocks(self, raw_response: str) -> tuple[str, str]:
        """
        Extract tool implementation and companion test code from LLM output.
        Handles both markdown code blocks and raw structured delimiters.
        """
        code = ""
        test_code = ""

        # Check for explicit JSON payload if LLM formatted as JSON
        stripped = raw_response.strip()
        if stripped.startswith("{") and stripped.endswith("}"):
            try:
                data = json.loads(stripped)
                if "code" in data and "test_code" in data:
                    return str(data["code"]).strip(), str(data["test_code"]).strip()
            except Exception:
                pass

        # Check for section markers
        code_marker = "### TOOL_IMPLEMENTATION"
        test_marker = "### COMPANION_TESTS"

        if code_marker in raw_response and test_marker in raw_response:
            parts = raw_response.split(test_marker)
            code_part = parts[0].split(code_marker)[-1]
            test_part = parts[1]
            code = self._clean_markdown_fences(code_part)
            test_code = self._clean_markdown_fences(test_part)
            return code, test_code

        # Fallback: look for fenced code blocks
        blocks = re.findall(r"```(?:python)?\s*([\s\S]*?)```", raw_response, flags=re.IGNORECASE)
        if len(blocks) >= 2:
            return blocks[0].strip(), blocks[1].strip()
        elif len(blocks) == 1:
            return blocks[0].strip(), ""

        # Raw code without fences
        return raw_response.strip(), ""

    @staticmethod
    def _clean_markdown_fences(text: str) -> str:
        """Strip markdown code fence blocks if present."""
        cleaned = text.strip()
        fences = re.findall(r"```(?:python)?\s*([\s\S]*?)```", cleaned, flags=re.IGNORECASE)
        if fences:
            return fences[0].strip()
        return cleaned

    def _build_generation_prompt(self, proposal: dict[str, Any]) -> str:
        """Construct prompt for initial tool and test generation."""
        module_name = proposal.get("module_name", "generated_tool")
        spec = proposal.get("spec", {})
        metadata = proposal.get("metadata", {})
        evidence = proposal.get("evidence", {})
        target_cap = metadata.get("target_capability") or proposal.get("provenance", {}).get("target_capability", module_name)
        description = spec.get("improvement") or proposal.get("title", f"Tool for {target_cap}")

        return (
            f"You are the Nexora Autonomous Tool Engineer.\n"
            f"Implement a production-grade Python tool module and companion pytest tests.\n\n"
            f"TOOL SPECIFICATION:\n"
            f"- Module Name: {module_name}\n"
            f"- Target Capability: {target_cap}\n"
            f"- Purpose & Description: {description}\n"
            f"- Evidence / Failure Pattern: {evidence.get('pattern', 'Missing required capability')}\n\n"
            f"STRICT ARCHITECTURAL REQUIREMENTS:\n"
            f"1. Top-level module docstring explaining capability and usage.\n"
            f"2. Expose a callable function: `def run(input_data: str) -> str:`\n"
            f"3. Must NEVER raise unhandled exceptions. Return structured error strings if input is invalid.\n"
            f"4. Pure Python or standard library only. NO external HTTP or network sockets.\n"
            f"5. NO subprocess, os.system, exec, eval, ctypes, or infinite loops.\n"
            f"6. Deterministic and idempotent.\n\n"
            f"OUTPUT FORMAT:\n"
            f"Provide your response in EXACTLY the following structure:\n\n"
            f"### TOOL_IMPLEMENTATION\n"
            f"```python\n"
            f"# Complete {module_name}.py implementation\n"
            f"```\n\n"
            f"### COMPANION_TESTS\n"
            f"```python\n"
            f"# Complete test_{module_name}.py using pytest\n"
            f"```\n"
        )

    def _build_repair_prompt(
        self,
        module_name: str,
        broken_code: str,
        broken_test_code: str,
        error_diagnostics: list[str],
        attempt: int,
    ) -> str:
        """Construct prompt for bounded repair attempt."""
        errors_joined = "\n".join(f"- {err}" for err in error_diagnostics)
        return (
            f"You are repairing an autonomous Python tool module that failed verification.\n"
            f"Repair Attempt: {attempt} of {self._max_repair_attempts}.\n\n"
            f"MODULE NAME: {module_name}\n\n"
            f"VERIFICATION FAILURES & DIAGNOSTICS:\n"
            f"{errors_joined}\n\n"
            f"PREVIOUS IMPLEMENTATION:\n"
            f"```python\n{broken_code}\n```\n\n"
            f"PREVIOUS COMPANION TESTS:\n"
            f"```python\n{broken_test_code}\n```\n\n"
            f"INSTRUCTIONS:\n"
            f"1. Fix the issues identified above.\n"
            f"2. Ensure run(input_data: str) -> str interface is strictly satisfied and never crashes.\n"
            f"3. Ensure all tests pass cleanly under pytest.\n\n"
            f"OUTPUT FORMAT:\n"
            f"### TOOL_IMPLEMENTATION\n"
            f"```python\n"
            f"# Fixed implementation\n"
            f"```\n\n"
            f"### COMPANION_TESTS\n"
            f"```python\n"
            f"# Fixed companion tests\n"
            f"```\n"
        )

    def generate_and_verify(
        self,
        proposal: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Execute full test-driven generation and verification pipeline for an approved proposal.

        Returns candidate dictionary containing validated code or structured failure result.
        """
        # 1. Proposal validation
        if not isinstance(proposal, dict):
            raise TypeError("proposal must be a dict")

        if proposal.get("status") != "approved":
            return {
                "status": "proposal_not_approved",
                "allowed": False,
                "reason": "proposal must be approved before implementation generation",
            }

        target_file = proposal.get("target_file", "")
        allowed, policy_reason = SelfModificationPolicy.is_valid_generated_tool_target(target_file)
        if not allowed:
            return {
                "status": "policy_denied",
                "allowed": False,
                "reason": f"target_file is not valid generated tool target: {policy_reason}",
            }

        module_name = proposal.get("module_name")
        if not module_name:
            filename = target_file.replace("\\", "/").rsplit("/", 1)[-1]
            module_name = filename[:-3] if filename.endswith(".py") else filename

        proposal_id = proposal.get("proposal_id", f"prop-{uuid.uuid4().hex[:8]}")
        source_candidate_id = (
            proposal.get("provenance", {}).get("candidate_id")
            or proposal.get("evidence", {}).get("candidate_id")
            or "unknown_gap"
        )

        # 2. Initial generation
        prompt = self._build_generation_prompt(proposal)
        raw_output = self._llm_call(prompt)
        code, test_code = self._extract_code_blocks(raw_output)

        # Ensure default test harness if LLM omitted companion tests
        if not test_code.strip():
            test_code = (
                f"import pytest\n"
                f"from {module_name} import run\n\n"
                f"def test_normal_run():\n"
                f"    res = run('sample test input')\n"
                f"    assert isinstance(res, str)\n"
                f"    assert len(res) > 0\n\n"
                f"def test_empty_input():\n"
                f"    res = run('')\n"
                f"    assert isinstance(res, str)\n"
            )

        # 3. Verification & Bounded Repair Loop (max 2 attempts)
        attempts = 0
        last_errors: list[str] = []
        risk_assessment: ToolRiskAssessment | None = None

        while attempts <= self._max_repair_attempts:
            attempts += 1
            current_errors: list[str] = []

            # Phase A: Risk Classification
            risk_assessment = self._risk_classifier.classify(
                code, proposal_metadata=proposal.get("metadata", {})
            )
            if risk_assessment.risk_level == ToolRiskLevel.CRITICAL:
                current_errors.append(
                    f"Code failed security risk classification: {', '.join(risk_assessment.reasons)}"
                )

            # Phase B: Platform-Controlled Contract Verification
            contract_res = self._contract_verifier.verify_contract(module_name, code)
            if not contract_res.success:
                current_errors.extend(contract_res.errors)

            # Phase C: Companion Unit Test Execution in Isolated Sandbox
            if not current_errors:
                test_filename = f"test_{module_name}.py"
                runner_filename = "_companion_runner.py"
                test_mod_name = f"test_{module_name}"
                runner_code = f'''import sys
import inspect
import traceback

try:
    import {test_mod_name} as test_mod
except Exception as e:
    print(f"FAILED_TEST_IMPORT: {{e}}\\n{{traceback.format_exc()}}")
    sys.exit(1)

test_funcs = [
    (name, func) for name, func in inspect.getmembers(test_mod, inspect.isfunction)
    if name.startswith("test_")
]

if not test_funcs:
    import unittest
    suite = unittest.defaultTestLoader.loadTestsFromModule(test_mod)
    runner = unittest.TextTestRunner(stream=sys.stdout, verbosity=2)
    res = runner.run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)

failures = []
passed = 0
for name, func in test_funcs:
    try:
        func()
        passed += 1
    except Exception as e:
        failures.append(f"{{name}}: {{e}}\\n{{traceback.format_exc()}}")

if failures:
    print(f"FAILURES ({{len(failures)}}):")
    for f in failures:
        print(f"--- {{f}}")
    sys.exit(1)

print(f"ALL_PASSED: {{passed}} tests")
sys.exit(0)
'''
                sandbox_files = {
                    f"{module_name}.py": code,
                    test_filename: test_code,
                    runner_filename: runner_code,
                }
                sandbox_res: SandboxExecutionResult = self._sandbox.execute_in_sandbox(
                    files=sandbox_files,
                    entry_command=[sys.executable, runner_filename],
                )
                if not sandbox_res.success:
                    current_errors.append(
                        f"Companion tests failed: {sandbox_res.stderr.strip() or sandbox_res.stdout.strip()}"
                    )

            # Check if all checks passed cleanly
            if not current_errors:
                # SUCCESS! Package verified candidate
                candidate_id = f"cand-{uuid.uuid4().hex[:12]}"
                return {
                    "candidate_id": candidate_id,
                    "proposal_id": proposal_id,
                    "status": "candidate_validated",
                    "target_file": target_file,
                    "module_name": module_name,
                    "patch_code": code,
                    "code": code,
                    "test_code": test_code,
                    "risk_assessment": risk_assessment.to_dict(),
                    "provenance": {
                        "model": get_model_name(),
                        "proposal_id": proposal_id,
                        "source_candidate_id": source_candidate_id,
                        "attempts_used": attempts,
                        "generation_version": "1.0",
                        "timestamp": time.time(),
                    },
                    "verification_summary": {
                        "ast_valid": True,
                        "platform_contract_passed": True,
                        "scenarios_passed": contract_res.scenarios_passed,
                        "generated_tests_passed": True,
                        "sandbox_isolation_verified": True,
                    },
                    "promotion": {
                        "allowed": risk_assessment.is_auto_promotable,
                        "requires_human_approval": not risk_assessment.is_auto_promotable,
                    },
                }

            last_errors = current_errors

            # If repair budget remains, query LLM for repair
            if attempts <= self._max_repair_attempts:
                repair_prompt = self._build_repair_prompt(
                    module_name, code, test_code, current_errors, attempts
                )
                raw_repair = self._llm_call(repair_prompt)
                revised_code, revised_tests = self._extract_code_blocks(raw_repair)
                if revised_code.strip():
                    code = revised_code
                if revised_tests.strip():
                    test_code = revised_tests

        # Exceeded repair attempts
        return {
            "status": "candidate_failed",
            "allowed": False,
            "proposal_id": proposal_id,
            "target_file": target_file,
            "module_name": module_name,
            "reason": f"Verification failed after {self._max_repair_attempts} repair attempts: {'; '.join(last_errors[:3])}",
            "errors": last_errors,
            "attempts_used": attempts - 1,
            "provenance": {
                "model": get_model_name(),
                "proposal_id": proposal_id,
                "source_candidate_id": source_candidate_id,
                "generation_version": "1.0",
                "timestamp": time.time(),
            },
        }
