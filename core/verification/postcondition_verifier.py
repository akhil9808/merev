"""
Nexora AI OS — Canonical Postcondition Verifier

FIX-08:
  Completion must be established from observable state.

The verifier intentionally does NOT trust:
- tool success strings
- ExecutionResult.output alone
- model-generated claims

For explicit filesystem requests it verifies:
- existence
- exact path
- exact UTF-8 content
- exact byte count

For explicit read requests it verifies:
- target existence
- expected content is observable in the returned output

For summary/path steps it verifies the underlying file state before
allowing the step to be considered complete.

No filesystem mutation occurs here.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PostconditionResult:
    verified: bool
    kind: str
    reason: str
    evidence: dict


class PostconditionVerifier:
    """
    Deterministic, read-only verification boundary.

    This class does not execute tools and does not modify the workspace.
    """

    _EXACT_CONTENT_RE = re.compile(
        r"\bexact(?:ly)?\s+(?:this\s+)?content\s*:\s*",
        re.IGNORECASE,
    )

    _FILE_RE = re.compile(
        r"\bfile\s+(?:named\s+)?"
        r"(?P<filename>[^\s:]+)",
        re.IGNORECASE,
    )

    def verify(
        self,
        step: str,
        output: str | None = None,
    ) -> PostconditionResult:
        if not isinstance(step, str) or not step.strip():
            return PostconditionResult(
                verified=False,
                kind="invalid_step",
                reason="step is empty or not a string",
                evidence={},
            )

        task = step.strip()
        lower = task.lower()
        output_text = (
            output
            if isinstance(output, str)
            else ""
        )

        # AIFiles organization reports are machine-readable; verify filesystem
        # postconditions independently rather than trusting the success message.
        organization_intent = re.search(
            r"\b(organize|organise|organization|organisation|sort|classify|categorize|categorise|file away)\b",
            lower,
        )
        absolute_file_reference = re.search(
            r'"[A-Za-z]:\\[^"\r\n]+\.[A-Za-z0-9]{1,8}"'
            r'|[A-Za-z]:\\[^\r\n"<>;]+?\.[A-Za-z0-9]{1,8}(?=\s|$|[,;])'
            r'|"(?P<quoted_posix>/(?:[^"\r\n]+/)*[^"\r\n]+\.[A-Za-z0-9]{1,8})"'
            r'|/(?:[^\s"<>;]+/)*[^\s"<>;]+\.[A-Za-z0-9]{1,8}(?=\s|$|[,;])',
            task,
            re.IGNORECASE,
        )
        if organization_intent and absolute_file_reference:
            return self._verify_aifiles_organization(output_text)

        # -----------------------------------------------------
        # EXACT FILE CREATE / WRITE
        # -----------------------------------------------------

        exact_match = self._EXACT_CONTENT_RE.search(task)

        if (
            exact_match
            and re.search(
                r"\b(create|make|write|save)\s+"
                r"(?:a\s+)?file\b",
                task,
                re.IGNORECASE,
            )
        ):
            content = task[
                exact_match.end():
            ].lstrip()

            filename_match = self._FILE_RE.search(
                task[:exact_match.start()]
            )

            if not filename_match:
                return PostconditionResult(
                    verified=False,
                    kind="file_write",
                    reason="could not extract target filename",
                    evidence={},
                )

            filename = (
                filename_match.group("filename")
                .strip()
                .strip("\"'")
            )

            return self._verify_exact_file(
                filename=filename,
                expected_content=content,
            )

        # -----------------------------------------------------
        # FILE READ
        # -----------------------------------------------------

        if re.search(
            r"\b(read|open|load)\s+"
            r"(?:the\s+)?file\b",
            lower,
        ):
            filename_match = self._FILE_RE.search(task)

            if filename_match:
                filename = (
                    filename_match.group("filename")
                    .strip()
                    .strip("\"'")
                )

                path = self._resolve_workspace_path(
                    filename
                )

                if not path.exists():
                    return PostconditionResult(
                        verified=False,
                        kind="file_read",
                        reason="target file does not exist",
                        evidence={
                            "path": str(path),
                            "exists": False,
                        },
                    )

                # A read step is considered grounded only when
                # the actual content was present in the result.
                actual = path.read_text(
                    encoding="utf-8"
                )

                visible = output_text

                # The AIFiles read adapter emits:
                # --- CONTENT START ---
                # <content>
                # --- CONTENT END ---
                # Extract that region when present.
                content_match = re.search(
                    r"---\s*CONTENT START\s*---\s*"
                    r"(.*?)"
                    r"---\s*CONTENT END\s*---",
                    visible,
                    re.DOTALL | re.IGNORECASE,
                )

                if content_match:
                    returned_content = (
                        content_match.group(1)
                    )

                    # The CONTENT START/END markers are transport framing.
                    # Remove only the newline immediately created by that
                    # framing. Do not call .strip(), because leading/trailing
                    # whitespace may be legitimate file content.
                    returned_content = returned_content.replace(
                        "\r\n",
                        "\n",
                    )
                    if returned_content.startswith("\n"):
                        returned_content = returned_content[1:]
                    if returned_content.endswith("\n"):
                        returned_content = returned_content[:-1]

                    verified = (
                        returned_content == actual
                    )
                else:
                    verified = (
                        actual in visible
                    )

                return PostconditionResult(
                    verified=verified,
                    kind="file_read",
                    reason=(
                        "actual file content matched returned "
                        "read evidence"
                        if verified
                        else
                        "returned read evidence did not match "
                        "actual file content"
                    ),
                    evidence={
                        "path": str(path),
                        "exists": True,
                        "bytes": path.stat().st_size,
                        "actual_content": actual,
                        "returned_content": (
                            content_match.group(1)
                            if content_match
                            else visible
                        ),
                    },
                )

        # -----------------------------------------------------
        # SUMMARIZE FILE
        # -----------------------------------------------------

        if "summarize" in lower and "file" in lower:
            filename_match = re.search(
                r"\bfrom\s+([A-Za-z0-9._-]+\.[A-Za-z0-9_-]+)\b",
                task,
                re.IGNORECASE,
            )

            if filename_match is None:
                filename_match = self._FILE_RE.search(task)

            if filename_match:
                filename = (
                    filename_match.group(1)
                    .strip()
                    .strip("\"'")
                )

                path = self._resolve_workspace_path(
                    filename
                )

                if not path.exists():
                    return PostconditionResult(
                        verified=False,
                        kind="summary",
                        reason="source file does not exist",
                        evidence={
                            "path": str(path),
                            "exists": False,
                        },
                    )

                if not output_text.strip():
                    return PostconditionResult(
                        verified=False,
                        kind="summary",
                        reason="summary output is empty",
                        evidence={
                            "path": str(path),
                        },
                    )

                actual = path.read_text(
                    encoding="utf-8"
                )

                return PostconditionResult(
                    verified=True,
                    kind="summary",
                    reason=(
                        "source file exists and summary output "
                        "is non-empty"
                    ),
                    evidence={
                        "path": str(path),
                        "exists": True,
                        "bytes": path.stat().st_size,
                        "source_content": actual,
                        "summary_output": output_text,
                    },
                )

        # -----------------------------------------------------
        # FULL PATH
        # -----------------------------------------------------

        if "full path" in lower and "file" in lower:
            filename_match = self._FILE_RE.search(task)

            if filename_match:
                filename = (
                    filename_match.group("filename")
                    .strip()
                    .strip("\"'")
                )

                path = self._resolve_workspace_path(
                    filename
                )

                exists = path.exists()

                reported_match = re.search(
                    r"[A-Za-z]:\\[^\r\n]+",
                    output_text,
                )

                reported = (
                    reported_match.group(0).strip()
                    if reported_match
                    else ""
                )

                normalized_reported = (
                    os.path.normcase(
                        os.path.normpath(reported)
                    )
                    if reported
                    else ""
                )

                normalized_actual = (
                    os.path.normcase(
                        os.path.normpath(str(path))
                    )
                )

                verified = (
                    exists
                    and normalized_reported
                    == normalized_actual
                )

                return PostconditionResult(
                    verified=verified,
                    kind="path",
                    reason=(
                        "reported path matches existing "
                        "workspace file"
                        if verified
                        else
                        "reported path is missing or incorrect"
                    ),
                    evidence={
                        "path": str(path),
                        "exists": exists,
                        "reported_path": reported,
                        "expected_path": str(path),
                    },
                )

        # -----------------------------------------------------
        # NON-FILESYSTEM STEPS
        # -----------------------------------------------------

        return PostconditionResult(
            verified=True,
            kind="not_applicable",
            reason="no deterministic filesystem postcondition",
            evidence={},
        )

    # ---------------------------------------------------------
    # AIFILES ORGANIZATION VERIFICATION
    # ---------------------------------------------------------

    def _verify_aifiles_organization(
        self,
        output_text: str,
    ) -> PostconditionResult:
        try:
            payload = json.loads(output_text)
        except (TypeError, json.JSONDecodeError):
            return PostconditionResult(
                verified=False,
                kind="aifiles_organization",
                reason="AIFiles organization result is not valid JSON",
                evidence={},
            )

        # Some tool-execution wrappers return {status, data:<JSON string>}.
        if isinstance(payload, dict) and isinstance(payload.get("data"), str):
            try:
                nested = json.loads(payload["data"])
                if isinstance(nested, dict):
                    payload = nested
            except json.JSONDecodeError:
                pass

        if not isinstance(payload, dict) or payload.get("status") != "success":
            return PostconditionResult(
                verified=False,
                kind="aifiles_organization",
                reason="AIFiles organization result did not report structured success",
                evidence={"result_type": type(payload).__name__},
            )

        operation = payload.get("operation")
        if operation not in {"preview", "apply"}:
            return PostconditionResult(
                verified=False,
                kind="aifiles_organization",
                reason="AIFiles organization operation is invalid",
                evidence={"operation": operation},
            )
        if payload.get("verified") is not True or payload.get("applied") is not (operation == "apply"):
            return PostconditionResult(
                verified=False,
                kind="aifiles_organization",
                reason="AIFiles organization report has inconsistent verification flags",
                evidence={"operation": operation, "verified": payload.get("verified"), "applied": payload.get("applied")},
            )

        source_raw = payload.get("source_path")
        destination_raw = payload.get("destination_path")
        if not isinstance(source_raw, str) or not source_raw.strip() or not isinstance(destination_raw, str) or not destination_raw.strip():
            return PostconditionResult(
                verified=False,
                kind="aifiles_organization",
                reason="AIFiles organization report is missing source/destination paths",
                evidence={},
            )

        try:
            source = Path(source_raw).resolve(strict=False)
            destination = Path(destination_raw).resolve(strict=False)
            source_parent = source.parent.resolve(strict=False)
            destination.relative_to(source_parent)
        except (OSError, RuntimeError, ValueError) as exc:
            return PostconditionResult(
                verified=False,
                kind="aifiles_organization",
                reason="AIFiles destination is invalid or escapes the source directory tree",
                evidence={"source_path": source_raw, "destination_path": destination_raw, "detail": str(exc)},
            )

        if os.path.normcase(str(source)) == os.path.normcase(str(destination)):
            return PostconditionResult(
                verified=False,
                kind="aifiles_organization",
                reason="AIFiles destination equals the source path",
                evidence={"source_path": str(source), "destination_path": str(destination)},
            )

        if operation == "preview":
            source_ok = source.is_file()
            destination_absent = not destination.exists()
            verified = source_ok and destination_absent
            return PostconditionResult(
                verified=verified,
                kind="aifiles_organization_preview",
                reason=(
                    "preview source exists and destination is unused"
                    if verified
                    else "preview source is missing or destination already exists"
                ),
                evidence={
                    "source_path": str(source),
                    "source_exists": source_ok,
                    "destination_path": str(destination),
                    "destination_absent": destination_absent,
                    "title": payload.get("title", ""),
                    "category": payload.get("category", ""),
                    "tags": payload.get("tags", []),
                },
            )

        backup_raw = payload.get("backup_path")
        if not isinstance(backup_raw, str) or not backup_raw.strip():
            return PostconditionResult(
                verified=False,
                kind="aifiles_organization_apply",
                reason="applied organization report is missing its backup path",
                evidence={"destination_path": str(destination)},
            )
        backup = Path(backup_raw).resolve(strict=False)
        destination_ok = destination.is_file()
        backup_ok = backup.is_file()
        verified = destination_ok and backup_ok
        return PostconditionResult(
            verified=verified,
            kind="aifiles_organization_apply",
            reason=(
                "organized destination and source backup both exist"
                if verified
                else "organized destination or source backup is missing"
            ),
            evidence={
                "source_path": str(source),
                "destination_path": str(destination),
                "destination_exists": destination_ok,
                "backup_path": str(backup),
                "backup_exists": backup_ok,
                "destination_bytes": destination.stat().st_size if destination_ok else None,
            },
        )

    # ---------------------------------------------------------
    # EXACT FILE VERIFICATION
    # ---------------------------------------------------------

    def _verify_exact_file(
        self,
        filename: str,
        expected_content: str,
    ) -> PostconditionResult:
        path = self._resolve_workspace_path(
            filename
        )

        if not path.exists():
            return PostconditionResult(
                verified=False,
                kind="file_write",
                reason="target file does not exist",
                evidence={
                    "path": str(path),
                    "exists": False,
                    "expected_content": expected_content,
                },
            )

        if not path.is_file():
            return PostconditionResult(
                verified=False,
                kind="file_write",
                reason="target path exists but is not a file",
                evidence={
                    "path": str(path),
                    "exists": True,
                    "is_file": False,
                },
            )

        raw = path.read_bytes()

        try:
            actual = raw.decode(
                "utf-8"
            )
        except UnicodeDecodeError as exc:
            return PostconditionResult(
                verified=False,
                kind="file_write",
                reason=(
                    "target file is not valid UTF-8: "
                    f"{exc}"
                ),
                evidence={
                    "path": str(path),
                    "bytes": len(raw),
                },
            )

        byte_match = (
            len(raw)
            == len(
                expected_content.encode(
                    "utf-8"
                )
            )
        )

        content_match = (
            actual
            == expected_content
        )

        verified = (
            byte_match
            and content_match
        )

        return PostconditionResult(
            verified=verified,
            kind="file_write",
            reason=(
                "filesystem state exactly matches requested content"
                if verified
                else
                "filesystem state does not exactly match requested content"
            ),
            evidence={
                "path": str(path),
                "exists": True,
                "bytes": len(raw),
                "expected_bytes": len(
                    expected_content.encode(
                        "utf-8"
                    )
                ),
                "actual_content": actual,
                "expected_content": expected_content,
                "byte_match": byte_match,
                "content_match": content_match,
            },
        )

    # ---------------------------------------------------------
    # WORKSPACE RESOLUTION
    # ---------------------------------------------------------

    def _resolve_workspace_path(
        self,
        filename: str,
    ) -> Path:
        candidate = Path(
            filename
        )

        workspace = Path(
            r"D:\Projects\Nexora"
        ).resolve()

        # Resolve first so existing symlinks/junctions are considered,
        # then enforce the workspace boundary for absolute and relative paths.
        resolved = (
            candidate.resolve()
            if candidate.is_absolute()
            else (workspace / candidate).resolve()
        )

        try:
            resolved.relative_to(workspace)
        except ValueError as exc:
            raise ValueError(
                f"Postcondition path escapes Nexora workspace: {resolved}"
            ) from exc

        return resolved


__all__ = [
    "PostconditionResult",
    "PostconditionVerifier",
]
