# MEREV — A Local-First Personal AI Operating Environment

**Your intelligence. Your machine. Your future.**

MEREV is a local-first AI operating environment built for Windows desktop machines. It combines a FastAPI cognitive runtime, persistent memory (`MemoryHub`), adaptive RAM/VRAM admission control, local Ollama inference (`qwen2.5:3b` tested), a Next.js 14 control center, and a deterministic Computer Intelligence Engine (CIE) for desktop perception and verified UI interaction.

---

## Core Design Principles

1. **Local-First & Local-Only:** All inference runs locally via Ollama (`http://127.0.0.1:11434`). Missing or blocked Ollama **never** falls back to cloud AI APIs.
2. **Adaptive Resource Safety:** Protects a configurable `2.5 GB` Windows OS reserve, tracks separate CPU RAM and GPU VRAM budgets, and enforces P0–P3 workload priorities with hysteresis and lease cleanup.
3. **Verified Desktop Control:** The Computer Intelligence Engine combines Windows UI Automation (UIA), screen capture, DPI-aware RapidOCR verification, clipboard-safe text entry, emergency stop, and audit logging—reporting honest `verified_success`, `failed`, or `uncertain` outcomes.
4. **Loopback-First Security:** Backend (`127.0.0.1:8000`) and frontend (`127.0.0.1:3000`) bind locally with loopback-restricted CORS.

---

## Architecture Overview

| Layer | Location | Responsibility |
|---|---|---|
| **Backend API & Control Center** | `server/main.py`, `server/routers/control_center.py` | FastAPI lifecycle, health, chat routing, memory/learning APIs, CIE endpoints |
| **Adaptive Resource & Admission** | `core/local_intelligence/memory_budget_controller.py`, `stage_b_gate.py` | RAM/VRAM telemetry, reservation leases, P0–P3 priority admission, Ollama `keep_alive` management |
| **Local Inference Provider** | `providers/ollama_provider.py`, `core/llm_wrapper.py` | Local Ollama execution (`qwen2.5:3b` primary, GPU-first with CPU fallback) |
| **Computer Intelligence Engine** | `core/agentic/ui_perception.py`, `computer_control.py`, `desktop_task_engine.py` | Monitor/window discovery, UIA inspection, mouse/keyboard/clipboard actions, OCR verification, emergency stop |
| **Persistent Memory** | `core/memory/`, `data/nexora_memory.db` *(compat)* | SQLite + ChromaDB local memory persistence across restarts |
| **Frontend UI** | `nexora-frontend/` | Next.js 14 Control Center, Daily Hub, Assistant, and Desktop Control workspace |
| **Launcher** | `scripts/merev_launcher.pyw` | Headless startup, health checks, and clean shutdown |

---

## Hardware Requirements & Tested Baseline

- **OS:** Windows 11 / 10 (64-bit)
- **Tested Hardware:** AMD Ryzen 7 5800H, 16 GB RAM, NVIDIA RTX 3050 Laptop GPU (4 GB VRAM)
- **Runtime Prerequisites:** Python `3.11+`, Node.js `18+` / `20+`, local Ollama (`0.40+`) with `qwen2.5:3b`
- **Memory Reality on 16 GB Shared Laptops:**
  - Adaptive GPU-offloaded `qwen2.5:3b` inference admits when host free RAM `>= 3.75 GB` and free VRAM `>= 2.2 GB` (preserving the `2.5 GB` Windows OS reserve).
  - Strict 6 GB mode remains available via `MEREV_STAGE_B_POLICY=strict_6gb`.
  - On shared 16 GB machines running heavy browsers/IDEs, external memory pressure can still cause inference deferrals (`30/34` blocked in a 20-minute stress run when host free RAM dropped below `3.75 GB`).

---

## Windows Installation & Startup

```powershell
# 1. Create and activate Python virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Install & build frontend
cd nexora-frontend
npm install
npm run build
cd ..

# 3. Copy environment template
copy .env.example .env

# 4. Launch MEREV (headless backend + frontend)
python scripts/merev_launcher.pyw --headless
python scripts/merev_launcher.pyw --status
```

Open `http://127.0.0.1:3000` in your browser. Stop cleanly with:

```powershell
python scripts/merev_launcher.pyw --stop
```

---

## Configuration

Copy .env.example to .env (optional frontend overrides in nexora-frontend/.env.local: NEXT_PUBLIC_API_URL, NEXT_PUBLIC_CORE_WS_URL, NEXT_PUBLIC_OBS_WS_URL). Key variables:
- `OLLAMA_BASE_URL` (default `http://127.0.0.1:11434`)
- `MEREV_STAGE_B_POLICY` (`adaptive` default; `strict_6gb` for strict 6 GB gate)
- `MEREV_CORS_ORIGINS` (loopback origins)
- `MEREV_DEMO_ARTIFACT_DIR` (optional override for interactive CIE demo artifacts)

---

## Known Limitations

1. **Interactive Desktop Context:** Desktop UI actions require an interactive Windows desktop (`WinSta0\Default`); sandboxed/headless agent sessions cannot drive interactive windows directly.
2. **Click Verification:** Mouse clicks inside already-focused controls without a UIA state transition report `uncertain` rather than fabricating `verified_success`.
3. **16 GB Shared RAM Pressure:** External Windows applications can trigger memory-pressure deferrals for local LLM inference while keeping core UI, memory, and CIE planning operational.
4. **Legacy Compatibility Identifiers:** Internal database filenames (`data/nexora_memory.db`, `data/nexora_sources.db`), `nexora-frontend/` folder name, and selected internal TypeScript/CSS symbols remain retained for backward compatibility.

---

## Testing & Troubleshooting

```powershell
# Core CIE, admission, shutdown, and recovery suite
python -m pytest tests/test_cie_milestone_1.py tests/test_cie_task_and_integration.py tests/test_stage_b_llm_admission.py tests/test_phase8c_eventbus_and_shutdown.py tests/test_concurrent_and_failure_recovery.py -v

# Frontend checks
cd nexora-frontend
npx tsc --noEmit
npm run build
```

- **Ollama unavailable:** MEREV reports local inference as unavailable/deferred and will not use cloud APIs. Start `ollama serve` locally and ensure `qwen2.5:3b` is pulled.

---

## Security, Privacy & Contributing

- See [SECURITY.md](SECURITY.md) for local-first security guarantees and reporting instructions.
- See [CONTRIBUTING.md](CONTRIBUTING.md) for development standards.

## License

Licensed under the **Apache License, Version 2.0**. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
*(Originated from the Nexora AI OS architecture.)*
