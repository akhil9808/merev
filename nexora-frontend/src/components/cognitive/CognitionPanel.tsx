"use client";

// ─────────────────────────────────────────────────────────────────────────────
// COGNITION PANEL (Right side panel)
// Displays: current objective, task, workers, runtime status, health, queue
// ─────────────────────────────────────────────────────────────────────────────

import { motion, AnimatePresence } from "framer-motion";
import { useCognitionStore } from "@/lib/stores/cognitionStore";
import { Activity, Cpu, Layers, CheckCircle, XCircle, Clock } from "lucide-react";

function SectionLabel({ children }: { children: React.ReactNode }) {
  return (
    <div
      className="uppercase tracking-widest mb-1.5"
      style={{
        fontSize: 9,
        fontFamily: "'DM Mono', monospace",
        color: "rgba(255,255,255,0.25)",
        letterSpacing: "0.18em",
      }}
    >
      {children}
    </div>
  );
}

function Divider() {
  return (
    <div
      className="w-full my-4"
      style={{ height: 1, background: "rgba(255,255,255,0.06)" }}
    />
  );
}

function StatusDot({ active }: { active: boolean }) {
  return (
    <span className="relative inline-flex" style={{ width: 8, height: 8 }}>
      {active && (
        <span
          className="animate-ping absolute inline-flex h-full w-full rounded-full opacity-75"
          style={{ background: "#34D399" }}
        />
      )}
      <span
        className="relative inline-flex rounded-full"
        style={{
          width: 8,
          height: 8,
          background: active ? "#34D399" : "rgba(255,255,255,0.2)",
        }}
      />
    </span>
  );
}

function HealthBar({ value }: { value: number }) {
  const pct = Math.max(0, Math.min(1, value)) * 100;
  const color =
    pct > 70 ? "#34D399" : pct > 40 ? "#F59E0B" : "#F87171";
  return (
    <div
      className="w-full rounded-full overflow-hidden"
      style={{ height: 3, background: "rgba(255,255,255,0.08)" }}
    >
      <motion.div
        className="h-full rounded-full"
        style={{ background: color }}
        animate={{ width: `${pct}%` }}
        transition={{ duration: 0.6, ease: "easeOut" }}
      />
    </div>
  );
}

