"""
Nexora AI Operating System — First-Run Readiness & Diagnostic Engine.

Phase 4, Milestone 4.3 deliverable.

Evaluates system environment, dependencies, storage, models/providers,
tool permissions, governance guardrails, and deterministic diagnostic execution.

Provides non-destructive verification with graceful degradation and
actionable remediation instructions.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Mapping, Sequence


class CheckStatus(str, Enum):
    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"
    INFO = "INFO"


class FirstRunVerdict(str, Enum):
    READY = "READY"
    DEGRADED = "DEGRADED"
    BLOCKED = "BLOCKED"


@dataclass
class CheckResult:
    category: str
    name: str
    status: CheckStatus
    details: str
    remediation: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "name": self.name,
            "status": self.status.value,
            "details": self.details,
            "remediation": self.remediation,
        }


@dataclass
class FirstRunReport:
    verdict: FirstRunVerdict
    summary: str
    environment_checks: list[CheckResult] = field(default_factory=list)
    dependency_checks: list[CheckResult] = field(default_factory=list)
    storage_checks: list[CheckResult] = field(default_factory=list)
    provider_checks: list[CheckResult] = field(default_factory=list)
    tool_checks: list[CheckResult] = field(default_factory=list)
    governance_checks: list[CheckResult] = field(default_factory=list)
    diagnostic_check: CheckResult | None = None
    remediation_steps: list[str] = field(default_factory=list)
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict.value,
            "summary": self.summary,
            "timestamp": self.timestamp,
            "environment_checks": [c.to_dict() for c in self.environment_checks],
            "dependency_checks": [c.to_dict() for c in self.dependency_checks],
            "storage_checks": [c.to_dict() for c in self.storage_checks],
            "provider_checks": [c.to_dict() for c in self.provider_checks],
            "tool_checks": [c.to_dict() for c in self.tool_checks],
            "governance_checks": [c.to_dict() for c in self.governance_checks],
            "diagnostic_check": self.diagnostic_check.to_dict() if self.diagnostic_check else None,
            "remediation_steps": list(self.remediation_steps),
        }


# Expected baseline SHA-256 for Planning Engine invariant
EXPECTED_PLANNING_ENGINE_BASELINE_SHA256 = (
    "a8ec55db1b324c24e943c9f7d97f30221c6fc0e894801c7de8a202ca7208d569"
)


class FirstRunReadinessEngine:
    """
    Evaluator for Nexora first-run operational readiness.
    """

    def __init__(self, root_dir: Path | str | None = None):
        if root_dir is None:
            self.root_dir = Path(__file__).resolve().parent.parent
        else:
            self.root_dir = Path(root_dir).resolve()

    def check_environment(self) -> list[CheckResult]:
        results: list[CheckResult] = []

        # 1. Python version
        py_ver = sys.version_info
        py_str = f"{py_ver.major}.{py_ver.minor}.{py_ver.micro}"
        if py_ver >= (3, 11):
            results.append(
                CheckResult(
                    category="Environment",
                    name="Python Runtime",
                    status=CheckStatus.PASS,
                    details=f"Python {py_str} ({platform.python_implementation()}) is modern and supported.",
                )
            )
        elif py_ver >= (3, 10):
            results.append(
                CheckResult(
                    category="Environment",
                    name="Python Runtime",
                    status=CheckStatus.WARN,
                    details=f"Python {py_str} is supported but 3.11+ is recommended.",
                    remediation="Consider upgrading to Python 3.11 or newer for optimal performance.",
                )
            )
        else:
            results.append(
                CheckResult(
                    category="Environment",
                    name="Python Runtime",
                    status=CheckStatus.FAIL,
                    details=f"Python {py_str} is below the minimum required version (3.10+).",
                    remediation="Install Python 3.11 or newer.",
                )
            )

        # 2. Operating System
        results.append(
            CheckResult(
                category="Environment",
                name="Operating System",
                status=CheckStatus.PASS,
                details=f"{platform.system()} {platform.release()} ({platform.machine()})",
            )
        )

        # 3. Directory accessibility and writability
        data_dir = self.root_dir / "data"
        logs_dir = self.root_dir / "logs"
        config_dir = self.root_dir / "config"

        for d, name, required_writable in [
            (data_dir, "Data Directory", True),
            (logs_dir, "Logs Directory", True),
            (config_dir, "Config Directory", False),
        ]:
            if not d.exists():
                try:
                    d.mkdir(parents=True, exist_ok=True)
                except Exception as exc:
                    results.append(
                        CheckResult(
                            category="Environment",
                            name=name,
                            status=CheckStatus.FAIL,
                            details=f"Cannot create directory {d}: {exc}",
                            remediation=f"Ensure write permissions exist for {d}.",
                        )
                    )
                    continue

            if required_writable:
                test_file = d / ".write_probe"
                try:
                    test_file.write_text("probe", encoding="utf-8")
                    test_file.unlink()
                    results.append(
                        CheckResult(
                            category="Environment",
                            name=name,
                            status=CheckStatus.PASS,
                            details=f"Directory {d.name}/ is present and writable.",
                        )
                    )
                except Exception as exc:
                    results.append(
                        CheckResult(
                            category="Environment",
                            name=name,
                            status=CheckStatus.FAIL,
                            details=f"Directory {d.name}/ is not writable: {exc}",
                            remediation=f"Grant write permissions to {d}.",
                        )
                    )
            else:
                results.append(
                    CheckResult(
                        category="Environment",
                        name=name,
                        status=CheckStatus.PASS,
                        details=f"Directory {d.name}/ is accessible.",
                    )
                )

        return results

    def check_dependencies(self) -> list[CheckResult]:
        results: list[CheckResult] = []

        # Required dependencies
        required_pkgs = [
            ("fastapi", "FastAPI web framework for REST API"),
            ("uvicorn", "ASGI server for FastAPI"),
            ("pydantic", "Data validation and typed schemas"),
            ("sqlite3", "Built-in SQLite database engine"),
        ]

        import importlib.util
        import importlib.metadata

        for pkg, desc in required_pkgs:
            spec = importlib.util.find_spec(pkg)
            if spec is not None:
                try:
                    ver = importlib.metadata.version(pkg)
                except Exception:
                    ver = "installed"
                results.append(
                    CheckResult(
                        category="Dependencies",
                        name=f"Required: {pkg}",
                        status=CheckStatus.PASS,
                        details=f"{pkg} ({ver}) is installed. ({desc})",
                    )
                )
            else:
                results.append(
                    CheckResult(
                        category="Dependencies",
                        name=f"Required: {pkg}",
                        status=CheckStatus.FAIL,
                        details=f"Missing required package: {pkg}. ({desc})",
                        remediation=f"Run: pip install {pkg}",
                    )
                )

        # Optional dependencies
        optional_pkgs = [
            ("chromadb", "Chroma vector database for semantic memory retrieval"),
            ("ollama", "Official Ollama client for local LLMs"),
            ("sentence_transformers", "Dense neural embedding models"),
            ("torch", "PyTorch for local tensor acceleration"),
        ]

        for pkg, desc in optional_pkgs:
            spec = importlib.util.find_spec(pkg)
            if spec is not None:
                try:
                    ver = importlib.metadata.version(pkg)
                except Exception:
                    ver = "installed"
                results.append(
                    CheckResult(
                        category="Dependencies",
                        name=f"Optional: {pkg}",
                        status=CheckStatus.PASS,
                        details=f"{pkg} ({ver}) is installed. ({desc})",
                    )
                )
            else:
                results.append(
                    CheckResult(
                        category="Dependencies",
                        name=f"Optional: {pkg}",
                        status=CheckStatus.WARN,
                        details=f"Optional package {pkg} is not installed. ({desc})",
                        remediation=f"Run: pip install {pkg} (optional, enables advanced features)",
                    )
                )

        return results

    def check_storage_and_memory(self, container: Any = None) -> list[CheckResult]:
        results: list[CheckResult] = []
        data_dir = self.root_dir / "data"

        # SQLite databases
        db_files = [
            ("nexora_memory.db", "Core relational memory index"),
            ("nexora_sources.db", "Source tracking and provenance database"),
            ("canonical_scheduler.db", "Persistent scheduler job queue"),
        ]

        for filename, desc in db_files:
            db_path = data_dir / filename
            if not db_path.exists():
                # Test whether it can be created and queried
                try:
                    conn = sqlite3.connect(str(db_path))
                    conn.execute("CREATE TABLE IF NOT EXISTS _test_probe (id INT)")
                    conn.execute("DROP TABLE _test_probe")
                    conn.close()
                    results.append(
                        CheckResult(
                            category="Storage",
                            name=filename,
                            status=CheckStatus.PASS,
                            details=f"{filename} successfully initialized. ({desc})",
                        )
                    )
                except Exception as exc:
                    results.append(
                        CheckResult(
                            category="Storage",
                            name=filename,
                            status=CheckStatus.FAIL,
                            details=f"Failed to initialize SQLite DB {filename}: {exc}",
                            remediation=f"Ensure {data_dir} is writable.",
                        )
                    )
            else:
                try:
                    conn = sqlite3.connect(str(db_path))
                    cursor = conn.cursor()
                    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
                    tables = [row[0] for row in cursor.fetchall()]
                    conn.close()
                    results.append(
                        CheckResult(
                            category="Storage",
                            name=filename,
                            status=CheckStatus.PASS,
                            details=f"{filename} is healthy ({len(tables)} tables: {', '.join(tables[:4])}{'...' if len(tables) > 4 else ''}).",
                        )
                    )
                except Exception as exc:
                    results.append(
                        CheckResult(
                            category="Storage",
                            name=filename,
                            status=CheckStatus.FAIL,
                            details=f"SQLite DB {filename} is corrupt or unreadable: {exc}",
                            remediation=f"Check SQLite permissions or restore {filename} from backup.",
                        )
                    )

        # JSON stores
        json_files = [
            ("knowledge.json", "Direct knowledge store"),
            ("memory.json", "Runtime memory dump"),
            ("tool_index.json", "Dynamic tool catalog and usage metrics"),
        ]

        for filename, desc in json_files:
            json_path = data_dir / filename
            if not json_path.exists():
                results.append(
                    CheckResult(
                        category="Storage",
                        name=filename,
                        status=CheckStatus.INFO,
                        details=f"{filename} does not exist yet; will be auto-created on first use. ({desc})",
                    )
                )
            else:
                try:
                    with open(json_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    item_count = len(data) if isinstance(data, (dict, list)) else 0
                    results.append(
                        CheckResult(
                            category="Storage",
                            name=filename,
                            status=CheckStatus.PASS,
                            details=f"{filename} is valid JSON ({item_count} top-level entries).",
                        )
                    )
                except Exception as exc:
                    results.append(
                        CheckResult(
                            category="Storage",
                            name=filename,
                            status=CheckStatus.WARN,
                            details=f"{filename} contains invalid JSON: {exc}",
                            remediation=f"Inspect or backup and reset {filename}.",
                        )
                    )

        # Vector store directory
        chroma_dir = data_dir / "chroma"
        if chroma_dir.exists():
            results.append(
                CheckResult(
                    category="Storage",
                    name="ChromaDB Vector Store",
                    status=CheckStatus.PASS,
                    details=f"ChromaDB store present at {chroma_dir.name}/.",
                )
            )
        else:
            results.append(
                CheckResult(
                    category="Storage",
                    name="ChromaDB Vector Store",
                    status=CheckStatus.INFO,
                    details=f"ChromaDB store directory not yet created; will be initialized on vector ingestion.",
                )
            )

        # MemoryHub live metrics if container provided
        if container is not None:
            hub = container.get("memory_hub")
            if hub is not None:
                lessons = getattr(hub, "lessons_count", lambda: 0)()
                docs = getattr(hub, "documents_count", lambda: 0)()
                pending = getattr(hub, "pending_count", lambda: 0)()
                results.append(
                    CheckResult(
                        category="Storage",
                        name="MemoryHub Live State",
                        status=CheckStatus.PASS,
                        details=f"Active MemoryHub: {lessons} approved lessons, {docs} documents, {pending} pending reviews.",
                    )
                )

        return results

    def check_providers_and_models(self) -> list[CheckResult]:
        results: list[CheckResult] = []

        # Read config if present
        config_path = self.root_dir / "config" / "config.json"
        provider_name = "ollama"
        ollama_host = "http://127.0.0.1:11434"
        default_model = "qwen2.5:3b"

        if config_path.exists():
            try:
                with open(config_path, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                provider_name = cfg.get("provider", provider_name)
                ollama_host = cfg.get("ollama_host", ollama_host)
                default_model = cfg.get("model", default_model)
            except Exception:
                pass

        # Parse host and port for fast socket probe
        reachable = False
        available_models: list[str] = []

        try:
            from urllib.parse import urlparse
            import socket

            parsed = urlparse(ollama_host)
            host = parsed.hostname or "127.0.0.1"
            port = parsed.port or 11434

            # Fast TCP socket probe (0.5s timeout)
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(0.5)
            err = sock.connect_ex((host, port))
            sock.close()

            if err == 0:
                # Port is open, fetch installed models
                tags_url = f"{ollama_host.rstrip('/')}/api/tags"
                req = urllib.request.Request(tags_url, headers={"User-Agent": "Nexora/FirstRun"})
                with urllib.request.urlopen(req, timeout=1.5) as resp:
                    if resp.status == 200:
                        reachable = True
                        raw = json.loads(resp.read().decode("utf-8"))
                        models_list = raw.get("models", [])
                        available_models = [m.get("name", "") for m in models_list]
        except Exception:
            reachable = False

        if reachable:
            results.append(
                CheckResult(
                    category="Providers",
                    name="Ollama Service Liveness",
                    status=CheckStatus.PASS,
                    details=f"Ollama server is reachable at {ollama_host} ({len(available_models)} models installed).",
                )
            )
            # Check default model
            has_default = any(default_model in m for m in available_models)
            if has_default:
                results.append(
                    CheckResult(
                        category="Providers",
                        name=f"Default Model ({default_model})",
                        status=CheckStatus.PASS,
                        details=f"Configured model '{default_model}' is present and ready for inference.",
                    )
                )
            else:
                results.append(
                    CheckResult(
                        category="Providers",
                        name=f"Default Model ({default_model})",
                        status=CheckStatus.WARN,
                        details=f"Model '{default_model}' is not installed in Ollama. Available: {', '.join(available_models[:3]) or 'none'}",
                        remediation=f"Run: ollama pull {default_model}",
                    )
                )
        else:
            results.append(
                CheckResult(
                    category="Providers",
                    name="Ollama Service Liveness",
                    status=CheckStatus.WARN,
                    details=f"Ollama is currently OFFLINE at {ollama_host}. Tier-0 deterministic logic, knowledge retrieval, and rule-based tasks remain 100% operational.",
                    remediation=f"To enable local neural reasoning: 1. Install Ollama (https://ollama.ai). 2. Run 'ollama serve'. 3. Run 'ollama pull {default_model}'.",
                )
            )

        # Secret Masking Guarantee: inspect environment for remote API keys without exposing secrets
        remote_keys = [
            ("OPENAI_API_KEY", "OpenAI"),
            ("ANTHROPIC_API_KEY", "Anthropic"),
            ("GEMINI_API_KEY", "Google Gemini"),
        ]

        for env_var, provider_label in remote_keys:
            val = os.getenv(env_var, "").strip()
            if val:
                masked = f"{val[:3]}...{val[-3:]}" if len(val) > 6 else "***"
                results.append(
                    CheckResult(
                        category="Providers",
                        name=f"Remote Provider: {provider_label}",
                        status=CheckStatus.PASS,
                        details=f"{env_var} configured ({masked}, length: {len(val)}).",
                    )
                )
            else:
                results.append(
                    CheckResult(
                        category="Providers",
                        name=f"Remote Provider: {provider_label}",
                        status=CheckStatus.INFO,
                        details=f"{env_var} not set (optional for local-only deployment).",
                    )
                )

        return results

    def check_tools_and_permissions(self, container: Any = None) -> list[CheckResult]:
        results: list[CheckResult] = []

        # Builtin tools
        from tools.tool_registry import BUILTIN_TOOLS
        results.append(
            CheckResult(
                category="Tools & Permissions",
                name="Builtin Tools",
                status=CheckStatus.PASS,
                details=f"{len(BUILTIN_TOOLS)} built-in tools registered: {', '.join(sorted(BUILTIN_TOOLS))}.",
            )
        )

        # Dynamic tools via ToolIndex
        from core.tool_index import ToolIndex
        tool_index = ToolIndex(str(self.root_dir / "data" / "tool_index.json"))
        tracked_tools = tool_index.list_tools()
        results.append(
            CheckResult(
                category="Tools & Permissions",
                name="Dynamic Tools Catalog",
                status=CheckStatus.PASS,
                details=f"{len(tracked_tools)} dynamic tools tracked in ToolIndex.",
            )
        )

        # Permission Manager if container provided
        if container is not None:
            pm = container.get("permission_manager")
            if pm is not None:
                agents = getattr(pm, "list_agents", lambda: [])()
                results.append(
                    CheckResult(
                        category="Tools & Permissions",
                        name="PermissionManager Governance",
                        status=CheckStatus.PASS,
                        details=f"PermissionManager active with {len(agents)} registered agent policies.",
                    )
                )
            else:
                results.append(
                    CheckResult(
                        category="Tools & Permissions",
                        name="PermissionManager Governance",
                        status=CheckStatus.WARN,
                        details="PermissionManager service not found in container.",
                        remediation="Verify service_registration.py registers permission_manager.",
                    )
                )

        return results

    def check_governance_and_safety(self) -> list[CheckResult]:
        results: list[CheckResult] = []

        # 1. Baseline Planning Engine SHA-256
        pe_path = self.root_dir / "core" / "planning" / "planning_engine.py"
        if not pe_path.exists():
            results.append(
                CheckResult(
                    category="Governance & Safety",
                    name="Planning Engine Baseline",
                    status=CheckStatus.FAIL,
                    details=f"Baseline planning engine not found at {pe_path}.",
                    remediation="Restore core/planning/planning_engine.py.",
                )
            )
        else:
            content = pe_path.read_bytes()
            actual_sha = hashlib.sha256(content).hexdigest()
            if actual_sha == EXPECTED_PLANNING_ENGINE_BASELINE_SHA256:
                results.append(
                    CheckResult(
                        category="Governance & Safety",
                        name="Planning Engine Baseline SHA-256",
                        status=CheckStatus.PASS,
                        details=f"Exact match ({actual_sha[:16]}...). Untampered production baseline.",
                    )
                )
            else:
                results.append(
                    CheckResult(
                        category="Governance & Safety",
                        name="Planning Engine Baseline SHA-256",
                        status=CheckStatus.FAIL,
                        details=f"SHA-256 mismatch! Expected {EXPECTED_PLANNING_ENGINE_BASELINE_SHA256[:16]}..., got {actual_sha[:16]}...",
                        remediation="Revert core/planning/planning_engine.py to authorized baseline.",
                    )
                )

        # 2. Canary routing policy
        try:
            from core.self_improvement.subsystem_canary_router import CanaryPolicy
            default_canary = CanaryPolicy()
            if not default_canary.enabled:
                results.append(
                    CheckResult(
                        category="Governance & Safety",
                        name="Canary Routing Default",
                        status=CheckStatus.PASS,
                        details="Canary routing is disabled by default (enabled=False). Production is safe.",
                    )
                )
            else:
                results.append(
                    CheckResult(
                        category="Governance & Safety",
                        name="Canary Routing Default",
                        status=CheckStatus.FAIL,
                        details="Canary routing is enabled in default policy!",
                        remediation="Ensure CanaryPolicy.enabled defaults to False.",
                    )
                )
        except Exception as exc:
            results.append(
                CheckResult(
                    category="Governance & Safety",
                    name="Canary Routing Default",
                    status=CheckStatus.WARN,
                    details=f"Could not inspect CanaryPolicy: {exc}",
                )
            )

        # 3. Adaptive replanning policy
        try:
            from core.planning.adaptive_recovery import AdaptiveExecutionPolicy
            default_adaptive = AdaptiveExecutionPolicy()
            if not default_adaptive.enabled:
                results.append(
                    CheckResult(
                        category="Governance & Safety",
                        name="Adaptive Replanning Default",
                        status=CheckStatus.PASS,
                        details="Adaptive replanning is disabled by default (enabled=False).",
                    )
                )
            else:
                results.append(
                    CheckResult(
                        category="Governance & Safety",
                        name="Adaptive Replanning Default",
                        status=CheckStatus.WARN,
                        details="Adaptive replanning is enabled by default.",
                        remediation="Ensure AdaptiveExecutionPolicy.enabled defaults to False.",
                    )
                )
        except Exception as exc:
            results.append(
                CheckResult(
                    category="Governance & Safety",
                    name="Adaptive Replanning Default",
                    status=CheckStatus.WARN,
                    details=f"Could not inspect AdaptiveExecutionPolicy: {exc}",
                )
            )

        # 4. Experiential planning policy
        try:
            from core.planning.experiential_policy import ExperientialPlanningPolicy
            default_experiential = ExperientialPlanningPolicy()
            if not default_experiential.enabled:
                results.append(
                    CheckResult(
                        category="Governance & Safety",
                        name="Experiential Planning Default",
                        status=CheckStatus.PASS,
                        details="Experiential planning is disabled by default (enabled=False).",
                    )
                )
            else:
                results.append(
                    CheckResult(
                        category="Governance & Safety",
                        name="Experiential Planning Default",
                        status=CheckStatus.WARN,
                        details="Experiential planning is enabled by default.",
                        remediation="Ensure ExperientialPlanningPolicy.enabled defaults to False.",
                    )
                )
        except Exception as exc:
            results.append(
                CheckResult(
                    category="Governance & Safety",
                    name="Experiential Planning Default",
                    status=CheckStatus.WARN,
                    details=f"Could not inspect ExperientialPlanningPolicy: {exc}",
                )
            )

        return results

    def run_diagnostic_task(self, container: Any = None) -> CheckResult:
        """
        Executes a safe, deterministic Tier-0 diagnostic query through the kernel.
        Verifies end-to-end request handling, dispatching, and completion contracts.
        """
        try:
            from core.kernel.bootstrap.bootstrap import boot
            from api.contracts import CanonicalAPIRequest

            kernel = boot()
            kernel_iface = kernel.container.get("kernel_interface")

            if kernel_iface is None:
                return CheckResult(
                    category="Diagnostics",
                    name="Diagnostic Execution",
                    status=CheckStatus.FAIL,
                    details="KernelInterface is not registered in the service container.",
                    remediation="Check bootstrap service registration.",
                )

            # Issue deterministic memory/knowledge query that exercises KernelInterface,
            # DecisionEngine, RuntimeDispatcher, and MemoryHub without needing external LLMs.
            req = CanonicalAPIRequest(
                query_string="what do you remember",
                session_id=f"diag-{int(time.time())}",
                client_metadata={"source": "first_run_diagnostics"},
                request_timestamp=datetime.now(timezone.utc),
            )

            resp = kernel_iface.execute(req)

            status_str = getattr(resp.status, "value", str(resp.status))
            if str(status_str).lower() in ("completed", "success", "verified"):
                payload_str = str(resp.result_payload)
                short_payload = payload_str[:120] + "..." if len(payload_str) > 120 else payload_str
                return CheckResult(
                    category="Diagnostics",
                    name="Deterministic Diagnostic Task",
                    status=CheckStatus.PASS,
                    details=f"Execution completed successfully. Status: {status_str}, Summary: {short_payload}",
                )
            else:
                return CheckResult(
                    category="Diagnostics",
                    name="Deterministic Diagnostic Task",
                    status=CheckStatus.WARN,
                    details=f"Diagnostic executed with status '{status_str}'. Payload: {resp.result_payload}",
                    remediation="Review runtime logs to determine why diagnostic task did not report COMPLETED.",
                )

        except Exception as exc:
            return CheckResult(
                category="Diagnostics",
                name="Deterministic Diagnostic Task",
                status=CheckStatus.FAIL,
                details=f"Diagnostic execution raised an exception: {exc}",
                remediation="Check runtime stack trace and dependencies.",
            )

    def evaluate_first_run_readiness(
        self,
        run_diagnostic: bool = True,
        container: Any = None,
    ) -> FirstRunReport:
        """
        Performs full readiness evaluation and returns structured FirstRunReport.
        """
        env_checks = self.check_environment()
        dep_checks = self.check_dependencies()
        storage_checks = self.check_storage_and_memory(container=container)
        provider_checks = self.check_providers_and_models()
        tool_checks = self.check_tools_and_permissions(container=container)
        gov_checks = self.check_governance_and_safety()

        diag_check = None
        if run_diagnostic:
            diag_check = self.run_diagnostic_task(container=container)

        all_checks = (
            env_checks
            + dep_checks
            + storage_checks
            + provider_checks
            + tool_checks
            + gov_checks
        )
        if diag_check is not None:
            all_checks.append(diag_check)

        # Aggregate remediation steps
        remediations: list[str] = []
        for c in all_checks:
            if c.remediation and c.remediation not in remediations:
                remediations.append(c.remediation)

        # Determine verdict
        has_fail = any(c.status == CheckStatus.FAIL for c in all_checks)
        has_warn = any(c.status == CheckStatus.WARN for c in all_checks)

        if has_fail:
            verdict = FirstRunVerdict.BLOCKED
            summary = (
                "System is BLOCKED: One or more critical requirements failed. "
                "Review remediation steps below before launching."
            )
        elif has_warn:
            verdict = FirstRunVerdict.DEGRADED
            summary = (
                "System is DEGRADED: Core deterministic and storage services are operational, "
                "but one or more optional capabilities (e.g. local LLM or optional packages) need attention."
            )
        else:
            verdict = FirstRunVerdict.READY
            summary = "System is READY: All environment, dependency, storage, provider, tool, and safety checks passed."

        return FirstRunReport(
            verdict=verdict,
            summary=summary,
            environment_checks=env_checks,
            dependency_checks=dep_checks,
            storage_checks=storage_checks,
            provider_checks=provider_checks,
            tool_checks=tool_checks,
            governance_checks=gov_checks,
            diagnostic_check=diag_check,
            remediation_steps=remediations,
        )


def run_first_run_cli(run_diagnostic: bool = True) -> int:
    """
    Console runner for MEREV First-Run Guided Setup.
    """
    print("\n" + "=" * 68)
    print("           MEREV OS — FIRST-RUN SETUP & READINESS")
    print("        Your intelligence. Your machine. Your future.")
    print("=" * 68)
    print("Evaluating system readiness...\n")

    engine = FirstRunReadinessEngine()
    report = engine.evaluate_first_run_readiness(run_diagnostic=run_diagnostic)

    groups = [
        ("ENVIRONMENT", report.environment_checks),
        ("DEPENDENCIES", report.dependency_checks),
        ("STORAGE & MEMORY", report.storage_checks),
        ("MODELS & PROVIDERS", report.provider_checks),
        ("TOOLS & PERMISSIONS", report.tool_checks),
        ("GOVERNANCE & SAFETY", report.governance_checks),
    ]

    for title, checks in groups:
        print(f"[{title}]")
        for c in checks:
            tag = f"[{c.status.value}]"
            print(f"  {tag:<8} {c.name}: {c.details}")
            if c.remediation:
                print(f"           -> Remediation: {c.remediation}")
        print()

    if report.diagnostic_check:
        print("[DIAGNOSTIC TASK]")
        c = report.diagnostic_check
        tag = f"[{c.status.value}]"
        print(f"  {tag:<8} {c.name}: {c.details}")
        if c.remediation:
            print(f"           -> Remediation: {c.remediation}")
        print()

    print("=" * 68)
    print(f"VERDICT: {report.verdict.value}")
    print(f"SUMMARY: {report.summary}")
    print("=" * 68)

    if report.remediation_steps:
        print("\nActionable Remediation Steps:")
        for idx, step in enumerate(report.remediation_steps, 1):
            print(f"  {idx}. {step}")
        print()

    return 0 if report.verdict != FirstRunVerdict.BLOCKED else 1


if __name__ == "__main__":
    sys.exit(run_first_run_cli())
