"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  History,
  Monitor,
  MousePointer,
  Play,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Square,
  XCircle,
} from "lucide-react";

const API_PREFIX = "/api/control/desktop";

function formatConnectivityError(err: unknown, context: string): string {
  const raw = err instanceof Error ? err.message : String(err);
  if (/failed to fetch|networkerror|load failed/i.test(raw)) {
    return `Backend unreachable (${context}): verify MEREV FastAPI backend is running on port 8000.`;
  }
  return raw;
}

interface WindowItem {
  hwnd: number;
  title: string;
  proc_name: string;
  is_active?: boolean;
  is_minimized?: boolean;
  rect?: { left: number; top: number; right: number; bottom: number; width?: number; height?: number };
}

interface MonitorItem {
  index: number;
  device: string;
  rect: number[];
  is_primary?: boolean;
}

interface DesktopStatus {
  emergency_stopped: boolean;
  monitor_count: number;
  monitors: MonitorItem[];
  window_count: number;
  windows: WindowItem[];
  active_window: WindowItem | null;
}

interface TaskStep {
  step_id: string;
  action: string;
  target: string;
  permission_requirement: string;
  expected_outcome: string;
  verification_method: string;
  recovery_strategy: string;
  status?: string;
  attempts?: number;
  actual_result?: {
    verification_status?: string;
    reason?: string;
    error?: string;
    confirmation_required?: boolean;
    evidence?: Record<string, unknown>;
  };
}

interface TaskExecutionResponse {
  success: boolean;
  status: string;
  steps: TaskStep[];
}

interface AuditEntry {
  timestamp_utc: string;
  action: string;
  verification_status: string;
  success: boolean;
  error?: string | null;
}

