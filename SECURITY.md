# Security Policy

## Local-First Security Model

MEREV is designed to run **strictly locally** on your machine:

- **No Cloud AI Fallback:** Local inference uses your local Ollama server. If Ollama is unavailable or host memory is below safety thresholds, MEREV rejects or defers inference rather than falling back to external AI APIs.
- **Loopback Binding by Default:** Backend (`127.0.0.1:8000`) and frontend (`127.0.0.1:3000`) bind to loopback interfaces by default, with loopback-restricted CORS.
- **Desktop Control Safety Boundaries:**
  - Every Computer Intelligence Engine (CIE) desktop action is logged to an audit trail.
  - Sensitive/destructive actions require explicit confirmation.
  - Emergency stop (`halt`) immediately blocks subsequent desktop actions until explicitly reset.
  - Target-window checks prevent typing/clicking into the wrong foreground window.
- **Protected Windows OS Reserve:** Adaptive memory admission protects a configurable `2.5 GB` Windows safety reserve.

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.
Report security issues privately to the repository maintainer with reproduction steps, affected component, and impact assessment.
