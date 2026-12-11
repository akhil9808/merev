"""Deterministic MEREV release packager (committed-source only, non-destructive)."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path

INCLUDE_PREFIXES = (
    "api/",
    "automation/",
    "config/",
    "core/",
    "engineering/",
    "prompts/",
    "providers/",
    "schemas/",
    "server/",
    "tools/",
    "scripts/",
    "nexora-frontend/src/",
    "nexora-frontend/public/",
)

INCLUDE_EXACT = {
    "config.py",
    "requirements.txt",
    ".env.example",
    "nexora_setup.py",
    "nexora-frontend/package.json",
    "nexora-frontend/package-lock.json",
    "nexora-frontend/next.config.mjs",
    "nexora-frontend/next.config.js",
    "nexora-frontend/next.config.ts",
    "nexora-frontend/postcss.config.mjs",
    "nexora-frontend/tailwind.config.js",
    "nexora-frontend/.env.local.example",
    "nexora-frontend/tsconfig.json",
    "architecture_audit/MEREV_V01_DEPLOYMENT_AND_OPERATIONS.md",
}

REQUIRED_IN_ARCHIVE = {
    "server/main.py",
    "server/routers/control_center.py",
    "core/local_intelligence/memory_budget_controller.py",
    "core/assistant/backup_service.py",
    "scripts/merev_launcher.pyw",
    "nexora-frontend/.next/BUILD_ID",
    "nexora-frontend/public/merev-logo.svg",
    ".env.example",
    "requirements.txt",
}

EXCLUDE_DIR_NAMES = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    "node_modules",
    "cache",
    "data",
    "dist",
    "chrome_data",
    "tests",
}

EXCLUDE_SUFFIXES = {".pyc", ".pyo", ".log", ".tmp", ".bak", ".db", ".sqlite"}
EXCLUDE_FILENAMES = {".env", ".env.local"}


def _should_exclude(rel_path: Path) -> bool:
    name_l = rel_path.name.lower()
    if rel_path.name in EXCLUDE_FILENAMES or name_l.startswith(".env.") and name_l != ".env.example" and name_l != ".env.local.example":
        return True
    if rel_path.suffix.lower() in EXCLUDE_SUFFIXES:
        return True
    if any(tok in name_l for tok in (".bak", "_backup", "-backup", "backups", "gate_a_backup", "gate_b_backup", "gate_b_correction", "test_failing")):
        return True
    if any(part in EXCLUDE_DIR_NAMES or "backups" in part.lower() or "-backup" in part.lower() or "_backup" in part.lower() for part in rel_path.parts[:-1]):
        return True
    return False


def _assert_clean_committed_source(repo_root: Path) -> str:
    status = subprocess.check_output(
        ["git", "-C", str(repo_root), "status", "--porcelain"],
        text=True,
    )
    dirty = []
    for line in status.splitlines():
        if not line.strip():
            continue
        p = line[3:].strip().strip('"')
        if p.startswith(("dist/", "nexora-frontend/.next/")):
            continue
        dirty.append(line)
    if dirty:
        raise RuntimeError(f"Refusing to package uncommitted source changes: {dirty[:10]}")
    return subprocess.check_output(["git", "-C", str(repo_root), "rev-parse", "HEAD"], text=True).strip()


def build_release_package(repo_root: Path, out_dir: Path, version: str = "0.1.1") -> dict:
    source_commit = _assert_clean_committed_source(repo_root)

    frontend_dir = repo_root / "nexora-frontend"
    build_id = frontend_dir / ".next" / "BUILD_ID"
    if not build_id.is_file():
        npm_cmd = shutil.which("npm")
        if not npm_cmd:
            raise RuntimeError("npm not found to build production frontend")
        subprocess.run([npm_cmd, "run", "build"], cwd=str(frontend_dir), check=True)
        if not build_id.is_file():
            raise RuntimeError("Production frontend build did not produce .next/BUILD_ID")

    committed = subprocess.check_output(
        ["git", "-C", str(repo_root), "ls-tree", "-r", "--name-only", "HEAD"],
        text=True,
    ).splitlines()

    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"merev-v{version}-win64.zip"
    sha_path = out_dir / f"merev-v{version}-win64.sha256"
    manifest_path = out_dir / f"merev-v{version}-manifest.json"

    archived_files: list[dict] = []
    archived_set: set[str] = set()

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel_str in sorted(committed):
            if not (rel_str in INCLUDE_EXACT or rel_str.startswith(INCLUDE_PREFIXES)):
                continue
            rel = Path(rel_str)
            if _should_exclude(rel):
                continue
            src = repo_root / rel
            if src.is_file():
                zf.write(src, arcname=rel.as_posix())
                archived_files.append({"path": rel.as_posix(), "bytes": src.stat().st_size})
                archived_set.add(rel.as_posix())

        next_dir = frontend_dir / ".next"
        for item in sorted(next_dir.rglob("*")):
            if not item.is_file():
                continue
            rel = item.relative_to(repo_root)
            if _should_exclude(rel):
                continue
            zf.write(item, arcname=rel.as_posix())
            archived_files.append({"path": rel.as_posix(), "bytes": item.stat().st_size})
            archived_set.add(rel.as_posix())

    missing_req = sorted(REQUIRED_IN_ARCHIVE - archived_set)
    if missing_req:
        zip_path.unlink(missing_ok=True)
        raise RuntimeError(f"Missing required runtime/build files in archive: {missing_req}")

    hasher = hashlib.sha256()
    with open(zip_path, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    digest = hasher.hexdigest()
    sha_path.write_text(f"{digest}  {zip_path.name}\n", encoding="utf-8")

    manifest = {
        "package_name": zip_path.name,
        "version": version,
        "source_commit": source_commit,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "sha256": digest,
        "archive_bytes": zip_path.stat().st_size,
        "total_files": len(archived_files),
        "excludes_env_and_user_data": True,
        "reproducible_from_committed_source": True,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Build reproducible MEREV release package from committed source")
    parser.add_argument("--out-dir", default="dist", help="Output directory (default: dist)")
    parser.add_argument("--version", default="0.1.1", help="Release version (default: 0.1.1)")
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parent.parent
    manifest = build_release_package(repo_root, repo_root / args.out_dir, version=args.version)
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
