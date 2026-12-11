"use client";

// ─────────────────────────────────────────────────────────────────────────────
// SYSTEM HUD
// Top-right cinematic status indicator for Nexora system
// ─────────────────────────────────────────────────────────────────────────────

import { motion } from "framer-motion";
import { useCognitionStore } from "@/lib/stores/cognitionStore";
import Link from "next/link";

export function SystemHUD() {
  const wsStatus = useCognitionStore((s) => s.wsStatus);
  const pipelineActive = useCognitionStore((s) => s.pipelineActive);
  const currentStage = useCognitionStore((s) => s.currentStage);

  const isConnected = wsStatus === "connected";

  return (
    <div
      className="flex items-center gap-3"
      style={{
        background: "rgba(0,0,0,0.6)",
        border: "1px solid rgba(255,255,255,0.07)",
        borderRadius: 8,
        padding: "6px 12px",
        backdropFilter: "blur(12px)",
      }}
    >
      {/* System name */}
      <span
        style={{
          fontSize: 11,
          fontFamily: "'DM Mono', monospace",
          color: "rgba(255,255,255,0.6)",
          letterSpacing: "0.15em",
        }}
      >
        MEREV
      </span>

      <div
        style={{ width: 1, height: 12, background: "rgba(255,255,255,0.1)" }}
      />

      {/* Pipeline status */}
      <div className="flex items-center gap-1.5">
        <motion.div
          className="rounded-full"
          style={{
            width: 6,
            height: 6,
            background: pipelineActive
              ? "#F59E0B"
              : isConnected
              ? "#34D399"
              : "#F87171",
          }}
          animate={
            pipelineActive ? { opacity: [1, 0.3, 1] } : { opacity: 1 }
          }
          transition={{ duration: 1, repeat: Infinity }}
        />
        <span
          style={{
            fontSize: 9,
            fontFamily: "'DM Mono', monospace",
            color: pipelineActive
              ? "#F59E0B"
              : isConnected
              ? "#34D399"
              : "rgba(255,255,255,0.3)",
            letterSpacing: "0.1em",
            textTransform: "uppercase",
          }}
        >
          {pipelineActive ? currentStage : isConnected ? "online" : wsStatus}
        </span>
      </div>

      <div
        style={{ width: 1, height: 12, background: "rgba(255,255,255,0.1)" }}
      />

      {/* Nav links */}
      <div className="flex items-center gap-3">
        <Link
          href="/core"
          style={{
            fontSize: 9,
            fontFamily: "'DM Mono', monospace",
            color: "rgba(255,255,255,0.35)",
            letterSpacing: "0.1em",
            textDecoration: "none",
            textTransform: "uppercase",
          }}
          className="hover:text-white transition-colors"
        >
          Core
        </Link>
        <Link
          href="/observatory"
          style={{
            fontSize: 9,
            fontFamily: "'DM Mono', monospace",
            color: "rgba(255,255,255,0.35)",
            letterSpacing: "0.1em",
            textDecoration: "none",
            textTransform: "uppercase",
          }}
          className="hover:text-white transition-colors"
        >
          Observatory
        </Link>
      </div>
    </div>
  );
}
