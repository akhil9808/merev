// ─────────────────────────────────────────────────────────────────────────────
// COGNITION STORE
// Zustand store for live cognitive state, pipeline events, and semantic stream
// ─────────────────────────────────────────────────────────────────────────────

import { create } from "zustand";
import { immer } from "zustand/middleware/immer";

import type {
  CognitiveStage,
  NexoraEvent,
  SemanticMessage,
  ActiveRuntime,
} from "../types/events";
import { normalizeEvent } from "../websocket/normalize";
import type { WSStatus } from "../websocket/client";

const MAX_STREAM_MESSAGES = 120;

interface CognitionStore {
  // ─── Connection ───────────────────────────────────────────────────────────
  wsStatus: WSStatus;
  setWsStatus: (s: WSStatus) => void;

  // ─── Active Pipeline ──────────────────────────────────────────────────────
  currentStage: CognitiveStage;
  currentGoal: string;
  currentIntent: string;
  currentTask: string;
  pipelineActive: boolean;
  pipelineSuccess: boolean | null;
  errors: string[];

  // ─── Runtime ──────────────────────────────────────────────────────────────
  activeRuntime: ActiveRuntime | null;
  setActiveRuntime: (r: ActiveRuntime | null) => void;

  // ─── Semantic Event Stream ────────────────────────────────────────────────
  streamMessages: SemanticMessage[];

  // ─── Ingest ───────────────────────────────────────────────────────────────
  ingestEvent: (raw: unknown) => void;
}

export const useCognitionStore = create<CognitionStore>()(
  immer((set) => ({
    wsStatus: "disconnected",

    setWsStatus: (s) =>
      set((state) => {
        state.wsStatus = s;
      }),

    currentStage: "initialized",
    currentGoal: "",
    currentIntent: "",
    currentTask: "",
    pipelineActive: false,
    pipelineSuccess: null,
    errors: [],

    activeRuntime: null,
    setActiveRuntime: (r) =>
      set((state) => {
        state.activeRuntime = r;
      }),

    streamMessages: [],

    ingestEvent: (raw) =>
      set((state) => {
        const ev = raw as NexoraEvent;

        // ── Derive cognitive state from events ────────────────────────────
        switch (ev.event) {
          case "runtime_started":
            state.pipelineActive = true;
            state.pipelineSuccess = null;
            state.errors = [];
            state.currentStage = "initialized";
            break;

          case "runtime_completed":
            state.pipelineActive = false;
            break;

          case "runtime_failed":
            state.pipelineActive = false;
            state.errors.push(ev.payload.error);
            break;

          case "cognitive_pipeline_started":
            state.pipelineActive = true;
            state.currentGoal = ev.payload.goal || ev.payload.user_input;
            state.currentTask = ev.payload.user_input;
            state.currentStage = "intent";
            state.errors = [];
            break;

          case "cognitive_pipeline_completed":
            state.currentStage = ev.payload.current_stage as CognitiveStage;
            state.currentGoal = ev.payload.goal || "";
            state.currentIntent = ev.payload.intent || "";
            state.pipelineActive = false;
            state.pipelineSuccess = ev.payload.success;
            if (ev.payload.errors?.length) {
              state.errors = ev.payload.errors;
            }
            break;

          case "cognitive_pipeline_failed":
            state.currentStage = ev.payload.stage as CognitiveStage;
            state.pipelineActive = false;
            state.pipelineSuccess = false;
            state.errors.push(ev.payload.error);
            break;
        }

        // ── Normalize to semantic message ─────────────────────────────────
        const msg = normalizeEvent(raw);
        if (msg) {
          state.streamMessages.unshift(msg);
          if (state.streamMessages.length > MAX_STREAM_MESSAGES) {
            state.streamMessages.length = MAX_STREAM_MESSAGES;
          }
        }
      }),
  }))
);
