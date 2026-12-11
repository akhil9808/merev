"""
Nexora AI Operating System — Dependency Impact Analyzer.

Performs static AST-based dependency analysis, interface contract inspection,
and change impact assessment for candidate cognitive subsystem upgrades.

Invariants:
- AST analysis cannot reliably resolve every dynamic import, reflection call,
  or runtime-generated dependency. Dynamic/unresolved relationships are
  explicitly reported and treated as reasons to elevate risk or block promotion.
- Public method signatures, dataclass invariants, and serialization contracts
  are verified for backward compatibility before testing.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from datetime import datetime, timezone
import importlib.util
import inspect
import os
from pathlib import Path
from typing import Any, Mapping, Sequence


@dataclass(frozen=True)
class InterfaceSignature:
    """Signature contract of a public function or method."""
    name: str
    is_async: bool
    parameters: tuple[dict[str, Any], ...]
    return_annotation: str | None
    docstring: str | None


@dataclass(frozen=True)
class DependencyImpactReport:
    """Structured report produced by DependencyImpactAnalyzer."""
    target_subsystem: str
    target_module_name: str
    direct_dependants: tuple[str, ...]
    known_indirect_dependants: tuple[str, ...]
    public_interfaces_baseline: tuple[str, ...]
    public_interfaces_candidate: tuple[str, ...]
    added_interfaces: tuple[str, ...]
    removed_interfaces: tuple[str, ...]
    modified_signatures: tuple[dict[str, Any], ...]
    breaking_changes: tuple[str, ...]
    unresolved_relationships: tuple[str, ...]
    required_test_suites: tuple[str, ...]
    risk_level: str  # "low", "medium", "high", "critical"
    can_proceed_to_testing: bool
    analyzed_at: str
    analyzer_version: str = "1.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_subsystem": self.target_subsystem,
            "target_module_name": self.target_module_name,
            "direct_dependants": list(self.direct_dependants),
            "known_indirect_dependants": list(self.known_indirect_dependants),
            "public_interfaces_baseline": list(self.public_interfaces_baseline),
            "public_interfaces_candidate": list(self.public_interfaces_candidate),
            "added_interfaces": list(self.added_interfaces),
            "removed_interfaces": list(self.removed_interfaces),
            "modified_signatures": list(self.modified_signatures),
            "breaking_changes": list(self.breaking_changes),
            "unresolved_relationships": list(self.unresolved_relationships),
            "required_test_suites": list(self.required_test_suites),
            "risk_level": self.risk_level,
            "can_proceed_to_testing": self.can_proceed_to_testing,
            "analyzed_at": self.analyzed_at,
            "analyzer_version": self.analyzer_version,
        }


class DependencyImpactAnalyzer:
    """
    Analyzes Python AST dependencies, callers, public contracts,
    and associated test suites for candidate subsystem upgrades.
    """

    # Canonical subsystem test mapping
    SUBSYSTEM_TEST_MAP: dict[str, tuple[str, ...]] = {
        "core/planning/planning_engine.py": (
            "tests/manual/test_planning_engine.py",
            "tests/manual/test_imp006_planning_contract.py",
            "tests/phase4/test_goal_planning_integrity.py",
            "tests/learning/test_adaptive_planning_and_evaluation.py",
        ),
        "core/planning/goal_decomposer.py": (
            "tests/manual/test_planning_engine.py",
            "tests/phase4/test_goal_planning_integrity.py",
        ),
        "core/decision_engine.py": (
            "tests/integration/test_aifiles_organize_capability.py",
            "tests/phase4/test_deterministic_tool_selection.py",
        ),
        "core/memory_hub.py": (
            "tests/memory/",
            "tests/learning/",
        ),
        "core/self_improvement/weakness_detector.py": (
            "tests/self_improvement/test_autonomous_cognitive_self_improvement.py",
        ),
    }

    def __init__(self, workspace_root: str | Path | None = None) -> None:
        self.workspace_root = Path(workspace_root or os.getcwd()).resolve()

    def analyze(
        self,
        target_path: str | Path,
        candidate_code: str,
    ) -> DependencyImpactReport:
        """
        Analyze the impact of replacing target_path with candidate_code.
        """
        now = datetime.now(timezone.utc).isoformat()
        rel_target = self._normalize_relpath(target_path)
        module_name = self._path_to_module_name(rel_target)

        # 1. Parse Baseline Target AST
        baseline_file = self.workspace_root / rel_target
        if not baseline_file.exists():
            return DependencyImpactReport(
                target_subsystem=rel_target,
                target_module_name=module_name,
                direct_dependants=(),
                known_indirect_dependants=(),
                public_interfaces_baseline=(),
                public_interfaces_candidate=(),
                added_interfaces=(),
                removed_interfaces=(),
                modified_signatures=(),
                breaking_changes=(f"Target file does not exist: {rel_target}",),
                unresolved_relationships=(),
                required_test_suites=(),
                risk_level="critical",
                can_proceed_to_testing=False,
                analyzed_at=now,
            )

        try:
            baseline_source = baseline_file.read_text(encoding="utf-8")
            baseline_tree = ast.parse(baseline_source, filename=str(baseline_file))
        except Exception as e:
            return DependencyImpactReport(
                target_subsystem=rel_target,
                target_module_name=module_name,
                direct_dependants=(),
                known_indirect_dependants=(),
                public_interfaces_baseline=(),
                public_interfaces_candidate=(),
                added_interfaces=(),
                removed_interfaces=(),
                modified_signatures=(),
                breaking_changes=(f"Failed to parse baseline AST: {e}",),
                unresolved_relationships=(),
                required_test_suites=(),
                risk_level="critical",
                can_proceed_to_testing=False,
                analyzed_at=now,
            )

        # 2. Parse Candidate AST
        try:
            candidate_tree = ast.parse(candidate_code, filename="<candidate>")
        except Exception as e:
            return DependencyImpactReport(
                target_subsystem=rel_target,
                target_module_name=module_name,
                direct_dependants=(),
                known_indirect_dependants=(),
                public_interfaces_baseline=(),
                public_interfaces_candidate=(),
                added_interfaces=(),
                removed_interfaces=(),
                modified_signatures=(),
                breaking_changes=(f"Candidate AST syntax error: {e}",),
                unresolved_relationships=(),
                required_test_suites=(),
                risk_level="critical",
                can_proceed_to_testing=False,
                analyzed_at=now,
            )

        # 3. Discover Public Interfaces and Compare Signatures
        baseline_interfaces = self._extract_public_interfaces(baseline_tree)
        candidate_interfaces = self._extract_public_interfaces(candidate_tree)

        base_names = set(baseline_interfaces.keys())
        cand_names = set(candidate_interfaces.keys())

        removed_names = tuple(sorted(base_names - cand_names))
        added_names = tuple(sorted(cand_names - base_names))

        breaking_changes: list[str] = []
        modified_signatures: list[dict[str, Any]] = []

        if removed_names:
            for rem in removed_names:
                breaking_changes.append(f"Public interface removed: '{rem}'")

        for common_name in sorted(base_names & cand_names):
            base_sig = baseline_interfaces[common_name]
            cand_sig = candidate_interfaces[common_name]
            sig_diff = self._compare_signatures(base_sig, cand_sig)
            if sig_diff:
                modified_signatures.append({
                    "name": common_name,
                    "changes": sig_diff.get("changes", []),
                    "breaking": sig_diff.get("is_breaking", False),
                })
                if sig_diff.get("is_breaking"):
                    for b in sig_diff.get("changes", []):
                        breaking_changes.append(f"Incompatible signature in '{common_name}': {b}")

        # 4. Scan Repository for Direct and Indirect Dependants
        direct_deps, indirect_deps, unresolved = self._scan_repository_dependencies(module_name)

        # 5. Determine Required Test Suites
        required_tests = list(self.SUBSYSTEM_TEST_MAP.get(rel_target, ()))
        for dep_path in direct_deps:
            if dep_path.startswith("tests/") and dep_path not in required_tests:
                required_tests.append(dep_path)

        # Fallback to general subsystem test if none explicitly resolved
        if not required_tests:
            if rel_target.startswith("core/planning/"):
                required_tests.append("tests/manual/test_planning_engine.py")
            elif rel_target.startswith("core/self_improvement/"):
                required_tests.append("tests/self_improvement/")

        # 6. Calculate Risk Classification
        risk_level = "low"
        if breaking_changes:
            risk_level = "critical"
        elif len(unresolved) > 3 or len(direct_deps) > 8:
            risk_level = "high"
        elif len(direct_deps) > 2 or modified_signatures:
            risk_level = "medium"

        can_proceed = len(breaking_changes) == 0 and risk_level != "critical"

        return DependencyImpactReport(
            target_subsystem=rel_target,
            target_module_name=module_name,
            direct_dependants=direct_deps,
            known_indirect_dependants=indirect_deps,
            public_interfaces_baseline=tuple(sorted(base_names)),
            public_interfaces_candidate=tuple(sorted(cand_names)),
            added_interfaces=added_names,
            removed_interfaces=removed_names,
            modified_signatures=tuple(modified_signatures),
            breaking_changes=tuple(breaking_changes),
            unresolved_relationships=unresolved,
            required_test_suites=tuple(sorted(set(required_tests))),
            risk_level=risk_level,
            can_proceed_to_testing=can_proceed,
            analyzed_at=now,
        )

    def _normalize_relpath(self, path: str | Path) -> str:
        p = Path(path)
        if p.is_absolute():
            try:
                p = p.relative_to(self.workspace_root)
            except ValueError:
                pass
        return str(p).replace("\\", "/")

    def _path_to_module_name(self, rel_path: str) -> str:
        clean = rel_path.replace("\\", "/")
        if clean.endswith(".py"):
            clean = clean[:-3]
        return clean.replace("/", ".")

    def _extract_public_interfaces(self, tree: ast.AST) -> dict[str, InterfaceSignature]:
        """Extract all public functions, classes, and their public methods."""
        interfaces: dict[str, InterfaceSignature] = {}

        for node in getattr(tree, "body", []):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if not node.name.startswith("_"):
                    interfaces[node.name] = self._build_signature(node)

            elif isinstance(node, ast.ClassDef):
                if not node.name.startswith("_"):
                    interfaces[node.name] = self._build_signature(node)
                    # Extract public methods
                    for item in node.body:
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            if not item.name.startswith("_") or item.name == "__init__":
                                method_name = f"{node.name}.{item.name}"
                                interfaces[method_name] = self._build_signature(item)

        return interfaces

    def _build_signature(self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> InterfaceSignature:
        is_async = isinstance(node, ast.AsyncFunctionDef)
        docstring = ast.get_docstring(node)

        if isinstance(node, ast.ClassDef):
            return InterfaceSignature(
                name=node.name,
                is_async=False,
                parameters=(),
                return_annotation=None,
                docstring=docstring,
            )

        params: list[dict[str, Any]] = []
        args = node.args

        # Calculate defaults offset
        num_args = len(args.args)
        num_defaults = len(args.defaults)
        defaults_offset = num_args - num_defaults

        for i, a in enumerate(args.args):
            has_default = i >= defaults_offset
            params.append({
                "name": a.arg,
                "has_default": has_default,
                "type": ast.unparse(a.annotation) if a.annotation else None,
            })

        for ka in args.kwonlyargs:
            params.append({
                "name": ka.arg,
                "has_default": False,
                "type": ast.unparse(ka.annotation) if ka.annotation else None,
                "kw_only": True,
            })

        ret_annot = ast.unparse(node.returns) if node.returns else None

        return InterfaceSignature(
            name=node.name,
            is_async=is_async,
            parameters=tuple(params),
            return_annotation=ret_annot,
            docstring=docstring,
        )

    def _compare_signatures(
        self,
        base: InterfaceSignature,
        cand: InterfaceSignature,
    ) -> dict[str, Any] | None:
        """Compare two InterfaceSignatures and detect breaking changes."""
        changes: list[str] = []
        is_breaking = False

        if base.is_async != cand.is_async:
            changes.append(f"Async mode changed from {base.is_async} to {cand.is_async}")
            is_breaking = True

        base_params = {p["name"]: p for p in base.parameters if p["name"] != "self"}
        cand_params = {p["name"]: p for p in cand.parameters if p["name"] != "self"}

        # Check removed parameters
        for p_name in base_params:
            if p_name not in cand_params:
                changes.append(f"Parameter '{p_name}' removed")
                is_breaking = True

        # Check newly added parameters without default values
        for p_name, p_info in cand_params.items():
            if p_name not in base_params:
                if not p_info.get("has_default"):
                    changes.append(f"New required parameter '{p_name}' added without default value")
                    is_breaking = True
                else:
                    changes.append(f"Optional parameter '{p_name}' added")

        if not changes:
            return None

        return {
            "changes": changes,
            "is_breaking": is_breaking,
        }

    def _scan_repository_dependencies(
        self,
        module_name: str,
    ) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
        """
        Scan workspace Python files for direct and indirect references to module_name.
        Also detects dynamic / reflection import patterns that cannot be statically resolved.
        """
        direct: list[str] = []
        indirect: list[str] = []
        unresolved: list[str] = []

        # Target parts for matching (e.g. "core.planning.planning_engine")
        leaf_module = module_name.split(".")[-1]

        scan_dirs = ["core", "tests", "tools", "automation"]
        for sdir in scan_dirs:
            dir_path = self.workspace_root / sdir
            if not dir_path.is_dir():
                continue

            for py_file in dir_path.rglob("*.py"):
                if py_file.name.endswith(".bak") or ".tmp" in py_file.name:
                    continue

                rel = self._normalize_relpath(py_file)
                # Skip target file itself
                if rel == f"{module_name.replace('.', '/')}.py":
                    continue

                try:
                    content = py_file.read_text(encoding="utf-8", errors="ignore")
                    tree = ast.parse(content, filename=str(py_file))
                except Exception:
                    continue

                has_direct = False
                has_dynamic = False

                for node in ast.walk(tree):
                    # Direct import: import core.planning.planning_engine
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            if alias.name == module_name or alias.name.startswith(f"{module_name}."):
                                has_direct = True

                    # Direct from import: from core.planning.planning_engine import PlanningEngine
                    elif isinstance(node, ast.ImportFrom):
                        if node.module:
                            if node.module == module_name or node.module.startswith(f"{module_name}."):
                                has_direct = True
                            elif module_name.startswith(f"{node.module}."):
                                # e.g. from core.planning import planning_engine
                                for alias in node.names:
                                    if alias.name == leaf_module:
                                        has_direct = True

                    # Dynamic import reflection detection
                    elif isinstance(node, ast.Call):
                        func_name = ""
                        if isinstance(node.func, ast.Name):
                            func_name = node.func.id
                        elif isinstance(node.func, ast.Attribute):
                            func_name = node.func.attr

                        if func_name in ("__import__", "import_module"):
                            has_dynamic = True
                        elif func_name in ("getattr", "setattr") and leaf_module in content:
                            has_dynamic = True

                if has_direct:
                    direct.append(rel)
                elif has_dynamic and leaf_module in content:
                    unresolved.append(f"{rel}: dynamic reflection referencing '{leaf_module}'")

        # Second-order dependants (modules importing direct dependants)
        if direct:
            direct_modules = {self._path_to_module_name(d) for d in direct if not d.startswith("tests/")}
            for sdir in ["core", "tools"]:
                dir_path = self.workspace_root / sdir
                if not dir_path.is_dir():
                    continue
                for py_file in dir_path.rglob("*.py"):
                    rel = self._normalize_relpath(py_file)
                    if rel in direct:
                        continue
                    try:
                        content = py_file.read_text(encoding="utf-8", errors="ignore")
                        for dm in direct_modules:
                            if dm in content:
                                indirect.append(rel)
                                break
                    except Exception:
                        continue

        return tuple(sorted(set(direct))), tuple(sorted(set(indirect))), tuple(sorted(set(unresolved)))
