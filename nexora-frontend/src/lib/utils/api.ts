// ─────────────────────────────────────────────────────────────────────────────
// NEXORA API CLIENT
// Typed REST client for all backend API endpoints
// ─────────────────────────────────────────────────────────────────────────────

import type { CognitionState, ActiveRuntime, ExecutionGraph } from "../types/events";

const BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`API error ${res.status}: ${path}`);
  }
  return res.json() as Promise<T>;
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`API error ${res.status}: ${path}`);
  }
  return res.json() as Promise<T>;
}

async function put<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`API error ${res.status}: ${path}`);
  }
  return res.json() as Promise<T>;
}

async function del<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    method: "DELETE",
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`API error ${res.status}: ${path}`);
  }
  return res.json() as Promise<T>;
}

export interface OverviewData {
  system: string;
  release: string;
  status: string;
  timestamp: string;
  total_services: number;
  services: Array<{ name: string; type: string; status: string }>;
  memory_health: {
    lessons_count: number;
    documents_count: number;
    pending_count: number;
    databases: string[];
    chroma_store: string;
  };
  provider_health: {
    default_provider: string;
    host: string;
    model: string;
    reachable: boolean;
    status: string;
    tier_0_operational: boolean;
  };
  governance_guardrails: {
    planning_canary_enabled: boolean;
    adaptive_replanning_enabled: boolean;
    experiential_planning_enabled: boolean;
    all_experimental_disabled_by_default: boolean;
  };
  platform: {
    os: string;
    python: string;
    machine: string;
  };
}

export interface CognitionData {
  pipeline_status: string;
  subsystems: Record<string, any>;
  milestone_4_1_adaptive_recovery: {
    enabled: boolean;
    max_replans: number;
    allowed_categories: string[];
    prohibited_categories: string[];
    exposure_percentage: number;
    kill_switch: boolean;
  };
  milestone_4_2_experiential_planning: {
    enabled: boolean;
    min_confidence: number;
    max_lessons: number;
    require_approved_status: boolean;
    reject_superseded: boolean;
    eligible_categories: string[] | string;
  };
}

export interface TaskExecuteResult {
  task_id: string;
  status: string;
  result_payload: any;
  response_timestamp: string;
  elapsed_ms: number;
  verified: boolean;
  error?: string;
}

export interface ProvidersData {
  default_provider: string;
  ollama: {
    host: string;
    reachable: boolean;
    status: string;
    installed_models: string[];
    default_model: string;
    default_model_installed: boolean;
    remediation?: string;
  };
  remote_providers: Array<{
    provider: string;
    configured: boolean;
    masked_key: string | null;
    env_var: string;
  }>;
  capabilities: Record<string, boolean>;
}

export interface MemoryData {
  lessons_count: number;
  documents_count: number;
  pending_count: number;
  recent_approved_lessons: Array<{
    candidate_id: string;
    lesson: string;
    strategy: string;
    task_class: string;
    utility_score: number;
    confidence_score: number;
    status: string;
  }>;
  stores: Record<string, string>;
}

export interface ToolsData {
  total_tools: number;
  builtin_count: number;
  dynamic_count: number;
  tools: Array<{
    name: string;
    kind: string;
    permission: string;
    purpose: string;
    version: number;
    success_count: number;
    failure_count: number;
    last_used: string | null;
  }>;
  permission_tiers: string[];
}

export interface GovernanceData {
  planning_engine_baseline: {
    path: string;
    expected_sha256: string;
    actual_sha256: string;
    intact: boolean;
  };
  canary_policy: {
    enabled: boolean;
    status: string;
    traffic_fraction: number;
    eligible_tasks: string[];
    excluded_tasks: string[];
    note: string;
  };
  candidate_subsystems: Array<{
    candidate_id: string;
    target: string;
    expected_sha256: string;
    status: string;
    traffic_routed: boolean;
  }>;
  proposals_count: number;
  recent_proposals: Array<{
    proposal_id: string;
    status: string;
    title: string;
  }>;
  verification_registry_count: number;
  verification_entries: Array<{
    id: string;
    target: string;
    status: string;
  }>;
}

