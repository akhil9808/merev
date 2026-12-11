"use client";

// ─────────────────────────────────────────────────────────────────────────────
// NEXORA OBSERVATORY — Screen 2
// Engineering-grade observability: graphs, event logs, runtime tree, WS status.
// ─────────────────────────────────────────────────────────────────────────────

import { useState } from "react";
import { motion } from "framer-motion";
import { SystemHUD } from "@/components/hud/SystemHUD";
import { ObsEventLog } from "@/components/observatory/events/ObsEventLog";
import { ExecutionGraph } from "@/components/observatory/graph/ExecutionGraph";
import { WSStatusPanel } from "@/components/observatory/WSStatusPanel";
import { RuntimeTree } from "@/components/observatory/RuntimeTree";

type Tab = "graph" | "events" | "runtime";

const TABS: { id: Tab; label: string }[] = [
  { id: "graph", label: "Execution Graph" },
  { id: "events", label: "Event Stream" },
  { id: "runtime", label: "Runtime Tree" },
];

export default function ObservatoryPage() {
  const [activeTab, setActiveTab] = useState<Tab>("graph");

  return (
    <div
      style={{
        width: "100vw",
        height: "100vh",
        background: "var(--nexora-bg)",
        overflow: "hidden",
        display: "flex",
        flexDirection: "column",
      }}
    >
      {/* ── Top bar ───────────────────────────────────────────────────── */}
      <div
        className="flex items-center justify-between px-6 py-4 shrink-0"
        style={{ borderBottom: "1px solid rgba(255,255,255,0.04)" }}
      >
        <motion.div
          initial={{ opacity: 0, x: -12 }}
          animate={{ opacity: 1, x: 0 }}
          transition={{ duration: 0.5 }}
          className="flex items-center gap-3"
        >
          <span
            style={{
              fontSize: 18,
              fontFamily: "'DM Sans', sans-serif",
              fontWeight: 300,
              letterSpacing: "0.22em",
              color: "rgba(255,255,255,0.85)",
            }}
          >
            MEREV
          </span>
          <span
            style={{
              fontSize: 10,
              fontFamily: "'DM Mono', monospace",
              color: "rgba(255,255,255,0.2)",
              letterSpacing: "0.15em",
            }}
          >
            OBSERVATORY
          </span>
        </motion.div>

        <SystemHUD />
      </div>

      {/* ── WS status row ─────────────────────────────────────────────── */}
      <div
        className="px-4 pt-3 pb-2 shrink-0"
        style={{ borderBottom: "1px solid rgba(255,255,255,0.04)" }}
      >
        <WSStatusPanel />
      </div>

      {/* ── Tab bar ───────────────────────────────────────────────────── */}
      <div
        className="flex items-center gap-1 px-4 pt-2 shrink-0"
        style={{ borderBottom: "1px solid rgba(255,255,255,0.04)" }}
      >
        {TABS.map((tab) => {
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className="relative px-4 py-2 transition-colors"
              style={{
                background: "none",
                border: "none",
                cursor: "pointer",
                fontSize: 11,
                fontFamily: "'DM Mono', monospace",
                color: isActive
                  ? "rgba(255,255,255,0.85)"
                  : "rgba(255,255,255,0.25)",
                letterSpacing: "0.08em",
                textTransform: "uppercase",
              }}
            >
              {tab.label}
              {isActive && (
                <motion.div
                  layoutId="obs-tab-indicator"
                  className="absolute bottom-0 left-0 right-0"
                  style={{
                    height: 1,
                    background: "#7DD3FC",
                  }}
                  transition={{ type: "spring", stiffness: 380, damping: 30 }}
                />
              )}
            </button>
          );
        })}
      </div>

      {/* ── Tab content ───────────────────────────────────────────────── */}
      <div className="flex-1 min-h-0 p-4">
        {activeTab === "graph" && (
          <motion.div
            key="graph"
            className="w-full h-full"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.3 }}
          >
            <ExecutionGraph />
          </motion.div>
        )}

        {activeTab === "events" && (
          <motion.div
            key="events"
            className="w-full h-full"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.3 }}
          >
            <ObsEventLog />
          </motion.div>
        )}

        {activeTab === "runtime" && (
          <motion.div
            key="runtime"
            className="w-full h-full"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.3 }}
          >
            <RuntimeTree />
          </motion.div>
        )}
      </div>
    </div>
  );
}
