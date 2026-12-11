// ─────────────────────────────────────────────────────────────────────────────
// NEXORA EVENT TYPES
// Typed contracts for all WebSocket events from backend
// ─────────────────────────────────────────────────────────────────────────────

export type CognitiveStage =
  | "initialized"
  | "intent"
  | "reasoning"
  | "planning"
  | "execution"
  | "reflection"
  | "memory"
  | "completed"
  | "failed";

export type RuntimeStatus =
  | "idle"
  | "active"
  | "completed"
  | "failed"
  | "paused";

// ─── Base Event Envelope ──────────────────────────────────────────────────────

export interface BaseEvent {
  event: string;
  timestamp: number;
  sequence: number;
}

// ─── Runtime Events ───────────────────────────────────────────────────────────

export interface RuntimeCreatedPayload {
  runtime_id: string;
  created_at: number;
}

export interface RuntimeStartedPayload {
  runtime_id: string;
  started_at: number;
}

export interface RuntimeCompletedPayload {
  runtime_id: string;
  completed_at: number;
  duration_ms: number;
}

export interface RuntimeFailedPayload {
  runtime_id: string;
  error: string;
  failed_at: number;
}

// ─── Cognitive Pipeline Events ────────────────────────────────────────────────

export interface CognitivePipelineStartedPayload {
  pipeline_id: string;
  runtime_id: string;
  user_input: string;
  goal: string;
  started_at: number;
}

export interface CognitivePipelineCompletedPayload {
  pipeline_id: string;
  runtime_id: string;
  success: boolean;
  current_stage: CognitiveStage;
  user_input: string;
  goal: string;
  intent: string;
  reasoning_output: Record<string, unknown>;
  execution_plan: Array<Record<string, unknown>>;
  execution_results: Array<Record<string, unknown>>;
  reflection_output: Record<string, unknown>;
  memory_updates: Array<Record<string, unknown>>;
  errors: string[];
  created_at: number;
  updated_at: number;
  duration_ms?: number;
}

export interface CognitivePipelineFailedPayload {
  pipeline_id: string;
  runtime_id: string;
  error: string;
  stage: CognitiveStage;
  failed_at: number;
}

// ─── Discriminated Union of All Events ───────────────────────────────────────

export type NexoraEvent =
  | (BaseEvent & { event: "runtime_created"; payload: RuntimeCreatedPayload })
  | (BaseEvent & { event: "runtime_started"; payload: RuntimeStartedPayload })
  | (BaseEvent & { event: "runtime_completed"; payload: RuntimeCompletedPayload })
  | (BaseEvent & { event: "runtime_failed"; payload: RuntimeFailedPayload })
  | (BaseEvent & { event: "cognitive_pipeline_started"; payload: CognitivePipelineStartedPayload })
  | (BaseEvent & { event: "cognitive_pipeline_completed"; payload: CognitivePipelineCompletedPayload })
  | (BaseEvent & { event: "cognitive_pipeline_failed"; payload: CognitivePipelineFailedPayload });

// ─── Semantic Stream Message (derived, human-readable) ───────────────────────

export interface SemanticMessage {
  id: string;
  text: string;
  stage: CognitiveStage | "system";
  timestamp: number;
  type: "info" | "success" | "warning" | "error";
}

// ─── Cognition State (from REST API) ─────────────────────────────────────────

export interface CognitionState {
  user_input: string;
  goal: string;
  intent: string;
  reasoning_output: Record<string, unknown>;
  execution_plan: Array<Record<string, unknown>>;
  execution_results: Array<Record<string, unknown>>;
  reflection_output: Record<string, unknown>;
  memory_updates: Array<Record<string, unknown>>;
  current_stage: CognitiveStage;
  success: boolean;
  errors: string[];
  created_at: number;
  updated_at: number;
}

// ─── Runtime Info ─────────────────────────────────────────────────────────────

export interface ActiveRuntime {
  runtime_id: string;
  status: RuntimeStatus;
  worker_count: number;
  queue_depth: number;
  health: number; // 0–1
  started_at: number;
}

// ─── Execution Graph ──────────────────────────────────────────────────────────

export interface GraphNode {
  id: string;
  type: "worker" | "stage" | "memory" | "input" | "output";
  label: string;
  status: "pending" | "active" | "completed" | "failed";
  worker_name?: string;
  metadata?: Record<string, unknown>;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  label?: string;
}

export interface ExecutionGraph {
  nodes: GraphNode[];
  edges: GraphEdge[];
}