export interface SetupReport {
  verdict: "READY" | "DEGRADED" | "BLOCKED";
  summary: string;
  timestamp: string;
  environment_checks: Array<{ category: string; name: string; status: string; details: string; remediation?: string }>;
  dependency_checks: Array<{ category: string; name: string; status: string; details: string; remediation?: string }>;
  storage_checks: Array<{ category: string; name: string; status: string; details: string; remediation?: string }>;
  provider_checks: Array<{ category: string; name: string; status: string; details: string; remediation?: string }>;
  tool_checks: Array<{ category: string; name: string; status: string; details: string; remediation?: string }>;
  governance_checks: Array<{ category: string; name: string; status: string; details: string; remediation?: string }>;
  diagnostic_check?: { category: string; name: string; status: string; details: string; remediation?: string };
  remediation_steps: string[];
}

// Phase 4.7 Daily Operating System Types
export interface ChatMessage {
  role: "user" | "assistant" | "system";
  content: string;
  timestamp: string;
  thought_steps?: string[];
  tools_used?: string[];
  model_used?: string;
  latency_ms?: number;
  status?: string;
  artifacts?: Array<{
    name: string;
    type: string;
    content?: string;
    path?: string;
    job_id?: string;
    check_url?: string;
  }>;
}

export interface DurableJobRecord {
  job_id: string;
  query: string;
  correlation_id?: string;
  job_type: string;
  status: "queued" | "running" | "completed" | "failed" | "cancelled" | string;
  session_id?: string;
  created_at?: number;
  started_at?: number | null;
  updated_at?: number;
  completed_at?: number | null;
  time_budget_s?: number;
  progress: number;
  current_stage: string;
  progress_updates?: Array<{
    timestamp: number;
    stage: string;
    progress: number;
    message: string;
  }>;
  result?: any;
  error?: string | null;
}

export interface AssistantSession {
  session_id: string;
  title: string;
  created_at: string;
  updated_at: string;
  messages: ChatMessage[];
  metadata?: Record<string, any>;
}

export interface PersonalTask {
  task_id: string;
  title: string;
  description: string;
  priority: "low" | "medium" | "high" | "urgent";
  status: "pending" | "in_progress" | "completed" | "cancelled";
  category: "work" | "personal" | "system" | "learning";
  due_date?: string;
  created_at: string;
  completed_at?: string;
  tags?: string[];
}

export interface DailyBriefing {
  title: string;
  date: string;
  markdown_content: string;
  pending_count: number;
  urgent_count: number;
  completed_count: number;
}

export interface PersonalNote {
  note_id: string;
  title: string;
  content?: string;
  tags: string[];
  created_at: string;
  updated_at: string;
  word_count: number;
  preview?: string;
}

export interface ModelCatalogItem {
  name: string;
  size_bytes: number;
  size_gb: number;
  family: string;
  parameter_size: string;
  format: string;
  quantization: string;
  is_active: boolean;
  suitability: "OPTIMAL" | "TIGHT" | "HIGH_RISK";
  suitability_note: string;
}

export interface ModelBenchmarkResult {
  model_name: string;
  tokens_generated: number;
  eval_latency_seconds: number;
  total_latency_seconds: number;
  tokens_per_second: number;
  response_sample: string;
  memory_tier_fit: string;
  timestamp: number;
}

export interface AgentWorkflowRecord {
  workflow_id: string;
  goal: string;
  agent_name: string;
  status: "running" | "completed" | "waiting_approval" | "failed" | "cancelled";
  steps: Array<{
    step_id: number;
    title: string;
    tool?: string;
    status: string;
    result?: string;
    error?: string;
  }>;
  pending_approval?: {
    approval_id: string;
    action_type: string;
    target: string;
    risk_level: string;
    status: string;
  };
  artifacts?: Array<{ name: string; path: string; type: string }>;
  created_at: string;
  completed_at?: string;
}

