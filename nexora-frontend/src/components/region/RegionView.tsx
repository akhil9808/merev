"use client";

/**
 * RegionView — the HTML overlay that appears when the camera zooms into a
 * brain region (zoom level 1).
 *
 * Architecture note
 * ─────────────────
 * This overlay is intentionally decoupled from the 3-D canvas. It reads from
 * the same CognitiveZoom context as BrainScene and renders in regular DOM.
 * This keeps the Two.js surface clean (only geometry lives there) while rich
 * UI lives in React DOM — easy to extend without touching Three.js.
 *
 * Future layers
 * ─────────────
 *   Level 2 (Cluster) — render <ClusterView> inside the same overlay wrapper,
 *     conditioned on `level === 2`. Animate in over the RegionView.
 *   Level 3+ — keep nesting: each level's panel slides over the previous.
 *   Runtime/File inspection — add a side-drawer rendered at level 4–5 that
 *     receives `execNode` / `filePath` from zoom context and displays live data
 *     (process list, open file handles, call stack, etc.) from an API/WebSocket.
 */

import { useEffect, useState } from "react";
import {
  useCognitiveZoomState,
  useCognitiveZoomActions,
  type CognitiveRegion,
} from "@/store/useCognitiveZoom";

/* ─── Role colour map ─────────────────────────────────────────────────────── */

const ROLE_COLORS: Record<CognitiveRegion["role"], string> = {
  reasoning:    "#7c3aed",
  memory:       "#06b6d4",
  execution:    "#f59e0b",
  perception:   "#3b82f6",
  coordination: "#10b981",
};

/* ─── Tiny sub-components ─────────────────────────────────────────────────── */

function MetricCard({ label, value, unit, color }: { label: string; value: string; unit: string; color: string }) {
  return (
    <div
      style={{
        flex: "1 1 calc(50% - 6px)",
        minWidth: 80,
        padding: "10px 12px",
        borderRadius: 10,
        background: `${color}0d`,
        border: `0.5px solid ${color}33`,
        display: "flex",
        flexDirection: "column",
        gap: 4,
      }}
    >
      <span style={{ fontSize: "0.48rem", letterSpacing: "0.22em", color: `${color}99` }}>{label}</span>
      <span
        style={{
          fontFamily: "'Syne', sans-serif",
          fontSize: "1.0rem",
          fontWeight: 700,
          color,
          letterSpacing: "0.04em",
          lineHeight: 1,
          textShadow: `0 0 14px ${color}88`,
        }}
      >
        {value}
        {unit && <span style={{ fontSize: "0.52rem", color: "rgba(255,255,255,0.30)", marginLeft: 2 }}>{unit}</span>}
      </span>
    </div>
  );
}

function ActivityBar({ color }: { color: string }) {
  const bars = [0.4, 0.9, 0.6, 1.0, 0.5, 0.8, 0.3, 0.7, 0.95, 0.45, 0.62, 0.88];
  return (
    <div style={{ display: "flex", alignItems: "flex-end", gap: 2, height: 14 }}>
      {bars.map((h, i) => (
        <div key={i} style={{ width: 2.5, height: "100%", display: "flex", alignItems: "flex-end" }}>
          <div
            style={{
              width: "100%",
              height: `${h * 100}%`,
              background: color,
              borderRadius: 1,
              transformOrigin: "bottom",
              animation: `activity-bar ${0.7 + (i * 0.13) % 1.0}s ${i * 0.07}s ease-in-out infinite`,
            }}
          />
        </div>
      ))}
    </div>
  );
}

