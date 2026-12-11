"use client";

/**
 * useCognitiveZoom — Shared zoom state for Nexora's spatial navigation.
 *
 * ZOOM HIERARCHY (current: levels 0 and 1 implemented)
 *   0  Brain       — full global view
 *   1  Region      — zoomed into a lobe
 *   2  Cluster     — neural cluster inside a region         (future)
 *   3  Exec graph  — execution DAG for a cluster            (future)
 *   4  Runtime     — live node inspection                   (future)
 *   5  File layer  — file/process inspection at a node      (future)
 *
 * STATE SHAPE
 *   level        — current zoom depth
 *   region       — active CognitiveRegion (null at level 0)
 *   transitioning— true while camera is animating
 *
 * EXTENDING
 *   - For level 2 (Cluster), add `cluster` field and a `zoomToCluster` action.
 *   - Each deeper level just adds a field + action here; consumers subscribe via
 *     useCognitiveZoom() hook and react to `level`.
 *   - Runtime inspection (level 4–5) can populate `runtimeNode` and `filePath`
 *     fields that a sidebar/overlay can read without touching Three.js at all.
 */

import {
  createContext,
  useContext,
  useState,
  useCallback,
  useMemo,
  type ReactNode,
} from "react";

/* ─── Region definitions ──────────────────────────────────────────────────── */

export interface CognitiveRegion {
  /** Unique machine key */
  id: string;
  /** Display name */
  label: string;
  /** Functional sub-label */
  sub: string;
  /** 3-D position of the lobe centre in brain-space (matches NeuralBrain lobes) */
  position: [number, number, number];
  /**
   * Camera target: where the camera should look *at* when zoomed in.
   * Usually near (or at) the lobe position.
   */
  lookAt: [number, number, number];
  /**
   * Camera position when zoomed into this region.
   * Chosen so the lobe fills ~60% of the viewport.
   */
  cameraPos: [number, number, number];
  /** Accent colour for this region's HUD / glow */
  color: string;
  targetPos?: [number, number, number];
  sublabel?: string;
  activity?: any[];
  /** Semantic role in the cognitive system */
  role: "reasoning" | "memory" | "execution" | "perception" | "coordination";
  /** Live metrics shown in the regional HUD */
  metrics?: { label: string; value: string; unit: string }[];
  /** Active traces shown in the regional trace log */
  traces?: string[];
}

