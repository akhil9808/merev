# MEREV — Apache License 2.0 Compliance Report

**Approved License:** Apache License, Version 2.0 (`LICENSE` at `D:\Projects\merev\LICENSE`)  
**Attribution File:** `D:\Projects\merev\NOTICE`

---

## 1. License & Attribution Artifacts

- **`LICENSE`:** Full official Apache License 2.0 text (`Copyright 2026 MEREV Contributors`).
- **`NOTICE`:** Identifies MEREV's origin from the Nexora AI OS architecture and explicitly states that third-party dependencies are distributed under their own open-source licenses and are not claimed as original MEREV work.
- **`nexora-frontend/package.json`:** Updated `"license": "Apache-2.0"`.

## 2. Dependency License Compatibility Summary

- **Python Core Runtime (`requirements.txt`, 24 packages):** `fastapi` (MIT), `uvicorn` (BSD-3-Clause), `pydantic` (MIT), `httpx` (BSD-3-Clause), `requests` (Apache-2.0), `PyYAML` (MIT), `filelock` (Unlicense), `psutil` (BSD-3-Clause), `ollama` (MIT), `chromadb` (Apache-2.0), `sentence-transformers` (Apache-2.0), `numpy` (BSD-3-Clause), `Pillow` (HPND/MIT-CMU), `opencv-python` (Apache-2.0), `rapidocr-onnxruntime` (Apache-2.0), `imagehash` (BSD-2-Clause), `pyautogui`/`pygetwindow`/`pyperclip` (BSD-3-Clause), `comtypes` (MIT), `pywin32` (PSFL), `anyio` (MIT), `pytest` (MIT).
- **Frontend (`nexora-frontend/package.json`):** `next` (MIT), `react`/`react-dom` (MIT), `three`/`@react-three/*` (MIT), `zustand` (MIT), `framer-motion` (MIT), `lucide-react` (ISC), `tailwindcss` (MIT), `reactflow` (MIT), `immer` (MIT).
- **Compatibility Verdict:** **COMPATIBLE** — All core backend and frontend dependencies use permissive licenses (MIT, BSD, ISC, PSFL, Apache-2.0) compatible with Apache-2.0 redistribution. No GPL/AGPL copyleft conflicts found in core runtime dependencies.
