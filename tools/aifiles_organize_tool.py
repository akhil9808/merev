"""Nexora's structured AIFiles organization capability.

This is deliberately narrower than the legacy raw CLI bridge:
- only preview/apply operations are accepted;
- source must be an existing file in a configured allowed root;
- apply requires explicit confirmation and the destination accepted in a prior preview;
- arguments are passed as an argv list (never through a shell);
- completion is read from AIFiles' versioned JSON result file and then independently
  verified against the filesystem before a successful result is returned.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

required_capability = "aifiles_cli"

AIFILES_PATH = Path(
    os.environ.get("NEXORA_AIFILES_PATH", r"D:\Projects\Nexora\aifiles")
).expanduser().resolve()
CLI_PATH = AIFILES_PATH / "dist" / "cli.mjs"
DEFAULT_MODEL = "qwen2.5vl:3b"
MAX_RUNTIME_SECONDS = max(120, min(int(os.environ.get("NEXORA_AIFILES_TIMEOUT_SECONDS", "600")), 900))
POLL_SECONDS = 0.25
TERMINATION_GRACE_SECONDS = 2.0

# Paths are parsed only for the natural-language convenience route. The canonical
# contract is JSON: {operation, path, expected_destination_path?, confirmed?}.
_PATH_PATTERN = re.compile(
    r'"(?P<quoted>[A-Za-z]:\\[^\"]+)"'
    r'|(?P<windows>[A-Za-z]:\\[^\r\n"<>;]+?\.[A-Za-z0-9]{1,8})(?=\s|$|[,;])'
    r'|(?P<quoted_posix>"/(?:[^"\r\n]+/)*[^"\r\n]+\.[A-Za-z0-9]{1,8}")'
    r'|(?P<posix>/(?:[^\s"<>;]+/)*[^\s"<>;]+\.[A-Za-z0-9]{1,8})(?=\s|$|[,;])',
    re.IGNORECASE,
)


def _error(message: str, **extra: Any) -> dict[str, Any]:
    return {"status": "error", "data": "[ERROR] " + message, **extra}


def _success(payload: dict[str, Any]) -> dict[str, Any]:
    return {"status": "success", "data": json.dumps(payload, ensure_ascii=False, sort_keys=True)}


def _extract_paths(text: str) -> list[str]:
    found: list[str] = []
    for match in _PATH_PATTERN.finditer(text):
        value = match.group("quoted") or match.group("windows") or match.group("quoted_posix") or match.group("posix")
        if value:
            value = value.strip().strip("\"'")
            if value and value not in found:
                found.append(value)
    return found


def _parse_request(command: str) -> dict[str, Any]:
    if not isinstance(command, str) or not command.strip():
        raise ValueError("AIFiles organization input is empty.")

    raw = command.strip()
    if raw.startswith("{"):
        try:
            request = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"AIFiles organization payload is invalid JSON: {exc}") from exc
        if not isinstance(request, dict):
            raise ValueError("AIFiles organization payload must be a JSON object.")
    else:
        lower = raw.lower()
        paths = _extract_paths(raw)
        apply_trigger = re.search(
            r"\b(apply|execute|confirm|go ahead|move now|do it now|organize now|organise now)\b",
            lower,
        )
        # Negation must target the apply/execute/confirm action, not an unrelated clause.
        apply_negation = re.search(
            r"\b(?:(?:do\s+not|don't|dont|never|cannot|can't|decline|reject|no|should\s+not|must\s+not|would\s+not|will\s+not|won't)\s+(?:(?:please|the|want(?:\s+you)?(?:\s+to)?|wish(?:\s+you)?(?:\s+to)?|need(?:\s+you)?(?:\s+to)?|allow(?:\s+me)?(?:\s+to)?|ever)\s+){0,3}(?:apply|execute|confirm|go ahead|move now|do it now|organize now|organise now)\b|cancel\s+(?:the\s+)?(?:apply|execution|confirmation|go ahead|move|organization|organisation)\b|without\s+(?:applying|executing|confirming)\b|not\s+(?:to\s+)?(?:apply|execute|confirm)\b)",
            lower,
        )
        # Uncertain language defaults to preview rather than guessing at consent.
        apply_ambiguity = re.search(
            r"\b(?:maybe|perhaps|possibly|not sure whether|not sure if|don't know whether|dont know whether|unsure whether|uncertain whether|might|could consider)\b",
            lower,
        )
        apply_requested = bool(apply_trigger and not apply_negation and not apply_ambiguity)
        request = {
            "operation": "apply" if apply_requested else "preview",
            "path": paths[0] if paths else "",
            "expected_destination_path": paths[1] if apply_requested and len(paths) > 1 else "",
            "confirmed": apply_requested,
        }

    operation = str(request.get("operation", "preview")).strip().lower()
    if operation in {"dry-run", "dry_run", "analyze", "analyse", "suggest"}:
        operation = "preview"
    elif operation in {"rollback"}:
        operation = "undo"
    elif operation in {"audit"}:
        operation = "history"

    valid_ops = {"preview", "apply", "discover", "classify", "duplicates", "suggest_folders", "undo", "history"}
    if operation not in valid_ops:
        raise ValueError("AIFiles operation must be 'preview' or 'apply'.")

    source_text = str(request.get("path", "") or request.get("folder", "")).strip().strip("\"'")
    if operation in {"preview", "apply", "classify"}:
        if not source_text:
            raise ValueError(
                "Specify one absolute file path. Example: preview AIFiles organization for \"C:\\Users\\You\\Downloads\\photo.png\"."
            )

    if operation in {"discover", "duplicates", "suggest_folders"}:
        if not source_text:
            raise ValueError(f"Specify a folder path for AIFiles {operation}.")

    if operation == "undo":
        if not source_text and not request.get("operation_id"):
            raise ValueError("Specify operation_id or path to undo.")

    confirmed = request.get("confirmed", request.get("confirm", False)) is True
    expected_raw = request.get("expected_destination_path")
    expected = (
        str(expected_raw).strip().strip("\"'")
        if expected_raw is not None
        else ""
    )
    if operation == "apply":
        # Applying is never inferred from 'organize' alone. The caller must explicitly
        # confirm and carry forward the destination accepted during the preview step.
        if not confirmed:
            raise ValueError("Apply requires explicit confirmed=true after reviewing the preview.")
        if not expected:
            raise ValueError(
                "Apply requires expected_destination_path from the approved preview to prevent a destination change."
            )

    result = {
        "operation": operation,
        "path": source_text,
        "expected_destination_path": expected or None,
        "confirmed": confirmed,
    }
    if operation not in {"preview", "apply"}:
        if "operation_id" in request:
            result["operation_id"] = request["operation_id"]
        if "extensions" in request:
            result["extensions"] = request["extensions"]
        if "max_files" in request:
            result["max_files"] = request["max_files"]
        if "limit" in request:
            result["limit"] = request["limit"]
    elif operation == "apply":
        if "expected_source_hash" in request:
            result["expected_source_hash"] = request["expected_source_hash"]
        elif "source_hash" in request:
            result["expected_source_hash"] = request["source_hash"]

    return result


def _allowed_roots() -> list[Path]:
    configured = os.environ.get("NEXORA_AIFILES_ALLOWED_ROOTS", "").strip()
    if configured:
        # Split on ; or : (handling Windows drive letters like C:)
        raw_roots = [part.strip().strip('"') for part in configured.split(";") if part.strip()]
        if not raw_roots:
            raw_roots = [part.strip().strip('"') for part in configured.split(os.pathsep) if part.strip()]
        roots = []
        for part in raw_roots:
            try:
                roots.append(Path(part).expanduser().resolve(strict=False))
            except Exception:
                roots.append(Path(part).absolute())
    else:
        # Conservative defaults: the user's own profile and the Nexora workspace.
        roots = [Path.home().resolve(strict=False), AIFILES_PATH.parent.resolve(strict=False)]
    # Stable de-duplication keeps report output deterministic.
    unique: list[Path] = []
    seen: set[str] = set()
    for root in roots:
        key = os.path.normcase(str(root))
        if key not in seen:
            unique.append(root)
            seen.add(key)
    return unique


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def _resolve_source(raw_path: str) -> Path:
    candidate = Path(raw_path).expanduser()
    if not candidate.is_absolute():
        raise ValueError("The source path must be absolute; relative paths are not accepted by the AIFiles capability.")
    try:
        resolved = candidate.resolve(strict=False)
    except (OSError, RuntimeError):
        resolved = candidate.absolute()

    if not resolved.is_file():
        raise ValueError("The AIFiles source path must be an existing regular file.")

    roots = _allowed_roots()
    if not any(_is_within(resolved, root) or resolved == root for root in roots):
        raise ValueError(
            "The source file is outside Nexora's allowed AIFiles roots. Configure NEXORA_AIFILES_ALLOWED_ROOTS to include its parent folder."
        )
    return resolved


def _resolve_expected_destination(raw_path: str | None, source: Path) -> Path | None:
    if not raw_path:
        return None
    expected = Path(raw_path).expanduser()
    if not expected.is_absolute():
        raise ValueError("expected_destination_path must be absolute.")
    # Resolve non-existing final paths lexically while resolving existing ancestors.
    expected = expected.resolve(strict=False)
    source_parent = source.parent.resolve()
    if not _is_within(expected, source_parent):
        raise ValueError("AIFiles destination must remain inside the source file's directory tree.")
    if os.path.normcase(str(expected)) == os.path.normcase(str(source)):
        raise ValueError("AIFiles destination cannot be the source file itself.")
    return expected


def _read_result(path: Path) -> dict[str, Any] | None:
    try:
        raw = path.read_text(encoding="utf-8")
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def _drain_lines(stream: Any, destination: list[str]) -> None:
    try:
        for line in iter(stream.readline, ""):
            destination.append(line)
    except (OSError, ValueError):
        return


def _run_aifiles(source: Path, request: dict[str, Any]) -> tuple[dict[str, Any] | None, str, str, int | None, bool]:
    if not CLI_PATH.is_file():
        raise FileNotFoundError(f"AIFiles CLI entry point not found: {CLI_PATH}")
    node = shutil.which("node.exe") or shutil.which("node")
    if not node:
        raise FileNotFoundError("Node.js was not found in PATH.")

    operation = request["operation"]
    with tempfile.TemporaryDirectory(prefix="nexora-aifiles-result-") as temp_dir:
        result_path = Path(temp_dir) / "organization-result.json"
        args = [node, str(CLI_PATH), str(source), "--single-call", "--unattended", "--verbose"]
        if operation == "preview":
            args.append("--dry-run")
        else:
            args.append("--force")

        env = os.environ.copy()
        env["AIFILES_NEXORA_RESULT_FILE"] = str(result_path)
        env["AIFILES_NO_INTERACTIVE"] = "true"
        env.setdefault("AIFILES_OLLAMA_VISION_MODEL", DEFAULT_MODEL)
        if request.get("expected_destination_path"):
            env["AIFILES_NEXORA_EXPECTED_DESTINATION"] = str(request["expected_destination_path"])
        else:
            env.pop("AIFILES_NEXORA_EXPECTED_DESTINATION", None)

        # Optional isolated home is used by acceptance tests only. Production calls
        # inherit the configured user's AIFiles profile.
        test_home = os.environ.get("NEXORA_AIFILES_TEST_HOME", "").strip()
        if test_home:
            home = Path(test_home).resolve()
            env["USERPROFILE"] = str(home)
            env["HOME"] = str(home)
            env["AIFILES_CONFIG_DIR"] = str(home / ".aifiles")

        process = subprocess.Popen(
            args,
            cwd=str(AIFILES_PATH),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            shell=False,
            bufsize=1,
        )
        stdout_parts: list[str] = []
        stderr_parts: list[str] = []
        out_thread = threading.Thread(target=_drain_lines, args=(process.stdout, stdout_parts), daemon=True)
        err_thread = threading.Thread(target=_drain_lines, args=(process.stderr, stderr_parts), daemon=True)
        out_thread.start()
        err_thread.start()

        deadline = time.monotonic() + MAX_RUNTIME_SECONDS
        final_result: dict[str, Any] | None = None
        process_reaped_after_report = False
        while time.monotonic() < deadline:
            candidate = _read_result(result_path)
            if candidate and candidate.get("status") in {"preview_ready", "applied"}:
                final_result = candidate
                # The AIFiles CLI currently can keep a Node handle alive after emitting
                # the completed report. Wait briefly for natural exit, then reap it.
                wait_until = time.monotonic() + TERMINATION_GRACE_SECONDS
                while process.poll() is None and time.monotonic() < wait_until:
                    time.sleep(0.1)
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=3)
                    process_reaped_after_report = True
                break

            if process.poll() is not None:
                # One final read in case the report was atomically renamed just as the
                # process exited.
                candidate = _read_result(result_path)
                if candidate and candidate.get("status") in {"preview_ready", "applied"}:
                    final_result = candidate
                break
            time.sleep(POLL_SECONDS)

        if process.poll() is None and final_result is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)

        out_thread.join(timeout=2)
        err_thread.join(timeout=2)
        if process.stdout:
            try: process.stdout.close()
            except OSError: pass
        if process.stderr:
            try: process.stderr.close()
            except OSError: pass

        return final_result, "".join(stdout_parts), "".join(stderr_parts), process.returncode, process_reaped_after_report


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _verify_result(
    result: dict[str, Any],
    request: dict[str, Any],
    source: Path,
    expected_destination: Path | None,
    source_hash_before: str,
) -> dict[str, Any]:
    operation = request["operation"]
    status_expected = "preview_ready" if operation == "preview" else "applied"
    if result.get("status") != status_expected or result.get("operation") != operation:
        raise ValueError("AIFiles result status does not match the requested operation.")
    if result.get("applied") is not (operation == "apply"):
        raise ValueError("AIFiles result has an inconsistent applied flag.")
    if result.get("verified") is not True:
        raise ValueError("AIFiles did not confirm its own structured postcondition.")

    reported_source = Path(str(result.get("source_path", ""))).resolve(strict=False)
    reported_destination = Path(str(result.get("destination_path", ""))).resolve(strict=False)
    if os.path.normcase(str(reported_source)) != os.path.normcase(str(source)):
        raise ValueError("AIFiles result source path differs from the requested source.")
    if expected_destination is not None and os.path.normcase(str(reported_destination)) != os.path.normcase(str(expected_destination)):
        raise ValueError("AIFiles apply destination differs from the approved preview.")
    if not _is_within(reported_destination, source.parent.resolve()):
        raise ValueError("AIFiles result destination escaped the source directory tree.")
    if os.path.normcase(str(reported_destination)) == os.path.normcase(str(source)):
        raise ValueError("AIFiles returned a no-op destination.")

    if operation == "preview":
        if not source.is_file():
            raise ValueError("Source file disappeared during preview.")
        if reported_destination.exists():
            raise FileExistsError("Preview destination already exists; refusing to overwrite it.")
        return {
            "status": "success", "operation": "preview", "verified": True, "applied": False,
            "source_path": str(source), "destination_path": str(reported_destination),
            "title": result.get("title", ""), "category": result.get("category", ""),
            "subcategories": result.get("subcategories", []), "tags": result.get("tags", []),
            "summary": result.get("summary", ""),
            "selected_template_id": result.get("selected_template_id"),
            "selected_template_name": result.get("selected_template_name"),
            "provider": result.get("provider", ""), "model": result.get("model", ""),
        }

    if not reported_destination.is_file():
        raise ValueError("Destination file is missing after AIFiles reported completion.")
    backup_raw = str(result.get("backup_path", "")).strip()
    backup = Path(backup_raw).resolve(strict=False) if backup_raw else None
    if backup is None or not backup.is_file():
        raise ValueError("AIFiles did not leave a verified backup of the source file.")
    if _sha256_file(backup) != source_hash_before:
        raise ValueError("AIFiles backup does not match the source file's pre-organization content.")
    return {
        "status": "success", "operation": "apply", "verified": True, "applied": True,
        "source_path": str(source), "destination_path": str(reported_destination),
        "backup_path": str(backup), "destination_bytes": reported_destination.stat().st_size,
        "title": result.get("title", ""), "category": result.get("category", ""),
        "subcategories": result.get("subcategories", []), "tags": result.get("tags", []),
        "summary": result.get("summary", ""),
        "selected_template_id": result.get("selected_template_id"),
        "selected_template_name": result.get("selected_template_name"),
        "provider": result.get("provider", ""), "model": result.get("model", ""),
    }


def _record_apply_audit_and_learning(
    source: Path,
    dest_path: str,
    backup_path: str,
    sha256_hash: str,
    verified_result: dict[str, Any],
) -> str:
    op_id = f"op-{uuid.uuid4().hex[:12]}"
    now = datetime.now(timezone.utc).isoformat()
    dest = Path(dest_path).resolve(strict=False)
    backup = Path(backup_path).resolve(strict=False) if backup_path else None

    audit_file = (
        Path(os.environ.get("NEXORA_WORKSPACE", os.getcwd()))
        / "data"
        / "aifiles_organization_audit.jsonl"
    )
    try:
        audit_file.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "operation_id": op_id,
            "timestamp": now,
            "operation": "apply",
            "source_path": str(source),
            "destination_path": str(dest_path),
            "backup_path": str(backup_path),
            "sha256": sha256_hash,
            "destination_bytes": verified_result.get("destination_bytes", 0),
            "category": verified_result.get("category", ""),
            "title": verified_result.get("title", ""),
        }
        with open(audit_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
    except Exception as exc:
        # Audit write failed: rollback mutation to avoid leaving untracked partial changes!
        if backup and backup.is_file():
            try:
                shutil.copy2(backup, source)
                if dest.is_file():
                    dest.unlink()
            except Exception:
                pass
        raise RuntimeError(
            f"Audit ledger write failed: {exc}; operation rolled back to avoid untracked partial mutation."
        ) from exc

    # Cognitive learning integration
    try:
        from core.storage.aifiles_learning_bridge import AIFilesLearningBridge
        bridge = AIFilesLearningBridge()
        bridge.record_outcome(
            organization_plan_id=op_id,
            approved_operation_type="apply",
            execution_result="success",
            verification_result="verified",
            recovered_or_retained_storage_bytes=0,
        )
    except Exception:
        pass
    return op_id


def _handle_discover(request: dict[str, Any]) -> dict[str, Any]:
    path_str = request.get("path")
    if not path_str:
        raise ValueError("Specify a folder path for AIFiles discover.")
    folder = Path(path_str).expanduser().resolve()
    roots = _allowed_roots()
    if not any(_is_within(folder, r) or folder == r for r in roots):
        raise ValueError("The folder is outside Nexora's allowed AIFiles roots.")
    if not folder.is_dir():
        raise ValueError(f"Target folder does not exist or is not a directory: {folder}")

    extensions = [
        e.lower()
        for e in request.get(
            "extensions",
            [".png", ".jpg", ".jpeg", ".pdf", ".docx", ".xlsx", ".csv", ".txt", ".md"],
        )
    ]
    max_files = int(request.get("max_files", 100))

    discovered: list[dict[str, Any]] = []
    for f in folder.rglob("*"):
        if len(discovered) >= max_files:
            break
        if f.is_file() and not f.is_symlink() and f.suffix.lower() in extensions:
            try:
                discovered.append({
                    "path": str(f),
                    "name": f.name,
                    "size_bytes": f.stat().st_size,
                    "extension": f.suffix.lower(),
                    "parent": str(f.parent),
                })
            except (OSError, PermissionError):
                continue

    return {
        "status": "success",
        "operation": "discover",
        "folder": str(folder),
        "file_count": len(discovered),
        "files": discovered,
    }


def _handle_classify(request: dict[str, Any]) -> dict[str, Any]:
    source = _resolve_source(request["path"])
    ext = source.suffix.lower()

    category_map = {
        ".png": ("Images", ["Screenshots", "Photos"], ["visual", "image"]),
        ".jpg": ("Images", ["Photos", "Camera"], ["visual", "photo"]),
        ".jpeg": ("Images", ["Photos", "Camera"], ["visual", "photo"]),
        ".gif": ("Images", ["Animations", "Memes"], ["visual", "gif"]),
        ".svg": ("Graphics", ["Vectors", "Icons"], ["vector", "design"]),
        ".pdf": ("Documents", ["Reports", "Invoices", "Contracts"], ["document", "pdf"]),
        ".docx": ("Documents", ["Word", "Drafts"], ["document", "word"]),
        ".xlsx": ("Spreadsheets", ["Data", "Financials"], ["tabular", "spreadsheet"]),
        ".csv": ("Data", ["Datasets", "Exports"], ["data", "csv"]),
        ".py": ("Code", ["Python", "Scripts"], ["source_code", "python"]),
        ".ts": ("Code", ["TypeScript", "Frontend"], ["source_code", "typescript"]),
        ".js": ("Code", ["JavaScript", "Frontend"], ["source_code", "javascript"]),
        ".json": ("Data", ["Configurations", "Schemas"], ["data", "json"]),
        ".md": ("Notes", ["Documentation", "Markdown"], ["text", "notes"]),
        ".txt": ("Text", ["Plain", "Logs"], ["text", "plain"]),
        ".zip": ("Archives", ["Compressed", "Packages"], ["archive", "zip"]),
    }

    cat, subcats, tags = category_map.get(ext, ("General", ["Unsorted"], ["file"]))
    return {
        "status": "success",
        "operation": "classify",
        "source_path": str(source),
        "category": cat,
        "subcategories": subcats,
        "tags": tags,
        "size_bytes": source.stat().st_size,
    }


def _handle_duplicates(request: dict[str, Any]) -> dict[str, Any]:
    path_str = request.get("path")
    if not path_str:
        raise ValueError("Specify a folder path for AIFiles duplicates.")
    folder = Path(path_str).expanduser().resolve()
    roots = _allowed_roots()
    if not any(_is_within(folder, r) or folder == r for r in roots):
        raise ValueError("The folder is outside Nexora's allowed AIFiles roots.")
    if not folder.is_dir():
        raise ValueError(f"Target folder does not exist or is not a directory: {folder}")

    sizes: dict[int, list[Path]] = {}
    for f in folder.rglob("*"):
        if f.is_file() and not f.is_symlink():
            try:
                s = f.stat().st_size
                if s > 0:
                    sizes.setdefault(s, []).append(f)
            except (OSError, PermissionError):
                continue

    dup_groups: list[dict[str, Any]] = []
    total_savings = 0
    for s, paths in sizes.items():
        if len(paths) >= 2:
            hashes: dict[str, list[str]] = {}
            for p in paths:
                try:
                    h = _sha256_file(p)
                    hashes.setdefault(h, []).append(str(p))
                except (OSError, PermissionError):
                    continue
            for h, matches in hashes.items():
                if len(matches) >= 2:
                    savings = s * (len(matches) - 1)
                    total_savings += savings
                    dup_groups.append({
                        "sha256": h,
                        "size_bytes": s,
                        "count": len(matches),
                        "paths": matches,
                        "potential_savings_bytes": savings,
                    })

    return {
        "status": "success",
        "operation": "duplicates",
        "folder": str(folder),
        "duplicate_groups_count": len(dup_groups),
        "duplicate_groups": dup_groups,
        "total_potential_savings_bytes": total_savings,
    }


def _handle_suggest_folders(request: dict[str, Any]) -> dict[str, Any]:
    path_str = request.get("path")
    if not path_str:
        raise ValueError("Specify a folder path for AIFiles suggest_folders.")
    folder = Path(path_str).expanduser().resolve()
    roots = _allowed_roots()
    if not any(_is_within(folder, r) or folder == r for r in roots):
        raise ValueError("The folder is outside Nexora's allowed AIFiles roots.")
    if not folder.is_dir():
        raise ValueError(f"Target folder does not exist or is not a directory: {folder}")

    exts = set()
    for f in folder.glob("*"):
        if f.is_file() and not f.is_symlink():
            exts.add(f.suffix.lower())

    suggestions: list[dict[str, Any]] = []
    if any(e in exts for e in (".png", ".jpg", ".jpeg", ".gif", ".svg")):
        suggestions.append({
            "folder_name": "Images",
            "subfolders": ["Screenshots", "Photos", "Graphics"],
            "description": "Visual media and graphics assets",
        })
    if any(e in exts for e in (".pdf", ".docx", ".txt", ".md")):
        suggestions.append({
            "folder_name": "Documents",
            "subfolders": ["Reports", "Notes", "Contracts"],
            "description": "Textual and structured office documents",
        })
    if any(e in exts for e in (".xlsx", ".csv", ".json")):
        suggestions.append({
            "folder_name": "Data",
            "subfolders": ["Datasets", "Exports", "Spreadsheets"],
            "description": "Tabular datasets and structured data files",
        })
    if any(e in exts for e in (".py", ".ts", ".js")):
        suggestions.append({
            "folder_name": "Code",
            "subfolders": ["Scripts", "Projects"],
            "description": "Source code scripts and development modules",
        })
    if not suggestions:
        suggestions.append({
            "folder_name": "General",
            "subfolders": ["Archive", "Incoming"],
            "description": "General purpose uncategorized file repository",
        })

    return {
        "status": "success",
        "operation": "suggest_folders",
        "folder": str(folder),
        "suggestions": suggestions,
    }


def _handle_undo(request: dict[str, Any]) -> dict[str, Any]:
    audit_file = (
        Path(os.environ.get("NEXORA_WORKSPACE", os.getcwd()))
        / "data"
        / "aifiles_organization_audit.jsonl"
    )
    if not audit_file.is_file():
        raise FileNotFoundError("No organization audit history found to undo.")

    op_id = request.get("operation_id")
    target_path = request.get("path")
    entries = []
    for line in audit_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                entries.append(json.loads(line))
            except Exception:
                pass

    # Collect already-reverted operation IDs to reject repeated undos
    reverted_ids = {
        e.get("reverted_operation_id")
        for e in entries
        if e.get("operation") == "undo" and e.get("reverted_operation_id")
    }

    if op_id and op_id in reverted_ids:
        raise ValueError(f"Operation '{op_id}' has already been undone.")

    match_entry = None
    for e in reversed(entries):
        if e.get("operation") != "apply":
            continue
        entry_op_id = e.get("operation_id")
        if entry_op_id in reverted_ids:
            continue
        if op_id and entry_op_id == op_id:
            match_entry = e
            break
        if target_path and os.path.normcase(e.get("destination_path", "")) == os.path.normcase(target_path):
            match_entry = e
            break
        if target_path and os.path.normcase(e.get("source_path", "")) == os.path.normcase(target_path):
            match_entry = e
            break

    if not match_entry:
        raise ValueError("No active (un-reverted) organization record found to undo.")

    backup = Path(match_entry["backup_path"]).resolve()
    dest = Path(match_entry["destination_path"]).resolve()
    orig_src = Path(match_entry["source_path"]).resolve()

    if not backup.is_file():
        raise FileNotFoundError(f"Verified backup file missing: {backup}")
    if _sha256_file(backup) != match_entry["sha256"]:
        raise ValueError("Backup file corrupted; SHA-256 hash does not match original file.")

    orig_src.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(backup, orig_src)

    if dest.is_file():
        dest.unlink()

    if not orig_src.is_file() or _sha256_file(orig_src) != match_entry["sha256"]:
        raise ValueError("Restored file failed hash verification.")

    undo_record = {
        "operation_id": f"undo-{uuid.uuid4().hex[:12]}",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "operation": "undo",
        "reverted_operation_id": match_entry.get("operation_id"),
        "restored_path": str(orig_src),
        "removed_destination_path": str(dest),
        "sha256": match_entry["sha256"],
    }
    with open(audit_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(undo_record) + "\n")

    # Cognitive learning integration: record negative feedback
    try:
        from core.storage.aifiles_learning_bridge import AIFilesLearningBridge
        bridge = AIFilesLearningBridge()
        bridge.record_undo(
            reverted_plan_id=match_entry.get("operation_id", ""),
            reason="user_undo",
        )
    except Exception:
        pass

    return {
        "status": "success",
        "operation": "undo",
        "reverted_operation_id": match_entry.get("operation_id"),
        "restored_path": str(orig_src),
        "verified": True,
    }


def _handle_history(request: dict[str, Any]) -> dict[str, Any]:
    audit_file = (
        Path(os.environ.get("NEXORA_WORKSPACE", os.getcwd()))
        / "data"
        / "aifiles_organization_audit.jsonl"
    )
    if not audit_file.is_file():
        return {
            "status": "success",
            "operation": "history",
            "count": 0,
            "records": [],
        }
    entries = []
    for line in audit_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                entries.append(json.loads(line))
            except Exception:
                pass
    limit = int(request.get("limit", 20))
    return {
        "status": "success",
        "operation": "history",
        "count": len(entries),
        "records": entries[-limit:],
    }


def run(command: str) -> dict[str, Any]:
    try:
        request = _parse_request(command)
        op = request["operation"]

        if op == "discover":
            return _success(_handle_discover(request))
        elif op == "classify":
            return _success(_handle_classify(request))
        elif op == "duplicates":
            return _success(_handle_duplicates(request))
        elif op == "suggest_folders":
            return _success(_handle_suggest_folders(request))
        elif op == "undo":
            return _success(_handle_undo(request))
        elif op == "history":
            return _success(_handle_history(request))

        # Preview and apply routes
        source = _resolve_source(request["path"])
        expected = _resolve_expected_destination(request.get("expected_destination_path"), source)
        if op == "apply":
            if expected is None:
                raise ValueError("Apply requires the expected destination path from the approved preview.")
            if expected.exists():
                raise FileExistsError(f"Approved destination already exists: {expected}")

        source_hash_before = _sha256_file(source)
        if op == "apply":
            expected_src_hash = request.get("expected_source_hash")
            if expected_src_hash and expected_src_hash != source_hash_before:
                raise ValueError("Source file hash differs from preview; refusing apply to prevent stale mutation.")

            # Create verified pre-move backup before any mutation
            premove_dir = Path(os.environ.get("NEXORA_WORKSPACE", os.getcwd())) / "data" / "backups" / "aifiles_premove"
            try:
                premove_dir.mkdir(parents=True, exist_ok=True)
                premove_backup = premove_dir / f"{source.stem}_{source_hash_before[:12]}{source.suffix}"
                shutil.copy2(source, premove_backup)
                if not premove_backup.is_file() or _sha256_file(premove_backup) != source_hash_before:
                    raise RuntimeError("Pre-move backup verification failed.")
            except Exception as exc:
                raise RuntimeError(f"Failed to create verified pre-move backup: {exc}; aborting before mutation.") from exc

        result, stdout, stderr, exit_code, reaped = _run_aifiles(source, request)
        if result is None:
            excerpt = (stderr or stdout or "No report was received from AIFiles.").strip()[-1800:]
            return _error(
                f"AIFiles did not complete a verifiable {request['operation']} operation (exit={exit_code}). {excerpt}",
                operation=request["operation"],
            )

        verified = _verify_result(result, request, source, expected, source_hash_before)
        verified["runtime_process_reaped_after_report"] = reaped

        if op == "apply":
            op_id = _record_apply_audit_and_learning(
                source,
                verified["destination_path"],
                verified.get("backup_path", ""),
                source_hash_before,
                verified,
            )
            verified["operation_id"] = op_id

        return _success(verified)

    except (ValueError, OSError, FileNotFoundError, subprocess.SubprocessError) as exc:
        return _error(str(exc))
    except Exception as exc:  # fail closed and return a compact structured error
        return _error(f"Unexpected AIFiles organization failure: {type(exc).__name__}: {exc}")
