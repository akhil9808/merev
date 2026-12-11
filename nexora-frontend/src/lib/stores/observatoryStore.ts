// ─────────────────────────────────────────────────────────────────────────────
// OBSERVATORY STORE
// Zustand store for engineering observability data
// ─────────────────────────────────────────────────────────────────────────────

import { create } from "zustand";
import { immer } from "zustand/middleware/immer";

import type { NexoraEvent, ExecutionGraph, GraphNode, GraphEdge } from "../types/events";
import type { WSStatus } from "../websocket/client";

const MAX_RAW_EVENTS = 200;

export interface RawObsEvent {
  id: string;
  event: string;
  payload: unknown;
  timestamp: number;
  sequence: number;
}

interface ObservatoryStore {
  // ─── Connection ───────────────────────────────────────────────────────────
  wsStatus: WSStatus;
  setWsStatus: (s: WSStatus) => void;

  // ─── Raw Event Log ────────────────────────────────────────────────────────
  rawEvents: RawObsEvent[];
  clearEvents: () => void;

  // ─── Execution Graph ──────────────────────────────────────────────────────
  executionGraph: ExecutionGraph;
  setExecutionGraph: (g: ExecutionGraph) => void;

  // ─── Worker Lifecycle ─────────────────────────────────────────────────────
  workerEvents: RawObsEvent[];

  // ─── Ingest ───────────────────────────────────────────────────────────────
  ingestEvent: (raw: unknown) => void;
}

let _seq = 0;

export const useObservatoryStore = create<ObservatoryStore>()(
  immer((set) => ({
    wsStatus: "disconnected",

    setWsStatus: (s) =>
      set((state) => {
        state.wsStatus = s;
      }),

    rawEvents: [],
    clearEvents: () =>
      set((state) => {
        state.rawEvents = [];
        state.workerEvents = [];
      }),

    executionGraph: { nodes: [], edges: [] },
    setExecutionGraph: (g) =>
      set((state) => {
        state.executionGraph = g;
      }),

    workerEvents: [],

    ingestEvent: (raw) =>
      set((state) => {
        const ev = raw as NexoraEvent & { payload: Record<string, unknown> };

        const entry: RawObsEvent = {
          id: `obs_${Date.now()}_${_seq++}`,
          event: ev.event,
          payload: ev.payload,
          timestamp: ev.timestamp ?? Date.now() / 1000,
          sequence: ev.sequence ?? _seq,
        };

        // Add to raw events log
        state.rawEvents.unshift(entry);
        if (state.rawEvents.length > MAX_RAW_EVENTS) {
          state.rawEvents.length = MAX_RAW_EVENTS;
        }

        // Build graph nodes from pipeline events
        if (ev.event === "cognitive_pipeline_started") {
          const nodes: GraphNode[] = COGNITIVE_STAGES.map((stage, i) => ({
            id: `stage_${stage}`,
            type: "stage",
            label: capitalize(stage),
            status: i === 0 ? "active" : "pending",
          }));

          const edges: GraphEdge[] = COGNITIVE_STAGES.slice(1).map(
            (stage, i) => ({
              id: `edge_${i}`,
              source: `stage_${COGNITIVE_STAGES[i]}`,
              target: `stage_${stage}`,
            })
          );

          state.executionGraph = { nodes, edges };
        }

        if (ev.event === "cognitive_pipeline_completed") {
          const completedStage = (ev.payload as { current_stage?: string })
            .current_stage;
          state.executionGraph.nodes = state.executionGraph.nodes.map(
            (n) => ({
              ...n,
              status:
                n.id === `stage_${completedStage}`
                  ? "completed"
                  : n.status === "pending"
                  ? "pending"
                  : "completed",
            })
          );
        }
      }),
  }))
);

const COGNITIVE_STAGES = [
  "intent",
  "reasoning",
  "planning",
  "execution",
  "reflection",
  "memory",
] as const;

function capitalize(s: string) {
  return s.charAt(0).toUpperCase() + s.slice(1);
}
