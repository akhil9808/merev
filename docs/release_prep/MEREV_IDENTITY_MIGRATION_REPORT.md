# MEREV — Identity Migration Report

**Snapshot Directory:** `D:\Projects\merev`  
**Product Identity:** `MEREV — A Local-First Personal AI Operating Environment`  
**Tagline:** `Your intelligence. Your machine. Your future.`

---

## 1. User-Facing Branding Migrated to MEREV

- `server/main.py:75-79`: `FastAPI(title="MEREV API", description="MEREV — A Local-First Personal AI Operating Environment", ...)`
- `server/routers/control_center.py:215`: `/api/control/status` `"system": "MEREV"` (verified live on port `8011`: `/api/health` `"system": "MEREV"`).
- `server/routers/control_center.py:842,861` & `server/routers/jobs.py:178`: Added `"[MEREV] ..."` prefixes alongside legacy `"[Nexora] ..."` checks.
- `core/continuous_loop.py:12`: `"🚀 MEREV Learning Mode Started..."`.
- `nexora-frontend/package.json:2-4`: `"name": "merev-frontend"`, `"license": "Apache-2.0"`.
- `nexora-frontend/public/nexora-logo.png`: Removed (`merev-logo.svg` retained).
- `nexora-frontend/src/app/layout.tsx`: Already `"MEREV OS — Your intelligence. Your machine. Your future."`.

## 2. Intentionally Retained Compatibility & Internal Identifiers

1. **Database Filenames (`data/nexora_memory.db`, `data/nexora_sources.db`):** Retained in `control_center.py` and memory modules so existing user databases remain readable without forced migration.
2. **Browser `localStorage` Fallbacks (`nexora_active_nav`, `nexora_zoom_level`):** Retained in `AdaptiveControlCenter.tsx` as fallback after `merev_active_nav` / `merev_zoom_level`.
3. **Frontend Directory (`nexora-frontend/`):** Retained for launcher (`merev_launcher.pyw:425`), installer, and packager path stability; can be renamed to `frontend/` in a future dedicated refactor.
4. **Internal Symbols (`NexoraWSClient`, `NexoraEvent`, `--nexora-*` CSS vars, `nexora-eventbus-worker`, `NexoraDaemon`, `config` `nexora.*` keys):** Internal-only; renaming deferred to avoid breaking WebSocket/CSS/daemon contracts without full-stack regression.
5. **Legacy Compatibility Shim (`core/config.py`):** Preserved for legacy callers.
