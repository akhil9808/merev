"""
Nexora AI OS — ToolCreator

Responsible for:
- Generate tools
- Validate tools
- Sandbox test tools
- Backup old versions
- Promote to production
- Auto repair failed tools
"""

import ast
import os
import re
import subprocess
import sys
import tempfile
import time

from core.llm_wrapper import safe_llm_call


TOOLS_DIR = "tools/generated_tools"
SANDBOX_DIR = "tools/sandbox"
BACKUP_DIR = "tools/backups"

SANDBOX_TIMEOUT = 5
MAX_REPAIR_ATTEMPTS = 1


BLOCKED_PATTERNS = [
    r"\bos\.system\b",
    r"\bos\.popen\b",
    r"\bsubprocess\b",
    r"\beval\s*\(",
    r"\bexec\s*\(",
    r"\b__import__\s*\(",
    r"\bimportlib\b",
    r"\bshutil\b",
    r"\bsocket\b",
]


PROTECTED_TOOLS = {
    "calculator",
    "weather",
    "github",
    "youtube"
}


DANGER_KEYWORDS = {
    "delete",
    "remove",
    "payment",
    "transfer",
    "login",
    "password",
    "browser",
    "selenium",
    "chrome",
    "firefox",
    "format",
    "wipe",
    "admin",
    "sudo",
    "root"
}


class ToolCreator:

    def __init__(self):
        os.makedirs(TOOLS_DIR, exist_ok=True)
        os.makedirs(SANDBOX_DIR, exist_ok=True)
        os.makedirs(BACKUP_DIR, exist_ok=True)

    # =====================================
    # CHECK EXISTING TOOL
    # =====================================
    def _tool_exists(self, tool_name):
        possible_paths = [
            f"tools/{tool_name}_tool.py",
            f"tools/generated_tools/{tool_name}_tool.py"
        ]

        for path in possible_paths:
            if os.path.exists(path):
                return True

        return False

    # =====================================
    # GET TOOL PATH
    # =====================================
    def _tool_path(self, tool_name):
        return f"tools/generated_tools/{tool_name}_tool.py"

    # =====================================
    # MAIN CREATE ENTRY
    # =====================================
    def create(self, tool_name: str, description: str):

        # Protected tools
        if tool_name in PROTECTED_TOOLS:
            return False, f"{tool_name} is protected"

        # Existing tools
        if self._tool_exists(tool_name):
            return True, self._tool_path(tool_name)

        # Danger check
        dangerous, reason = self._is_dangerous(
            tool_name,
            description
        )

        if dangerous:
            approved = self._request_approval(
                tool_name,
                description,
                reason
            )

            if not approved:
                return False, "Tool creation rejected"

        print(f"[ToolCreator] Generating: {tool_name}")

        code = self._generate(
            tool_name,
            description
        )

        if not code:
            return False, "LLM failed to generate code"

        return self._validate_test_save(
            tool_name,
            description,
            code,
            attempt=1
        )

    # =====================================
    # DANGER CHECK
    # =====================================
    def _is_dangerous(self, tool_name, description):
        combined = (
            tool_name +
            " " +
            description
        ).lower()

        hits = [
            k for k in DANGER_KEYWORDS
            if k in combined
        ]

        if hits:
            return True, ", ".join(hits)

        return False, ""

    # =====================================
    # APPROVAL
    # =====================================
    def _request_approval(
        self,
        tool_name,
        description,
        reason
    ):
        print("\n[APPROVAL REQUIRED]")
        print(f"Tool: {tool_name}")
        print(f"Purpose: {description}")
        print(f"Reason: {reason}")

        try:
            answer = input(
                "Approve? (yes/no): "
            ).strip().lower()

            return answer == "yes"

        except:
            return False

    # =====================================
    # GENERATE TOOL CODE
    # =====================================
    def _generate(
        self,
        tool_name,
        description
    ):
        prompt = f"""
Create Python tool for Nexora.

Tool Name:
{tool_name}

Purpose:
{description}

Requirements:
- function must be run(input_data)
- always return string
- handle errors
- no dangerous operations

Return ONLY python code.
"""

        try:
            raw = safe_llm_call(prompt)
            return self._extract_code(raw)

        except Exception as e:
            print(
                f"[ToolCreator] LLM error: {e}"
            )
            return ""

    # =====================================
    # EXTRACT CODE
    # =====================================
    def _extract_code(self, text):
        text = re.sub(
            r"```(?:python)?",
            "",
            text
        )

        text = text.replace(
            "```",
            ""
        )

        return text.strip()

    # =====================================
    # VALIDATE
    # =====================================
    def _validate(self, code):

        if not code.strip():
            return False, "Empty code"

        try:
            ast.parse(code)

        except SyntaxError as e:
            return False, f"Syntax error: {e}"

        for pattern in BLOCKED_PATTERNS:
            if re.search(pattern, code):
                return False, (
                    f"Blocked pattern: {pattern}"
                )

        if "def run" not in code:
            return False, "Missing run()"

        return True, "OK"

    # =====================================
    # SANDBOX TEST
    # =====================================
    def _sandbox_test(self, code):

        test_script = f"""
{code}

try:
    result = run("test")

    if not isinstance(result, str):
        raise Exception("Output not string")

    print("PASS")

except Exception as e:
    print("FAIL:" + str(e))
"""

        tmp_path = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                suffix=".py",
                delete=False,
                encoding="utf-8"
            ) as tmp:
                tmp.write(test_script)
                tmp_path = tmp.name

            proc = subprocess.run(
                [sys.executable, tmp_path],
                capture_output=True,
                text=True,
                timeout=SANDBOX_TIMEOUT
            )

            output = proc.stdout.strip()

            if output.startswith("PASS"):
                return True, ""

            return False, output

        except Exception as e:
            return False, str(e)

        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.unlink(tmp_path)

    # =====================================
    # VALIDATE + TEST + SAVE
    # =====================================
    def _validate_test_save(
        self,
        tool_name,
        description,
        code,
        attempt
    ):
        valid, reason = self._validate(code)

        if not valid:
            return False, reason

        passed, error = self._sandbox_test(code)

        if not passed:
            return False, error

        path = self._save(
            tool_name,
            code
        )

        return True, path

    # =====================================
    # SAVE TOOL
    # =====================================
    def _save(
        self,
        tool_name,
        code
    ):
        """
        Save generated tool code to the sandbox only.

        ToolCreator does not promote generated code directly
        into production.

        Production promotion belongs to SafeToolPipeline.
        """

        sandbox_path = os.path.join(
            SANDBOX_DIR,
            f"{tool_name}_tool.py"
        )

        with open(
            sandbox_path,
            "w",
            encoding="utf-8"
        ) as f:
            f.write(code)

        print(
            f"[ToolCreator] Sandbox saved: {sandbox_path}"
        )

        return sandbox_path
