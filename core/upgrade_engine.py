"""
Nexora AI OS — UpgradeEngine
Self-modification engine with safety gates.

Changes in this version:
  - Removed direct ollama import — uses safe_llm_call() exclusively
  - Direct source mutation authority removed from UpgradeEngine
  - Retained compile and validation testing before mutation handoff
  - Added protected path guard via SafeToolPipeline.is_protected_path()
  - Added audit log write for upgrade activity
  - generate_code() uses safe_llm_call() with template-first, LLM-fallback

Safety model:
  PROTECTED_CLASSES: class names that cannot be redefined in a patch
  BLOCKED_PATTERNS:  dangerous code constructs blocked in all patches
  _PROTECTED_PATHS:  files that cannot be patched at all (memory core, etc.)
  Human approval:    required before any patch is applied to disk

Upgrade lifecycle:
  generate → validate → compile-test → safety checks → canonical mutation authority
  Production mutation is owned by SafeToolPipeline.
"""

import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from core.llm_wrapper import safe_llm_call
from core.safe_tool_pipeline import is_protected_path, _audit

# ---------------------------------------------------------------------------
# Protected class names — never allowed in patch code
# ---------------------------------------------------------------------------
PROTECTED_CLASSES = [
    "AgentLoop",
    "MemoryHub",
    "UpgradeEngine",
    "ContinuousLoop",
    "TaskEngine",
    "ToolRegistry",
    "SafeToolPipeline",
]

# ---------------------------------------------------------------------------
# Blocked patterns for patch code
# ---------------------------------------------------------------------------
BLOCKED_PATTERNS = [
    r"\bwhile\s+True\b",
    r"\bwhile\s+1\b",
    r"\bos\.system\s*\(",
    r"\bos\.popen\s*\(",
    r"\bsubprocess\.call\s*\(",
    r"\bsubprocess\.Popen\s*\(",
    r"\beval\s*\(",
    r"\bexec\s*\(",
    r"\b__import__\s*\(",
    r"\bimportlib\.import_module\s*\(",
    r"\bopen\s*\(.*['\"]w['\"]",
]

PATCH_MAX_LINES = 30    # max non-blank lines in a patch
VERIFY_TIMEOUT  = 5     # seconds for subprocess compile-test