/* ─── Trace log — cycles through region traces with staggered fade ────────── */
function TraceLog({ traces, color }: { traces: string[]; color: string }) {
  const [visibleTraces, setVisibleTraces] = useState<{ text: string; key: number }[]>([]);
  const [counter, setCounter] = useState(0);

  useEffect(() => {
    // Seed with first 3
    setVisibleTraces(traces.slice(0, 3).map((text, i) => ({ text, key: i })));
    setCounter(traces.length);

    const interval = setInterval(() => {
      setVisibleTraces((prev) => {
        const next = [
          ...prev.slice(1),
          { text: traces[counter % traces.length], key: counter },
        ];
        setCounter((c) => c + 1);
        return next;
      });
    }, 2800);

    return () => clearInterval(interval);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      {visibleTraces.map((t, i) => (
        <div
          key={t.key}
          style={{
            display: "flex",
            alignItems: "flex-start",
            gap: 8,
            opacity: 0.3 + i * 0.35,
            animation: i === visibleTraces.length - 1 ? "trace-appear 380ms cubic-bezier(0.16,1,0.3,1) both" : undefined,
          }}
        >
          <div
            style={{
              flexShrink: 0,
              marginTop: 5,
              width: 4,
              height: 4,
              borderRadius: "50%",
              background: color,
              boxShadow: `0 0 6px ${color}`,
            }}
          />
          <span style={{ fontSize: "0.70rem", color: "rgba(255,255,255,0.55)", lineHeight: 1.6, letterSpacing: "0.01em" }}>
            {t.text}
          </span>
        </div>
      ))}
    </div>
  );
}

/* ─── Neural cluster dots — fake local cluster visualisation ─────────────── */
function ClusterDots({ region }: { region: CognitiveRegion }) {
  const color = ROLE_COLORS[region.role];
  const dots = Array.from({ length: 12 }, (_, i) => ({
    x: 20 + Math.random() * 200,
    y: 20 + Math.random() * 80,
    r: 2 + Math.random() * 5,
    delay: i * 0.12,
  }));

  return (
    <svg width="240" height="120" style={{ overflow: "visible" }}>
      {/* Connecting lines */}
      {dots.map((d, i) =>
        i > 0 ? (
          <line
            key={`l${i}`}
            x1={dots[i - 1].x} y1={dots[i - 1].y}
            x2={d.x} y2={d.y}
            stroke={color}
            strokeOpacity={0.15}
            strokeWidth={0.8}
            strokeDasharray="3 4"
          >
            <animateTransform attributeName="transform" type="translate" values="0,0; 2,1; 0,0" dur="4s" repeatCount="indefinite" />
          </line>
        ) : null
      )}
      {/* Dot nodes */}
      {dots.map((d, i) => (
        <g key={i}>
          <circle cx={d.x} cy={d.y} r={d.r + 4} fill={color} fillOpacity={0.06}>
            <animate attributeName="r" values={`${d.r + 4};${d.r + 9};${d.r + 4}`} dur={`${2 + d.delay}s`} repeatCount="indefinite" />
          </circle>
          <circle cx={d.x} cy={d.y} r={d.r} fill={color} fillOpacity={0.7}>
            <animate attributeName="opacity" values="0.7;1;0.7" dur={`${1.5 + d.delay}s`} repeatCount="indefinite" />
          </circle>
        </g>
      ))}
    </svg>
  );
}

/* ─── Main RegionView ────────────────────────────────────────────────────── */

export default function RegionView() {
  const { level, region, transitioning } = useCognitiveZoomState();
  const { zoomOut } = useCognitiveZoomActions();

  const visible = level === 1 && !!region;
  const color   = region ? ROLE_COLORS[region.role] : "#7c3aed";

  // Mounted flag to trigger entrance animations after initial render
  const [entered, setEntered] = useState(false);
  useEffect(() => {
    if (visible) {
      const t = setTimeout(() => setEntered(true), 80);
      return () => clearTimeout(t);
    } else {
      setEntered(false);
    }
  }, [visible]);

  return (
    <>
      {/* ── Left panel: region overview ── */}
      <div
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          bottom: 0,
          width: "clamp(260px, 22vw, 320px)",
          zIndex: 25,
          display: "flex",
          flexDirection: "column",
          padding: "7rem 1.5rem 2rem",
          pointerEvents: visible ? "auto" : "none",
          opacity: entered ? 1 : 0,
          transform: entered ? "translateX(0)" : "translateX(-24px)",
          transition: "opacity 700ms cubic-bezier(0.16,1,0.3,1), transform 700ms cubic-bezier(0.16,1,0.3,1)",
        }}
      >
        {region && (
          <>
            {/* Region ID badge */}
            <div style={{ marginBottom: "1.5rem" }}>
              <div
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 8,
                  padding: "4px 12px",
                  borderRadius: 20,
                  background: `${color}15`,
                  border: `0.5px solid ${color}40`,
                  marginBottom: 12,
                }}
              >
                <div style={{ width: 5, height: 5, borderRadius: "50%", background: color, boxShadow: `0 0 8px ${color}`, animation: "pulse-glow 2.2s ease-in-out infinite" }} />
                <span style={{ fontSize: "0.50rem", letterSpacing: "0.28em", color }}>
                  REGION · {region.role.toUpperCase()}
                </span>
              </div>

              <h2
                style={{
                  fontFamily: "'Syne', sans-serif",
                  fontSize: "0.95rem",
                  fontWeight: 800,
                  letterSpacing: "0.12em",
                  color: "rgba(255,255,255,0.92)",
                  lineHeight: 1.2,
                  marginBottom: 6,
                  textShadow: `0 0 20px ${color}44`,
                }}
              >
                {region.label}
              </h2>
              <p style={{ fontSize: "0.60rem", letterSpacing: "0.10em", color: "rgba(255,255,255,0.38)", lineHeight: 1.6 }}>
                {region.sub}
              </p>
            </div>

            {/* Metrics grid */}
            <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: "1.5rem" }}>
              {(region.metrics || []).map((m: any) => (
                <MetricCard key={m.label} {...m} color={color} />
              ))}
            </div>

            {/* Activity header */}
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 10 }}>
              <span style={{ fontSize: "0.50rem", letterSpacing: "0.22em", color: "rgba(255,255,255,0.28)" }}>
                LIVE ACTIVITY
              </span>
              <ActivityBar color={`${color}99`} />
            </div>

            {/* Local cluster visualisation */}
            <div
              style={{
                padding: "12px",
                borderRadius: 12,
                background: `${color}08`,
                border: `0.5px solid ${color}22`,
                marginBottom: "1.5rem",
                overflow: "hidden",
              }}
            >
              <span style={{ fontSize: "0.46rem", letterSpacing: "0.22em", color: `${color}88`, display: "block", marginBottom: 8 }}>
                NEURAL CLUSTER MAP
              </span>
              <ClusterDots region={region} />
            </div>

            {/* Back button */}
            <button
              onClick={zoomOut}
              style={{
                marginTop: "auto",
                display: "flex",
                alignItems: "center",
                gap: 8,
                padding: "10px 16px",
                borderRadius: 10,
                background: "rgba(255,255,255,0.04)",
                border: "0.5px solid rgba(255,255,255,0.10)",
                color: "rgba(255,255,255,0.55)",
                cursor: "pointer",
                fontSize: "0.56rem",
                letterSpacing: "0.20em",
                transition: "all 180ms ease",
              }}
              onMouseEnter={(e) => { const b = e.currentTarget; b.style.background="rgba(255,255,255,0.08)"; b.style.color="rgba(255,255,255,0.85)"; }}
              onMouseLeave={(e) => { const b = e.currentTarget; b.style.background="rgba(255,255,255,0.04)"; b.style.color="rgba(255,255,255,0.55)"; }}
            >
              <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                <polyline points="15 18 9 12 15 6" />
              </svg>
              GLOBAL COGNITION
            </button>
          </>
        )}
      </div>

      {/* ── Right panel: reasoning traces ── */}
      <div
        style={{
          position: "absolute",
          top: 0,
          right: 0,
          bottom: 0,
          width: "clamp(240px, 20vw, 300px)",
          zIndex: 25,
          display: "flex",
          flexDirection: "column",
          padding: "7rem 1.5rem 2rem",
          pointerEvents: "none",
          opacity: entered ? 1 : 0,
          transform: entered ? "translateX(0)" : "translateX(24px)",
          transition: "opacity 700ms cubic-bezier(0.16,1,0.3,1) 120ms, transform 700ms cubic-bezier(0.16,1,0.3,1) 120ms",
        }}
      >
        {region && (
          <>
            {/* Breadcrumb */}
            <div style={{ marginBottom: "1.5rem", display: "flex", alignItems: "center", gap: 8 }}>
              <span style={{ fontSize: "0.46rem", letterSpacing: "0.22em", color: "rgba(255,255,255,0.22)" }}>
                BRAIN
              </span>
              <span style={{ fontSize: "0.40rem", color: "rgba(255,255,255,0.15)" }}>›</span>
              <span style={{ fontSize: "0.46rem", letterSpacing: "0.22em", color }}>
                {region.label}
              </span>
            </div>

            {/* Trace log panel */}
            <div
              style={{
                flex: 1,
                padding: "14px",
                borderRadius: 12,
                background: `${color}06`,
                border: `0.5px solid ${color}20`,
                overflow: "hidden",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 12 }}>
                <span style={{ fontSize: "0.48rem", letterSpacing: "0.22em", color: `${color}99` }}>
                  REASONING TRACE
                </span>
                <div style={{ width: 5, height: 5, borderRadius: "50%", background: "#34d399", boxShadow: "0 0 6px rgba(52,211,153,0.8)", animation: "pulse-glow 2.2s ease-in-out infinite" }} />
              </div>
              <TraceLog traces={region.traces || []} color={color} />
            </div>

            {/* Execution activity */}
            <div
              style={{
                marginTop: 12,
                padding: "12px",
                borderRadius: 12,
                background: "rgba(255,255,255,0.02)",
                border: "0.5px solid rgba(255,255,255,0.06)",
              }}
            >
              <span style={{ fontSize: "0.46rem", letterSpacing: "0.22em", color: "rgba(255,255,255,0.25)", display: "block", marginBottom: 10 }}>
                EXECUTION NODES · {region.id.toUpperCase()}
              </span>
              {[
                { label: "INTENT",    pct: 88, color: "#7dd3fc" },
                { label: "REASONING", pct: 74, color: "#a78bfa" },
                { label: "PLANNING",  pct: 62, color: "#34d399" },
                { label: "REFLECT",   pct: 45, color: "#f472b6" },
              ].map(({ label, pct, color: c }) => (
                <div key={label} style={{ marginBottom: 8, display: "flex", alignItems: "center", gap: 8 }}>
                  <span style={{ fontSize: "0.44rem", letterSpacing: "0.16em", color: "rgba(255,255,255,0.28)", width: 56, flexShrink: 0 }}>{label}</span>
                  <div style={{ flex: 1, height: 2, background: "rgba(255,255,255,0.06)", borderRadius: 2, overflow: "hidden" }}>
                    <div
                      style={{
                        height: "100%",
                        width: `${pct}%`,
                        background: c,
                        borderRadius: 2,
                        boxShadow: `0 0 6px ${c}`,
                        transition: "width 1200ms cubic-bezier(0.16,1,0.3,1)",
                      }}
                    />
                  </div>
                  <span style={{ fontSize: "0.44rem", color: "rgba(255,255,255,0.25)", width: 24, textAlign: "right" }}>{pct}%</span>
                </div>
              ))}
            </div>
          </>
        )}
      </div>

      {/* ── Bottom centre: zoom hint (before transition) ── */}
      <div
        style={{
          position: "absolute",
          bottom: "5.5rem",
          left: "50%",
          transform: "translateX(-50%)",
          zIndex: 25,
          pointerEvents: "none",
          opacity: !visible && !transitioning ? 1 : 0,
          transition: "opacity 600ms ease",
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 8,
            padding: "6px 16px",
            borderRadius: 20,
            background: "rgba(124,58,237,0.07)",
            border: "0.5px solid rgba(124,58,237,0.18)",
          }}
        >
          <svg width="9" height="9" viewBox="0 0 24 24" fill="none" stroke="rgba(124,58,237,0.75)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <circle cx="11" cy="11" r="8" />
            <line x1="21" y1="21" x2="16.65" y2="16.65" />
            <line x1="11" y1="8" x2="11" y2="14" />
            <line x1="8" y1="11" x2="14" y2="11" />
          </svg>
          <span style={{ fontSize: "0.50rem", letterSpacing: "0.20em", color: "rgba(124,58,237,0.65)" }}>
            CLICK REGION TO EXPLORE
          </span>
        </div>
      </div>
    </>
  );
}
