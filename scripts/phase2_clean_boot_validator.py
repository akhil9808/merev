"""Standalone Phase 2 Clean-Boot RAM Validator (Stages A, B, C).

Run this AFTER a clean Windows restart in a standalone PowerShell terminal
(before opening Antigravity or browsers for Stages A and B).
Preserves the 6.0 GB Stage B gate and 2.5 GB OS reserve. Never modifies Windows settings.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psutil

REPO_ROOT = Path(__file__).resolve().parent.parent
AUDIT_DIR = REPO_ROOT / "architecture_audit"

_PS_SNAPSHOT = r"""
$ErrorActionPreference = "SilentlyContinue"
$os = Get-CimInstance Win32_OperatingSystem
$cs = Get-CimInstance Win32_ComputerSystem
$physRam = (Get-CimInstance Win32_PhysicalMemory | Measure-Object -Property Capacity -Sum).Sum
$counters = @(
  '\Memory\Available MBytes',
  '\Memory\Committed Bytes',
  '\Memory\Commit Limit',
  '\Memory\Pool Paged Bytes',
  '\Memory\Pool Nonpaged Bytes',
  '\Memory\Modified Page List Bytes',
  '\Memory\Standby Cache Core Bytes',
  '\Memory\Standby Cache Normal Priority Bytes',
  '\Memory\Standby Cache Reserve Bytes'
)
$c = Get-Counter -Counter $counters
$mem = @{
  installed_mb = [math]::Round($physRam / 1MB, 1)
  os_visible_mb = [math]::Round($cs.TotalPhysicalMemory / 1MB, 1)
  uptime_hours = [math]::Round(((Get-Date) - $os.LastBootUpTime).TotalHours, 2)
}
foreach ($s in $c.CounterSamples) {
  $k = $s.Path.Split('\')[-1].ToLower().Replace(' ', '_')
  $v = if ($k -eq 'available_mbytes') { [math]::Round($s.CookedValue, 1) } else { [math]::Round($s.CookedValue / 1MB, 1) }
  $mem[$k] = $v
}
$pf = Get-CimInstance Win32_PageFileUsage | Select-Object -First 1
if ($pf) {
  $mem['pagefile_allocated_mb'] = $pf.AllocatedBaseSize
  $mem['pagefile_current_mb'] = $pf.CurrentUsage
  $mem['pagefile_peak_mb'] = $pf.PeakUsage
}
$gpu = @()
(Get-Counter -Counter @('\GPU Adapter Memory(*)\Dedicated Usage', '\GPU Adapter Memory(*)\Shared Usage')).CounterSamples | ForEach-Object {
  if ($_.CookedValue -gt 0) {
    $gpu += @{ instance = $_.InstanceName; metric = $_.Path.Split('\')[-1]; mb = [math]::Round($_.CookedValue / 1MB, 1) }
  }
}
$procs = Get-CimInstance Win32_Process | ForEach-Object {
  @{
    name = $_.Name
    pid = [int]$_.ProcessId
    ws_mb = [math]::Round($_.WorkingSetSize / 1MB, 1)
    priv_bytes_mb = [math]::Round($_.PrivatePageCount / 1MB, 1)
  }
} | Sort-Object priv_bytes_mb -Descending | Select-Object -First 25
@{ timestamp_utc = (Get-Date).ToUniversalTime().ToString('o'); memory = $mem; gpu = $gpu; top25 = $procs } | ConvertTo-Json -Depth 5
"""


def collect_full_sample() -> dict[str, Any]:
    out = subprocess.check_output(
        ["powershell", "-NoProfile", "-Command", _PS_SNAPSHOT],
        text=True,
        timeout=30,
    )
    return json.loads(out)


def run_stage_a() -> dict[str, Any]:
    samples = []
    for i in range(3):
        s = collect_full_sample()
        samples.append(s)
        avail_gb = s["memory"].get("available_mbytes", 0.0) / 1024.0
        print(f"[Stage A {i+1}/3] uptime={s['memory'].get('uptime_hours')}h avail={avail_gb:.2f}GB")
        if i < 2:
            time.sleep(60)
    out_json = AUDIT_DIR / "phase2_stage_a_samples.json"
    out_json.write_text(json.dumps(samples, indent=2), encoding="utf-8")
    return {"samples": samples}


def run_stage_b() -> dict[str, Any]:
    before = collect_full_sample()
    avail_gb = before["memory"].get("available_mbytes", 0.0) / 1024.0
    if avail_gb < 6.0:
        payload = {
            "status": "BLOCKED_INSUFFICIENT_RAM",
            "available_gb": round(avail_gb, 2),
            "required_gb": 6.0,
            "before": before,
        }
        (AUDIT_DIR / "MEREV_DEDICATED_MODE_VALIDATION.json").write_text(
            json.dumps(payload, indent=2), encoding="utf-8"
        )
        print(f"[Stage B] BLOCKED: avail={avail_gb:.2f}GB < 6.00GB")
        return payload

    ollama_proc = subprocess.Popen(
        ["ollama", "serve"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    backend_proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(REPO_ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    timeline: list[dict[str, Any]] = [{"label": "before", "sample": before}]
    try:
        time.sleep(15)
        # Single local qwen2.5:3b inference check
        req = urllib.request.Request(
            "http://127.0.0.1:11434/api/generate",
            data=json.dumps({"model": "qwen2.5:3b", "prompt": "Reply with OK.", "stream": False}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            inf_ok = resp.status == 200

        for label, wait_s in [("2m", 105), ("5m", 180), ("10m", 300), ("15m", 300)]:
            time.sleep(wait_s)
            timeline.append({"label": label, "sample": collect_full_sample()})
            print(f"[Stage B] Captured {label} sample")

        payload = {
            "status": "COMPLETED",
            "inference_ok": inf_ok,
            "model": "qwen2.5:3b",
            "timeline": timeline,
        }
        (AUDIT_DIR / "MEREV_DEDICATED_MODE_VALIDATION.json").write_text(
            json.dumps(payload, indent=2), encoding="utf-8"
        )
        return payload
    finally:
        for p in (backend_proc, ollama_proc):
            try:
                p.terminate()
                p.wait(timeout=5)
            except Exception:
                p.kill()


def run_stage_c() -> dict[str, Any]:
    sample = collect_full_sample()
    out_json = AUDIT_DIR / "phase2_stage_c_sample.json"
    out_json.write_text(json.dumps(sample, indent=2), encoding="utf-8")
    avail_gb = sample["memory"].get("available_mbytes", 0.0) / 1024.0
    print(f"[Stage C] Concurrent avail={avail_gb:.2f}GB saved to {out_json}")
    return sample


def main() -> None:
    parser = argparse.ArgumentParser(description="MEREV Phase 2 Clean-Boot Validator")
    parser.add_argument("--stage", choices=["a", "b", "c"], required=True)
    args = parser.parse_args()
    if args.stage == "a":
        run_stage_a()
    elif args.stage == "b":
        run_stage_b()
    else:
        run_stage_c()


if __name__ == "__main__":
    main()
