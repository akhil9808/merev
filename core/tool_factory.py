"""
Nexora AI OS — ToolFactory (L4)

Handles:
- loading tools from core and production dirs
- creating built-in tools from templates
- deleting generated tools
- listing available tools

Added in this version:
  - staging_tool_path() — path in tools/staging/ for pre-promotion tools
  - load_from_staging() — loads a tool module from staging (test use only)
  - promote_to_production() — moves staging file to production with backup
  - rollback() — restores production from tools/staging/backups/
  - list_staging() — lists tool names in staging
  - _module_cache — caches loaded modules so stateful tools (e.g. browser_agent)
    retain their state across calls instead of being re-executed every time

Safety contract:
  - Production tools live in tools/generated_tools/
  - Staged tools live in tools/staging/ — never executed by ToolRegistry
  - Backups live in tools/staging/backups/ — restored by rollback()
  - Core tools in tools/ are permanent — never deleted or overwritten
"""

import os
import re
import shutil
import importlib.util

# Production directories
GENERATED_TOOLS_DIR = "tools/generated_tools"
CORE_TOOLS_DIR      = "tools"

# Staging directories (managed by SafeToolPipeline)
STAGING_DIR         = "tools/staging"
BACKUP_DIR          = "tools/staging/backups"

# Built-in templates — recreated from these if deleted from production
BUILTIN_TEMPLATES = {
    "calculator": r"""
required_capability = "tool_execute"
import re

_MAX_EXPRESSION_LENGTH = 512
_MAX_TOKENS = 128

_NUMBER_RE = re.compile(r"^(?:\d+(?:\.\d*)?|\.\d+)$")
_TOKEN_RE = re.compile(r"\d+(?:\.\d*)?|\.\d+|[()+\-*/]")


def _tokenize(expression):
    if len(expression) > _MAX_EXPRESSION_LENGTH:
        raise ValueError("Expression too long")

    expression = expression.strip()

    if not expression:
        raise ValueError("Empty expression")

    # Whitespace is allowed around operators and parentheses, but
    # numbers/tokens must never be joined by whitespace.
    if re.search(r"(?<=\d)\s+(?=\d)", expression):
        raise ValueError("Invalid whitespace between numbers")

    compact = re.sub(r"\s+", "", expression)

    if not compact:
        raise ValueError("Empty expression")

    tokens = _TOKEN_RE.findall(compact)

    if "".join(tokens) != compact:
        raise ValueError("Invalid characters in expression")

    if len(tokens) > _MAX_TOKENS:
        raise ValueError("Too many tokens")

    return tokens


def _number(token):
    if not _NUMBER_RE.fullmatch(token):
        raise ValueError("Invalid number")

    if "." in token:
        return float(token)

    return int(token)


def _apply(values, operator):
    if operator in ("u-", "u+"):
        if not values:
            raise ValueError("Invalid unary operator")

        value = values.pop()

        if operator == "u-":
            values.append(-value)
        else:
            values.append(value)

        return

    if len(values) < 2:
        raise ValueError("Invalid expression")

    right = values.pop()
    left = values.pop()

    if operator == "+":
        values.append(left + right)
    elif operator == "-":
        values.append(left - right)
    elif operator == "*":
        values.append(left * right)
    elif operator == "/":
        if right == 0:
            raise ZeroDivisionError("Division by zero")
        values.append(left / right)
    else:
        raise ValueError("Unsupported operator")


def _evaluate(expression):
    tokens = _tokenize(expression)

    values = []
    operators = []

    precedence = {
        "+": 1,
        "-": 1,
        "*": 2,
        "/": 2,
        "u+": 3,
        "u-": 3,
    }

    expecting_value = True

    for token in tokens:
        if _NUMBER_RE.fullmatch(token):
            if not expecting_value:
                raise ValueError("Missing operator")

            values.append(_number(token))
            expecting_value = False

        elif token in ("+", "-"):
            if expecting_value:
                operators.append("u+" if token == "+" else "u-")
            else:
                operator = token

                while (
                    operators
                    and operators[-1] != "("
                    and precedence[operators[-1]] >= precedence[operator]
                ):
                    _apply(values, operators.pop())

                operators.append(operator)
                expecting_value = True

        elif token in ("*", "/"):
            if expecting_value:
                raise ValueError("Invalid operator placement")

            operator = token

            while (
                operators
                and operators[-1] != "("
                and precedence[operators[-1]] >= precedence[operator]
            ):
                _apply(values, operators.pop())

            operators.append(operator)
            expecting_value = True

        elif token == "(":
            if not expecting_value:
                raise ValueError("Missing operator before '('")

            operators.append(token)
            expecting_value = True

        elif token == ")":
            if expecting_value:
                raise ValueError("Invalid ')'")

            while operators and operators[-1] != "(":
                _apply(values, operators.pop())

            if not operators:
                raise ValueError("Unmatched ')'")

            operators.pop()
            expecting_value = False

        else:
            raise ValueError("Unsupported token")

    if expecting_value:
        raise ValueError("Incomplete expression")

    while operators:
        if operators[-1] == "(":
            raise ValueError("Unmatched '('")

        _apply(values, operators.pop())

    if len(values) != 1:
        raise ValueError("Invalid expression")

    return values[0]


def run(input_data):
    try:
        return str(_evaluate(str(input_data)))
    except ZeroDivisionError:
        return "[ERROR] Division by zero"
    except Exception as exc:
        return f"[ERROR] {exc}"
""",
    "weather": """
def run(input_data):
    city = input_data.strip().title()
    if not city:
        return "[ERROR] No city provided"
    return (
        f"Weather in {city}: "
        f"conditions currently unavailable "
        f"(no live API connected)"
    )
""",
}

