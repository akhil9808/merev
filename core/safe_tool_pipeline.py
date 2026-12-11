"""
Nexora AI OS — SafeToolPipeline (L4)
Single orchestrator for all tool self-improvement operations.

Replaces the direct ToolCreator.create() → _save() → production path.

Safe pipeline:
  1. GENERATE   — LLM writes tool code
  2. VALIDATE   — static checks (AST, blocked patterns, imports, loops)
  3. SANDBOX    — isolated subprocess, 3 input scenarios, restricted env
  4. STAGE      — write to tools/staging/ (never production directly)
  5. PROMOTE    — move staging → production, backup previous version
  6. ROLLBACK   — restore production from backup on any post-deploy failure

Audit log:
  Every event (generate/validate/sandbox/stage/promote/rollback/block)
  written to data/tool_audit_log.json with timestamp, tool name, result.

ToolRegistry calls SafeToolPipeline.run() instead of ToolCreator.create().
ToolCreator still generates and validates — but no longer writes to production.
"""

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

from config.platform_environment import get_process_path
import time
from core.llm_wrapper import safe_llm_call

# ---------------------------------------------------------------------------
# Directory layout
# ---------------------------------------------------------------------------
STAGING_DIR     = "tools/staging"
BACKUP_DIR      = "tools/staging/backups"
PRODUCTION_DIR  = "tools/generated_tools"
CORE_TOOLS_DIR  = "tools"
AUDIT_LOG_PATH  = "data/tool_audit_log.json"
AUDIT_MAX_ENTRIES = 500

# ---------------------------------------------------------------------------
# Execution limits
# ---------------------------------------------------------------------------
SANDBOX_TIMEOUT   = 8    # seconds per subprocess test
MAX_REPAIR_CYCLES = 1    # LLM repair attempts after first failure
RESTRICTED_ENV = {       # sandbox subprocess gets this only — no secrets leak
    "PATH": get_process_path(),
    "PYTHONPATH": "",
    "HOME": tempfile.gettempdir(),
}

# ---------------------------------------------------------------------------
# Blocked patterns — checked by static validator
# Extends tool_creator.py BLOCKED_PATTERNS with loop + import checks
# ---------------------------------------------------------------------------
_BLOCKED_CODE_PATTERNS = [
    r"\bos\.system\b",
    r"\bos\.popen\b",
    r"\bsubprocess\b",
    r"\beval\s*\(",
    r"\bexec\s*\(",
    r"\b__import__\s*\(",
    r"\bopen\s*\(.*['\"]w['\"]",
    r"\bimportlib\b",
    r"\bshutil\b",
    r"\bsocket\b",
    r"\bwhile\s+True\b",          # infinite loop guard
    r"\bwhile\s+1\b",             # alt infinite loop
    r"\bimport\s+os\b",           # block os import outright
    r"\bimport\s+sys\b",          # block sys import
    r"\bimport\s+subprocess\b",   # belt + suspenders
    r"\bimport\s+socket\b",
    r"\bimport\s+shutil\b",
    r"\bfrom\s+os\b",
    r"\bfrom\s+subprocess\b",
]

# Files and directories that can never be targets of self-modification
_PROTECTED_PATHS = frozenset([
    "core/memory_hub.py",
    "core/memory_engine.py",
    "core/knowledge_engine.py",
    "core/memory.py",
    "core/agent_loop.py",
    "core/decision_engine.py",
    "core/llm_wrapper.py",
    "core/safe_tool_pipeline.py",   # self-protection
    "core/state_manager.py",
    "main.py",
])

# Tools that are always loaded from templates — never LLM-generated
_PROTECTED_TOOLS = frozenset(["calculator", "weather", "github", "youtube"])

# Danger keywords that require human approval before any generation
_DANGER_KEYWORDS = frozenset(["delete", "remove", "unlink", "payment", "pay", "charge", "transfer", "login", "password", "credential", "auth", "selenium","chrome", "firefox", "form", "submit", "registry", "regedit", "format", "wipe", "overwrite", "admin", "sudo", "root",])

# Multi-input test scenarios run against every generated tool
_SANDBOX_TEST_CASES = [
    ("empty",  ""),
    ("normal", "test input"),
    ("long",   "a" * 300),
]


# ---------------------------------------------------------------------------
# Audit log
# ---------------------------------------------------------------------------

