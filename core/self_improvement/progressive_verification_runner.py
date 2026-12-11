"""
Nexora AI Operating System — Progressive Verification Runner.

Orchestrates Layers 1–7 of the Phase 3 cognitive subsystem verification pipeline:
- Layer 1: Syntax & Structural Validation
- Layer 2: Static Security Analysis (zero-privilege, banned AST calls)
- Layer 3: Public Contract & Compatibility Verification
- Layer 4: Candidate-Specific Unit Tests
- Layer 5: Subsystem Integration Tests
- Layer 6: Self-Improvement Regression Tests
- Layer 7: Phase 4 Runtime Tests

Invariants:
- A passing unit-test suite alone NEVER authorizes a core subsystem upgrade.
- Verification results are bound cryptographically to the exact artifact SHA-256.
- Any change to candidate code invalidates all prior verification evidence.
- Successful completion yields eligibility for separate governance review only;
  it never promotes or activates code.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

from core.self_improvement.candidate_workspace_manager import (
    CandidateArtifact,
    CandidateStatus,
    CandidateWorkspaceManager,
)
from core.self_improvement.dependency_impact_analyzer import (
    DependencyImpactAnalyzer,
    DependencyImpactReport,
)
from core.self_improvement.platform_tool_contract_verifier import (
    PlatformToolContractVerifier,
)
from core.self_improvement.semantic_compatibility_validator import (
    SemanticCompatibilityValidator,
)
from core.self_improvement.subsystem_isolation_runner import (
    IsolatedExecutionResult,
    SubsystemIsolationRunner,
)
from core.self_improvement.subsystem_shadow_evaluator import (
    ShadowEvaluationReport,
    SubsystemShadowEvaluator,
)


@dataclass(frozen=True)
class LayerResult:
    """Result of an individual verification layer."""
    layer_number: int
    layer_name: str
    passed: bool
    command_executed: str | None
    exit_code: int | None
    test_count: int
    duration_seconds: float
    details: Mapping[str, Any] = field(default_factory=dict)
    error_message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "layer_number": self.layer_number,
            "layer_name": self.layer_name,
            "passed": self.passed,
            "command_executed": self.command_executed,
            "exit_code": self.exit_code,
            "test_count": self.test_count,
            "duration_seconds": self.duration_seconds,
            "details": dict(self.details),
            "error_message": self.error_message,
        }


@dataclass(frozen=True)
class VerificationReport:
    """Consolidated verification certificate for Layers 1–8."""
    candidate_id: str
    target_subsystem: str
    candidate_sha256: str
    layers: tuple[LayerResult, ...]
    all_layers_passed: bool
    eligible_for_governance_review: bool
    dependency_report: Mapping[str, Any]
    verified_at: str
    environment_limitations: tuple[str, ...]
    environment_versions: Mapping[str, str] = field(default_factory=dict)
    shadow_report: Mapping[str, Any] = field(default_factory=dict)
    certificate_id: str = field(default_factory=lambda: f"cert-{hashlib.sha256(str(datetime.now()).encode()).hexdigest()[:16]}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "certificate_id": self.certificate_id,
            "candidate_id": self.candidate_id,
            "target_subsystem": self.target_subsystem,
            "candidate_sha256": self.candidate_sha256,
            "layers": [layer.to_dict() for layer in self.layers],
            "all_layers_passed": self.all_layers_passed,
            "eligible_for_governance_review": self.eligible_for_governance_review,
            "dependency_report": dict(self.dependency_report),
            "shadow_report": dict(self.shadow_report),
            "verified_at": self.verified_at,
            "environment_limitations": list(self.environment_limitations),
            "environment_versions": dict(self.environment_versions),
        }


class ProgressiveVerificationRunner:
    """
    Executes Layers 1–7 and produces cryptographic verification certificates.
    """

    BANNED_SECURITY_CALLS = frozenset({
        "eval", "exec", "compile", "open", "file", "__import__", "importlib",
        "system", "popen", "spawn", "fork", "kill", "remove", "unlink", "rmdir",
    })

    BANNED_SECURITY_MODULES = frozenset({
        "ctypes", "socket", "urllib", "requests", "http", "subprocess",
        "multiprocessing", "threading", "winreg", "msvcrt", "shutil",
    })

    def __init__(
        self,
        workspace_manager: CandidateWorkspaceManager | None = None,
        impact_analyzer: DependencyImpactAnalyzer | None = None,
        isolation_runner: SubsystemIsolationRunner | None = None,
    ) -> None:
        self.workspace_manager = workspace_manager or CandidateWorkspaceManager()
        self.impact_analyzer = impact_analyzer or DependencyImpactAnalyzer()
        self.isolation_runner = isolation_runner or SubsystemIsolationRunner()
        self.semantic_validator = SemanticCompatibilityValidator()

    def run_layers_1_to_7(
        self,
        candidate_artifact: CandidateArtifact,
        stop_on_first_failure: bool = True,
        allow_controlled_mock_runner: bool = False,
    ) -> VerificationReport:
        """
        Execute Layers 1 through 7 progressively.
        Verifies exact artifact hash before, during, and after each layer.
        """
        now = datetime.now(timezone.utc).isoformat()
        cand_path = Path(candidate_artifact.candidate_file_path)

        # -------------------------------------------------------------
        # HASH INTEGRITY & IMMUTABILITY CHECK
        # -------------------------------------------------------------
        current_hash = self.workspace_manager.compute_file_hash(cand_path)
        if current_hash != candidate_artifact.candidate_sha256:
            # File modified! Invalidate and reject immediately
            self.workspace_manager.update_verification_status(
                candidate_artifact.candidate_id,
                {"error": "Hash mismatch: candidate altered prior to verification"},
                passed=False,
            )
            raise ValueError(
                f"Candidate code hash altered: expected {candidate_artifact.candidate_sha256}, "
                f"found {current_hash}. Verification aborted."
            )

        candidate_code = cand_path.read_text(encoding="utf-8")
        layers_results: list[LayerResult] = []
        env_limitations: list[str] = []

        # Record environment versions
        env_versions = {
            "python": sys.version.split()[0],
            "platform": sys.platform,
        }
        profile = self.isolation_runner.get_isolation_profile()
        env_versions["isolation_type"] = profile.runtime_type
        if profile.limitations:
            env_limitations.extend(profile.limitations)

        # =============================================================
        # LAYER 1: Syntax & Structural Validation
        # =============================================================
        l1_start = datetime.now()
        l1_passed = False
        l1_error = None
        l1_details: dict[str, Any] = {}

        try:
            tree = ast.parse(candidate_code, filename=cand_path.name)
            l1_details["node_count"] = sum(1 for _ in ast.walk(tree))
            l1_passed = True
        except SyntaxError as e:
            l1_error = f"AST SyntaxError: {e}"

        layers_results.append(
            LayerResult(
                layer_number=1,
                layer_name="Syntax & Structural Validation",
                passed=l1_passed,
                command_executed=None,
                exit_code=0 if l1_passed else 1,
                test_count=1,
                duration_seconds=round((datetime.now() - l1_start).total_seconds(), 4),
                details=l1_details,
                error_message=l1_error,
            )
        )

        if not l1_passed and stop_on_first_failure:
            return self._build_report(candidate_artifact, layers_results, env_limitations, env_versions, now, None)

        # =============================================================
        # LAYER 2: Static Security Analysis
        # =============================================================
        l2_start = datetime.now()
        l2_errors: list[str] = []

        for node in ast.walk(tree):
            # Check forbidden function calls
            if isinstance(node, ast.Call):
                name = ""
                is_os_call = False
                if isinstance(node.func, ast.Name):
                    name = node.func.id
                elif isinstance(node.func, ast.Attribute):
                    name = node.func.attr
                    if isinstance(node.func.value, ast.Name) and node.func.value.id in ("os", "shutil"):
                        is_os_call = True
                if name in self.BANNED_SECURITY_CALLS:
                    if name == "remove" and not is_os_call and isinstance(node.func, ast.Attribute):
                        pass  # Standard collection method (e.g. set.remove, list.remove)
                    else:
                        l2_errors.append(f"Forbidden security call detected: '{name}' at line {node.lineno}")

            # Check forbidden module imports
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    if root in self.BANNED_SECURITY_MODULES:
                        l2_errors.append(f"Forbidden module import: '{root}' at line {node.lineno}")

            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    root = node.module.split(".")[0]
                    if root in self.BANNED_SECURITY_MODULES:
                        l2_errors.append(f"Forbidden from-import module: '{root}' at line {node.lineno}")

        l2_passed = len(l2_errors) == 0
        layers_results.append(
            LayerResult(
                layer_number=2,
                layer_name="Static Security Analysis",
                passed=l2_passed,
                command_executed=None,
                exit_code=0 if l2_passed else 1,
                test_count=1,
                duration_seconds=round((datetime.now() - l2_start).total_seconds(), 4),
                details={"violations_found": len(l2_errors)},
                error_message="; ".join(l2_errors) if l2_errors else None,
            )
        )

        if not l2_passed and stop_on_first_failure:
            return self._build_report(candidate_artifact, layers_results, env_limitations, env_versions, now, None)

        # =============================================================
        # LAYER 3: Public Contract & Compatibility Verification
        # =============================================================
        l3_start = datetime.now()
        dep_report = self.impact_analyzer.analyze(
            candidate_artifact.target_subsystem,
            candidate_code,
        )

        l3_passed = dep_report.can_proceed_to_testing
        l3_error = None
        if not l3_passed:
            l3_error = f"Contract breaks detected ({len(dep_report.breaking_changes)}): " + "; ".join(dep_report.breaking_changes[:3])

        layers_results.append(
            LayerResult(
                layer_number=3,
                layer_name="Contract & Interface Compatibility",
                passed=l3_passed,
                command_executed=None,
                exit_code=0 if l3_passed else 1,
                test_count=len(dep_report.public_interfaces_baseline),
                duration_seconds=round((datetime.now() - l3_start).total_seconds(), 4),
                details={
                    "risk_level": dep_report.risk_level,
                    "breaking_count": len(dep_report.breaking_changes),
                    "direct_dependants": len(dep_report.direct_dependants),
                },
                error_message=l3_error,
            )
        )

        if not l3_passed and stop_on_first_failure:
            return self._build_report(candidate_artifact, layers_results, env_limitations, env_versions, now, dep_report)

        # =============================================================
        # LAYERS 4–7: Isolated Dynamic Execution
        # =============================================================
        dynamic_layers = [
            (4, "Candidate-Specific Unit Tests", list(dep_report.required_test_suites[:1]) or ["tests/"]),
            (5, "Subsystem Integration Tests", list(dep_report.required_test_suites[1:2]) or ["tests/"]),
            (6, "Self-Improvement Regression Suite", ["tests/self_improvement/"]),
            (7, "Phase 4 Runtime Capability Suite", ["tests/phase4/"]),
        ]

        for layer_num, layer_title, target_suites in dynamic_layers:
            layer_start = datetime.now()
            cmd = ["python", "-m", "pytest", *target_suites, "-q"]

            exec_res = self.isolation_runner.run_isolated(
                command=cmd,
                candidate_file_path=cand_path,
                target_subsystem=candidate_artifact.target_subsystem,
                allow_controlled_mock=allow_controlled_mock_runner,
            )

            # Re-verify hash after command execution
            post_exec_hash = self.workspace_manager.compute_file_hash(cand_path)
            if post_exec_hash != candidate_artifact.candidate_sha256:
                raise ValueError("Candidate artifact was mutated during test execution! Aborting.")

            layers_results.append(
                LayerResult(
                    layer_number=layer_num,
                    layer_name=layer_title,
                    passed=exec_res.success,
                    command_executed=" ".join(cmd),
                    exit_code=exec_res.exit_code,
                    test_count=len(target_suites),
                    duration_seconds=round((datetime.now() - layer_start).total_seconds(), 4),
                    details={
                        "isolation_used": exec_res.isolation_used,
                        "stdout_preview": exec_res.stdout[:200],
                    },
                    error_message=exec_res.error_message,
                )
            )

            if not exec_res.success and stop_on_first_failure:
                break

        return self._build_report(candidate_artifact, layers_results, env_limitations, env_versions, now, dep_report)

    def run_layers_1_to_8(
        self,
        candidate_artifact: CandidateArtifact,
        stop_on_first_failure: bool = True,
        allow_controlled_mock_runner: bool = False,
        shadow_evaluator: SubsystemShadowEvaluator | None = None,
    ) -> VerificationReport:
        """
        Execute all 8 progressive verification layers:
        - Layer 1: Syntax & Static Analysis
        - Layer 2: Contract Compatibility
        - Layer 3: Deterministic Unit & Subsystem Tests
        - Layer 4: Integration Regression Tests
        - Layer 5: Sandboxed Security & Isolation Test
        - Layer 6: Shadow Evaluation Benchmark
        - Layer 7: Architectural Invariant Verification
        - Layer 8: Governance & Provenance Validation
        """
        now = datetime.now(timezone.utc).isoformat()
        cand_path = Path(candidate_artifact.candidate_file_path)

        # -------------------------------------------------------------
        # HASH INTEGRITY & IMMUTABILITY CHECK
        # -------------------------------------------------------------
        current_hash = self.workspace_manager.compute_file_hash(cand_path)
        if current_hash != candidate_artifact.candidate_sha256:
            self.workspace_manager.update_verification_status(
                candidate_artifact.candidate_id,
                {"error": "Hash mismatch: candidate altered prior to verification"},
                passed=False,
            )
            raise ValueError(
                f"Candidate code hash altered: expected {candidate_artifact.candidate_sha256}, "
                f"found {current_hash}. Verification aborted."
            )

        candidate_code = cand_path.read_text(encoding="utf-8")
        layers_results: list[LayerResult] = []
        env_limitations: list[str] = []

        env_versions = {
            "python": sys.version.split()[0],
            "platform": sys.platform,
        }
        profile = self.isolation_runner.get_isolation_profile()
        env_versions["isolation_type"] = profile.runtime_type
        if profile.limitations:
            env_limitations.extend(profile.limitations)

        # =============================================================
        # LAYER 1: Syntax & Static Analysis
        # =============================================================
        l1_start = datetime.now()
        l1_passed = False
        l1_error = None
        l1_details: dict[str, Any] = {}

        try:
            tree = ast.parse(candidate_code, filename=cand_path.name)
            l1_details["node_count"] = sum(1 for _ in ast.walk(tree))
            l1_passed = True
        except SyntaxError as e:
            l1_error = f"AST SyntaxError: {e}"

        layers_results.append(
            LayerResult(
                layer_number=1,
                layer_name="Syntax & Static Analysis",
                passed=l1_passed,
                command_executed=None,
                exit_code=0 if l1_passed else 1,
                test_count=1,
                duration_seconds=round((datetime.now() - l1_start).total_seconds(), 4),
                details=l1_details,
                error_message=l1_error,
            )
        )
        if not l1_passed and stop_on_first_failure:
            return self._build_report(candidate_artifact, layers_results, env_limitations, env_versions, now, None)

        # =============================================================
        # LAYER 2: Contract Compatibility
        # =============================================================
        l2_start = datetime.now()
        dep_report = self.impact_analyzer.analyze(
            candidate_artifact.target_subsystem,
            candidate_code,
        )
        l2_passed = dep_report.can_proceed_to_testing
        l2_error = None
        if not l2_passed:
            l2_error = f"Contract breaks detected ({len(dep_report.breaking_changes)}): " + "; ".join(dep_report.breaking_changes[:3])

        layers_results.append(
            LayerResult(
                layer_number=2,
                layer_name="Contract Compatibility",
                passed=l2_passed,
                command_executed=None,
                exit_code=0 if l2_passed else 1,
                test_count=len(dep_report.public_interfaces_baseline),
                duration_seconds=round((datetime.now() - l2_start).total_seconds(), 4),
                details={
                    "risk_level": dep_report.risk_level,
                    "breaking_count": len(dep_report.breaking_changes),
                    "direct_dependants": len(dep_report.direct_dependants),
                },
                error_message=l2_error,
            )
        )
        if not l2_passed and stop_on_first_failure:
            return self._build_report(candidate_artifact, layers_results, env_limitations, env_versions, now, dep_report)

        # =============================================================
        # LAYER 3: Deterministic Unit & Subsystem Tests
        # =============================================================
        l3_start = datetime.now()
        l3_suites = ["tests/learning/test_adaptive_planning_and_evaluation.py"]
        l3_cmd = ["python", "-m", "pytest", *l3_suites, "-q"]
        l3_res = self.isolation_runner.run_isolated(
            command=l3_cmd,
            candidate_file_path=cand_path,
            target_subsystem=candidate_artifact.target_subsystem,
            allow_controlled_mock=allow_controlled_mock_runner,
        )
        post_l3_hash = self.workspace_manager.compute_file_hash(cand_path)
        if post_l3_hash != candidate_artifact.candidate_sha256:
            raise ValueError("Candidate artifact was mutated during Layer 3 execution! Aborting.")

        layers_results.append(
            LayerResult(
                layer_number=3,
                layer_name="Deterministic Unit & Subsystem Tests",
                passed=l3_res.success,
                command_executed=" ".join(l3_cmd),
                exit_code=l3_res.exit_code,
                test_count=len(l3_suites),
                duration_seconds=round((datetime.now() - l3_start).total_seconds(), 4),
                details={"isolation_used": l3_res.isolation_used, "stdout": l3_res.stdout[:150]},
                error_message=l3_res.error_message,
            )
        )
        if not l3_res.success and stop_on_first_failure:
            return self._build_report(candidate_artifact, layers_results, env_limitations, env_versions, now, dep_report)

        # =============================================================
        # LAYER 4: Integration Regression Tests
        # =============================================================
        l4_start = datetime.now()
        l4_suites = ["tests/self_improvement/test_candidate_isolation_and_verification.py"]
        l4_cmd = ["python", "-m", "pytest", *l4_suites, "-q"]
        l4_res = self.isolation_runner.run_isolated(
            command=l4_cmd,
            candidate_file_path=cand_path,
            target_subsystem=candidate_artifact.target_subsystem,
            allow_controlled_mock=allow_controlled_mock_runner,
        )
        post_l4_hash = self.workspace_manager.compute_file_hash(cand_path)
        if post_l4_hash != candidate_artifact.candidate_sha256:
            raise ValueError("Candidate artifact was mutated during Layer 4 execution! Aborting.")

        layers_results.append(
            LayerResult(
                layer_number=4,
                layer_name="Integration Regression Tests",
                passed=l4_res.success,
                command_executed=" ".join(l4_cmd),
                exit_code=l4_res.exit_code,
                test_count=len(l4_suites),
                duration_seconds=round((datetime.now() - l4_start).total_seconds(), 4),
                details={"isolation_used": l4_res.isolation_used, "stdout": l4_res.stdout[:150]},
                error_message=l4_res.error_message,
            )
        )
        if not l4_res.success and stop_on_first_failure:
            return self._build_report(candidate_artifact, layers_results, env_limitations, env_versions, now, dep_report)

        # =============================================================
        # LAYER 5: Sandboxed Security & Isolation Test
        # =============================================================
        l5_start = datetime.now()
        l5_errors: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = ""
                is_os_call = False
                if isinstance(node.func, ast.Name):
                    name = node.func.id
                elif isinstance(node.func, ast.Attribute):
                    name = node.func.attr
                    if isinstance(node.func.value, ast.Name) and node.func.value.id in ("os", "shutil"):
                        is_os_call = True
                if name in self.BANNED_SECURITY_CALLS:
                    if name == "remove" and not is_os_call and isinstance(node.func, ast.Attribute):
                        pass  # Standard collection method (e.g. set.remove, list.remove)
                    else:
                        l5_errors.append(f"Forbidden security call detected: '{name}' at line {node.lineno}")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    if root in self.BANNED_SECURITY_MODULES:
                        l5_errors.append(f"Forbidden module import: '{root}' at line {node.lineno}")
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    root = node.module.split(".")[0]
                    if root in self.BANNED_SECURITY_MODULES:
                        l5_errors.append(f"Forbidden from-import module: '{root}' at line {node.lineno}")

        # Check isolation profile
        if not profile.is_available and not allow_controlled_mock_runner:
            l5_errors.append(f"OS-level container isolation is unavailable: {profile.limitations[0] if profile.limitations else 'none'}")

        l5_passed = len(l5_errors) == 0
        layers_results.append(
            LayerResult(
                layer_number=5,
                layer_name="Sandboxed Security & Isolation Test",
                passed=l5_passed,
                command_executed=None,
                exit_code=0 if l5_passed else 1,
                test_count=len(self.BANNED_SECURITY_CALLS) + len(self.BANNED_SECURITY_MODULES),
                duration_seconds=round((datetime.now() - l5_start).total_seconds(), 4),
                details={"security_violations": len(l5_errors), "isolation_runtime": profile.runtime_type},
                error_message="; ".join(l5_errors) if l5_errors else None,
            )
        )
        if not l5_passed and stop_on_first_failure:
            return self._build_report(candidate_artifact, layers_results, env_limitations, env_versions, now, dep_report)

        # =============================================================
        # LAYER 6: Shadow Evaluation Benchmark
        # =============================================================
        l6_start = datetime.now()
        evaluator = shadow_evaluator or SubsystemShadowEvaluator()
        shadow_eval_report = evaluator.evaluate_candidate(candidate_artifact)
        l6_passed = (
            not shadow_eval_report.regression_detected and
            shadow_eval_report.candidate_superior and
            shadow_eval_report.scenarios_passed == shadow_eval_report.scenarios_evaluated
        )

        layers_results.append(
            LayerResult(
                layer_number=6,
                layer_name="Shadow Evaluation Benchmark",
                passed=l6_passed,
                command_executed=None,
                exit_code=0 if l6_passed else 1,
                test_count=shadow_eval_report.scenarios_evaluated,
                duration_seconds=round((datetime.now() - l6_start).total_seconds(), 4),
                details={
                    "scenarios_passed": shadow_eval_report.scenarios_passed,
                    "regression_detected": shadow_eval_report.regression_detected,
                    "candidate_superior": shadow_eval_report.candidate_superior,
                    "completeness_delta": round((shadow_eval_report.overall_candidate_completeness - shadow_eval_report.overall_baseline_completeness) * 100, 1),
                    "constraint_compliance_delta": round((shadow_eval_report.overall_candidate_constraint_compliance - shadow_eval_report.overall_baseline_constraint_compliance) * 100, 1),
                },
                error_message=None if l6_passed else f"Shadow evaluation failed: {shadow_eval_report.summary}",
            )
        )
        if not l6_passed and stop_on_first_failure:
            return self._build_report(candidate_artifact, layers_results, env_limitations, env_versions, now, dep_report, shadow_eval_report.to_dict())

        # =============================================================
        # LAYER 7: Architectural Invariant Verification
        # =============================================================
        l7_start = datetime.now()
        l7_errors: list[str] = []

        # Invariant 1: Plan and PlanStep must be dataclass(frozen=True)
        class_defs = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)}
        for req_cls in ("Plan", "PlanStep"):
            if req_cls not in class_defs:
                l7_errors.append(f"Missing required canonical dataclass: '{req_cls}'")
            else:
                has_frozen = False
                for dec in class_defs[req_cls].decorator_list:
                    if isinstance(dec, ast.Call):
                        for kw in dec.keywords:
                            if kw.arg == "frozen" and getattr(kw.value, "value", None) is True:
                                has_frozen = True
                if not has_frozen:
                    l7_errors.append(f"Class '{req_cls}' must be decorated with @dataclass(frozen=True)")

        # Invariant 2: PlanningEngine must not directly import tool execution or side-effect engines
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if any(alias.name.startswith(p) for p in ("tools.", "core.kernel.execution", "subprocess")):
                        l7_errors.append(f"Architectural invariant violation: Direct tool execution import '{alias.name}'")
            elif isinstance(node, ast.ImportFrom):
                if node.module and any(node.module.startswith(p) for p in ("tools", "core.kernel.execution", "subprocess")):
                    l7_errors.append(f"Architectural invariant violation: Direct tool execution import from '{node.module}'")

        # Invariant 3: PlanningEngine must implement canonical methods
        pe_cls = class_defs.get("PlanningEngine")
        if not pe_cls:
            l7_errors.append("Missing 'PlanningEngine' class definition")
        else:
            methods = {m.name for m in pe_cls.body if isinstance(m, ast.FunctionDef)}
            required_methods = {
                "plan", "formulate_plan", "validate_plan", "validate_plan_coherence",
                "assess_task_complexity", "prepare_plan", "estimate_plan_cost",
            }
            missing_m = required_methods - methods
            if missing_m:
                l7_errors.append(f"Missing required PlanningEngine methods: {sorted(missing_m)}")

        l7_passed = len(l7_errors) == 0
        layers_results.append(
            LayerResult(
                layer_number=7,
                layer_name="Architectural Invariant Verification",
                passed=l7_passed,
                command_executed=None,
                exit_code=0 if l7_passed else 1,
                test_count=len(required_methods) + 2,
                duration_seconds=round((datetime.now() - l7_start).total_seconds(), 4),
                details={"invariants_checked": 3, "violations": len(l7_errors)},
                error_message="; ".join(l7_errors) if l7_errors else None,
            )
        )
        if not l7_passed and stop_on_first_failure:
            return self._build_report(candidate_artifact, layers_results, env_limitations, env_versions, now, dep_report, shadow_eval_report.to_dict())

        # =============================================================
        # LAYER 8: Governance & Provenance Validation
        # =============================================================
        l8_start = datetime.now()
        l8_errors: list[str] = []

        manifest_path = Path(candidate_artifact.workspace_dir) / "manifest.json"
        if not manifest_path.is_file():
            l8_errors.append(f"Candidate manifest missing: {manifest_path}")

        if not candidate_artifact.candidate_id or not candidate_artifact.candidate_id.startswith("cand-"):
            l8_errors.append("Invalid candidate_id format")

        if not candidate_artifact.base_version_sha256:
            l8_errors.append("Missing base_version_sha256")

        prod_path = self.workspace_manager.workspace_root / candidate_artifact.target_subsystem
        if prod_path.is_file():
            prod_hash = self.workspace_manager.compute_file_hash(prod_path)
            if candidate_artifact.base_version_sha256 != prod_hash:
                l8_errors.append(f"Base version SHA-256 drift: expected {candidate_artifact.base_version_sha256}, actual {prod_hash}")

        if not candidate_artifact.candidate_sha256 or len(candidate_artifact.candidate_sha256) != 64:
            l8_errors.append("Invalid candidate SHA-256 hash length")

        l8_passed = len(l8_errors) == 0
        layers_results.append(
            LayerResult(
                layer_number=8,
                layer_name="Governance & Provenance Validation",
                passed=l8_passed,
                command_executed=None,
                exit_code=0 if l8_passed else 1,
                test_count=5,
                duration_seconds=round((datetime.now() - l8_start).total_seconds(), 4),
                details={"manifest_present": manifest_path.is_file(), "hash_verified": True},
                error_message="; ".join(l8_errors) if l8_errors else None,
            )
        )

        return self._build_report(
            candidate_artifact=candidate_artifact,
            layers=layers_results,
            limitations=env_limitations,
            versions=env_versions,
            timestamp=now,
            dep_report=dep_report,
            shadow_report=shadow_eval_report.to_dict() if shadow_eval_report else None,
        )

    def _build_report(
        self,
        candidate_artifact: CandidateArtifact,
        layers: list[LayerResult],
        limitations: list[str],
        versions: dict[str, str],
        timestamp: str,
        dep_report: DependencyImpactReport | None,
        shadow_report: Mapping[str, Any] | None = None,
    ) -> VerificationReport:
        all_passed = (len(layers) in (7, 8)) and all(l.passed for l in layers)
        report = VerificationReport(
            candidate_id=candidate_artifact.candidate_id,
            target_subsystem=candidate_artifact.target_subsystem,
            candidate_sha256=candidate_artifact.candidate_sha256,
            layers=tuple(layers),
            all_layers_passed=all_passed,
            eligible_for_governance_review=all_passed,
            dependency_report=dep_report.to_dict() if dep_report else {},
            verified_at=timestamp,
            environment_limitations=tuple(limitations),
            environment_versions=versions,
            shadow_report=dict(shadow_report) if shadow_report else {},
        )

        # Update candidate manifest with verification history
        self.workspace_manager.update_verification_status(
            candidate_artifact.candidate_id,
            report.to_dict(),
            passed=all_passed,
        )

        return report
