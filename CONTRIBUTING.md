# Contributing to MEREV

Thank you for your interest in contributing to **MEREV**!

## Core Engineering Principles

1. **Local-First & Local-Only:** Never introduce cloud AI inference APIs or cloud fallbacks.
2. **Deterministic Verification:** Desktop automation actions must verify state (`verified_success`, `failed`, or `uncertain`) rather than assuming success.
3. **Resource Safety:** Respect the `2.5 GB` Windows OS reserve and adaptive RAM/VRAM admission gates.
4. **No Personal Data or Machine Paths:** Never commit `.env`, SQLite databases, screenshots, or hardcoded `C:\Users\...` paths.

## Local Development & Testing

```powershell
# Backend tests
python -m pytest tests/test_cie_milestone_1.py tests/test_cie_task_and_integration.py tests/test_stage_b_llm_admission.py tests/test_phase8c_eventbus_and_shutdown.py tests/test_concurrent_and_failure_recovery.py -v

# Frontend typecheck & production build
cd nexora-frontend
npx tsc --noEmit
npm run build
```

All pull requests are expected to pass these checks without skipping assertions or weakening safety gates.
