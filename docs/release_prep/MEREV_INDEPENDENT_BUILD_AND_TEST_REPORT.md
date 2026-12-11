# MEREV — Independent Snapshot Build & Test Report

**Snapshot Directory:** `D:\Projects\merev`  
**All checks below were executed directly inside `D:\Projects\merev`.**

---

## 1. Backend Tests (`pytest`)
- **Command:** `python -m pytest tests/test_cie_milestone_1.py tests/test_cie_task_and_integration.py tests/test_stage_b_llm_admission.py tests/test_phase8c_eventbus_and_shutdown.py tests/test_concurrent_and_failure_recovery.py -v`
- **Result:** **33 passed, 0 failed, 0 skipped in 10.01s**

## 2. Frontend Offline Install, TypeScript & Production Build
- **`npm ci --offline`:** Failed because `package-lock.json` is out of sync with `package.json` (`Missing: @emnapi/core@1.10.0`, `@emnapi/runtime@1.11.3`, `@emnapi/runtime@1.10.0` from lock file).
- **`npm install --offline --no-audit --no-fund`:** **PASS** (`added 515 packages in 14s` from local npm cache).
- **`npx tsc --noEmit`:** **PASS** (exit `0`).
- **`npm run build`:** **PASS** (`merev-frontend@0.1.0`, Next.js `14.2.35`, `8/8` static pages generated).

## 3. Isolated Startup, Local-Only & Ollama Verification
- **Backend Startup (`uvicorn server.main:app --host 127.0.0.1 --port 8011`):**
  - `/api/health` returned HTTP `200`: `{"status":"healthy","system":"MEREV","version":"1.0.0","core_ready":true,"components":{"api":"healthy","core_runtime":"healthy","memory":"healthy","tools":"healthy","cognitive_llm":"healthy","voice":"ready"},"active_model":"qwen2.5:3b",...}`
  - Process stopped cleanly after test.
- **No Cloud Fallback:**
  - `validate_local_endpoint("https://api.openai.com/v1")` raised `ProhibitedRemoteInferenceError` (`[MEREV Privacy Boundary] Cloud AI inference is strictly prohibited`).
  - `OllamaProvider.check_liveness()` against unreachable `http://127.0.0.1:19999` returned `LivenessReport(provider_id='ollama', alive=False, ...)` with zero cloud fallback.
- **Local Ollama Connectivity (Read-Only):** `http://127.0.0.1:11434/api/tags` reachable; `qwen2.5:3b` and `13` other local models present (no models downloaded).
- **CIE Safety:** Verified via `test_safety_emergency_stop_session_and_sensitive_confirmation` (`PASSED`).
