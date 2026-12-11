"use client";

// ─────────────────────────────────────────────────────────────────────────────
// OBSERVATORY EVENT LOG
// Engineering-grade raw event stream with filtering
// ─────────────────────────────────────────────────────────────────────────────

import { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { useObservatoryStore, type RawObsEvent } from "@/lib/stores/observatoryStore";
import { Trash2 } from "lucide-react";

const EVENT_COLORS: Record<string, string> = {
  runtime_created: "#7DD3FC",
  runtime_started: "#34D399",
  runtime_completed: "#34D399",
  runtime_failed: "#F87171",
  cognitive_pipeline_started: "#A78BFA",
  cognitive_pipeline_completed: "#34D399",
  cognitive_pipeline_failed: "#F87171",
};

function EventRow({ ev }: { ev: RawObsEvent }) {
  const [expanded, setExpanded] = useState(false);
  const color = EVENT_COLORS[ev.event] ?? "rgba(255,255,255,0.4)";
  const time = new Date(ev.timestamp * 1000).toLocaleTimeString("en-US", {
    hour12: false,
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });

  return (
    <div>
      <div
        className="flex items-center gap-3 py-2 px-3 cursor-pointer rounded transition-colors"
        style={{ background: expanded ? "rgba(255,255,255,0.03)" : "transparent" }}
        onClick={() => setExpanded((v) => !v)}
      >
        <span
          style={{
            fontSize: 9,
            fontFamily: "'DM Mono', monospace",
            color: "rgba(255,255,255,0.2)",
            minWidth: 64,
          }}
        >
          {time}
        </span>

        <span
          style={{
            fontSize: 10,
            fontFamily: "'DM Mono', monospace",
            color,
            minWidth: 220,
          }}
        >
          {ev.event}
        </span>

        <span
          style={{
            fontSize: 9,
            fontFamily: "'DM Mono', monospace",
            color: "rgba(255,255,255,0.2)",
            marginLeft: "auto",
          }}
        >
          #{ev.sequence}
        </span>
      </div>

      <AnimatePresence>
        {expanded && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="overflow-hidden"
          >
            <pre
              className="mx-3 mb-2 p-3 rounded overflow-x-auto"
              style={{
                fontSize: 10,
                fontFamily: "'DM Mono', monospace",
                color: "rgba(255,255,255,0.5)",
                background: "rgba(0,0,0,0.4)",
                border: "1px solid rgba(255,255,255,0.06)",
                lineHeight: 1.7,
                maxHeight: 200,
                overflowY: "auto",
              }}
            >
              {JSON.stringify(ev.payload, null, 2)}
            </pre>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

export function ObsEventLog() {
  const rawEvents = useObservatoryStore((s) => s.rawEvents);
  const clearEvents = useObservatoryStore((s) => s.clearEvents);
  const wsStatus = useObservatoryStore((s) => s.wsStatus);
  const [filter, setFilter] = useState("");

  const filtered = filter
    ? rawEvents.filter((e) =>
        e.event.toLowerCase().includes(filter.toLowerCase())
      )
    : rawEvents;

  return (
    <div
      className="flex flex-col h-full"
      style={{
        background: "rgba(0,0,0,0.5)",
        border: "1px solid rgba(255,255,255,0.06)",
        borderRadius: 8,
        overflow: "hidden",
      }}
    >
      {/* Header */}
      <div
        className="flex items-center gap-3 px-3 py-2 border-b"
        style={{ borderColor: "rgba(255,255,255,0.06)" }}
      >
        <div
          className="rounded-full"
          style={{
            width: 6,
            height: 6,
            background:
              wsStatus === "connected"
                ? "#34D399"
                : wsStatus === "connecting"
                ? "#F59E0B"
                : "#F87171",
          }}
        />
        <span
          style={{
            fontSize: 10,
            fontFamily: "'DM Mono', monospace",
            color: "rgba(255,255,255,0.4)",
            letterSpacing: "0.12em",
          }}
        >
          LIVE EVENT STREAM
        </span>
        <span
          style={{
            fontSize: 9,
            fontFamily: "'DM Mono', monospace",
            color: "rgba(255,255,255,0.2)",
          }}
        >
          {filtered.length} / {rawEvents.length}
        </span>
        <button
          onClick={clearEvents}
          className="ml-auto opacity-30 hover:opacity-60 transition-opacity"
        >
          <Trash2 size={12} color="white" />
        </button>
      </div>

      {/* Filter */}
      <div className="px-3 py-2 border-b" style={{ borderColor: "rgba(255,255,255,0.04)" }}>
        <input
          type="text"
          placeholder="filter events…"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          className="w-full bg-transparent outline-none"
          style={{
            fontSize: 11,
            fontFamily: "'DM Mono', monospace",
            color: "rgba(255,255,255,0.5)",
            caretColor: "#7DD3FC",
          }}
        />
      </div>

      {/* Event list */}
      <div className="flex-1 overflow-y-auto">
        <div
          className="border-b divide-y"
          style={{
            borderColor: "rgba(255,255,255,0.04)",
          }}
        >
          {filtered.length === 0 ? (
            <div
              className="py-8 text-center"
              style={{
                fontSize: 11,
                fontFamily: "'DM Mono', monospace",
                color: "rgba(255,255,255,0.15)",
              }}
            >
              no events yet
            </div>
          ) : (
            filtered.map((ev) => (
              <div
                key={ev.id}
                style={{ borderColor: "rgba(255,255,255,0.04)" }}
              >
                <EventRow ev={ev} />
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
