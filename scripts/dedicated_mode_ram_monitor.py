"""Standalone read-only Dedicated Mode RAM Validation Monitor (no Antigravity dependency).

Reuses StageBReadinessMonitor (6.0 GB threshold, 2 consecutive readings 5 minutes apart,
2.5 GB OS reserve) and enriches each sample with committed memory and top process RSS.
Never terminates processes, disables services, or starts Ollama/inference.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

import psutil

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.stage_b_readiness_monitor import StageBReadinessMonitor, collect_readiness_sample

DEFAULT_LOG_PATH = REPO_ROOT / "architecture_audit" / "dedicated_mode_ram_log.jsonl"


def collect_enriched_sample(stage_b: StageBReadinessMonitor) -> dict[str, Any]:
    """Collect a read-only Stage B sample enriched with commit memory and top processes."""
    sample = asdict(
        collect_readiness_sample(
            min_free_ram_gb=stage_b.min_free_ram_gb,
            os_reserve_gb=stage_b.os_reserve_gb,
        )
    )
    swap = psutil.swap_memory()

    procs: list[tuple[float, int, str]] = []
    for p in psutil.process_iter(["pid", "name", "memory_info"]):
        try:
            mem = p.info["memory_info"]
            if mem is not None:
                procs.append((mem.rss / (1024 * 1024), int(p.info["pid"]), str(p.info["name"] or "unknown")))
        except Exception:
            continue
    procs.sort(reverse=True)

    vram_total = sample.get("vram_total_mb")
    vram_free = sample.get("vram_free_mb")
    vram_used = round(vram_total - vram_free, 1) if (vram_total is not None and vram_free is not None) else None

    return {
        **sample,
        "vram_used_mb": vram_used,
        "commit_total_gb": round(swap.total / (1024 ** 3), 2),
        "commit_used_gb": round(swap.used / (1024 ** 3), 2),
        "commit_free_gb": round(swap.free / (1024 ** 3), 2),
        "top_processes": [
            {"name": name, "pid": pid, "rss_mb": round(rss_mb, 1)}
            for rss_mb, pid, name in procs[:10]
        ],
    }


def _append_log(log_path: Path, payload: dict[str, Any]) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(payload) + "\n")


def run_monitor(once: bool = False, log_path: Path = DEFAULT_LOG_PATH) -> dict[str, Any]:
    stage_b = StageBReadinessMonitor(
        min_free_ram_gb=6.0,
        os_reserve_gb=2.5,
        consecutive_required=2,
        interval_seconds=300.0,
        log_path=log_path,
    )

    if once:
        sample = collect_enriched_sample(stage_b)
        result = {
            "ready": False,
            "status": "SINGLE_CHECK_PASS" if sample["meets_ram_gate"] else "BLOCKED_INSUFFICIENT_RAM",
            "consecutive_passes": 1 if sample["meets_ram_gate"] else 0,
            "sample": sample,
        }
        _append_log(log_path, result)
        return result

    consecutive = 0
    try:
        while True:
            sample = collect_enriched_sample(stage_b)
            if sample["meets_ram_gate"]:
                consecutive += 1
            else:
                consecutive = 0

            ready = consecutive >= stage_b.consecutive_required
            record = {
                "ready": ready,
                "status": "READY_FOR_STAGE_B" if ready else "WAIT_CONSECUTIVE_RAM_GATE",
                "consecutive_passes": consecutive,
                "required_consecutive": stage_b.consecutive_required,
                "sample": sample,
            }
            _append_log(log_path, record)
            print(
                f"[{sample['timestamp_utc']}] avail={sample['ram_available_gb']:.2f}GB "
                f"commit_used={sample['commit_used_gb']:.2f}GB "
                f"vram_free={sample['vram_free_mb']}MB "
                f"passes={consecutive}/{stage_b.consecutive_required} status={record['status']}",
                flush=True,
            )
            if ready:
                record["stage_b_sequence"] = list(stage_b.STAGE_B_SEQUENCE)
                return record
            time.sleep(stage_b.interval_seconds)
    except KeyboardInterrupt:
        return {
            "ready": False,
            "status": "CANCELLED_BY_USER",
            "consecutive_passes": consecutive,
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="MEREV Standalone Dedicated Mode RAM Monitor (Read-Only)")
    parser.add_argument("--once", action="store_true", help="Collect one read-only sample and exit.")
    parser.add_argument("--log", default=str(DEFAULT_LOG_PATH), help="Dedicated JSONL output log path.")
    args = parser.parse_args()
    res = run_monitor(once=args.once, log_path=Path(args.log))
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