export default function DesktopControlWorkspace() {
  const [status, setStatus] = useState<DesktopStatus | null>(null);
  const [history, setHistory] = useState<AuditEntry[]>([]);
  const [instruction, setInstruction] = useState(
    "Open Notepad and write: MEREV is operating locally."
  );
  const [planSteps, setPlanSteps] = useState<TaskStep[]>([]);
  const [execResult, setExecResult] = useState<TaskExecutionResponse | null>(null);
  const [confirmHighRisk, setConfirmHighRisk] = useState(false);

  const [loadingStatus, setLoadingStatus] = useState(false);
  const [planning, setPlanning] = useState(false);
  const [executing, setExecuting] = useState(false);
  const [stopBusy, setStopBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const fetchDesktopState = useCallback(async () => {
    setLoadingStatus(true);
    setErrorMsg(null);
    try {
      const [statusRes, histRes] = await Promise.all([
        fetch(`${API_PREFIX}/status`, { cache: "no-store" }),
        fetch(`${API_PREFIX}/history?limit=15`, { cache: "no-store" }),
      ]);
      if (!statusRes.ok) {
        throw new Error(`Desktop status returned HTTP ${statusRes.status}`);
      }
      const sData = (await statusRes.json()) as DesktopStatus;
      setStatus(sData);
      if (histRes.ok) {
        const hData = (await histRes.json()) as { entries?: AuditEntry[] };
        setHistory(hData.entries ?? []);
      }
    } catch (err) {
      setStatus(null);
      setErrorMsg(formatConnectivityError(err, "/api/control/desktop/status"));
    } finally {
      setLoadingStatus(false);
    }
  }, []);

  useEffect(() => {
    void fetchDesktopState();
  }, [fetchDesktopState]);

  const handlePlan = async () => {
    if (!instruction.trim()) {
      setErrorMsg("Enter a desktop task instruction before planning.");
      return;
    }
    setPlanning(true);
    setErrorMsg(null);
    setExecResult(null);
    try {
      const res = await fetch(`${API_PREFIX}/plan`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ instruction }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Plan failed (HTTP ${res.status})`);
      }
      const data = (await res.json()) as { steps?: TaskStep[] };
      setPlanSteps(data.steps ?? []);
    } catch (err) {
      setErrorMsg(formatConnectivityError(err, "/api/control/desktop/plan"));
    } finally {
      setPlanning(false);
    }
  };

  const handleExecute = async () => {
    if (!instruction.trim() && planSteps.length === 0) {
      setErrorMsg("Enter a task instruction or plan steps before executing.");
      return;
    }
    setExecuting(true);
    setErrorMsg(null);
    try {
      const res = await fetch(`${API_PREFIX}/task`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          instruction,
          confirm: confirmHighRisk,
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Execution failed (HTTP ${res.status})`);
      }
      const data = (await res.json()) as TaskExecutionResponse;
      setExecResult(data);
      if (data.steps) {
        setPlanSteps(data.steps);
      }
      await fetchDesktopState();
    } catch (err) {
      setErrorMsg(formatConnectivityError(err, "/api/control/desktop/task"));
    } finally {
      setExecuting(false);
    }
  };

  const handleEmergencyStop = async () => {
    setStopBusy(true);
    setErrorMsg(null);
    try {
      const res = await fetch(`${API_PREFIX}/emergency-stop`, { method: "POST" });
      if (!res.ok) throw new Error(`Emergency stop failed (HTTP ${res.status})`);
      await fetchDesktopState();
    } catch (err) {
      setErrorMsg(formatConnectivityError(err, "/api/control/desktop/emergency-stop"));
    } finally {
      setStopBusy(false);
    }
  };

  const handleResetStop = async () => {
    setStopBusy(true);
    setErrorMsg(null);
    try {
      const res = await fetch(`${API_PREFIX}/reset-stop`, { method: "POST" });
      if (!res.ok) throw new Error(`Reset stop failed (HTTP ${res.status})`);
      await fetchDesktopState();
    } catch (err) {
      setErrorMsg(formatConnectivityError(err, "/api/control/desktop/reset-stop"));
    } finally {
      setStopBusy(false);
    }
  };

  const requiresConfirmation = planSteps.some(
    (s) => s.permission_requirement === "confirmation_required"
  );

  return (
    <div className="h-full overflow-y-auto px-6 py-5 space-y-5 text-slate-200">
      {/* Header & Emergency Stop Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-[#101420]/80 border border-slate-800/80 rounded-2xl p-4">
        <div className="flex items-center gap-3">
          <div className="p-2.5 rounded-xl bg-cyan-500/15 border border-cyan-500/30 text-cyan-300">
            <MousePointer className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-white">
              MEREV Computer Intelligence Engine
            </h2>
            <p className="text-xs text-slate-400">
              Local-only desktop perception, deterministic planning, UIA/OCR verification &amp; safety controls
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          <span
            data-testid="cie-stop-badge"
            className={`px-2.5 py-1 rounded-full text-xs font-semibold border ${
              !status
                ? "bg-red-500/20 text-red-300 border-red-500/40"
                : status.emergency_stopped
                ? "bg-red-500/20 text-red-300 border-red-500/40"
                : "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
            }`}
          >
            {loadingStatus && !status
              ? "CONNECTING..."
              : !status
              ? "BACKEND UNREACHABLE"
              : status.emergency_stopped
              ? "EMERGENCY STOPPED"
              : "READY (LOCAL)"}
          </span>

          <button
            onClick={() => void fetchDesktopState()}
            disabled={loadingStatus}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs text-slate-200 disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loadingStatus ? "animate-spin" : ""}`} />
            <span>{loadingStatus ? "Refreshing..." : "Refresh"}</span>
          </button>

          {!status?.emergency_stopped ? (
            <button
              onClick={() => void handleEmergencyStop()}
              disabled={stopBusy}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-red-600/80 hover:bg-red-600 text-white text-xs font-semibold border border-red-400/40 disabled:opacity-50"
            >
              <Square className="w-3.5 h-3.5" />
              <span>Emergency Stop</span>
            </button>
          ) : (
            <button
              onClick={() => void handleResetStop()}
              disabled={stopBusy}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-600/80 hover:bg-amber-600 text-white text-xs font-semibold border border-amber-400/40 disabled:opacity-50"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Reset Stop</span>
            </button>
          )}
        </div>
      </div>

      {errorMsg && (
        <div
          role="alert"
          className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-red-950/50 border border-red-500/40 text-red-200 text-xs"
        >
          <XCircle className="w-4 h-4 shrink-0 text-red-400" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Task Planner & Executor */}
      <div className="bg-[#101420]/80 border border-slate-800/80 rounded-2xl p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-white">Desktop Task Planner &amp; Execution</h3>
          <span className="text-[11px] text-slate-400">No 3B LLM required for deterministic tasks</span>
        </div>

        <div className="flex flex-col sm:flex-row gap-2.5">
          <input
            type="text"
            aria-label="Desktop task instruction"
            value={instruction}
            onChange={(e) => setInstruction(e.target.value)}
            placeholder="e.g. Open Notepad and write: MEREV is operating locally."
            className="flex-1 px-3.5 py-2 rounded-xl bg-slate-950/90 border border-slate-700/80 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500"
          />
          <button
            onClick={() => void handlePlan()}
            disabled={planning}
            className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-cyan-500/30 text-cyan-200 text-xs font-semibold disabled:opacity-50"
          >
            {planning ? "Planning..." : "Plan Task"}
          </button>
          <button
            onClick={() => void handleExecute()}
            disabled={executing || Boolean(status?.emergency_stopped)}
            className="flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold disabled:opacity-50"
          >
            <Play className="w-3.5 h-3.5" />
            <span>{executing ? "Executing..." : "Execute Task"}</span>
          </button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
          <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={confirmHighRisk}
              onChange={(e) => setConfirmHighRisk(e.target.checked)}
              className="rounded border-slate-600 bg-slate-900"
            />
            <span>Authorize confirmation-required steps (explicit user approval)</span>
          </label>
          {requiresConfirmation && !confirmHighRisk && (
            <span className="flex items-center gap-1 text-xs text-amber-300">
              <ShieldAlert className="w-3.5 h-3.5" />
              Plan contains confirmation-required step(s)
            </span>
          )}
        </div>

        {/* Planned / Executed Steps */}
        {planSteps.length > 0 && (
          <div className="space-y-2 pt-2">
            <div className="text-xs font-medium text-slate-400">
              Action Plan &amp; Verification ({planSteps.length} steps)
            </div>
            <div className="space-y-1.5">
              {planSteps.map((step) => (
                <div
                  key={step.step_id}
                  className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-xl bg-slate-950/70 border border-slate-800 text-xs"
                >
                  <div className="space-y-0.5">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-cyan-300">{step.step_id}</span>
                      <span className="font-semibold text-white">{step.action}</span>
                      {step.target && (
                        <span className="text-slate-400">→ {step.target}</span>
                      )}
                      {step.permission_requirement === "confirmation_required" && (
                        <span className="px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 text-[10px]">
                          confirmation_required
                        </span>
                      )}
                    </div>
                    <div className="text-slate-400">{step.expected_outcome}</div>
                    {step.actual_result?.reason && (
                      <div className="text-slate-300">Result: {step.actual_result.reason}</div>
                    )}
                    {step.actual_result?.error && (
                      <div className="text-red-300">Error: {step.actual_result.error}</div>
                    )}
                  </div>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[11px] font-medium ${
                      step.status === "verified_success" || step.status === "recovered_success"
                        ? "bg-emerald-500/20 text-emerald-300"
                        : step.status === "failed" || step.status === "confirmation_required"
                        ? "bg-red-500/20 text-red-300"
                        : step.status === "uncertain"
                        ? "bg-amber-500/20 text-amber-300"
                        : "bg-slate-800 text-slate-300"
                    }`}
                  >
                    {step.status || "planned"}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        {execResult && (
          <div className="flex items-center justify-between px-3 py-2 rounded-xl bg-slate-900/90 border border-slate-700 text-xs">
            <span className="flex items-center gap-1.5 font-medium">
              {execResult.success ? (
                <CheckCircle2 className="w-4 h-4 text-emerald-400" />
              ) : (
                <AlertTriangle className="w-4 h-4 text-amber-400" />
              )}
              Final Task Status: <strong className="text-white">{execResult.status}</strong>
            </span>
            <span className="text-slate-400">{execResult.steps.length} step(s) recorded</span>
          </div>
        )}
      </div>

      {/* Monitors, Windows & Action History */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-[#101420]/80 border border-slate-800/80 rounded-2xl p-4 space-y-2.5">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-sm font-semibold text-white">
              <Monitor className="w-4 h-4 text-cyan-400" />
              <span>Monitors &amp; Visible Windows</span>
            </h3>
            <span className="text-xs text-slate-400">
              {status ? `${status.monitor_count} monitor(s) · ${status.window_count} window(s)` : "—"}
            </span>
          </div>

          {status?.monitors && status.monitors.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {status.monitors.map((m) => (
                <span
                  key={m.index}
                  className="px-2 py-1 rounded-lg bg-slate-950 border border-slate-800 text-[11px] text-slate-300"
                >
                  {m.device} [{m.rect.join(", ")}] {m.is_primary ? "(Primary)" : ""}
                </span>
              ))}
            </div>
          )}

          <div className="max-h-56 overflow-y-auto space-y-1.5">
            {(status?.windows ?? []).map((w) => (
              <div
                key={w.hwnd}
                className="flex items-center justify-between px-2.5 py-1.5 rounded-lg bg-slate-950/70 border border-slate-800/80 text-xs"
              >
                <div className="truncate pr-2">
                  <span className="text-white font-medium">{w.title}</span>
                  <span className="text-slate-500 ml-2">({w.proc_name})</span>
                </div>
                <span className="text-[11px] text-slate-400 shrink-0">
                  {w.is_active ? "active" : w.is_minimized ? "minimized" : `hwnd:${w.hwnd}`}
                </span>
              </div>
            ))}
            {(!status || status.windows.length === 0) && (
              <div className="text-xs text-slate-500 py-3">No visible windows reported.</div>
            )}
          </div>
        </div>

        <div className="bg-[#101420]/80 border border-slate-800/80 rounded-2xl p-4 space-y-2.5">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-sm font-semibold text-white">
              <History className="w-4 h-4 text-cyan-400" />
              <span>Action Audit History</span>
            </h3>
            <span className="text-xs text-slate-400">{history.length} recent</span>
          </div>

          <div className="max-h-56 overflow-y-auto space-y-1.5">
            {history.map((h, idx) => (
              <div
                key={`${h.timestamp_utc}-${idx}`}
                className="flex items-center justify-between px-2.5 py-1.5 rounded-lg bg-slate-950/70 border border-slate-800/80 text-xs"
              >
                <div className="truncate pr-2">
                  <span className="font-mono text-cyan-300">{h.action}</span>
                  <span className="text-slate-500 ml-2 text-[11px]">
                    {h.timestamp_utc.slice(11, 19)} UTC
                  </span>
                </div>
                <span
                  className={`px-2 py-0.5 rounded-full text-[10px] font-medium shrink-0 ${
                    h.verification_status === "verified_success" || h.verification_status === "executed"
                      ? "bg-emerald-500/20 text-emerald-300"
                      : h.verification_status === "failed" || h.verification_status === "confirmation_required"
                      ? "bg-red-500/20 text-red-300"
                      : "bg-slate-800 text-slate-300"
                  }`}
                >
                  {h.verification_status}
                </span>
              </div>
            ))}
            {history.length === 0 && (
              <div className="text-xs text-slate-500 py-3">No desktop audit entries recorded yet.</div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
