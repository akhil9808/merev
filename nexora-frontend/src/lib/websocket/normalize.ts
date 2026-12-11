// ─────────────────────────────────────────────────────────────────────────────
// EVENT NORMALIZATION
// Transforms raw backend events into semantic, human-readable messages
// ─────────────────────────────────────────────────────────────────────────────

import type {
  NexoraEvent,
  SemanticMessage,
  CognitiveStage,
} from "../types/events";

let _idCounter = 0;
const uid = () => `msg_${Date.now()}_${_idCounter++}`;

// Maps a cognitive stage to a readable present-tense phrase
const STAGE_LABELS: Record<CognitiveStage, string> = {
  initialized: "Initializing cognitive pipeline",
  intent: "Resolving intent",
  reasoning: "Reasoning about the problem",
  planning: "Planning execution strategy",
  execution: "Executing cognitive plan",
  reflection: "Reflecting on outcomes",
  memory: "Updating memory systems",
  completed: "Pipeline completed",
  failed: "Pipeline encountered failure",
};

export function normalizeEvent(raw: unknown): SemanticMessage | null {
  if (!raw || typeof raw !== "object") return null;

  const ev = raw as NexoraEvent;

  switch (ev.event) {
    case "runtime_created":
      return {
        id: uid(),
        text: `Runtime ${shortId(ev.payload.runtime_id)} initialized`,
        stage: "system",
        timestamp: ev.timestamp,
        type: "info",
      };

    case "runtime_started":
      return {
        id: uid(),
        text: `Runtime ${shortId(ev.payload.runtime_id)} started`,
        stage: "system",
        timestamp: ev.timestamp,
        type: "info",
      };

    case "runtime_completed":
      return {
        id: uid(),
        text: `Runtime completed in ${formatMs(ev.payload.duration_ms)}`,
        stage: "system",
        timestamp: ev.timestamp,
        type: "success",
      };

    case "runtime_failed":
      return {
        id: uid(),
        text: `Runtime failed — ${truncate(ev.payload.error, 80)}`,
        stage: "system",
        timestamp: ev.timestamp,
        type: "error",
      };

    case "cognitive_pipeline_started": {
      const goal = truncate(ev.payload.goal || ev.payload.user_input, 60);
      return {
        id: uid(),
        text: `Cognitive pipeline started — ${goal}`,
        stage: "intent",
        timestamp: ev.timestamp,
        type: "info",
      };
    }

    case "cognitive_pipeline_completed": {
      const p = ev.payload;
      const stage = p.current_stage as CognitiveStage;
      if (!p.success) {
        return {
          id: uid(),
          text: `Pipeline completed with errors at ${STAGE_LABELS[stage] ?? stage}`,
          stage,
          timestamp: ev.timestamp,
          type: "warning",
        };
      }
      return {
        id: uid(),
        text: `${STAGE_LABELS[stage] ?? "Pipeline"} — completed successfully`,
        stage,
        timestamp: ev.timestamp,
        type: "success",
      };
    }

    case "cognitive_pipeline_failed":
      return {
        id: uid(),
        text: `Pipeline failed at ${STAGE_LABELS[ev.payload.stage] ?? ev.payload.stage} — ${truncate(ev.payload.error, 60)}`,
        stage: ev.payload.stage,
        timestamp: ev.timestamp,
        type: "error",
      };

    default:
      return null;
  }
}

// ─── Helpers ──────────────────────────────────────────────────────────────────

function shortId(id: string) {
  return id?.slice(-8) ?? "unknown";
}

function truncate(str: string, max: number) {
  if (!str) return "";
  return str.length > max ? str.slice(0, max) + "…" : str;
}

function formatMs(ms: number | undefined) {
  if (!ms) return "—";
  if (ms < 1000) return `${Math.round(ms)}ms`;
  return `${(ms / 1000).toFixed(2)}s`;
}
