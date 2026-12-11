"use client";

// ─────────────────────────────────────────────────────────────────────────────
// COGNITIVE RING
// SVG-based animated ring representing all six cognitive stages.
// Active stage glows, arcs animate, idle state breathes.
// ─────────────────────────────────────────────────────────────────────────────

import { useEffect, useRef, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import type { CognitiveStage } from "@/lib/types/events";

interface StageConfig {
  id: CognitiveStage;
  label: string;
  shortLabel: string;
  color: string;
  glowColor: string;
  startAngle: number;
  endAngle: number;
}

const STAGES: StageConfig[] = [
  {
    id: "intent",
    label: "Intent",
    shortLabel: "INT",
    color: "#7DD3FC",
    glowColor: "rgba(125,211,252,0.6)",
    startAngle: -90,
    endAngle: -30,
  },
  {
    id: "reasoning",
    label: "Reasoning",
    shortLabel: "RSN",
    color: "#A78BFA",
    glowColor: "rgba(167,139,250,0.6)",
    startAngle: -30,
    endAngle: 30,
  },
  {
    id: "planning",
    label: "Planning",
    shortLabel: "PLN",
    color: "#34D399",
    glowColor: "rgba(52,211,153,0.6)",
    startAngle: 30,
    endAngle: 90,
  },
  {
    id: "execution",
    label: "Execution",
    shortLabel: "EXE",
    color: "#F59E0B",
    glowColor: "rgba(245,158,11,0.6)",
    startAngle: 90,
    endAngle: 150,
  },
  {
    id: "reflection",
    label: "Reflection",
    shortLabel: "RFL",
    color: "#F472B6",
    glowColor: "rgba(244,114,182,0.6)",
    startAngle: 150,
    endAngle: 210,
  },
  {
    id: "memory",
    label: "Memory",
    shortLabel: "MEM",
    color: "#60A5FA",
    glowColor: "rgba(96,165,250,0.6)",
    startAngle: 210,
    endAngle: 270,
  },
];

function polarToCartesian(
  cx: number,
  cy: number,
  r: number,
  angleDeg: number
) {
  const rad = ((angleDeg - 90) * Math.PI) / 180;
  return {
    x: cx + r * Math.cos(rad),
    y: cy + r * Math.sin(rad),
  };
}

function describeArc(
  cx: number,
  cy: number,
  r: number,
  startAngle: number,
  endAngle: number,
  gap = 6
) {
  const s = polarToCartesian(cx, cy, r, startAngle + gap);
  const e = polarToCartesian(cx, cy, r, endAngle - gap);
  const largeArc = endAngle - startAngle - gap * 2 > 180 ? 1 : 0;
  return `M ${s.x} ${s.y} A ${r} ${r} 0 ${largeArc} 1 ${e.x} ${e.y}`;
}

function labelPosition(
  cx: number,
  cy: number,
  r: number,
  startAngle: number,
  endAngle: number
) {
  const mid = (startAngle + endAngle) / 2;
  return polarToCartesian(cx, cy, r, mid);
}

interface CognitiveRingProps {
  activeStage: CognitiveStage;
  isActive: boolean;
  size?: number;
}

export function CognitiveRing({
  activeStage,
  isActive,
  size = 420,
}: CognitiveRingProps) {
  const cx = size / 2;
  const cy = size / 2;
  const outerR = size * 0.42;
  const innerR = size * 0.31;
  const labelR = size * 0.485;
  const tickR = size * 0.455;

  const [breathe, setBreathe] = useState(false);

  useEffect(() => {
    const t = setInterval(() => setBreathe((b) => !b), 2200);
    return () => clearInterval(t);
  }, []);

  const activeConfig = STAGES.find((s) => s.id === activeStage);

  return (
    <div
      className="relative select-none"
      style={{ width: size, height: size }}
    >
      {/* Ambient glow beneath active stage */}
      <AnimatePresence>
        {activeConfig && isActive && (
          <motion.div
            key={activeStage}
            className="absolute inset-0 rounded-full pointer-events-none"
            style={{
              background: `radial-gradient(circle at center, ${activeConfig.glowColor} 0%, transparent 65%)`,
            }}
            initial={{ opacity: 0, scale: 0.8 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0, scale: 0.8 }}
            transition={{ duration: 0.6, ease: "easeOut" }}
          />
        )}
      </AnimatePresence>

      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        className="overflow-visible"
      >
        <defs>
          {STAGES.map((stage) => (
            <filter key={`glow_${stage.id}`} id={`glow_${stage.id}`}>
              <feGaussianBlur stdDeviation="4" result="coloredBlur" />
              <feMerge>
                <feMergeNode in="coloredBlur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          ))}
          <filter id="glow_center">
            <feGaussianBlur stdDeviation="8" result="coloredBlur" />
            <feMerge>
              <feMergeNode in="coloredBlur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {/* Background track ring */}
        <circle
          cx={cx}
          cy={cy}
          r={(outerR + innerR) / 2}
          fill="none"
          stroke="rgba(255,255,255,0.04)"
          strokeWidth={outerR - innerR}
        />

        {/* Stage arcs */}
        {STAGES.map((stage) => {
          const isThisActive = stage.id === activeStage;
          const path = describeArc(
            cx,
            cy,
            (outerR + innerR) / 2,
            stage.startAngle,
            stage.endAngle
          );

          return (
            <motion.path
              key={stage.id}
              d={path}
              fill="none"
              stroke={isThisActive && isActive ? stage.color : `${stage.color}40`}
              strokeWidth={outerR - innerR}
              strokeLinecap="round"
              filter={isThisActive && isActive ? `url(#glow_${stage.id})` : undefined}
              animate={
                isThisActive && isActive
                  ? {
                      strokeOpacity: [0.8, 1, 0.8],
                      strokeWidth: [
                        outerR - innerR,
                        (outerR - innerR) * 1.12,
                        outerR - innerR,
                      ],
                    }
                  : { strokeOpacity: 0.25, strokeWidth: outerR - innerR }
              }
              transition={
                isThisActive && isActive
                  ? { duration: 2, repeat: Infinity, ease: "easeInOut" }
                  : { duration: 0.4 }
              }
            />
          );
        })}

        {/* Tick marks */}
        {STAGES.map((stage) => {
          const mid = (stage.startAngle + stage.endAngle) / 2;
          const outer = polarToCartesian(cx, cy, tickR, mid);
          const inner = polarToCartesian(cx, cy, tickR - size * 0.022, mid);
          return (
            <line
              key={`tick_${stage.id}`}
              x1={inner.x}
              y1={inner.y}
              x2={outer.x}
              y2={outer.y}
              stroke={stage.id === activeStage ? stage.color : "rgba(255,255,255,0.15)"}
              strokeWidth="1.5"
              strokeLinecap="round"
            />
          );
        })}

        {/* Stage labels */}
        {STAGES.map((stage) => {
          const pos = labelPosition(
            cx,
            cy,
            labelR,
            stage.startAngle,
            stage.endAngle
          );
          const isThisActive = stage.id === activeStage;
          return (
            <text
              key={`label_${stage.id}`}
              x={pos.x}
              y={pos.y}
              textAnchor="middle"
              dominantBaseline="central"
              fill={isThisActive && isActive ? stage.color : "rgba(255,255,255,0.3)"}
              fontSize={size * 0.028}
              fontFamily="'DM Mono', monospace"
              fontWeight={isThisActive ? "600" : "400"}
              letterSpacing="0.08em"
              style={{
                transition: "fill 0.4s ease",
                textTransform: "uppercase",
              }}
            >
              {stage.shortLabel}
            </text>
          );
        })}

        {/* Inner circle — center display */}
        <motion.circle
          cx={cx}
          cy={cy}
          r={innerR - size * 0.025}
          fill="rgba(0,0,0,0.6)"
          stroke={
            activeConfig && isActive
              ? `${activeConfig.color}30`
              : "rgba(255,255,255,0.06)"
          }
          strokeWidth="1"
          animate={
            isActive && breathe
              ? { r: innerR - size * 0.015 }
              : { r: innerR - size * 0.025 }
          }
          transition={{ duration: 1.8, ease: "easeInOut" }}
        />

        {/* Center label — active stage */}
        <AnimatePresence mode="wait">
          <motion.text
            key={activeStage}
            x={cx}
            y={cy - size * 0.04}
            textAnchor="middle"
            dominantBaseline="central"
            fill={activeConfig ? activeConfig.color : "rgba(255,255,255,0.6)"}
            fontSize={size * 0.055}
            fontFamily="'DM Sans', sans-serif"
            fontWeight="300"
            letterSpacing="0.1em"
            filter={isActive ? `url(#glow_center)` : undefined}
            initial={{ opacity: 0, y: cy - size * 0.02 }}
            animate={{ opacity: 1, y: cy - size * 0.04 }}
            exit={{ opacity: 0, y: cy - size * 0.06 }}
            transition={{ duration: 0.4, ease: "easeOut" }}
          >
            {activeStage.toUpperCase()}
          </motion.text>
        </AnimatePresence>

        {/* Center sub-label */}
        <text
          x={cx}
          y={cy + size * 0.04}
          textAnchor="middle"
          dominantBaseline="central"
          fill="rgba(255,255,255,0.25)"
          fontSize={size * 0.025}
          fontFamily="'DM Mono', monospace"
          letterSpacing="0.15em"
        >
          {isActive ? "COGNIZING" : "STANDBY"}
        </text>
      </svg>
    </div>
  );
}
