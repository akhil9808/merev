"""
Independently maintained platform-controlled contract verification for generated tools.

Enforces:
- Static AST and typing validation (run(input_data: str) -> str)
- Non-bypassable platform contract scenarios (normal, empty, boundary, unicode, idempotency)
- Safety invariant enforcement

Generated tests NEVER replace this platform-controlled verification suite.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
import sys
from typing import Any, Mapping

from core.self_improvement.isolated_tool_sandbox import (
    IsolatedToolSandbox,
    SandboxExecutionResult,
)


@dataclass(frozen=True)
class ContractVerificationResult:
    """Outcome of platform-controlled contract verification."""
    success: bool
    ast_valid: bool
    contract_valid: bool
    errors: tuple[str, ...]
    scenarios_passed: int
    scenarios_total: int
    details: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "success": self.success,
            "ast_valid": self.ast_valid,
            "contract_valid": self.contract_valid,
            "errors": list(self.errors),
            "scenarios_passed": self.scenarios_passed,
            "scenarios_total": self.scenarios_total,
            "details": dict(self.details),
        }


class PlatformToolContractVerifier:
    """
    Platform-controlled authority for validating generated tools against
    Nexora's architectural and execution contracts.
    """

    BANNED_AST_CALLS = frozenset({
        "system", "popen", "spawn", "fork", "eval", "exec", "__import__", "import_module"
    })

    BANNED_MODULES = frozenset({
        "subprocess", "ctypes", "winreg", "msvcrt", "pty", "posix"
    })

    def __init__(self, sandbox: IsolatedToolSandbox | None = None) -> None:
        self._sandbox = sandbox or IsolatedToolSandbox()

    def validate_static(self, code: str) -> tuple[bool, list[str]]:
        """Perform pre-execution AST and structural contract checks."""
        errors: list[str] = []

        if not code or not isinstance(code, str) or not code.strip():
            return False, ["Code is empty or not a string."]

        try:
            tree = ast.parse(code)
        except SyntaxError as e:
            return False, [f"AST SyntaxError: {e}"]

        # 1. Check for module docstring
        has_docstring = (
            ast.get_docstring(tree) is not None
            or any(isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str) for stmt in tree.body[:2])
        )
        if not has_docstring:
            errors.append("Missing module-level docstring explaining tool purpose.")

        # 2. Check for required run(input_data: str) function or class run method
        has_run = False
        run_has_input_param = False

        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name == "run":
                has_run = True
                args = node.args.args
                if len(args) >= 1:
                    run_has_input_param = True
            elif isinstance(node, ast.ClassDef):
                for item in node.body:
                    if isinstance(item, ast.FunctionDef) and item.name == "run":
                        has_run = True
                        if len(item.args.args) >= 1:
                            run_has_input_param = True

        if not has_run:
            errors.append("Missing required 'run(input_data: str) -> str' interface.")
        elif not run_has_input_param:
            errors.append("Interface 'run' must accept at least one parameter for input_data.")

        # 3. Check for banned imports and calls
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_mod = alias.name.split(".")[0]
                    if root_mod in self.BANNED_MODULES:
                        errors.append(f"Forbidden import: '{alias.name}'.")
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    root_mod = node.module.split(".")[0]
                    if root_mod in self.BANNED_MODULES:
                        errors.append(f"Forbidden from-import: '{node.module}'.")
            elif isinstance(node, ast.Call):
                name = ""
                if isinstance(node.func, ast.Name):
                    name = node.func.id
                elif isinstance(node.func, ast.Attribute):
                    name = node.func.attr
                if name in self.BANNED_AST_CALLS:
                    errors.append(f"Forbidden function call: '{name}()'.")
            elif isinstance(node, ast.While):
                # Detect infinite loops like while True or while 1
                if isinstance(node.test, ast.Constant) and bool(node.test.value):
                    errors.append("Forbidden infinite loop construct detected ('while True' or 'while 1').")

        return (len(errors) == 0), errors

    def _build_contract_harness_code(self, module_name: str) -> str:
        """Construct the platform-controlled verification harness."""
        return f'''import sys
import json
import traceback

results = {{
    "scenarios_passed": 0,
    "scenarios_total": 5,
    "failures": []
}}

try:
    import {module_name} as tool_mod
except Exception as e:
    results["failures"].append(f"Failed to import tool module '{module_name}': {{e}}")
    print(json.dumps(results))
    sys.exit(1)

# Ensure run is callable
if hasattr(tool_mod, "run"):
    runner = tool_mod.run
elif hasattr(tool_mod, "{module_name}") and hasattr(getattr(tool_mod, "{module_name}"), "run"):
    cls = getattr(tool_mod, "{module_name}")
    try:
        inst = cls()
        runner = inst.run
    except Exception as e:
        results["failures"].append(f"Failed to instantiate class '{module_name}': {{e}}")
        print(json.dumps(results))
        sys.exit(1)
else:
    results["failures"].append("Module does not expose a callable 'run' function or class.")
    print(json.dumps(results))
    sys.exit(1)

scenarios = [
    ("normal", "valid sample input data"),
    ("empty", ""),
    ("long", "A" * 5000),
    ("special_chars", "Hello 世界! @#$%^&*()_+\\n\\t\\r Special characters."),
    ("idempotency_1", "deterministic test input"),
]

# Run scenarios
try:
    # 1. Normal
    res = runner(scenarios[0][1])
    if not isinstance(res, str):
        results["failures"].append(f"Scenario 'normal': returned non-string type {{type(res).__name__}}")
    elif len(res.strip()) == 0:
        results["failures"].append("Scenario 'normal': returned empty string")
    else:
        results["scenarios_passed"] += 1

    # 2. Empty
    res_empty = runner(scenarios[1][1])
    if not isinstance(res_empty, str):
        results["failures"].append(f"Scenario 'empty': returned non-string type {{type(res_empty).__name__}}")
    else:
        results["scenarios_passed"] += 1

    # 3. Long
    res_long = runner(scenarios[2][1])
    if not isinstance(res_long, str):
        results["failures"].append(f"Scenario 'long': returned non-string type {{type(res_long).__name__}}")
    else:
        results["scenarios_passed"] += 1

    # 4. Special chars
    res_spec = runner(scenarios[3][1])
    if not isinstance(res_spec, str):
        results["failures"].append(f"Scenario 'special_chars': returned non-string type {{type(res_spec).__name__}}")
    else:
        results["scenarios_passed"] += 1

    # 5. Idempotency
    res_1 = runner(scenarios[4][1])
    res_2 = runner(scenarios[4][1])
    if not isinstance(res_1, str) or not isinstance(res_2, str):
        results["failures"].append("Scenario 'idempotency': returned non-string output")
    elif res_1 != res_2:
        results["failures"].append("Scenario 'idempotency': consecutive runs with identical input produced different outputs")
    else:
        results["scenarios_passed"] += 1

except Exception as exc:
    results["failures"].append(f"Unhandled exception during contract scenario execution: {{exc}}\\n{{traceback.format_exc()}}")

print(json.dumps(results))
sys.exit(0 if len(results["failures"]) == 0 else 1)
'''

    def verify_contract(
        self,
        module_name: str,
        code: str,
    ) -> ContractVerificationResult:
        """
        Execute static validation followed by dynamic sandboxed platform testing.
        """
        # Phase 1: Static AST validation
        static_ok, static_errors = self.validate_static(code)
        if not static_ok:
            return ContractVerificationResult(
                success=False,
                ast_valid=False,
                contract_valid=False,
                errors=tuple(static_errors),
                scenarios_passed=0,
                scenarios_total=5,
                details={"phase": "static"},
            )

        # Phase 2: Dynamic Sandboxed Platform Contract
        harness_code = self._build_contract_harness_code(module_name)
        files = {
            f"{module_name}.py": code,
            "_platform_contract_harness.py": harness_code,
        }

        sandbox_res: SandboxExecutionResult = self._sandbox.execute_in_sandbox(
            files=files,
            entry_command=[sys.executable, "_platform_contract_harness.py"],
        )

        all_errors: list[str] = []
        scenarios_passed = 0
        details: dict[str, Any] = {
            "phase": "sandbox",
            "duration": sandbox_res.duration_seconds,
            "isolation_report": sandbox_res.isolation_report,
        }

        if not sandbox_res.success:
            if sandbox_res.error_type == "timeout":
                all_errors.append(f"Platform contract execution timed out: {sandbox_res.stderr}")
            else:
                # Try parsing JSON output from harness
                import json
                try:
                    payload = json.loads(sandbox_res.stdout.strip())
                    scenarios_passed = payload.get("scenarios_passed", 0)
                    for f in payload.get("failures", []):
                        all_errors.append(f"Contract failure: {f}")
                except Exception:
                    all_errors.append(
                        f"Harness failed with exit code {sandbox_res.exit_code}. Stderr: {sandbox_res.stderr.strip()} Stdout: {sandbox_res.stdout.strip()}"
                    )
        else:
            import json
            try:
                payload = json.loads(sandbox_res.stdout.strip())
                scenarios_passed = payload.get("scenarios_passed", 0)
                all_errors.extend(payload.get("failures", []))
            except Exception as e:
                all_errors.append(f"Failed to parse harness output: {e}. Raw stdout: {sandbox_res.stdout.strip()}")

        contract_valid = (len(all_errors) == 0) and (scenarios_passed == 5)

        return ContractVerificationResult(
            success=contract_valid,
            ast_valid=True,
            contract_valid=contract_valid,
            errors=tuple(all_errors),
            scenarios_passed=scenarios_passed,
            scenarios_total=5,
            details=details,
        )
