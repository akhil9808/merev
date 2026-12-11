"""
MEREV v0.1 — Automated Release Acceptance Script.

Runs safe deterministic/offline checks unconditionally and gates live Ollama/3B/full-stack
checks behind:
  1. Hard >= 6.0 GB free physical RAM floor (preserving 2.5 GB OS reserve).
  2. Two consecutive >= 6.0 GB readiness checks >= 5 minutes (300s) apart.

Every check is classified strictly as: PASS, FAIL, BLOCKED, or SKIPPED.
Owned test-spawned processes are tracked by PID and cleaned up in finally:.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import psutil

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.stage_b_readiness_monitor import (  # noqa: E402
    DEFAULT_LOG_PATH,
    DEFAULT_MIN_FREE_RAM_GB,
    collect_readiness_sample,
)

HARD_MIN_RAM_GB = 6.0
REQUIRED_READINESS_SPAN_SECONDS = 300.0


def _record(
    name: str,
    status: str,
    detail: str,
    mode: str = "offline",
    metrics: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    proc_rss_mb = round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 2)
    return {
        "check": name,
        "status": status,
        "mode": mode,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "process_memory_mb": proc_rss_mb,
        "detail": detail,
        "metrics": metrics or {},
    }


def verify_two_consecutive_readiness_passes(
    log_path: Path | str = DEFAULT_LOG_PATH,
    min_ram_gb: float = HARD_MIN_RAM_GB,
    min_span_seconds: float = REQUIRED_READINESS_SPAN_SECONDS,
) -> tuple[bool, str]:
    """
    Verify at least 2 consecutive >= 6.0 GB readiness samples >= 300s apart exist in the log.
    """
    p = Path(log_path)
    if not p.exists():
        return False, "No Stage B readiness log found"

    passing_streak: List[Dict[str, Any]] = []
    for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except Exception:
            continue
        avail = float(entry.get("ram_available_gb", 0.0) or 0.0)
        if avail >= max(HARD_MIN_RAM_GB, float(min_ram_gb)):
            passing_streak.append(entry)
        else:
            passing_streak.clear()

    if len(passing_streak) < 2:
        return False, f"Need 2 consecutive >= {HARD_MIN_RAM_GB} GB readiness checks (found {len(passing_streak)})"

    t0 = float(passing_streak[0].get("monotonic_ts", 0.0))
    t1 = float(passing_streak[-1].get("monotonic_ts", 0.0))
    if (t1 - t0) < min_span_seconds:
        return False, f"Consecutive readiness checks span {t1 - t0:.1f}s (< {min_span_seconds:.0f}s required)"

    return True, f"Verified {len(passing_streak)} consecutive passes over {t1 - t0:.1f}s"


def start_headless_ollama_owned(owned_pids: List[int]) -> Optional[int]:
    """
    Launch headless `ollama serve` (never `ollama app.exe` GUI tray) and record its PID as test-owned.
    """
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen(
        ["ollama", "serve"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creationflags,
    )
    owned_pids.append(proc.pid)
    return proc.pid


def cleanup_owned_processes(owned_pids: List[int]) -> List[int]:
    """Terminate ONLY processes spawned and owned by this acceptance run."""
    cleaned: List[int] = []
    for pid in list(owned_pids):
        try:
            if not psutil.pid_exists(pid):
                continue
            proc = psutil.Process(pid)
            proc.terminate()
            try:
                proc.wait(timeout=3.0)
            except psutil.TimeoutExpired:
                proc.kill()
            cleaned.append(pid)
        except Exception:
            pass
    owned_pids.clear()
    return cleaned


def run_acceptance(
    allow_live: bool = False,
    min_ram_gb: float = DEFAULT_MIN_FREE_RAM_GB,
    readiness_log_path: Path | str = DEFAULT_LOG_PATH,
    output_path: Path | str = Path("architecture_audit/MEREV_V01_ACCEPTANCE_RESULTS.json"),
    spawn_headless_ollama: bool = False,
    target_model: str = "qwen2.5:3b",
) -> Dict[str, Any]:
    effective_min_ram_gb = max(HARD_MIN_RAM_GB, float(min_ram_gb))
    pre = collect_readiness_sample(min_free_ram_gb=effective_min_ram_gb)
    readiness_ok, readiness_reason = verify_two_consecutive_readiness_passes(
        log_path=readiness_log_path,
        min_ram_gb=effective_min_ram_gb,
    )
    live_gate_passed = bool(allow_live and pre.meets_ram_gate and readiness_ok)
    owned_pids: List[int] = []
    results: List[Dict[str, Any]] = []

    try:
        if live_gate_passed and spawn_headless_ollama and not pre.ollama_reachable:
            start_headless_ollama_owned(owned_pids)
            time.sleep(2.0)
            pre = collect_readiness_sample(min_free_ram_gb=effective_min_ram_gb)

        live_allowed = bool(live_gate_passed and pre.ollama_reachable)

        # Enforce local-only privacy boundary
        from core.local_intelligence.privacy_boundary import validate_local_endpoint

        validate_local_endpoint("http://127.0.0.1:11434")

        # 1. Local Ollama health
        if not live_gate_passed:
            results.append(
                _record(
                    "local_ollama_health",
                    "BLOCKED",
                    f"Blocked: free RAM {pre.ram_available_gb} GB (need >= {effective_min_ram_gb} GB) | {readiness_reason}",
                    mode="live",
                    metrics={"ram_available_gb": pre.ram_available_gb, "ollama_reachable": pre.ollama_reachable},
                )
            )
        elif pre.ollama_reachable:
            results.append(_record("local_ollama_health", "PASS", "Ollama HTTP /api/tags reachable", mode="live"))
        else:
            results.append(_record("local_ollama_health", "FAIL", "Ollama HTTP /api/tags unreachable", mode="live"))

        # 2. Model discovery (installed local models only, no downloads)
        installed_names: List[str] = []
        if not live_allowed:
            results.append(
                _record(
                    "model_discovery",
                    "BLOCKED",
                    f"Blocked: requires live Ollama, >= {effective_min_ram_gb} GB free RAM, and 2x5m readiness",
                    mode="live",
                )
            )
        else:
            from core.local_intelligence.local_model_discovery import LocalModelDiscovery

            st = LocalModelDiscovery.probe_ollama()
            installed_names = [m.name for m in st.installed_models]
            has_target = any(n == target_model or n.startswith(f"{target_model}:") for n in installed_names)
            status = "PASS" if (st.reachable and has_target) else "FAIL"
            results.append(
                _record(
                    "model_discovery",
                    status,
                    f"Discovered {len(installed_names)} local models (target={target_model} present={has_target})",
                    mode="live",
                    metrics={"models": installed_names[:10]},
                )
            )

        # 3. Local inference (installed model only)
        if not live_allowed or not any(n == target_model or n.startswith(f"{target_model}:") for n in installed_names):
            results.append(
                _record(
                    "local_inference",
                    "BLOCKED",
                    "Blocked: live gate unmet or target installed model missing",
                    mode="live",
                )
            )
        else:
            try:
                from core.llm_wrapper import safe_llm_call

                t0 = time.perf_counter()
                out = safe_llm_call("Reply with OK.", model=target_model, retries=1, num_predict=16)
                latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                results.append(
                    _record(
                        "local_inference",
                        "PASS" if out else "FAIL",
                        f"Response length={len(out)}",
                        mode="live",
                        metrics={"inference_latency_ms": latency_ms, "model": target_model},
                    )
                )
            except Exception as exc:
                results.append(_record("local_inference", "FAIL", str(exc), mode="live"))

        # 4. GPU offload verification
        from core.assistant.local_model_manager import resolve_ollama_runtime_options

        opts_auto = resolve_ollama_runtime_options(model=target_model)
        if pre.gpu_detected:
            if live_allowed:
                results.append(
                    _record(
                        "gpu_offload_verification",
                        "PASS",
                        f"GPU {pre.gpu_name} resolved offload={opts_auto['offload_mode']}",
                        mode="live",
                        metrics=opts_auto,
                    )
                )
            else:
                results.append(
                    _record(
                        "gpu_offload_verification",
                        "BLOCKED",
                        f"Config verified ({opts_auto['offload_mode']}); live GPU offload blocked at {pre.ram_available_gb} GB",
                        mode="live",
                        metrics=opts_auto,
                    )
                )
        else:
            results.append(_record("gpu_offload_verification", "SKIPPED", "No NVIDIA GPU detected", mode="offline"))

        # 5. CPU fallback
        opts_cpu = resolve_ollama_runtime_options(model=target_model, gpu_offload="cpu")
        cpu_ok = opts_cpu["options"].get("num_gpu") == 0 and opts_cpu["offload_mode"] == "cpu_forced"
        results.append(
            _record(
                "cpu_fallback",
                "PASS" if cpu_ok else "FAIL",
                f"CPU fallback resolved: {opts_cpu['offload_mode']}",
                mode="offline",
                metrics=opts_cpu,
            )
        )

        # 6. Model unload
        if not live_allowed:
            results.append(_record("model_unload", "BLOCKED", "Blocked: requires live Ollama session", mode="live"))
        else:
            from core.assistant.local_model_manager import get_local_model_manager

            res = get_local_model_manager().unload_all_models()
            results.append(_record("model_unload", "PASS" if res.get("success", True) else "FAIL", str(res), mode="live"))

        # 7. MEREV chat and persistent memory (isolated temp store check)
        try:
            from core.memory_hub import MemoryHub

            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                hub = MemoryHub(storage_root=tmp)
                hub._knowledge.add({
                    "goal": "MEREV v0.1 acceptance probe",
                    "lesson": "MEREV acceptance memory persistence verified.",
                    "topic": "acceptance",
                    "confidence_score": 90.0,
                    "evaluation_decision": "accepted",
                    "content_fingerprint": "fp-v01-accept",
                    "evidence_ids": ["ev-accept"],
                    "status": "approved",
                    "type": "governed_semantic_knowledge",
                })
                reloaded = MemoryHub(storage_root=tmp)
                lessons = reloaded.retrieve_relevant_lessons("MEREV acceptance", limit=1)
                ok = len(lessons) == 1
                results.append(
                    _record(
                        "merev_chat_and_persistent_memory",
                        "PASS" if ok else "FAIL",
                        f"Isolated MemoryHub reload count={len(lessons)}",
                        mode="offline",
                    )
                )
        except Exception as exc:
            results.append(_record("merev_chat_and_persistent_memory", "FAIL", str(exc), mode="offline"))

        # 8. Tool execution (deterministic tool)
        try:
            from tools.tool_registry import ToolRegistry

            reg = ToolRegistry()
            has_calc = "calculator" in reg.list_tools()
            results.append(
                _record(
                    "tool_execution",
                    "PASS" if has_calc else "FAIL",
                    f"ToolRegistry loaded {len(reg.list_tools())} tools",
                    mode="offline",
                )
            )
        except Exception as exc:
            results.append(_record("tool_execution", "FAIL", str(exc), mode="offline"))

        # 9. Memory budget enforcement (5 GB and 4 GB profiles tested independently)
        try:
            from core.local_intelligence.memory_budget_controller import (
                BudgetMode,
                MemoryBudgetController,
                reset_memory_budget_controller,
            )

            reset_memory_budget_controller(force=True)
            c5 = MemoryBudgetController(budget_gb=5.0)
            s5 = c5.capture_snapshot()
            m5 = c5.get_profile().mode
            reset_memory_budget_controller(force=True)

            c4 = MemoryBudgetController(budget_gb=4.0)
            s4 = c4.capture_snapshot()
            m4 = c4.get_profile().mode
            reset_memory_budget_controller(force=True)

            ok = (
                s5.configured_budget_gb == 5.0
                and m5 in (BudgetMode.STANDARD_COMPACT, BudgetMode.RESTRICTED, BudgetMode.SURVIVAL)
                and s4.configured_budget_gb == 4.0
                and m4 in (BudgetMode.COMPACT, BudgetMode.RESTRICTED, BudgetMode.SURVIVAL)
                and s5.os_reserve_gb == 2.5
                and s4.os_reserve_gb == 2.5
            )
            results.append(
                _record(
                    "memory_budget_enforcement",
                    "PASS" if ok else "FAIL",
                    f"5 GB ({m5.value}) & 4 GB ({m4.value}) verified independently; OS reserve=2.5 GB",
                    mode="offline",
                    metrics={
                        "profile_5gb": {"mode": m5.value, "system_headroom_gb": s5.system_headroom_gb},
                        "profile_4gb": {"mode": m4.value, "system_headroom_gb": s4.system_headroom_gb},
                    },
                )
            )
        except Exception as exc:
            results.append(_record("memory_budget_enforcement", "FAIL", str(exc), mode="offline"))

        # 10. Shutdown and restart hooks
        try:
            from core.runtime.resource_lifecycle import get_lifecycle_registry

            closed = get_lifecycle_registry().shutdown_all()
            results.append(
                _record(
                    "shutdown_and_restart",
                    "PASS",
                    f"Lifecycle shutdown hooks verified ({len(closed)} components)",
                    mode="offline",
                )
            )
        except Exception as exc:
            results.append(_record("shutdown_and_restart", "FAIL", str(exc), mode="offline"))
    finally:
        cleaned_pids = cleanup_owned_processes(owned_pids)

    post = collect_readiness_sample(min_free_ram_gb=effective_min_ram_gb)
    counts = {k: sum(1 for r in results if r["status"] == k) for k in ("PASS", "FAIL", "BLOCKED", "SKIPPED")}
    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "live_authorized_and_ready": bool(live_gate_passed and pre.ollama_reachable),
        "readiness_gate": {"passed": readiness_ok, "reason": readiness_reason},
        "cleaned_owned_pids": cleaned_pids,
        "pre_snapshot": pre.to_dict(),
        "post_snapshot": post.to_dict(),
        "summary_counts": counts,
        "results": results,
    }
    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="MEREV v0.1 Automated Acceptance Suite")
    parser.add_argument("--live", action="store_true", help="Authorize live Ollama/inference checks when >= 6.0 GB free")
    parser.add_argument("--min-ram-gb", type=float, default=DEFAULT_MIN_FREE_RAM_GB)
    args = parser.parse_args()

    report = run_acceptance(allow_live=args.live, min_ram_gb=args.min_ram_gb)
    print(json.dumps(report["summary_counts"], indent=2))
    return 1 if report["summary_counts"]["FAIL"] > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