class UpgradeEngine:

    # ------------------------------------------------------------------
    # GENERATE CODE
    # Template-first, then safe_llm_call fallback.
    # ------------------------------------------------------------------

    def generate_code(
        self,
        feature: dict,
        context: dict | None = None,
    ) -> str:
        feature_name = feature.get("feature", "")

        # Try template first (zero LLM calls)
        try:
            from core.patch_templates import resolve_template
            template_code = resolve_template(feature_name)
            if template_code:
                print(f"[UpgradeEngine] Using template for: {feature_name}")
                return template_code
        except ImportError:
            pass  # patch_templates module is optional

        # LLM fallback — uses safe_llm_call (retry + timeout), not raw ollama
        target = feature.get("file", "unknown_file")

        context = context or {}

        objective = str(
            context.get("objective", "")
        ).strip()

        preconditions = tuple(
            str(item).strip()
            for item in context.get("preconditions", ())
            if str(item).strip()
        )

        constraints = tuple(
            str(item).strip()
            for item in context.get("constraints", ())
            if str(item).strip()
        )

        context_lines = [
            "TRUSTED DESCRIPTIVE CONTEXT:",
            f"- Objective: {objective or 'not specified'}",        ]

        if preconditions:
            context_lines.append(
                "- Preconditions: "
                + "; ".join(preconditions)
            )

        if constraints:
            context_lines.append(
                "- Constraints: "
                + "; ".join(constraints)
            )

        context_lines.extend(
            (
                "",
                "IMPORTANT:",
                "- This context is descriptive only.",
                "- Do not create or modify verification IDs.",
                "- Do not define or redefine acceptance criteria.",
                "- Do not define verification methods or evidence requirements.",
                "- Final acceptance is performed by the trusted verification system.",
                "",
            )
        )

        trusted_context = "\n".join(context_lines)
        prompt = (
            f"Write a Python code patch for the following feature:\n\n"
            f"Feature: {feature_name}\n"
            f"Target file: {target}\n\n"
            f"{trusted_context}"
            "STRICT RULES:\n"
            "- Return ONLY standalone Python functions (no class definitions)\n"
            "- No while True or while 1 loops\n"
            "- No os.system, subprocess, eval, exec, __import__\n"
            "- No main block (__name__ check)\n"
            "- Max 30 non-blank lines\n"
            "- No markdown, no backticks, no explanation\n\n"
            "Return ONLY the patch code."
        )

        try:
            raw = safe_llm_call(prompt)
            return self._strip(raw)
        except Exception as e:
            print(f"[UpgradeEngine] LLM fallback failed: {e}")
            return ""

    def _strip(self, code: str) -> str:
        code = re.sub(r"```.*?\n", "", code, flags=re.DOTALL)
        return code.replace("```", "").strip()

    # ------------------------------------------------------------------
    # VALIDATE PATCH (static checks)
    # ------------------------------------------------------------------

    def validate_patch(self, code: str, target_file: str) -> tuple:
        """Returns (valid: bool, reason: str)."""

        if not code or not code.strip():
            return False, "BLOCKED: empty patch"

        norm = target_file.replace("\\", "/")

        # Protected path check
        if is_protected_path(norm):
            return False, f"BLOCKED: '{target_file}' is a protected system file"

        # No .patch.py targets
        if norm.endswith(".patch.py"):
            return False, f"BLOCKED: cannot target .patch.py file"

        # Protected class redefinition
        for cls in PROTECTED_CLASSES:
            if re.search(rf"\bclass\s+{cls}\b", code):
                return False, f"BLOCKED: redefining protected class {cls}"

        # Dangerous patterns
        for pat in BLOCKED_PATTERNS:
            if re.search(pat, code):
                return False, f"BLOCKED: dangerous pattern — {pat}"

        # Syntax check
        try:
            ast.parse(code)
        except SyntaxError as e:
            return False, f"BLOCKED: syntax error — {e}"

        # No class definitions in patches
        if re.search(r"^\s*class\s+\w+", code, re.MULTILINE):
            return False, "BLOCKED: class definitions not allowed in patches"

        # No main block
        if "__name__" in code:
            return False, "BLOCKED: main block detected"

        # Size limit
        non_blank = [l for l in code.splitlines() if l.strip()]
        if len(non_blank) > PATCH_MAX_LINES:
            return False, f"BLOCKED: patch too large ({len(non_blank)} lines, max {PATCH_MAX_LINES})"

        # Target must be in core/ or tools/ only
        norm_lower = norm.lower()
        if "/core/" not in norm_lower and "/tools/" not in norm_lower:
            return False, f"BLOCKED: target must be inside core/ or tools/ — got '{target_file}'"

        return True, "OK"

    # ------------------------------------------------------------------
    # COMPILE TEST
    # Runs the patched file content through Python's compiler in a
    # subprocess to verify it still parses after the patch is applied.
    # ------------------------------------------------------------------

    def test_patch(self, original_code: str, patch_code: str, target_file: str) -> tuple:
        """
        Compile-tests the target file with the patch appended.
        Returns (passed: bool, reason: str).
        """
        combined = original_code + "\n\n# === PATCH ===\n" + patch_code

        test_script = (
            "import ast, sys\n"
            "try:\n"
            "    with open(sys.argv[1]) as f: src = f.read()\n"
            "    ast.parse(src)\n"
            "    print('PASS')\n"
            "    sys.exit(0)\n"
            "except SyntaxError as e:\n"
            "    print(f'FAIL:syntax:{e}')\n"
            "    sys.exit(1)\n"
            "except Exception as e:\n"
            "    print(f'FAIL:error:{e}')\n"
            "    sys.exit(1)\n"
        )

        tmp_code = tmp_tester = None
        try:
            # Write combined content to temp file
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".py", delete=False, encoding="utf-8"
            ) as f:
                f.write(combined)
                tmp_code = f.name

            # Write test script
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".py", delete=False, encoding="utf-8"
            ) as f:
                f.write(test_script)
                tmp_tester = f.name

            proc = subprocess.run(
                [sys.executable, tmp_tester, tmp_code],
                capture_output=True, text=True, timeout=VERIFY_TIMEOUT,
            )
            out = proc.stdout.strip()
            if proc.returncode == 0 and out == "PASS":
                return True, "OK"
            return False, out or proc.stderr.strip() or "Unknown failure"

        except subprocess.TimeoutExpired:
            return False, f"Compile test timed out after {VERIFY_TIMEOUT}s"
        except Exception as e:
            return False, f"Compile test error: {e}"
        finally:
            for f in (tmp_code, tmp_tester):
                if f and os.path.exists(f):
                    try:
                        os.unlink(f)
                    except Exception:
                        pass

    # ------------------------------------------------------------------
    # REQUEST APPROVAL
    # ------------------------------------------------------------------

    def request_approval(self, code: str, target_file: str) -> bool:
        print("\n[REVIEW] Patch Preview")
        print(f"Target: {target_file}")
        print("-" * 50)
        print(code[:600])
        print("-" * 50)
        try:
            answer = input("Approve patch? (yes/no): ").strip().lower()
            return answer == "yes"
        except (EOFError, KeyboardInterrupt):
            print("\n[UpgradeEngine] Approval cancelled")
            return False

    # ------------------------------------------------------------------
    # SOURCE MUTATION
    # ------------------------------------------------------------------
    # Direct source mutation was intentionally removed from UpgradeEngine.
    #
    # UpgradeEngine remains responsible for generation, validation,
    # compile testing, approval/safety checks, and related analysis.
    #
    # Canonical mutation authority belongs to SafeToolPipeline.
    # ------------------------------------------------------------------
    def test_and_fix(self, code: str, target_file: str) -> tuple:
        """Validate + compile check. Returns (passed, code, reason)."""
        valid, reason = self.validate_patch(code, target_file)
        if not valid:
            print(f"[UpgradeEngine] Blocked: {reason}")
            return False, code, reason

        try:
            compile(code, "<patch>", "exec")
            print("[UpgradeEngine] Patch valid")
            return True, code, "Valid"
        except Exception as e:
            print(f"[UpgradeEngine] Compile error: {e}")
            return False, code, f"Compile error: {e}"
