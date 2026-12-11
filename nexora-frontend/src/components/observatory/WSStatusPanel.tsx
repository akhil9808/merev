"use client";

// ─────────────────────────────────────────────────────────────────────────────
// WS STATUS PANEL
// Shows both WebSocket connection states side by side
// ─────────────────────────────────────────────────────────────────────────────

import { motion } from "framer-motion";
import { useCognitionStore } from "@/lib/stores/cognitionStore";
import { useObservatoryStore } from "@/lib/stores/observatoryStore";
import type { WSStatus } from "@/lib/websocket/client";

const CORE_WS_URL =
  process.env.NEXT_PUBLIC_CORE_WS_URL ?? "ws://127.0.0.1:8000/ws/core";
const OBS_WS_URL =
  process.env.NEXT_PUBLIC_OBS_WS_URL ?? "ws://127.0.0.1:8000/ws/observatory";

function statusColor(s: WSStatus) {
  switch (s) {
    case "connected": return "#34D399";
    case "connecting": return "#F59E0B";
    case "error": return "#F87171";
    default: return "rgba(255,255,255,0.2)";
  }
}

function WSCard({
  label,
  url,
  status,
}: {
  label: string;
  url: string;
  status: WSStatus;
}) {
  const color = statusColor(status);

  return (
    <div
      className="flex-1 p-3 rounded"
      style={{
        background: "rgba(0,0,0,0.4)",
        border: `1px solid ${status === "connected" ? `${color}30` : "rgba(255,255,255,0.06)"}`,
      }}
    >
      <div className="flex items-center gap-2 mb-2">
        <motion.div
          className="rounded-full"
          style={{ width: 7, height: 7, background: color }}
          animate={status === "connected" ? { opacity: [1, 0.4, 1] } : {}}
          transition={{ duration: 1.5, repeat: Infinity }}
        />
        <span
          style={{
            fontSize: 9,
            fontFamily: "'DM Mono', monospace",
            color: "rgba(255,255,255,0.4)",
            letterSpacing: "0.12em",
          }}
        >
          {label}
        </span>
      </div>

      <div
        style={{
          fontSize: 10,
          fontFamily: "'DM Mono', monospace",
          color,
          marginBottom: 6,
          letterSpacing: "0.06em",
          textTransform: "uppercase",
        }}
      >
        {status}
      </div>

      <div
        style={{
          fontSize: 9,
          fontFamily: "'DM Mono', monospace",
          color: "rgba(255,255,255,0.15)",
          wordBreak: "break-all",
        }}
      >
        {url}
      </div>
    </div>
  );
}

export function WSStatusPanel() {
  const coreStatus = useCognitionStore((s) => s.wsStatus);
  const obsStatus = useObservatoryStore((s) => s.wsStatus);

  return (
    <div
      className="p-3 rounded"
      style={{
        background: "rgba(0,0,0,0.5)",
        border: "1px solid rgba(255,255,255,0.06)",
      }}
    >
      <div
        className="mb-3"
        style={{
          fontSize: 10,
          fontFamily: "'DM Mono', monospace",
          color: "rgba(255,255,255,0.3)",
          letterSpacing: "0.12em",
        }}
      >
        WEBSOCKET STATUS
      </div>
      <div className="flex gap-2">
        <WSCard label="CORE" url={CORE_WS_URL} status={coreStatus} />
        <WSCard label="OBSERVATORY" url={OBS_WS_URL} status={obsStatus} />
      </div>
    </div>
  );
}