export const COGNITIVE_REGIONS: CognitiveRegion[] = [
  {
    id: "prefrontal",
    label: "PREFRONTAL CORTEX",
    sub: "Executive Function · Planning",
    position: [-1.45, 0.62, 1.45],
    lookAt:   [-1.1,  0.5,  1.1],
    cameraPos: [-3.4,  1.6,  6.4],
    color: "#7c3aed",
    role: "reasoning",
    metrics: [
      { label: "EXEC LOAD",    value: "84",   unit: "%" },
      { label: "PLAN DEPTH",   value: "7",    unit: "lvl" },
      { label: "INHIBITION",   value: "91",   unit: "%" },
      { label: "WM CHUNKS",    value: "6/7",  unit: "" },
    ],
    traces: [
      "Resolving intent vector from semantic embedding…",
      "Planning sub-goal tree (depth 4) · branching factor 2.8",
      "Inhibitory control applied — suppressing 3 irrelevant paths",
      "Working memory loaded: context tokens 0–1024",
      "Forward simulation: evaluating outcome probability 0.91",
    ],
  },
  {
    id: "temporal",
    label: "TEMPORAL LOBE",
    sub: "Language · Memory Retrieval",
    position: [2.14, -0.30, 0.28],
    lookAt:   [1.8,  -0.2,  0.2],
    cameraPos: [6.0,   0.7,  3.6],
    color: "#06b6d4",
    role: "memory",
    metrics: [
      { label: "RETRIEVAL",  value: "340", unit: "Hz" },
      { label: "EPISODES",   value: "14",  unit: "k" },
      { label: "LANG MATCH", value: "98",  unit: "%" },
      { label: "CACHE HIT",  value: "76",  unit: "%" },
    ],
    traces: [
      "Episodic retrieval: context window t-4 through t-0",
      "Phonological loop engaged — lexical frequency 0.88",
      "Long-term store query: semantic similarity >0.74",
      "Hippocampal index: 1 match consolidated in 80ms",
      "Language model alignment: syntactic parse complete",
    ],
  },
  {
    id: "parietal",
    label: "PARIETAL LOBE",
    sub: "Sensory Integration · Salience",
    position: [-1.14, 1.45, -0.55],
    lookAt:   [-0.9,  1.2, -0.5],
    cameraPos: [-3.2,  3.2,  1.8],
    color: "#3b82f6",
    role: "perception",
    metrics: [
      { label: "SALIENCE",  value: "73",  unit: "%" },
      { label: "ATTENTION", value: "2.4", unit: "ms" },
      { label: "SPATIAL",   value: "88",  unit: "%" },
      { label: "TOKENS",    value: "1.2", unit: "k" },
    ],
    traces: [
      "Attention spotlight: focal region 0.34 of context",
      "Multi-modal binding: audio + semantic fused at 12ms",
      "Salience map updated — priority queue reordered",
      "Spatial working memory: grid 6×6 active",
      "Cross-modal suppression: 4 distractors gated",
    ],
  },
  {
    id: "occipital",
    label: "OCCIPITAL LOBE",
    sub: "Pattern Recognition · Encoding",
    position: [0.0, 0.30, -2.28],
    lookAt:   [0.0, 0.2,  -1.8],
    cameraPos: [0.8, 1.5, -7.0],
    color: "#10b981",
    role: "perception",
    metrics: [
      { label: "PATTERNS",  value: "2.8", unit: "k" },
      { label: "ENCODE",    value: "98",  unit: "%" },
      { label: "COMPRESS",  value: "12",  unit: "×" },
      { label: "LATENCY",   value: "6",   unit: "ms" },
    ],
    traces: [
      "Feature extraction: 2,847 edge detectors active",
      "Hierarchical encoding: 5 abstraction levels complete",
      "Compression ratio 12× — lossy semantic preserving",
      "Pattern match: 94.3% confidence on input token",
      "Back-propagating prediction error 0.042 to V1",
    ],
  },
  {
    id: "cerebellum",
    label: "CEREBELLUM",
    sub: "Motor Control · Procedural Memory",
    position: [0.0, -1.65, -1.25],
    lookAt:   [0.0, -1.4,  -1.0],
    cameraPos: [0.6, -3.8,   1.6],
    color: "#f59e0b",
    role: "coordination",
    metrics: [
      { label: "SYNC",     value: "99",  unit: "%" },
      { label: "TIMING",   value: "1.1", unit: "ms" },
      { label: "PROC MEM", value: "847", unit: "" },
      { label: "LOOPS",    value: "14",  unit: "" },
    ],
    traces: [
      "Predictive error correction: delta 0.003 applied",
      "Timing circuit: 1.1ms resolution achieved",
      "Procedural sequence loaded: 847 cached routines",
      "Internal model updated — forward model Δ=0.0008",
      "Motor loop 14 synchronized at 40Hz carrier",
    ],
  },
];

/* ─── Zoom state ──────────────────────────────────────────────────────────── */

export type ZoomLevel = 0 | 1 | 2 | 3 | 4 | 5;

export interface CognitiveZoomState {
  level: ZoomLevel;
  region: CognitiveRegion | null;
  transitioning: boolean;
  /* Future fields (add here as levels are implemented):
   * cluster: NeuralCluster | null;    // level 2
   * execNode: ExecNode | null;        // level 3–4
   * filePath: string | null;          // level 5
   */
}

export interface CognitiveZoomActions {
  zoomToRegion:  (region: CognitiveRegion) => void;
  zoomOut:       () => void;
  setTransitioning: (v: boolean) => void;
}

/* ─── Context ────────────────────────────────────────────────────────────── */

const ZoomStateCtx   = createContext<CognitiveZoomState   | null>(null);
const ZoomActionsCtx = createContext<CognitiveZoomActions | null>(null);

export function CognitiveZoomProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<CognitiveZoomState>({
    level: 0,
    region: null,
    transitioning: false,
  });

  const zoomToRegion = useCallback((region: CognitiveRegion) => {
    setState((s) => ({ ...s, transitioning: true, region, level: 1 }));
  }, []);

  const zoomOut = useCallback(() => {
    setState((s) => ({ ...s, transitioning: true, region: null, level: 0 }));
  }, []);

  const setTransitioning = useCallback((v: boolean) => {
    setState((s) => ({ ...s, transitioning: v }));
  }, []);

  const actions = useMemo(
    () => ({ zoomToRegion, zoomOut, setTransitioning }),
    [zoomToRegion, zoomOut, setTransitioning],
  );

  return (
    <ZoomStateCtx.Provider value={state}>
      <ZoomActionsCtx.Provider value={actions}>
        {children}
      </ZoomActionsCtx.Provider>
    </ZoomStateCtx.Provider>
  );
}

export function useCognitiveZoomState() {
  const ctx = useContext(ZoomStateCtx);
  if (!ctx) throw new Error("useCognitiveZoomState must be inside CognitiveZoomProvider");
  return ctx;
}

export function useCognitiveZoomActions() {
  const ctx = useContext(ZoomActionsCtx);
  if (!ctx) throw new Error("useCognitiveZoomActions must be inside CognitiveZoomProvider");
  return ctx;
}