_VALID_NAME_RE = re.compile(r"^[a-z0-9_]{1,64}$")


class ToolFactory:

    def __init__(self):
        for d in (GENERATED_TOOLS_DIR, STAGING_DIR, BACKUP_DIR):
            os.makedirs(d, exist_ok=True)
        # Module cache — key: tool name, value: loaded module object
        # Keeps stateful tools (browser_agent, etc.) alive across calls
        self._module_cache: dict = {}

    # ------------------------------------------------------------------
    # NAME SAFETY
    # ------------------------------------------------------------------

    def _safe_name(self, name: str) -> str:
        if not name:
            raise ValueError("Tool name cannot be empty")
        name = name.strip().lower()
        if not _VALID_NAME_RE.match(name):
            raise ValueError(f"Invalid tool name: {name!r}")
        return name

    # ------------------------------------------------------------------
    # PATH HELPERS
    # ------------------------------------------------------------------

    def core_tool_path(self, name: str) -> str:
        return os.path.join(CORE_TOOLS_DIR, f"{self._safe_name(name)}_tool.py")

    def generated_tool_path(self, name: str) -> str:
        return os.path.join(GENERATED_TOOLS_DIR, f"{self._safe_name(name)}_tool.py")

    def staging_tool_path(self, name: str) -> str:
        return os.path.join(STAGING_DIR, f"{self._safe_name(name)}_tool.py")

    def backup_tool_path(self, name: str) -> str:
        return os.path.join(BACKUP_DIR, f"{self._safe_name(name)}_tool.py.bak")

    # ------------------------------------------------------------------
    # EXISTS CHECKS
    # ------------------------------------------------------------------

    def tool_exists(self, name: str) -> bool:
        try:
            safe = self._safe_name(name)
            return (
                os.path.exists(self.core_tool_path(safe))
                or os.path.exists(self.generated_tool_path(safe))
                or os.path.exists(os.path.join(GENERATED_TOOLS_DIR, f"{safe}.py"))
                or os.path.exists(os.path.join(CORE_TOOLS_DIR, f"{safe}.py"))
            )
        except ValueError:
            return False

    def get_tool_path(self, name: str) -> str | None:
        try:
            safe = self._safe_name(name)
            candidate_paths = [
                os.path.join(GENERATED_TOOLS_DIR, f"{safe}.py"),
                self.generated_tool_path(safe),
                os.path.join(CORE_TOOLS_DIR, f"{safe}.py"),
                self.core_tool_path(safe),
            ]
            for path in candidate_paths:
                if os.path.exists(path):
                    return path
            return None
        except ValueError:
            return None

    def is_generated_tool(self, name: str) -> bool:
        try:
            safe = self._safe_name(name)
            return (
                os.path.exists(os.path.join(GENERATED_TOOLS_DIR, f"{safe}.py"))
                or os.path.exists(self.generated_tool_path(safe))
            )
        except ValueError:
            return False

    def tool_in_staging(self, name: str) -> bool:
        try:
            return os.path.exists(self.staging_tool_path(name))
        except ValueError:
            return False

    def backup_exists(self, name: str) -> bool:
        try:
            return os.path.exists(self.backup_tool_path(name))
        except ValueError:
            return False

    # ------------------------------------------------------------------
    # CACHE INVALIDATION
    # Call this whenever a tool file is written/replaced on disk
    # ------------------------------------------------------------------

    def _invalidate_cache(self, name: str):
        self._module_cache.pop(name, None)

    # ------------------------------------------------------------------
    # DELETE (production only — never core)
    # ------------------------------------------------------------------

    def delete_tool(self, name: str):
        try:
            path = self.generated_tool_path(name)
            if os.path.exists(path):
                os.remove(path)
                self._invalidate_cache(name)
                print(f"[ToolFactory] Deleted production tool: {name}")
        except Exception as e:
            print(f"[ToolFactory] Delete failed: {e}")

    def delete_staged(self, name: str):
        try:
            path = self.staging_tool_path(name)
            if os.path.exists(path):
                os.remove(path)
                print(f"[ToolFactory] Deleted staged tool: {name}")
        except Exception as e:
            print(f"[ToolFactory] Staged delete failed: {e}")

    # ------------------------------------------------------------------
    # CREATE BUILT-IN (from template)
    # ------------------------------------------------------------------

    def create_tool(self, name: str) -> bool:
        try:
            safe = self._safe_name(name)
        except ValueError as e:
            print(f"[ToolFactory] Create blocked: {e}")
            return False

        code = BUILTIN_TEMPLATES.get(safe)
        if code is None:
            print(f"[ToolFactory] No built-in template for: {safe}")
            return False

        path = self.generated_tool_path(safe)
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(f"# Built-in tool: {safe}\n\n")
                f.write(code)
            self._invalidate_cache(safe)   # force reload from new file
            print(f"[ToolFactory] Created built-in: {safe}")
            return True
        except Exception as e:
            print(f"[ToolFactory] Failed creating tool: {e}")
            return False

    # ------------------------------------------------------------------
    # LOAD FROM PRODUCTION (called by ToolRegistry)
    # Returns cached module if available — preserves tool state across calls
    # ------------------------------------------------------------------

    def load_tool(self, name: str):
        """
        Load a tool module from production paths only (core or generated_tools).
        Caches the module object after first load — subsequent calls return the
        same module instance, preserving any module-level state (e.g. browser session).
        Staging tools are never loaded here — they are not production-ready.
        """
        try:
            safe = self._safe_name(name)
        except ValueError as e:
            print(f"[ToolFactory] Load blocked: {e}")
            return None

        # Return cached module — same instance, same state
        if safe in self._module_cache:
            return self._module_cache[safe]

        candidate_paths = [
            self.core_tool_path(safe),
            self.generated_tool_path(safe),
            os.path.join(GENERATED_TOOLS_DIR, f"{safe}.py"),
            os.path.join(CORE_TOOLS_DIR, f"{safe}.py"),
        ]
        for path in candidate_paths:
            if not os.path.exists(path):
                continue
            try:
                spec   = importlib.util.spec_from_file_location(safe, path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                self._module_cache[safe] = module   # cache it
                print(f"[ToolFactory] Loaded: {path}")
                return module
            except Exception as e:
                print(f"[ToolFactory] Broken tool '{safe}' at {path}: {e}")

        return None

    def load_from_staging(self, name: str):
        """
        Load a tool module from staging for testing purposes only.
        NOT cached — staging modules are transient.
        Should never be used for production execution.
        """
        try:
            safe = self._safe_name(name)
        except ValueError as e:
            print(f"[ToolFactory] Staging load blocked: {e}")
            return None

        path = self.staging_tool_path(safe)
        if not os.path.exists(path):
            print(f"[ToolFactory] No staged tool: {safe}")
            return None

        try:
            spec   = importlib.util.spec_from_file_location(f"staged_{safe}", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            print(f"[ToolFactory] Loaded from staging (test only): {path}")
            return module
        except Exception as e:
            print(f"[ToolFactory] Staging load error '{safe}': {e}")
            return None

    # ------------------------------------------------------------------
    # PROMOTE (staging → production, with backup)
    # Called by SafeToolPipeline — not directly by ToolRegistry
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # PRODUCTION PROMOTION
    # ------------------------------------------------------------------
    # Production promotion and rollback are intentionally owned by
    # SafeToolPipeline.
    #
    # ToolFactory remains responsible for tool discovery, loading,
    # path resolution, and cache management.
    # ------------------------------------------------------------------
    def list_tools(self) -> list:
        """Returns all production tool names (core + generated)."""
        tools = set()
        for folder in (CORE_TOOLS_DIR, GENERATED_TOOLS_DIR):
            try:
                for fname in os.listdir(folder):
                    if fname.endswith("_tool.py"):
                        tools.add(fname.replace("_tool.py", ""))
                    elif fname.endswith(".py") and not fname.startswith("__"):
                        tools.add(fname[:-3])
            except OSError:
                pass
        return sorted(tools)

    def list_staging(self) -> list:
        """Returns tool names currently in staging."""
        try:
            return [
                f.replace("_tool.py", "")
                for f in os.listdir(STAGING_DIR)
                if f.endswith("_tool.py")
            ]
        except OSError:
            return []

    def list_backups(self) -> list:
        """Returns tool names that have rollback backups."""
        try:
            return [
                f.replace("_tool.py.bak", "")
                for f in os.listdir(BACKUP_DIR)
                if f.endswith("_tool.py.bak")
            ]
        except OSError:
            return []