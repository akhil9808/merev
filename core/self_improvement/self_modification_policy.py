from __future__ import annotations

import os
import re


class SelfModificationPolicy:
    """
    Independent safety policy for live self-modification.

    A candidate cannot grant itself promotion authority.
    The policy decides whether a target is even eligible.
    """

    PROTECTED_PREFIXES = (
        ".git",
        "core/memory",
        "core/kernel",
        "core/runtime",
        "core/execution",
        "core/security",
        "core/governance",
        "core/safe_tool_pipeline.py",
        "core/upgrade_engine.py",
        "core/agent_loop.py",
    )

    PROTECTED_FILENAMES = (
        ".env",
        "credentials.json",
        "secrets.json",
    )

    PROTECTED_TOOL_NAMES = frozenset({
        "calculator",
        "weather",
        "github",
        "youtube",
        "aifiles",
        "terminal",
        "bash",
    })

    # Explicit standalone file allowlist
    AUTO_UPGRADE_ALLOWLIST = frozenset({
        "core/self_improvement/self_upgrade_canary.py",
    })

    GENERATED_TOOLS_PREFIX = "tools/generated_tools/"
    GENERATED_TOOL_FILENAME_RE = re.compile(r"^[a-z][a-z0-9_]{1,47}\.py$")

    @classmethod
    def normalize(
        cls,
        target_file: str,
    ) -> str:

        value = os.path.abspath(
            os.path.normpath(
                str(target_file)
            )
        )

        value = value.replace(
            "\\",
            "/",
        )

        root = os.path.abspath(
            os.getcwd()
        ).replace(
            "\\",
            "/",
        )

        if value.startswith(
            root + "/"
        ):
            value = value[len(root) + 1:]

        return value

    @classmethod
    def is_protected(
        cls,
        target_file: str,
    ) -> bool:

        normalized = cls.normalize(
            target_file
        )

        filename = (
            normalized.rsplit(
                "/",
                1,
            )[-1]
        )

        if filename in cls.PROTECTED_FILENAMES:
            return True

        for prefix in cls.PROTECTED_PREFIXES:

            if (
                normalized == prefix
                or normalized.startswith(
                    prefix + "/"
                )
            ):
                return True

        return False

    @classmethod
    def is_valid_generated_tool_target(
        cls,
        target_file: str,
    ) -> tuple[bool, str]:
        """Validate if a target is a safe, strictly bounded generated-tool target."""
        if not target_file or not isinstance(target_file, str):
            return False, "target must be a non-empty string"

        raw = target_file.replace("\\", "/").strip()
        if ".." in raw.split("/"):
            return False, "path traversal detected"

        normalized = cls.normalize(target_file)

        if cls.is_protected(normalized):
            return False, f"target '{normalized}' is protected"

        if not normalized.startswith(cls.GENERATED_TOOLS_PREFIX):
            return False, f"target must be inside '{cls.GENERATED_TOOLS_PREFIX}'"

        filename = normalized[len(cls.GENERATED_TOOLS_PREFIX):]
        if "/" in filename or "\\" in filename:
            return False, "nested subdirectories inside generated_tools are not permitted"

        if not cls.GENERATED_TOOL_FILENAME_RE.match(filename):
            return (
                False,
                f"invalid generated tool filename: '{filename}' (must be snake_case .py matching [a-z][a-z0-9_]{{1,47}}\\.py)",
            )

        module_name = filename[:-3]
        if module_name in cls.PROTECTED_TOOL_NAMES:
            return False, f"tool name '{module_name}' is protected and cannot be overwritten"

        return True, "valid generated tool target"

    @classmethod
    def is_auto_upgrade_allowed(
        cls,
        target_file: str,
    ) -> bool:

        normalized = cls.normalize(
            target_file
        )

        if cls.is_protected(
            normalized
        ):
            return False

        if normalized in cls.AUTO_UPGRADE_ALLOWLIST:
            return True

        is_tool, _ = cls.is_valid_generated_tool_target(normalized)
        return is_tool

    @classmethod
    def explain(
        cls,
        target_file: str,
    ) -> tuple[bool, str]:

        raw = str(target_file).replace("\\", "/").strip()
        if ".." in raw.split("/"):
            return (
                False,
                "path traversal detected",
            )

        normalized = cls.normalize(
            target_file
        )

        if cls.is_protected(
            normalized
        ):
            return (
                False,
                "target is protected",
            )

        if normalized in cls.AUTO_UPGRADE_ALLOWLIST:
            return (
                True,
                "target is explicitly allowed",
            )

        is_tool, tool_reason = cls.is_valid_generated_tool_target(normalized)
        if is_tool:
            return (
                True,
                "generated tool target is explicitly allowed",
            )

        if normalized.startswith(cls.GENERATED_TOOLS_PREFIX):
            return (
                False,
                f"invalid generated tool target: {tool_reason}",
            )

        return (
            False,
            "target is not in the explicit auto-upgrade allowlist",
        )
