"use client";

// ─────────────────────────────────────────────────────────────────────────────
// WORKER NODES
// Animated worker orbs that orbit the ring during execution stage
// ─────────────────────────────────────────────────────────────────────────────

import { motion, AnimatePresence } from "framer-motion";

interface Worker {
  id: string;
  name: string;
  status: "active" | "completed" | "pending";
}

interface WorkerNodesProps {
  workers: Worker[];
  isVisible: boolean;
}

const STATUS_COLOR: Record<string, string> = {
  active: "#F59E0B",
  completed: "#34D399",
  pending: "rgba(255,255,255,0.3)",
};

export function WorkerNodes({ workers, isVisible }: WorkerNodesProps) {
  if (!workers.length) return null;

  return (
    <AnimatePresence>
      {isVisible && (
        <div className="absolute inset-0 pointer-events-none">
          {workers.slice(0, 6).map((worker, i) => {
            const total = Math.min(workers.length, 6);
            const angle = (i / total) * 360 - 90;
            const rad = (angle * Math.PI) / 180;
            // Position just outside the ring
            const r = 52; // % from center
            const x = 50 + r * Math.cos(rad);
            const y = 50 + r * Math.sin(rad);

            return (
              <motion.div
                key={worker.id}
                className="absolute"
                style={{
                  left: `${x}%`,
                  top: `${y}%`,
                  transform: "translate(-50%, -50%)",
                }}
                initial={{ opacity: 0, scale: 0 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0 }}
                transition={{ delay: i * 0.08, duration: 0.3, ease: "backOut" }}
              >
                {/* Pulse ring */}
                {worker.status === "active" && (
                  <motion.div
                    className="absolute inset-0 rounded-full"
                    style={{
                      background: STATUS_COLOR[worker.status],
                      borderRadius: "50%",
                    }}
                    animate={{ scale: [1, 2.2], opacity: [0.5, 0] }}
                    transition={{ duration: 1.5, repeat: Infinity, ease: "easeOut" }}
                  />
                )}

                {/* Node */}
                <div
                  className="relative flex items-center justify-center rounded-full"
                  style={{
                    width: 36,
                    height: 36,
                    background: "rgba(0,0,0,0.8)",
                    border: `1.5px solid ${STATUS_COLOR[worker.status]}`,
                    boxShadow: worker.status === "active"
                      ? `0 0 12px ${STATUS_COLOR[worker.status]}60`
                      : "none",
                  }}
                >
                  <span
                    className="text-center leading-none"
                    style={{
                      fontSize: 9,
                      fontFamily: "'DM Mono', monospace",
                      color: STATUS_COLOR[worker.status],
                      letterSpacing: "0.05em",
                      maxWidth: 28,
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                      whiteSpace: "nowrap",
                    }}
                  >
                    {worker.name.slice(0, 3).toUpperCase()}
                  </span>
                </div>

                {/* Label tooltip */}
                <div
                  className="absolute top-full mt-1 left-1/2 -translate-x-1/2 whitespace-nowrap"
                  style={{
                    fontSize: 9,
                    fontFamily: "'DM Mono', monospace",
                    color: "rgba(255,255,255,0.4)",
                    letterSpacing: "0.05em",
                  }}
                >
                  {worker.name}
                </div>
              </motion.div>
            );
          })}
        </div>
      )}
    </AnimatePresence>
  );
}
