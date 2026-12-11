# MEREV — Public Snapshot Manifest

**Snapshot Directory:** `D:\Projects\merev`  
**Source Commit:** `D:\Projects\Nexora-cie-m1` (`feat/cie-milestone-1` @ `0ac77383bdd4e48fcd7681bca92366eda8aeb975`)  
**Original Repo (`D:\Projects\Nexora`) & Releases (`v0.1.0`, `v0.1.1`):** Untouched

---

## 1. Curated Snapshot Size & Inventory

- **Source-only size (excluding `node_modules/`, `.next/`, `.pytest_cache/`, `__pycache__/`):** `7.83 MB` across `1,022` files (including `4` generated synthetic placeholder JPEGs and newly added `LICENSE`, `NOTICE`, `README.md`, `SECURITY.md`, `CONTRIBUTING.md`, `.gitignore`, `.github/`, and curated `requirements*.txt`).
- **Included Directories:**
  - `api/`, `automation/`, `config/`, `core/`, `engineering/`, `prompts/`, `providers/`, `schemas/`, `server/`, `tools/`, `scripts/`
  - `nexora-frontend/` (`src/`, `public/` excluding `nexora-logo.png`, `package.json`, `package-lock.json`, `next.config.*`, `tsconfig.json`, `tailwind.config.js`, `postcss.config.mjs`, `.env.local.example`)
  - `tests/` (curated suites + `4` synthetic `tests/datasets/test_pipeline/*.jpg` placeholders)
  - `.github/` (`PULL_REQUEST_TEMPLATE.md`, `ISSUE_TEMPLATE/{bug_report.md,feature_request.md}`)
  - Root metadata: `LICENSE`, `NOTICE`, `README.md`, `SECURITY.md`, `CONTRIBUTING.md`, `.gitignore`, `.env.example`, `requirements.txt`, `requirements-optional.txt`, `config.py`, `nexora_setup.py`.

## 2. Excluded Files & Reasons (`208` files inside included dirs + entire non-runtime dirs)

- **Databases & Runtime Logs (`data/`, `archive/`):** Excluded SQLite DBs (`archive/phase1_data_backup/vector_db/chroma.sqlite3`), event/action logs (`data/events/event_log.jsonl`, `data/observability/event_trace.json`, `data/action_journal/`), and runtime JSONs to prevent leaking local machine history.
- **Backup & Scratch Clutter:** Excluded `208` `*.bak`, `*-backup-*`, `_backup`, `.recon*`, `test_backups/`, `nexora-frontend-backup-before-region-zoom/`, and `naoa*` files.
- **Bloat & Historical Dumps:** Excluded `160+ MB` of root text/CSV dumps (`repository_inventory.txt`, `repository_tree.txt`, `tree.txt`, `project_tree.txt`, `ArchitectureSnapshot/`, `engineering_analysis/`).
- **Obsolete Branding & Personal Fixtures:** Excluded `nexora-frontend/public/nexora-logo.png` (`4.11 MB`) and replaced the `4` original images in `tests/datasets/test_pipeline/` with synthetic Pillow-generated placeholders (`bank_statement.jpg`, `flight_ticket.jpg`, `medical_prescription.jpg`, `passport_scan.jpg`).
- **Internal Developer Docs:** Removed `core/CANONICAL_COMPONENTS.md` and `core/MIGRATION_MAP.md` (`file:///D:/Projects/Nexora/...` links).
