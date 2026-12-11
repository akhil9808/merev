"use client";

// ─────────────────────────────────────────────────────────────────────────────
// COGNITION STREAM
// Bottom scrolling stream of semantic events — not raw logs
// ─────────────────────────────────────────────────────────────────────────────

import { useRef, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { useCognitionStore } from "@/lib/stores/cognitionStore";
import type { SemanticMessage } from "@/lib/types/events";

const TYPE_CONFIG = {
  info: { color: "rgba(125,211,252,0.7)", dot: "#7DD3FC" },
  success: { color: "rgba(52,211,153,0.8)", dot: "#34D399" },
  warning: { color: "rgba(245,158,11,0.8)", dot: "#F59E0B" },
  error: { color: "rgba(248,113,113,0.8)", dot: "#F87171" },
};

const STAGE_ACCENT: Record<string, string> = {
  intent: "#7DD3FC",
  reasoning: "#A78BFA",
  planning: "#34D399",
  execution: "#F59E0B",
  reflection: "#F472B6",
  memory: "#60A5FA",
  system: "rgba(255,255,255,0.3)",
};

function StreamEntry({ msg }: { msg: SemanticMessage }) {
  const cfg = TYPE_CONFIG[msg.type];
  const accent = STAGE_ACCENT[msg.stage] ?? "rgba(255,255,255,0.3)";
  const time = new Date(msg.timestamp * 1000).toLocaleTimeString("en-US", {
    hour12: false,
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });

  return (
    <motion.div
      layout
      initial={{ opacity: 0, x: -16 }}
      animate={{ opacity: 1, x: 0 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.25, ease: "easeOut" }}
      className="flex items-center gap-3 py-1.5 px-2 rounded"
      style={{ background: "rgba(255,255,255,0.02)" }}
    >
      {/* Stage accent bar */}
      <div
        className="shrink-0 rounded-full"
        style={{
          width: 2,
          height: 28,
          background: accent,
          opacity: 0.7,
        }}
      />

      {/* Dot */}
      <div
        className="shrink-0 rounded-full"
        style={{
          width: 5,
          height: 5,
          background: cfg.dot,
          boxShadow: `0 0 6px ${cfg.dot}`,
        }}
      />

      {/* Message text */}
      <span
        className="flex-1 truncate"
        style={{
          fontSize: 12,
          fontFamily: "'DM Sans', sans-serif",
          color: cfg.color,
          letterSpacing: "0.01em",
        }}
      >
        {msg.text}
      </span>

      {/* Stage tag */}
      <span
        className="shrink-0 uppercase"
        style={{
          fontSize: 9,
          fontFamily: "'DM Mono', monospace",
          color: `${accent}80`,
          letterSpacing: "0.1em",
        }}
      >
        {msg.stage}
      </span>

      {/* Timestamp */}
      <span
        className="shrink-0"
        style={{
          fontSize: 9,
          fontFamily: "'DM Mono', monospace",
          color: "rgba(255,255,255,0.2)",
        }}
      >
        {time}
      </span>
    </motion.div>
  );
}

export function CognitionStream() {
  const messages = useCognitionStore((s) => s.streamMessages);

  return (
    <div
      className="w-full"
      style={{
        background: "rgba(0,0,0,0.4)",
        borderTop: "1px solid rgba(255,255,255,0.06)",
        backdropFilter: "blur(8px)",
      }}
    >
      {/* Header */}
      <div
        className="flex items-center gap-2 px-4 py-2 border-b"
        style={{ borderColor: "rgba(255,255,255,0.04)" }}
      >
        <div
          className="rounded-full animate-pulse"
          style={{ width: 5, height: 5, background: "#34D399" }}
        />
        <span
          style={{
            fontSize: 10,
            fontFamily: "'DM Mono', monospace",
            color: "rgba(255,255,255,0.3)",
            letterSpacing: "0.15em",
          }}
        >
          COGNITION STREAM
        </span>
        <span
          className="ml-auto"
          style={{
            fontSize: 10,
            fontFamily: "'DM Mono', monospace",
            color: "rgba(255,255,255,0.2)",
          }}
        >
          {messages.length} events
        </span>
      </div>

      {/* Events */}
      <div className="flex flex-col gap-0.5 p-2 overflow-hidden max-h-40 overflow-y-auto">
        <AnimatePresence initial={false}>
          {messages.length === 0 ? (
            <div
              className="py-4 text-center"
              style={{
                fontSize: 11,
                fontFamily: "'DM Mono', monospace",
                color: "rgba(255,255,255,0.15)",
                letterSpacing: "0.1em",
              }}
            >
              awaiting cognition events…
            </div>
          ) : (
            messages.slice(0, 20).map((msg) => (
              <StreamEntry key={msg.id} msg={msg} />
            ))
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}