def _audit(event: str, tool: str, result: str, detail: str = ""):
    """Append one entry to the audit log. Never raises."""
    try:
        os.makedirs(os.path.dirname(AUDIT_LOG_PATH), exist_ok=True)
        log = []
        if os.path.exists(AUDIT_LOG_PATH):
            with open(AUDIT_LOG_PATH, "r", encoding="utf-8") as f:
                log = json.load(f)
        log.append({
            "ts":     time.strftime("%Y-%m-%dT%H:%M:%S"),
            "event":  event,
            "tool":   tool,
            "result": result,
            "detail": str(detail)[:300],
        })
        with open(AUDIT_LOG_PATH, "w", encoding="utf-8") as f:
            json.dump(log[-AUDIT_MAX_ENTRIES:], f, indent=2)
    except Exception:
        pass   # audit failure never blocks execution


# ---------------------------------------------------------------------------
# SafeToolPipeline
# ---------------------------------------------------------------------------

_GENERATED_CAPABILITIES = {
    "tool_execute",
    "network",
    "file_read",
}

class SafeToolPipeline:
    """
    Orchestrates the full safe tool creation and upgrade pipeline.

    Usage:
        pipeline = SafeToolPipeline()
        success, message = pipeline.run("email_parser", "parses raw email text")

    If success is True, the tool is in production and loadable via ToolFactory.
    If success is False, nothing in production was touched.
    """

    def __init__(self):
        for d in (STAGING_DIR, BACKUP_DIR, PRODUCTION_DIR):
            os.makedirs(d, exist_ok=True)

    # ------------------------------------------------------------------
    # PUBLIC ENTRY POINT
    # ------------------------------------------------------------------

    def run(self, tool_name: str, description: str) -> tuple:
        """
        Full pipeline: generate → validate → sandbox → stage → promote.
        Returns (success: bool, message: str).
        """
        name = self._safe_name(tool_name)
        if name is None:
            return False, f"Invalid tool name: {tool_name!r}"

        if name in _PROTECTED_TOOLS:
            return False, f"'{name}' is a protected built-in — cannot regenerate"

        # Already in production — nothing to do
        if os.path.exists(self._prod_path(name)):
            return True, self._prod_path(name)

        # Danger gate
        ok, danger_reason = self._danger_check(name, description)
        if not ok:
            approved = self._request_approval(name, description, danger_reason)
            if not approved:
                _audit("BLOCK", name, "rejected", danger_reason)
                return False, f"Tool '{name}' rejected at approval gate"

        # Generate
        code = self._generate(name, description)
        if not code:
            _audit("GENERATE", name, "fail", "LLM returned empty code")
            return False, "LLM did not return usable code"
        _audit("GENERATE", name, "ok")

        # Validate + Sandbox (with one repair attempt)
        return self._validate_sandbox_stage_promote(name, description, code, attempt=1)

    def rollback(self, tool_name: str) -> tuple:
        """
        Restore previous production version from backup, or remove if unbacked.
        Returns (success: bool, message: str).
        """
        name = self._safe_name(tool_name)
        if name is None:
            return False, f"Invalid tool name: {tool_name!r}"

        backup_candidates = [
            self._backup_path(name),
            os.path.join(BACKUP_DIR, f"{name}.py.bak"),
            os.path.join(BACKUP_DIR, f"{name}.bak"),
        ]
        backup = next((b for b in backup_candidates if os.path.exists(b)), None)

        prod_candidates = [
            self._prod_path(name),
            os.path.join(PRODUCTION_DIR, f"{name}.py"),
        ]
        prod = next((p for p in prod_candidates if os.path.exists(p)), None)
        if not prod:
            prod = os.path.join(PRODUCTION_DIR, f"{name}.py")

        if not backup:
            if prod and os.path.exists(prod):
                try:
                    os.remove(prod)
                    _audit("ROLLBACK", name, "ok", f"removed unbacked tool {prod}")
                    return True, f"Removed newly generated tool '{name}' (no prior backup)"
                except Exception as e:
                    return False, f"Failed removing tool '{name}': {e}"
            return False, f"No backup found for '{name}'"

        try:
            shutil.copy2(backup, prod)
            _audit("ROLLBACK", name, "ok", f"restored from {backup}")
            print(f"[SafeToolPipeline] Rolled back '{name}' from backup")
            return True, f"Rolled back '{name}' successfully"
        except Exception as e:
            _audit("ROLLBACK", name, "fail", str(e))
            return False, f"Rollback failed: {e}"

    def list_staging(self) -> list:
        """Returns tool names currently in staging (awaiting promotion)."""
        try:
            return [
                f.replace("_tool.py", "")
                for f in os.listdir(STAGING_DIR)
                if f.endswith("_tool.py")
            ]
        except OSError:
            return []

    def list_backups(self) -> list:
        """Returns tool names that have rollback backups available."""
        try:
            return [
                f.replace("_tool.py.bak", "")
                for f in os.listdir(BACKUP_DIR)
                if f.endswith("_tool.py.bak")
            ]
        except OSError:
            return []

    # ------------------------------------------------------------------
    # PIPELINE STAGES
    # ------------------------------------------------------------------

    def _validate_sandbox_stage_promote(
        self, name: str, description: str, code: str, attempt: int
    ) -> tuple:
        """Stages 2–5. Shared between initial creation and auto-repair."""

        # Stage 2: Static validation
        valid, reason = self._validate(code)
        if not valid:
            _audit("VALIDATE", name, "fail", reason)
            if attempt <= MAX_REPAIR_CYCLES:
                print(f"[SafeToolPipeline] Validation failed (attempt {attempt}): {reason} — repairing")
                return self._repair(name, description, code, reason, attempt)
            return False, f"Validation failed after repair: {reason}"
        _audit("VALIDATE", name, "ok")

        # Stage 3: Multi-input sandbox test
        passed, failures = self._sandbox_test(code)
        if not passed:
            _audit("SANDBOX", name, "fail", failures)
            if attempt <= MAX_REPAIR_CYCLES:
                print(f"[SafeToolPipeline] Sandbox failed (attempt {attempt}): {failures} — repairing")
                return self._repair(name, description, code, failures, attempt)
            return False, f"Sandbox failed after repair: {failures}"
        _audit("SANDBOX", name, "ok", f"3/3 test scenarios passed")

        # Stage 4: Write to staging (never production)
        staged = self._write_staging(name, code)
        _audit("STAGE", name, "ok", staged)
        print(f"[SafeToolPipeline] Staged: {staged}")

        # Stage 5: Promote staging → production (with backup)
        print(f"\n[STAGED] Tool '{name}' passed validation.")
        print("Review staged tool before promotion.")
        print(f"Staged path: {staged}")

        approve = input("Promote to production? (yes/no): ").strip().lower()

        if approve != "yes":
            _audit("PROMOTE", name, "manual_hold", "Awaiting approval")
            return True, f"Tool staged only: {staged}"

        ok, msg = self._promote(name)
        
        if ok:
            _audit("PROMOTE", name, "ok", msg)
        else:
            _audit("PROMOTE", name, "fail", msg)
        return ok, msg

    def _repair(
        self, name: str, description: str, broken_code: str, error: str, attempt: int
    ) -> tuple:
        """Ask LLM to fix the failure, then retry pipeline once."""
        # REQUIRED GENERATED PROVIDER CONTRACT
        # required_capability must be one of:
        # "tool_execute", "network", "file_read".
        print(f"[SafeToolPipeline] Repairing '{name}' — error: {error[:120]}")

        prompt = (
            f"You wrote a Python tool that failed with this error:\n\n"
            f"Error:\n{error}\n\n"
            f"Broken code:\n{broken_code}\n\n"
            f"Tool purpose: {description}\n\n"
            "Fix the code so it no longer produces this error.\n\n"
            "STRICT RULES:\n"
            "- Function must be named exactly: run\n"
            "- Input is always a string, output must always be a string\n"
            "- NO os, sys, subprocess, eval, exec, __import__, shutil, socket\n"
            "- NO import os, import sys, from os import anything\n"
            "- NO while True or while 1 loops\n"
            "- NO file writes\n"
            "- Handle all exceptions internally — never raise\n"
            "- Standard library only: json, re, datetime, math, urllib.request\n\n"
            "Return ONLY the fixed Python code. No markdown. No backticks. No explanation."
        )

        try:
            raw = safe_llm_call(prompt)
            fixed = self._extract_code(raw)
            if not fixed:
                return False, "Repair produced empty code"
        except Exception as e:
            return False, f"Repair LLM failed: {e}"

        return self._validate_sandbox_stage_promote(name, description, fixed, attempt + 1)

    # ------------------------------------------------------------------
    # STATIC VALIDATOR
    # ------------------------------------------------------------------

    def _validate(self, code: str) -> tuple:

        try:
            tree = ast.parse(code)
        except SyntaxError as e:
            return False, f"Syntax error: {e}"


        # Generated providers must explicitly declare exactly
        # one runtime capability.
        declared_capabilities = []

        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if (
                        isinstance(target, ast.Name)
                        and target.id == "required_capability"
                        and isinstance(node.value, ast.Constant)
                        and isinstance(node.value.value, str)
                    ):
                        declared_capabilities.append(node.value.value)

        if len(declared_capabilities) != 1:
            return False, (
                "Generated tool must declare exactly one "
                "required_capability."
            )

        declared_capability = declared_capabilities[0]

        if declared_capability not in _GENERATED_CAPABILITIES:
            return False, (
                "Unsupported generated-tool capability: "
                f"{declared_capability}"
            )

        """
        Returns (valid: bool, reason: str).
        Checks: non-empty, AST parseable, blocked patterns, run() present, size limit.
        """
        if not code or not code.strip():
            return False, "Empty code"

        # Blocked patterns — includes os/sys imports and while True
        for pat in _BLOCKED_CODE_PATTERNS:
            if re.search(pat, code):
                return False, f"Blocked pattern detected: {pat}"

        # Must have a run() function
        has_run = any(
            isinstance(n, ast.FunctionDef) and n.name == "run"
            for n in ast.walk(tree)
        )
        if not has_run:
            return False, "Missing required function: def run(input_data: str) -> str"

        # Size limit — prevent bloated or obfuscated tools
        non_blank = [l for l in code.splitlines() if l.strip()]
        if len(non_blank) > 60:
            return False, f"Code too large ({len(non_blank)} lines, max 60)"

        # Top-level complexity — no class definitions in generated tools
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                return False, "Class definitions not allowed in generated tools"

        return True, "OK"

    # ------------------------------------------------------------------
    # MULTI-INPUT SANDBOX TEST
    # ------------------------------------------------------------------

    def _sandbox_test(self, code: str) -> tuple:
        """
        Run tool against 3 test scenarios in an isolated subprocess.
        Restricted environment: no HOME, no secrets, minimal PATH.
        Returns (passed: bool, failure_details: str).

        Rules:
          - empty input returning [ERROR] is acceptable
          - normal input returning [ERROR] is a FAILURE
          - long input must not crash (truncation is fine)
          - any exception in any scenario is a FAILURE
        """
        test_cases_repr = repr(_SANDBOX_TEST_CASES)

        script = f"""
import sys

{code}

test_cases = {test_cases_repr}
failures = []

for label, inp in test_cases:
    try:
        result = run(inp)
        if not isinstance(result, str):
            failures.append(f"{{label}}: output is not a string (got {{type(result).__name__}})")
            continue
        if label == "normal" and result.startswith("[ERROR]"):
            failures.append(f"{{label}}: returned error on normal input: {{result[:80]}}")
        # empty and long: [ERROR] is acceptable
    except Exception as e:
        failures.append(f"{{label}}: uncaught exception: {{e}}")

if failures:
    print("FAIL:" + " | ".join(failures))
    sys.exit(1)
else:
    print("PASS")
    sys.exit(0)
"""
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".py", delete=False, encoding="utf-8"
            ) as tmp:
                tmp.write(script)
                tmp_path = tmp.name

            proc = subprocess.run(
                [sys.executable, tmp_path],
                capture_output=True,
                text=True,
                timeout=SANDBOX_TIMEOUT,
                env=RESTRICTED_ENV,   # restricted — no secrets, no HOME
            )

            stdout = proc.stdout.strip()
            stderr = proc.stderr.strip()

            if proc.returncode != 0:
                return False, stdout or stderr or "Non-zero exit"

            if stdout.startswith("PASS"):
                return True, ""

            return False, stdout or stderr or "Unexpected output"

        except subprocess.TimeoutExpired:
            return False, f"Sandbox timed out after {SANDBOX_TIMEOUT}s"
        except Exception as e:
            return False, f"Sandbox runner error: {e}"
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except Exception:
                    pass

    # ------------------------------------------------------------------
    # STAGING
    # ------------------------------------------------------------------

    def _write_staging(self, name: str, code: str) -> str:
        """Write validated code to staging directory. Returns staging path."""
        path = self._staging_path(name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"# Staged tool: {name}\n")
            f.write(f"# Staged at: {time.strftime('%Y-%m-%dT%H:%M:%S')}\n")
            f.write("# Status: validated + sandbox-tested. Awaiting promotion.\n\n")
            f.write(code)
            f.write("\n")
        return path

    # ------------------------------------------------------------------
    # PROMOTE (staging → production, with backup)
    # ------------------------------------------------------------------

    def _promote(self, name: str) -> tuple:
        """
        Move tool from staging to production.
        If a production version exists, save it as backup first.
        Returns (success: bool, message: str).
        """
        staged = self._staging_path(name)
        prod   = self._prod_path(name)
        backup = self._backup_path(name)

        if not os.path.exists(staged):
            return False, f"Staged file not found: {staged}"

        try:
            # Backup existing production version
            if os.path.exists(prod):
                shutil.copy2(prod, backup)
                print(f"[SafeToolPipeline] Backed up previous version: {backup}")

            # Promote: copy staging to production, then remove from staging
            shutil.copy2(staged, prod)
            os.remove(staged)

            print(f"[SafeToolPipeline] Promoted '{name}' to production: {prod}")
            return True, prod

        except Exception as e:
            # If promotion failed after backup, restore backup to production
            if os.path.exists(backup) and not os.path.exists(prod):
                try:
                    shutil.copy2(backup, prod)
                except Exception:
                    pass
            return False, f"Promotion failed: {e}"

    # ------------------------------------------------------------------
    # CODE GENERATION
    # ------------------------------------------------------------------

    def _generate(self, name: str, description: str) -> str:
        # REQUIRED GENERATED PROVIDER CONTRACT
        # required_capability must be one of:
        # "tool_execute", "network", "file_read".
        prompt = (
            f"You are writing a Python tool module for an AI OS called Nexora.\n\n"
            f"Tool name: {name}\n"
            f"Tool purpose: {description}\n\n"
            "Write a Python module with exactly ONE function:\n\n"
            "def run(input_data: str) -> str:\n"
            "    # implementation here\n"
            "    ...\n\n"
            "STRICT RULES:\n"
            "- Function MUST be named exactly: run\n"
            "- Input is always a string\n"
            "- Output MUST always be a string\n"
            "- NO import os, import sys, import subprocess, import shutil, import socket\n"
            "- NO from os import ..., from sys import ...\n"
            "- NO eval(), exec(), or __import__()\n"
            "- NO while True or while 1 loops\n"
            "- NO file writes\n"
            "- Use only: json, re, datetime, math, urllib.request\n"
            "- Handle all exceptions internally — never raise or crash\n"
            "- Keep it under 60 lines\n\n"
            "Return ONLY the Python code. No explanation. No markdown. No backticks."
        )
        try:
            raw = safe_llm_call(prompt)
            return self._extract_code(raw)
        except Exception as e:
            print(f"[SafeToolPipeline] Generate LLM error: {e}")
            return ""

    # ------------------------------------------------------------------
    # HELPERS
    # ------------------------------------------------------------------

    def _extract_code(self, text: str) -> str:
        text = re.sub(r"```(?:python)?\s*", "", text)
        return text.replace("```", "").strip()

    def _danger_check(self, name: str, description: str) -> tuple:
        combined = (name + " " + description).lower()
        triggered = [kw for kw in _DANGER_KEYWORDS if kw in combined]
        if triggered:
            return False, f"Danger keywords: {', '.join(triggered)}"
        return True, ""

    def _request_approval(self, name: str, description: str, reason: str) -> bool:
        print("\n" + "=" * 56)
        print("[APPROVAL REQUIRED] Potentially dangerous tool request")
        print(f"  Tool    : {name}")
        print(f"  Purpose : {description}")
        print(f"  Reason  : {reason}")
        print("=" * 56)
        try:
            answer = input("Approve creation? (yes / no): ").strip().lower()
            return answer == "yes"
        except (EOFError, KeyboardInterrupt):
            print("\n[SafeToolPipeline] Approval cancelled")
            return False

    def _safe_name(self, name: str):
        """Returns cleaned name or None if invalid."""
        if not name or not isinstance(name, str):
            return None
        n = name.strip().lower().replace(" ", "_")
        if not re.fullmatch(r"[a-z0-9_]{1,64}", n):
            return None
        return n

    def _staging_path(self, name: str) -> str:
        return os.path.join(STAGING_DIR, f"{name}_tool.py")

    def _prod_path(self, name: str) -> str:
        return os.path.join(PRODUCTION_DIR, f"{name}_tool.py")

    def _backup_path(self, name: str) -> str:
        return os.path.join(BACKUP_DIR, f"{name}_tool.py.bak")


# ---------------------------------------------------------------------------
# is_protected_path — used by UpgradeEngine
# ---------------------------------------------------------------------------

def is_protected_path(filepath: str) -> bool:
    """
    Returns True if filepath refers to a protected system file
    that must not be modified by the self-improvement pipeline.
    """
    norm = filepath.replace("\\", "/").lstrip("./")
    return norm in _PROTECTED_PATHS