export function CognitionPanel() {
  const {
    currentGoal,
    currentTask,
    currentIntent,
    currentStage,
    pipelineActive,
    pipelineSuccess,
    activeRuntime,
    errors,
    wsStatus,
  } = useCognitionStore();

  const health = activeRuntime?.health ?? (pipelineActive ? 0.9 : 0.6);
  const workerCount = activeRuntime?.worker_count ?? 0;
  const queueDepth = activeRuntime?.queue_depth ?? 0;

  const isConnected = wsStatus === "connected";

  return (
    <div
      className="flex flex-col h-full overflow-y-auto"
      style={{
        padding: "24px 20px",
        background: "rgba(0,0,0,0.5)",
        borderLeft: "1px solid rgba(255,255,255,0.06)",
        backdropFilter: "blur(12px)",
        minWidth: 240,
        maxWidth: 280,
      }}
    >
      {/* ── OBJECTIVE ──────────────────────────────────────────────── */}
      <SectionLabel>Objective</SectionLabel>
      <AnimatePresence mode="wait">
        <motion.p
          key={currentGoal || "none"}
          initial={{ opacity: 0, y: 4 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.3 }}
          style={{
            fontSize: 13,
            fontFamily: "'DM Sans', sans-serif",
            color: currentGoal ? "rgba(255,255,255,0.85)" : "rgba(255,255,255,0.2)",
            lineHeight: 1.5,
            fontWeight: 300,
          }}
        >
          {currentGoal || "No active objective"}
        </motion.p>
      </AnimatePresence>

      <Divider />

      {/* ── CURRENT TASK ──────────────────────────────────────────── */}
      <SectionLabel>Task</SectionLabel>
      <p
        style={{
          fontSize: 12,
          fontFamily: "'DM Mono', monospace",
          color: currentTask ? "rgba(125,211,252,0.8)" : "rgba(255,255,255,0.15)",
          lineHeight: 1.6,
          letterSpacing: "0.02em",
        }}
      >
        {currentTask || "—"}
      </p>

      {currentIntent && (
        <>
          <div className="mt-2" />
          <SectionLabel>Intent</SectionLabel>
          <p
            style={{
              fontSize: 11,
              fontFamily: "'DM Mono', monospace",
              color: "rgba(167,139,250,0.7)",
              lineHeight: 1.6,
            }}
          >
            {currentIntent}
          </p>
        </>
      )}

      <Divider />

      {/* ── RUNTIME STATUS ────────────────────────────────────────── */}
      <SectionLabel>Runtime Status</SectionLabel>
      <div className="flex items-center gap-2 mb-3">
        <StatusDot active={pipelineActive} />
        <span
          style={{
            fontSize: 12,
            fontFamily: "'DM Mono', monospace",
            color: pipelineActive
              ? "#34D399"
              : pipelineSuccess === false
              ? "#F87171"
              : "rgba(255,255,255,0.4)",
            letterSpacing: "0.08em",
          }}
        >
          {pipelineActive
            ? "ACTIVE"
            : pipelineSuccess === true
            ? "COMPLETED"
            : pipelineSuccess === false
            ? "FAILED"
            : "STANDBY"}
        </span>
      </div>

      <div className="flex items-center gap-2 mb-1">
        <span
          style={{
            fontSize: 10,
            fontFamily: "'DM Mono', monospace",
            color: "rgba(255,255,255,0.3)",
          }}
        >
          STAGE
        </span>
        <span
          style={{
            fontSize: 11,
            fontFamily: "'DM Mono', monospace",
            color: "rgba(255,255,255,0.6)",
            marginLeft: "auto",
            textTransform: "uppercase",
          }}
        >
          {currentStage}
        </span>
      </div>

      <Divider />

      {/* ── HEALTH ────────────────────────────────────────────────── */}
      <SectionLabel>System Health</SectionLabel>
      <div className="flex items-center gap-2 mb-2">
        <Activity size={12} color="rgba(255,255,255,0.3)" />
        <span
          style={{
            fontSize: 11,
            fontFamily: "'DM Mono', monospace",
            color: "rgba(255,255,255,0.5)",
            marginLeft: "auto",
          }}
        >
          {Math.round(health * 100)}%
        </span>
      </div>
      <HealthBar value={health} />

      <Divider />

      {/* ── WORKERS & QUEUE ───────────────────────────────────────── */}
      <SectionLabel>Workers</SectionLabel>
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-1.5">
          <Cpu size={11} color="rgba(255,255,255,0.3)" />
          <span
            style={{
              fontSize: 11,
              fontFamily: "'DM Mono', monospace",
              color: "rgba(255,255,255,0.4)",
            }}
          >
            Active
          </span>
        </div>
        <span
          style={{
            fontSize: 14,
            fontFamily: "'DM Mono', monospace",
            color: workerCount > 0 ? "#F59E0B" : "rgba(255,255,255,0.2)",
          }}
        >
          {workerCount}
        </span>
      </div>

      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5">
          <Layers size={11} color="rgba(255,255,255,0.3)" />
          <span
            style={{
              fontSize: 11,
              fontFamily: "'DM Mono', monospace",
              color: "rgba(255,255,255,0.4)",
            }}
          >
            Queue
          </span>
        </div>
        <span
          style={{
            fontSize: 14,
            fontFamily: "'DM Mono', monospace",
            color: queueDepth > 0 ? "#7DD3FC" : "rgba(255,255,255,0.2)",
          }}
        >
          {queueDepth}
        </span>
      </div>

      {/* ── ERRORS ────────────────────────────────────────────────── */}
      {errors.length > 0 && (
        <>
          <Divider />
          <SectionLabel>Errors</SectionLabel>
          <div className="flex flex-col gap-1">
            {errors.slice(0, 3).map((err, i) => (
              <p
                key={i}
                style={{
                  fontSize: 10,
                  fontFamily: "'DM Mono', monospace",
                  color: "#F87171",
                  lineHeight: 1.5,
                }}
              >
                {err.slice(0, 80)}
              </p>
            ))}
          </div>
        </>
      )}

      {/* ── WS STATUS (bottom) ───────────────────────────────────── */}
      <div className="mt-auto pt-6">
        <div className="flex items-center gap-2">
          <div
            className="rounded-full"
            style={{
              width: 5,
              height: 5,
              background:
                isConnected
                  ? "#34D399"
                  : wsStatus === "connecting"
                  ? "#F59E0B"
                  : "#F87171",
              boxShadow: isConnected ? "0 0 6px #34D39960" : "none",
            }}
          />
          <span
            style={{
              fontSize: 9,
              fontFamily: "'DM Mono', monospace",
              color: "rgba(255,255,255,0.2)",
              letterSpacing: "0.12em",
              textTransform: "uppercase",
            }}
          >
            WS {wsStatus}
          </span>
        </div>
      </div>
    </div>
  );
}