export const api = {
  // Legacy observatory endpoints
  getCognitionState: () => get<CognitionState>("/api/cognition/state"),
  getActiveRuntime: () => get<ActiveRuntime>("/api/runtime/active"),
  getExecutionGraph: () => get<ExecutionGraph>("/api/graph/execution"),
  getEvents: () => get<unknown[]>("/api/events"),

  // Adaptive Control Center endpoints
  getOverview: () => get<OverviewData>("/api/control/overview"),
  getCognition: () => get<CognitionData>("/api/control/cognition"),
  getTasks: () => get<any>("/api/control/tasks"),
  executeTask: (query: string, sessionId?: string) =>
    post<TaskExecuteResult>("/api/control/task/execute", { query, session_id: sessionId }),
  getProviders: () => get<ProvidersData>("/api/control/providers"),
  getHardware: () => get<any>("/api/control/hardware"),
  getMemory: () => get<MemoryData>("/api/control/memory"),
  queryMemory: (query: string, topK: number = 5) =>
    post<any>("/api/control/memory/query", { query, top_k: topK }),
  getTools: () => get<ToolsData>("/api/control/tools"),
  getGovernance: () => get<GovernanceData>("/api/control/governance"),
  getConfig: () => get<any>("/api/control/config"),
  getSetupStatus: () => get<SetupReport>("/api/setup/status"),
  runDiagnostics: () => post<SetupReport>("/api/setup/diagnostics", {}),

  // Phase 4.7 Daily Assistant & OS Endpoints
  listAssistantSessions: () => get<{ sessions: Array<{ session_id: string; title: string; created_at: string; updated_at: string; message_count: number; last_message?: string }> }>("/api/control/assistant/sessions"),
  getAssistantSession: (sessionId: string) => get<AssistantSession>(`/api/control/assistant/session/${sessionId}`),
  deleteAssistantSession: (sessionId: string) => post<any>(`/api/control/assistant/session/${sessionId}`, {}),
  assistantChat: (message: string, sessionId?: string, model?: string) =>
    post<{ session_id: string; reply: string; thought_steps: string[]; tools_used: string[]; latency_ms: number; status: string; artifacts: any[] }>("/api/control/assistant/chat", { message, session_id: sessionId, model }),

  getPersonalTasks: (status?: string, category?: string, priority?: string) => {
    const params = new URLSearchParams();
    if (status) params.append("status", status);
    if (category) params.append("category", category);
    if (priority) params.append("priority", priority);
    const qs = params.toString() ? `?${params.toString()}` : "";
    return get<{ tasks: PersonalTask[] }>(`/api/control/assistant/tasks${qs}`);
  },
  createPersonalTask: (task: { title: string; description?: string; priority?: string; category?: string; due_date?: string; tags?: string[] }) =>
    post<{ status: string; task: PersonalTask }>("/api/control/assistant/tasks", task),
  updatePersonalTask: (taskId: string, updates: Partial<PersonalTask>) =>
    put<{ status: string; task: PersonalTask }>(`/api/control/assistant/tasks/${taskId}`, updates),
  deletePersonalTask: (taskId: string) =>
    del<any>(`/api/control/assistant/tasks/${taskId}`),
  getDailyBriefing: (model?: string) =>
    get<DailyBriefing>(`/api/control/assistant/daily-briefing${model ? `?model=${model}` : ""}`),

  getPersonalNotes: (query?: string) =>
    get<{ notes: PersonalNote[] }>(`/api/control/assistant/notes${query ? `?query=${encodeURIComponent(query)}` : ""}`),
  getPersonalNote: (noteId: string) => get<PersonalNote>(`/api/control/assistant/notes/${noteId}`),
  savePersonalNote: (note: { title: string; content: string; tags?: string[]; note_id?: string }) =>
    post<{ status: string; note: PersonalNote }>("/api/control/assistant/notes", note),
  deletePersonalNote: (noteId: string) =>
    del<any>(`/api/control/assistant/notes/${noteId}`),

  searchLocalFiles: (query: string, directory?: string, maxResults: number = 20) =>
    post<{ query: string; matches_count: number; matches: Array<{ name: string; path: string; size_kb: number; modified: string; extension: string }> }>("/api/control/assistant/files/search", { query, directory, max_results: maxResults }),

  getModelsCatalog: () => get<{ installed_count: number; active_model: string; models: ModelCatalogItem[] }>("/api/control/models/catalog"),
  selectModel: (modelName: string, unloadOthers: boolean = true) =>
    post<{ previous_model: string; active_model: string; previous_unloaded: boolean; status: string }>("/api/control/models/select", { model_name: modelName, unload_others: unloadOthers }),
  benchmarkModel: (modelName: string, numTokens: number = 25) =>
    post<{ status: string; benchmark: ModelBenchmarkResult }>("/api/control/models/benchmark", { model_name: modelName, num_tokens: numTokens }),
  unloadModels: () => post<{ unloaded: string[]; count: number }>("/api/control/models/unload", {}),

  getAgentExecutions: () => get<{ executions: AgentWorkflowRecord[] }>("/api/control/agents/executions"),
  getPendingApprovals: () => get<{ pending_approvals: any[] }>("/api/control/agents/approvals"),
  resolveApproval: (approvalId: string, approved: boolean, reason?: string) =>
    post<{ status: string; approval: any }>(`/api/control/agents/approvals/${approvalId}`, { approved, reason }),

  getJobStatus: (jobId: string) => get<DurableJobRecord>(`/api/control/jobs/${encodeURIComponent(jobId)}`),
  listJobs: (status?: string, limit: number = 50) => {
    const params = new URLSearchParams();
    if (status) params.append("status", status);
    params.append("limit", String(limit));
    return get<{ total_jobs: number; jobs: DurableJobRecord[] }>(`/api/control/jobs?${params.toString()}`);
  },
  cancelJob: (jobId: string, reason: string = "Cancelled by user") =>
    post<{ status: string; job_id: string; job: DurableJobRecord }>(`/api/control/jobs/${encodeURIComponent(jobId)}/cancel`, { reason }),

  // Phase 4.8 Voice, Evolution, Journal & Backup Endpoints
  synthesizeVoice: (text: string, rate?: number, volume?: number) =>
    post<{ success: boolean; audio_url?: string; filename?: string; error?: string; use_browser_tts?: boolean }>("/api/control/assistant/voice/synthesize", { text, rate, volume }),
  getVoiceSettings: () => get<any>("/api/control/assistant/voice/settings"),
  updateVoiceSettings: (settings: any) => post<any>("/api/control/assistant/voice/settings", settings),
  getSystemVoices: () => get<{ voices: Array<{ id: string; name: string; engine: string }> }>("/api/control/assistant/voice/voices"),
  transcribeVoice: (wavPath?: string, audioBase64?: string) =>
    post<{ text: string; success: boolean; language?: string; duration_seconds?: number }>("/api/control/assistant/voice/transcribe", { wav_path: wavPath, audio_base64: audioBase64 }),

  getEvolutionProposals: () => get<{ proposals: any[]; total: number }>("/api/control/evolution/proposals"),
  reviewEvolutionProposal: (proposalId: string, status: string, reason?: string) =>
    post<any>(`/api/control/evolution/proposals/${proposalId}/review`, { status, reason }),
  generateEvolutionProposal: () => post<any>("/api/control/evolution/proposals/generate", {}),
  runEvolutionExperiment: (proposalId: string) =>
    post<any>("/api/control/evolution/experiments/run", { proposal_id: proposalId }),

  getActivityJournal: (limit: number = 50) =>
    get<{ entries: any[]; total: number }>(`/api/control/activity/journal?limit=${limit}`),

  getBackups: () => get<{ backups: any[] }>("/api/control/system/backups"),
  createBackup: (tag: string = "manual") => post<any>("/api/control/system/backups/create", { tag }),
  restoreBackup: (backupId: string) => post<any>("/api/control/system/backups/restore", { backup_id: backupId }),
  exportUserDataBundle: () => get<any>("/api/control/system/backups/export"),

  getMemoryItems: (limit: number = 50) =>
    get<{ memory_items: any[]; lessons: any[]; total: number }>(`/api/control/assistant/memory/items?limit=${limit}`),
  deleteMemoryItem: (itemId: string) => del<any>(`/api/control/assistant/memory/items/${itemId}`),

  // Issue & Feedback Journal Endpoints
  getIssues: (component?: string, unresolvedOnly: boolean = false) => {
    const params = new URLSearchParams();
    if (component) params.append("component", component);
    if (unresolvedOnly) params.append("unresolved_only", "true");
    const qs = params.toString() ? `?${params.toString()}` : "";
    return get<{ issues: any[]; total: number }>(`/api/control/issues${qs}`);
  },
  createIssue: (issue: {
    title: string;
    component: string;
    severity?: string;
    what_happened: string;
    why_it_happened: string;
    recommendation?: string;
    context_data?: any;
  }) => post<{ status: string; issue: any }>("/api/control/issues", issue),
  resolveIssue: (issueId: string, resolutionNotes: string) =>
    post<{ status: string; issue: any }>(`/api/control/issues/${issueId}/resolve`, { resolution_notes: resolutionNotes }),
};
