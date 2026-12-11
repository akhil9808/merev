# MEREV — Release Candidate Validation (Phase 2)

**Snapshot Directory:** `D:\Projects\merev`  
**Validation Date:** `2026-12-11`  
**Source Repositories (`D:\Projects\Nexora`, `D:\Projects\Nexora-cie-m1`):** Untouched (`23477fcd5542754e65c6207ddfeee55b46098df2`, `0ac77383bdd4e48fcd7681bca92366eda8aeb975`)

---

## FINAL VERDICT: **READY FOR FINAL RELEASE APPROVAL**

---

## 1. npm Lockfile Repair
- **Environment:** Node.js `v24.19.0`, npm `11.17.0` in `D:\Projects\merev\nexora-frontend`.
- **Root Cause:** `package-lock.json` was missing `@emnapi/core@1.10.0`, `@emnapi/runtime@1.10.0`, and `@emnapi/runtime@1.11.3`, causing `npm ci --offline` to fail with `EUSAGE`.
- **Fix:** Regenerated lockfile resolution via `npm install --offline --no-audit --no-fund` (`added 515 packages in 14s`), preserving `package.json` dependency versions.

## 2. Clean `npm ci` Installation Results
- **Pass 1:** Deleted `node_modules` and `.next`; ran `npm ci --offline --no-audit --no-fund` -> **EXIT 0** (`added 515 packages in 13s`).
- **Pass 2:** Deleted `node_modules` again; ran `npm ci --offline --no-audit --no-fund` from the same lockfile -> **EXIT 0** (`added 515 packages in 15s`).

## 3. TypeScript & Frontend Build Results
- `npx tsc --noEmit`: **EXIT 0**
- `npm run build`: **EXIT 0** (`merev-frontend@0.1.0`, Next.js `14.2.35`, `8/8` static pages generated: `/`, `/_not-found`, `/core`, `/observatory`, `/showcase`).

## 4. Fresh Python Virtual Environment Results
- Created fresh `D:\Projects\merev\.venv` (`Python 3.11.9`, upgraded `pip` to `26.3.1`).
- **Real Dependency Conflict Found & Fixed:** Initial `pip install -r requirements.txt` failed (`ResolutionImpossible`) because `numpy==1.26.4` conflicted with `opencv-python==4.13.0.92` (`numpy>=2`). Updated `requirements.txt` line 13 to `numpy>=2.0.0,<3`.
- **Re-run:** `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` -> **EXIT 0** (installed `numpy-2.4.6`, `opencv-python-4.13.0.92`, `fastapi-0.128.8`, `chromadb-1.5.9`, `sentence-transformers-5.2.3`, `torch-2.15.0`, `rapidocr-onnxruntime-1.4.4`, `ollama-0.6.1`, `pytest-9.2.0`, etc.).

## 5. Backend Test Results (`.venv`)
- **Command:** `.\.venv\Scripts\python.exe -m pytest tests/test_cie_milestone_1.py tests/test_cie_task_and_integration.py tests/test_stage_b_llm_admission.py tests/test_phase8c_eventbus_and_shutdown.py tests/test_concurrent_and_failure_recovery.py -v`
- **Result:** **33 passed, 0 failed, 0 skipped in 10.99s**.

## 6. Independent Application Startup Results (`.venv`)
- Started `.\.venv\Scripts\python.exe -m uvicorn server.main:app --host 127.0.0.1 --port 8012` inside `D:\Projects\merev`:
  - `/api/health` returned HTTP `200`: `{"status":"healthy","system":"MEREV","version":"1.0.0","core_ready":true,"components":{"api":"healthy","core_runtime":"healthy","memory":"healthy","tools":"healthy","cognitive_llm":"healthy","voice":"ready"},"active_model":"qwen2.5:3b",...}`.
  - Stopped cleanly (`VENV_BACKEND_STOPPED: True`); no files outside `D:\Projects\merev` required.

## 7. Synthetic Fixture Inspection (`tests/datasets/test_pipeline/`)
Verified with Pillow + `RapidOCR`:
- `bank_statement.jpg` (`640x240`, `5042 B`): `'SYNTHETICTESTFIXTURE | Sample Ledger.0000-TEST | Amount100.00'`
- `flight_ticket.jpg` (`640x240`, `5053 B`): `'SYNTHETICTESTFIXTURE | Sample Route:AAA->BBB | Code:TEST-000'`
- `medical_prescription.jpg` (`640x240`, `5046 B`): `'SYNTHETICTESTFIXTURE | Sample RxcPLACEBO 10MG | Note:Synthetic'`
- `passport_scan.jpg` (`640x240`, `5388 B`): `'SYNTHETICTESTFIXTURE | DocumentTEST-ID-000 | Holder.SYNTHETIC USER'`
All 4 contain zero real PII and remain readable by OCR tests.

## 8. Security Findings (Automated + Manual Review)
- `0` database files (`*.db`/`*.sqlite*`), `0` `.env` / key files, `0` real secrets (`1` expected test string `"BEGIN PRIVATE KEY"` in `tests/test_imp014_configuration_profiles.py:227`).
- `0` personal Windows paths (`1` generic `"C:\Users\You\..."` example in `tools/aifiles_organize_tool.py:121`).
- Updated `.env.example` comments from Nexora to MEREV (retained `NEXORA_DATA_DIR=data` as documented legacy compatibility override).
- Zero non-local `https?://` URLs found in `config/` or `nexora-frontend/` YAML/JSON files.
- **Manual Limitation:** `scripts/` and `core/` still contain internal `Nexora` symbols (`NexoraWSClient`, `NexoraDaemon`, `data/nexora_memory.db`) retained intentionally for compatibility.

## 9. Apache License 2.0 Compliance Findings
- `LICENSE` (official Apache License 2.0) and `NOTICE` (Nexora origin + third-party attribution disclaimer) present at `D:\Projects\merev` root.
- `nexora-frontend/package.json` specifies `"license": "Apache-2.0"`.
- Core Python and frontend dependencies use Apache-2.0 compatible permissive licenses (MIT, BSD, ISC, PSFL, Apache-2.0).

## 10. Local-Only Inference & CIE Safety Verification (`.venv`)
- `validate_local_endpoint("https://api.openai.com/v1")` raised `ProhibitedRemoteInferenceError` (remote inference rejected).
- `OllamaProvider.check_liveness()` against unreachable `127.0.0.1:19999` returned `alive=False` with zero cloud fallback.
- Local Ollama (`127.0.0.1:11434/api/tags`) reachable with `14` models including `qwen2.5:3b` (no models downloaded).
- CIE emergency stop and confirmation controls verified (`test_safety_emergency_stop_session_and_sensitive_confirmation` PASSED).

## 11. Remaining Limitations
1. Interactive desktop UI actions require `WinSta0\Default` (sandboxed sessions cannot drive desktop windows directly).
2. `click_at` on already-focused controls without UIA state change returns `uncertain`.
3. On 16 GB shared laptops, external host memory pressure can trigger local LLM deferrals to protect the `2.5 GB` Windows OS reserve.
4. Legacy internal identifiers (`nexora-frontend/`, `data/nexora_memory.db`) remain for compatibility.

## 12. Exact Snapshot Directory & Size
- **Directory:** `D:\Projects\merev`
- **Source-only size (excluding `.venv`, `node_modules`, `.next`, `__pycache__`, `.pytest_cache`, `data`):** `1,031` files, `8.11 MB`
- **Full validated workspace size (including `.venv`, `node_modules`, `.next`, runtime test artifacts):** `78,057` files, `2,104.79 MB` (all generated dirs are excluded by `.gitignore`).
