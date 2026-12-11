# MEREV — Dependency Audit

**Source `requirements.txt`:** `299` frozen packages  
**Curated `requirements.txt` (`D:\Projects\merev\requirements.txt`):** `22` runtime + `2` test packages (`24` total)  
**Optional `requirements-optional.txt`:** `11` local document/media/web packages

---

## 1. AST Import Audit Summary

Scanned all non-backup `.py` files across `core/`, `server/`, `providers/`, `tools/`, `config/`, `scripts/`, and `tests/`.

### Classification
1. **Required Runtime Dependencies (`requirements.txt`):**
   `fastapi`, `uvicorn`, `pydantic`, `httpx`, `requests`, `PyYAML`, `filelock`, `psutil`, `ollama`, `chromadb`, `sentence-transformers`, `numpy`, `pillow`, `opencv-python`, `rapidocr-onnxruntime`, `imagehash`, `pyautogui`, `pygetwindow`, `pyperclip`, `comtypes`, `pywin32`.
2. **Required Dev/Test Dependencies (`requirements.txt`):**
   `anyio`, `pytest`.
3. **Optional Local Integrations (`requirements-optional.txt`):**
   `beautifulsoup4`, `ddgs`, `duckduckgo-search`, `faster-whisper`, `pdf2image`, `playwright`, `pypdf`, `python-docx`, `watchdog`, `youtube-transcript-api`, `yt-dlp`.
4. **Unused / Obsolete Dev Packages Excluded (~250+ packages):**
   `aider-chat`, `alembic`, `black`, `flake8`, `fpdf2`, `GitPython`, transitive build/dev clutter.
5. **Cloud SDKs Excluded (Never Used at Runtime):**
   `anthropic`, `boto3`, `botocore`, `google-genai`, `google-cloud-core`, `google-cloud-storage`, `google-api-python-client`, `azure-ai-documentintelligence`, `azure-core`, `azure-identity`, `azure-storage-blob`.

## 2. Local-Only Verification
- `validate_local_endpoint("https://api.openai.com/v1")` raises `ProhibitedRemoteInferenceError` (`[MEREV Privacy Boundary] Cloud AI inference is strictly prohibited`).
- Removing cloud SDKs from `requirements.txt` preserves all `33/33` backend tests and aligns the dependency manifest with MEREV's local-only architecture.
