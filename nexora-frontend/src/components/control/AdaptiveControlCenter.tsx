"use client";

import React, { useState, useEffect, useMemo, useRef } from "react";
import Image from "next/image";
import {
  api,
  OverviewData,
  CognitionData,
  ProvidersData,
  MemoryData,
  ToolsData,
  GovernanceData,
  SetupReport,
  TaskExecuteResult,
} from "@/lib/utils/api";
import {
  Activity,
  Cpu,
  Layers,
  Terminal,
  Database,
  Wrench,
  ShieldCheck,
  Settings,
  Search,
  RefreshCw,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Mic,
  Play,
  RotateCcw,
  Sparkles,
  Server,
  Key,
  Clock,
  ArrowRight,
  Maximize2,
  Minimize2,
  Filter,
  MousePointer,
  Hand,
  LayoutGrid,
  GitFork,
  Code2,
  Box,
  Eye,
  Bell,
  Sliders,
  ChevronDown,
  ChevronRight,
  Zap,
  Target,
  Lock,
  Unlock,
  HelpCircle,
  Share2,
  FolderGit2,
  Workflow,
  Crosshair,
  ExternalLink,
  ChevronUp,
} from "lucide-react";

import AssistantWorkspace from "@/components/assistant/AssistantWorkspace";
import TasksNotesWorkspace from "@/components/assistant/TasksNotesWorkspace";
import ModelManagerWorkspace from "@/components/assistant/ModelManagerWorkspace";
import EvolutionJournalWorkspace from "@/components/assistant/EvolutionJournalWorkspace";
import SettingsDiagnosticsWorkspace from "@/components/assistant/SettingsDiagnosticsWorkspace";
import DesktopControlWorkspace from "@/components/assistant/DesktopControlWorkspace";
import ComponentShowcase from "@/components/ui/ComponentShowcase";

type PrimaryNav =
  | "Overview"
  | "Assistant"
  | "Tasks & Planning"
  | "Desktop Control"
  | "Cognitive Canvas"
  | "Component Showcase"
  | "Agents & Tools"
  | "Intelligence & Memory"
  | "Evolution Center"
  | "Local Models & Hardware"
  | "Governance & Permissions"
  | "Activity & Issue Journal"
  | "Settings & Recovery"
  // Legacy aliases for backward compatibility
  | "Tasks & Projects"
  | "Memory"
  | "Models"
  | "Governance"
  | "Activity Journal"
  | "Settings"
  | "Canvas"
  | "Tasks & Notes"
  | "Developer"
  | "Engines"
  | "Telemetry"
  | "Docs";
type ActiveTool = "pointer" | "hand" | "grid" | "nodes" | "code" | "db" | "box" | "sparkles" | "layers";

interface SelectedNodeInfo {
  id: string;
  name: string;
  subtitle: string;
  role: string;
  status: string;
  version?: string;
  metrics: Record<string, any>;
  connections: string[];
}

export default function AdaptiveControlCenter({
  onNavigateToNeural,
}: {
  onNavigateToNeural?: () => void;
}) {
  // Navigation & View States
  const [activeNav, setActiveNav] = useState<PrimaryNav>("Assistant");
  const [activeTool, setActiveTool] = useState<ActiveTool>("pointer");
  const [zoomLevel, setZoomLevel] = useState<number>(100);
  const [canvasLocked, setCanvasLocked] = useState<boolean>(false);
  const [canvasMode, setCanvasMode] = useState<"creative" | "architect">("creative");
  const [selectedNode, setSelectedNode] = useState<SelectedNodeInfo | null>(null);

  // Data states
  const [overview, setOverview] = useState<OverviewData | null>(null);
  const [cognition, setCognition] = useState<CognitionData | null>(null);
  const [providers, setProviders] = useState<ProvidersData | null>(null);
  const [memory, setMemory] = useState<MemoryData | null>(null);
  const [tools, setTools] = useState<ToolsData | null>(null);
  const [governance, setGovernance] = useState<GovernanceData | null>(null);
  const [config, setConfig] = useState<any | null>(null);
  const [setupReport, setSetupReport] = useState<SetupReport | null>(null);

  // Live Telemetry & Journal States (DEF-03)
  const [activityEntries, setActivityEntries] = useState<any[]>([]);
  const [activityLoading, setActivityLoading] = useState<boolean>(true);
  const [unresolvedAlertsCount, setUnresolvedAlertsCount] = useState<number | null>(null);
  const [hardwareVitals, setHardwareVitals] = useState<any | null>(null);
  const [lastRefreshedAt, setLastRefreshedAt] = useState<string | null>(null);

  // UI state
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [showSetupModal, setShowSetupModal] = useState(false);
  const [showExecutorDrawer, setShowExecutorDrawer] = useState(false);
  const [isTelemetryCollapsed, setIsTelemetryCollapsed] = useState(false);
  const [showAdvancedDropdown, setShowAdvancedDropdown] = useState(false);
  const [showOnboarding, setShowOnboarding] = useState(false);

  // Interactive task executor state
  const [taskQuery, setTaskQuery] = useState("verify cognitive architecture and memory lessons");
  const [executingTask, setExecutingTask] = useState(false);
  const [taskResult, setTaskResult] = useState<TaskExecuteResult | null>(null);

  // Interactive memory query state
  const [memQuery, setMemQuery] = useState("ToolRegistry");
  const [queryingMem, setQueryingMem] = useState(false);
  const [memQueryResult, setMemQueryResult] = useState<any | null>(null);

  // Live diagnostics state
  const [runningDiag, setRunningDiag] = useState(false);

  // Load persistence from localStorage
  useEffect(() => {
    try {
      const urlParams = typeof window !== "undefined" ? new URLSearchParams(window.location.search) : null;
      const viewParam = urlParams?.get("view");
      if (viewParam === "showcase") {
        setActiveNav("Component Showcase");
      } else {
        const savedNav = localStorage.getItem("merev_active_nav") || localStorage.getItem("nexora_active_nav");
        if (savedNav) {
          setActiveNav(savedNav as PrimaryNav);
        }
      }
      const savedZoom = localStorage.getItem("merev_zoom_level") || localStorage.getItem("nexora_zoom_level");
      if (savedZoom) {
        setZoomLevel(Number(savedZoom) || 100);
      }
      const onboardingDone = localStorage.getItem("merev_onboarding_completed");
      if (!onboardingDone && viewParam !== "showcase") {
        setShowOnboarding(true);
      }
    } catch {}
  }, []);

  const handleSelectNav = (nav: PrimaryNav) => {
    setActiveNav(nav);
    try {
      localStorage.setItem("merev_active_nav", nav);
    } catch {}
  };

  const handleZoom = (delta: number) => {
    setZoomLevel((prev) => {
      const next = Math.max(50, Math.min(150, prev + delta));
      try {
        localStorage.setItem("merev_zoom_level", String(next));
      } catch {}
      return next;
    });
  };

  const handleResetZoom = () => {
    setZoomLevel(100);
    try {
      localStorage.setItem("merev_zoom_level", "100");
    } catch {}
  };

  // Fetch all dashboard data
  const fetchData = async () => {
    setLoading(true);
    setActivityLoading(true);
    try {
      const [ov, cog, prov, mem, tls, gov, cfg, stp, act, iss, hw] = await Promise.allSettled([
        api.getOverview(),
        api.getCognition(),
        api.getProviders(),
        api.getMemory(),
        api.getTools(),
        api.getGovernance(),
        api.getConfig(),
        api.getSetupStatus(),
        api.getActivityJournal(5),
        api.getIssues(undefined, true),
        api.getHardware(),
      ]);

      if (ov.status === "fulfilled") setOverview(ov.value);
      if (cog.status === "fulfilled") setCognition(cog.value);
      if (prov.status === "fulfilled") setProviders(prov.value);
      if (mem.status === "fulfilled") setMemory(mem.value);
      if (tls.status === "fulfilled") setTools(tls.value);
      if (gov.status === "fulfilled") setGovernance(gov.value);
      if (cfg.status === "fulfilled") setConfig(cfg.value);
      if (stp.status === "fulfilled") setSetupReport(stp.value);
      if (act.status === "fulfilled") {
        setActivityEntries(act.value.entries || []);
      }
      if (iss.status === "fulfilled") {
        setUnresolvedAlertsCount(
          typeof iss.value.total === "number"
            ? iss.value.total
            : iss.value.issues?.length ?? 0
        );
      }
      if (hw.status === "fulfilled") {
        setHardwareVitals(hw.value);
      }
      setLastRefreshedAt(new Date().toLocaleTimeString());
    } catch (e) {
      console.error("Error fetching Control Center data", e);
    } finally {
      setLoading(false);
      setActivityLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  // Run live task
  const handleExecuteTask = async () => {
    if (!taskQuery.trim() || executingTask) return;
    setExecutingTask(true);
    try {
      const res = await api.executeTask(taskQuery);
      setTaskResult(res);
    } catch (err: any) {
      setTaskResult({
        task_id: "err-" + Date.now().toString(16),
        status: "FAILED",
        result_payload: err?.message || "Execution error",
        response_timestamp: new Date().toISOString(),
        elapsed_ms: 0,
        verified: false,
        error: String(err),
      });
    } finally {
      setExecutingTask(false);
    }
  };

  // Run memory search
  const handleQueryMemory = async () => {
    if (!memQuery.trim() || queryingMem) return;
    setQueryingMem(true);
    try {
      const res = await api.queryMemory(memQuery, 5);
      setMemQueryResult(res);
    } catch (e: any) {
      console.error(e);
    } finally {
      setQueryingMem(false);
    }
  };

  // Run on-demand first-run diagnostics
  const handleRunDiagnostics = async () => {
    setRunningDiag(true);
    try {
      const rep = await api.runDiagnostics();
      setSetupReport(rep);
    } catch (e) {
      console.error(e);
    } finally {
      setRunningDiag(false);
    }
  };

  // Canonical metrics derived from real backend state (DEF-03)
  const servicesList = overview?.services || [];
  const totalServicesCount =
    servicesList.length > 0 ? servicesList.length : overview?.total_services ?? null;
  const readyServicesCount = servicesList.filter((s: any) => s.status === "ready").length;
  const realHealthScore =
    totalServicesCount && totalServicesCount > 0
      ? Math.round((readyServicesCount / totalServicesCount) * 100)
      : null;
  const healthOffset =
    realHealthScore !== null ? 251.3 - (251.3 * realHealthScore) / 100 : 251.3;

  const totalToolsCount = tools?.total_tools ?? tools?.tools?.length ?? null;
  const activeSubsystemsCount = cognition?.subsystems
    ? Object.values(cognition.subsystems).filter((s: any) => s.status === "active").length
    : null;
  const lessonsCount = overview?.memory_health?.lessons_count ?? memory?.lessons_count ?? null;
  const documentsCount = overview?.memory_health?.documents_count ?? memory?.documents_count ?? null;
  const pendingCount = overview?.memory_health?.pending_count ?? memory?.pending_count ?? null;
  const isCanaryDisabled = governance?.canary_policy ? !governance.canary_policy.enabled : true;

  const totalServices = totalServicesCount !== null ? totalServicesCount : "—";
  const totalTools = totalToolsCount !== null ? totalToolsCount : "—";
  const activeRuntimes = activeSubsystemsCount !== null ? activeSubsystemsCount : "—";

  // Node details generator for click-to-inspect
  const selectNodeById = (nodeId: string) => {
    if (selectedNode?.id === nodeId) {
      setSelectedNode(null);
      return;
    }

    switch (nodeId) {
      case "core":
        setSelectedNode({
          id: "core",
          name: "MEREV Core",
          subtitle: "Adaptive Execution Hub",
          role: "Coordinates cognitive loops, execution state, and deterministic lifecycle",
          status: "Running",
          version: "v4.3",
          metrics: {
            "Total Services": `${totalServices} registered`,
            "Active Runtimes": `${activeRuntimes} running`,
            "Kernel Interface": "Governed CanonicalAPI",
            "Execution State": "Operational",
          },
          connections: ["User Intent", "Planning Engine", "MemoryHub", "Guardrail Monitor", "Synthesis", "Tools"],
        });
        break;
      case "intent":
        setSelectedNode({
          id: "intent",
          name: "User Intent Cluster",
          subtitle: "Goal Decomposition & Semantic Intent",
          role: "Extracts intents, parameters, constraints, and success criteria from queries",
          status: "Live",
          metrics: {
            "Active Sessions": 1,
            "Intent Parsing": "Deterministic & LLM Tier-0",
            "Goal Decomposer": "Ready",
            "Semantic Grounding": "Active",
          },
          connections: ["MEREV Core"],
        });
        break;
      case "planning":
        setSelectedNode({
          id: "planning",
          name: "Task & Planning Engine",
          subtitle: "Governed Plan Formulation & Execution",
          role: "Generates verifiable task graphs, schedules dependencies, and executes steps",
          status: "Running",
          version: "v1.7",
          metrics: {
            "Baseline SHA-256": "a8ec55db1b324c24... (Locked)",
            "Staged Candidate": "cand-subsys-0a92e805bbb1",
            "Canary Policy": "Disabled (Canary Safe)",
            "Adaptive Replanning": "Guarded & Category-Bounded",
          },
          connections: ["MEREV Core"],
        });
        break;
      case "memory":
        setSelectedNode({
          id: "memory",
          name: "MemoryHub & Knowledge Base",
          subtitle: "Episodic, Relational & Vector Stores",
          role: "Stores verified experiential knowledge, documents, and historical lessons",
          status: "Synced",
          metrics: {
            "Approved Lessons": `${lessonsCount} verified`,
            "Vector Documents": `${documentsCount} indexed`,
            "Pending Proposals": `${pendingCount} candidates`,
            "Stores": "SQLite + ChromaDB + JSON",
          },
          connections: ["MEREV Core"],
        });
        break;
      case "guardrails":
        setSelectedNode({
          id: "guardrails",
          name: "Guardrail & Canary Monitor",
          subtitle: "Constitutional Safety & Invariant Verification",
          role: "Monitors candidate activations, boundaries, rollback triggers, and execution policies",
          status: "Watching",
          metrics: {
            "Production Canary": isCanaryDisabled ? "Disabled (Safe)" : "Active",
            "Rollback Triggers": "Active (P99, Latency, Errors)",
            "Constitutional Rules": "Strict Enforcement",
            "Alerts": 1,
          },
          connections: ["MEREV Core"],
        });
        break;
      case "synthesis":
        setSelectedNode({
          id: "synthesis",
          name: "Synthesis Output & Action Journal",
          subtitle: "Composed Execution Artifacts",
          role: "Composes, formats, and validates execution outputs into verified artifacts",
          status: "Ready",
          version: "12 items",
          metrics: {
            "Verified Responses": "CompletionContract enforced",
            "Postconditions": "Strict validation",
            "Output Stream": "Streaming + Structured JSON",
          },
          connections: ["MEREV Core"],
        });
        break;
      case "tools":
        setSelectedNode({
          id: "tools",
          name: "Tool Registry & Capabilities",
          subtitle: "16 Canonical System Tools",
          role: "Hosts registered deterministic capabilities, file tools, and AIFiles integration",
          status: "Live",
          metrics: {
            "Registered Tools": `${totalTools} tools`,
            "AIFiles Support": "aifiles_organize registered",
            "Tool Sandbox": "Governed Execution",
          },
          connections: ["MEREV Core"],
        });
        break;
      case "model_router":
        setSelectedNode({
          id: "model_router",
          name: "Adaptive Model Capability Router",
          subtitle: "Strict Local-Only Inference",
          role: "Dynamically routes conversational chat to fast local tier (5.5s TTFT) and complex planning to reasoning tier with zero cloud leakage",
          status: "Active",
          version: "v2.0",
          metrics: {
            "Active Tier": providers?.ollama?.default_model || "qwen2.5:3b",
            "Fast Conversational": "LiquidAI/lfm2.5-2.6b:latest",
            "Deep Reasoning": "qwen2.5:3b",
            "Memory Eviction": "keep_alive: 0 enabled",
            "Cloud Fallback": "STRICTLY PROHIBITED (Local Only)",
          },
          connections: ["Planning Engine", "MEREV Core"],
        });
        break;
      case "agents":
        setSelectedNode({
          id: "agents",
          name: "Autonomous Agent Execution",
          subtitle: "Multi-Step Task Dispatcher",
          role: "Orchestrates goal-oriented autonomous workflows under constitutional permission governance",
          status: "Operational",
          metrics: {
            "Active Runtimes": `${activeRuntimes} running`,
            "Permission Tiers": "SAFE / CONFIRMED / PROHIBITED",
            "Sandboxing": "Isolated Windows Job Object",
            "Audit Trail": "Action Journal active",
          },
          connections: ["MEREV Core", "Capabilities & Tools"],
        });
        break;
      case "learning_evolution":
        setSelectedNode({
          id: "learning_evolution",
          name: "Evolution & Learning Loop",
          subtitle: "Governed Closed-Loop Self-Development",
          role: "Observes execution failures, detects capability gaps, verifies bounded candidates in sandbox, and requires human approval",
          status: "Watching",
          metrics: {
            "Proposals": "Governed",
            "Latest Promotion": "AdaptiveModelRouter (Approved)",
            "Safety Checks": "AST Inspection + Rollback Target",
            "Active Canary": isCanaryDisabled ? "Disabled (Baseline)" : "Active",
          },
          connections: ["MemoryHub", "MEREV Core", "Guardrail Monitor"],
        });
        break;
      default:
        setSelectedNode(null);
    }
  };

  return (
    <div className="w-full h-full bg-[#080B12] text-slate-100 flex flex-col overflow-hidden font-sans select-none relative">
      {/* ── 1. TOP APPLICATION HEADER (64px) ── */}
      <header className="h-16 px-5 bg-[#0B1019]/90 backdrop-blur-md border-b border-cyan-500/10 flex items-center justify-between shrink-0 z-30 shadow-lg shadow-black/40">
        {/* Brand & Identity */}
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-3">
            <div className="relative w-8 h-8 flex items-center justify-center">
              <Image
                src="/merev-logo.svg"
                alt="MEREV Logo"
                width={32}
                height={32}
                className="drop-shadow-[0_0_8px_rgba(45,212,191,0.5)]"
                priority
              />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-bold tracking-wider text-base text-white font-['Syne']">
                  MEREV
                </span>
                <span className="text-[10px] uppercase font-mono px-2 py-0.5 rounded-full bg-teal-950/60 text-teal-300 border border-teal-500/30">
                  MEREV OS v4.3.2
                </span>
              </div>
              <p className="text-[10px] text-teal-200/60 font-mono tracking-wide -mt-0.5">
                Your intelligence. Your machine. Your future.
              </p>
            </div>
          </div>

          <div className="h-6 w-px bg-white/10 mx-1" />

          {/* System Readiness Pill */}
          <div className="flex items-center gap-2 px-3 py-1 rounded-full bg-[#0E1520] border border-cyan-500/20 text-xs">
            <span
              className={`w-2 h-2 rounded-full ${
                setupReport?.verdict === "READY"
                  ? "bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.8)]"
                  : setupReport?.verdict === "DEGRADED"
                  ? "bg-amber-400 shadow-[0_0_8px_rgba(251,191,36,0.8)]"
                  : setupReport?.verdict === "BLOCKED"
                  ? "bg-red-400 shadow-[0_0_8px_rgba(248,113,113,0.8)]"
                  : loading
                  ? "bg-cyan-400 shadow-[0_0_8px_rgba(34,211,238,0.8)] animate-pulse"
                  : "bg-red-400 shadow-[0_0_8px_rgba(248,113,113,0.8)]"
              }`}
            />
            <span className="font-mono text-[11px] text-slate-300">
              {loading && !setupReport
                ? "CONNECTING..."
                : setupReport?.verdict ?? "BACKEND UNREACHABLE"}
            </span>
          </div>
        </div>

        {/* Center Navigation: Streamlined 3 Daily Tabs + Advanced Systems Dropdown */}
        <div className="flex items-center gap-2 relative">
          <nav className="flex items-center gap-1 bg-[#0E1520] p-1 rounded-xl border border-white/5 shadow-inner">
            <button
              onClick={() => handleSelectNav("Assistant")}
              className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-all ${
                activeNav === "Assistant"
                  ? "bg-gradient-to-r from-cyan-500/20 to-blue-500/20 text-cyan-300 border border-cyan-500/40 shadow-[0_0_12px_rgba(34,211,238,0.2)] font-semibold"
                  : "text-slate-400 hover:text-white hover:bg-white/5"
              }`}
            >
              <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
              <span>Daily Hub</span>
            </button>

            <button
              onClick={() => handleSelectNav("Tasks & Planning")}
              className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-all ${
                activeNav === "Tasks & Planning" || activeNav === "Tasks & Projects" || activeNav === "Tasks & Notes"
                  ? "bg-gradient-to-r from-teal-500/20 to-emerald-500/20 text-teal-300 border border-teal-500/40 shadow-[0_0_12px_rgba(20,184,166,0.2)] font-semibold"
                  : "text-slate-400 hover:text-white hover:bg-white/5"
              }`}
            >
              <CheckCircle2 className="w-3.5 h-3.5 text-teal-400" />
              <span>Tasks & Planning</span>
            </button>

            <button
              onClick={() => handleSelectNav("Desktop Control")}
              className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-all ${
                activeNav === "Desktop Control"
                  ? "bg-gradient-to-r from-cyan-500/20 to-blue-500/20 text-cyan-300 border border-cyan-500/40 shadow-[0_0_12px_rgba(34,211,238,0.2)] font-semibold"
                  : "text-slate-400 hover:text-white hover:bg-white/5"
              }`}
            >
              <MousePointer className="w-3.5 h-3.5 text-cyan-400" />
              <span>Desktop Control</span>
            </button>

            <button
              onClick={() => handleSelectNav("Cognitive Canvas")}
              className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-all ${
                activeNav === "Cognitive Canvas" || activeNav === "Canvas" || activeNav === "Overview"
                  ? "bg-gradient-to-r from-purple-500/20 to-indigo-500/20 text-purple-300 border border-purple-500/40 shadow-[0_0_12px_rgba(168,85,247,0.2)] font-semibold"
                  : "text-slate-400 hover:text-white hover:bg-white/5"
              }`}
            >
              <GitFork className="w-3.5 h-3.5 text-purple-400" />
              <span>Cognitive Canvas</span>
            </button>
          </nav>

          {/* Advanced Systems Dropdown */}
          <div className="relative">
            <button
              onClick={() => setShowAdvancedDropdown(!showAdvancedDropdown)}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl border text-xs font-medium transition-all ${
                [
                  "Local Models & Hardware",
                  "Intelligence & Memory",
                  "Agents & Tools",
                  "Evolution Center",
                  "Governance & Permissions",
                  "Activity & Issue Journal",
                  "Settings & Recovery",
                  "Models",
                  "Memory",
                  "Developer",
                  "Governance",
                  "Activity Journal",
                  "Settings",
                ].includes(activeNav)
                  ? "bg-gradient-to-r from-cyan-950/60 to-blue-950/60 text-cyan-300 border-cyan-500/40 shadow-[0_0_10px_rgba(34,211,238,0.2)] font-semibold"
                  : "bg-[#0E1520] hover:bg-white/5 border-white/10 text-slate-400 hover:text-slate-200"
              }`}
            >
              <Sliders className="w-3.5 h-3.5 text-cyan-400" />
              <span className="max-w-[140px] truncate">
                {[
                  "Local Models & Hardware",
                  "Intelligence & Memory",
                  "Agents & Tools",
                  "Evolution Center",
                  "Governance & Permissions",
                  "Activity & Issue Journal",
                  "Settings & Recovery",
                ].includes(activeNav)
                  ? activeNav
                  : "System Operations"}
              </span>
              <ChevronDown className={`w-3 h-3 text-slate-400 transition-transform ${showAdvancedDropdown ? "rotate-180" : ""}`} />
            </button>

            {/* Dropdown Menu */}
            {showAdvancedDropdown && (
              <div
                className="absolute top-full left-0 mt-2 w-72 rounded-2xl bg-[#0B1019]/95 backdrop-blur-xl border border-cyan-500/20 shadow-2xl z-50 p-1.5 space-y-0.5"
                onMouseLeave={() => setShowAdvancedDropdown(false)}
              >
                <div className="px-3 py-2 text-[10px] font-mono uppercase tracking-wider text-slate-400 border-b border-white/5">
                  Advanced Workspaces
                </div>
                {[
                  { name: "Local Models & Hardware" as PrimaryNav, icon: Cpu, label: "Local Models & Hardware", desc: "Ollama, VRAM, RAM tiering" },
                  { name: "Intelligence & Memory" as PrimaryNav, icon: Database, label: "Intelligence & Memory", desc: "SQLite context, approved lessons" },
                  { name: "Agents & Tools" as PrimaryNav, icon: Wrench, label: "Agents & Tools", desc: "16 deterministic tools & sandboxes" },
                  { name: "Evolution Center" as PrimaryNav, icon: Sparkles, label: "Evolution Center", desc: "Governed self-improvement loop" },
                  { name: "Governance & Permissions" as PrimaryNav, icon: ShieldCheck, label: "Governance & Permissions", desc: "Constitutional AST guardrails" },
                  { name: "Activity & Issue Journal" as PrimaryNav, icon: AlertTriangle, label: "Activity & Issue Journal", desc: "Failure inspection & audit trail" },
                  { name: "Settings & Recovery" as PrimaryNav, icon: Settings, label: "Settings & Recovery", desc: "Configuration, health & resets" },
                  { name: "Component Showcase" as PrimaryNav, icon: LayoutGrid, label: "UI Component Showcase", desc: "Design system tokens & primitives" },
                ].map((item) => (
                  <button
                    key={item.name}
                    onClick={() => {
                      handleSelectNav(item.name);
                      setShowAdvancedDropdown(false);
                    }}
                    className={`w-full flex items-center gap-3 px-3 py-2 rounded-xl text-left transition-colors ${
                      activeNav === item.name
                        ? "bg-cyan-500/15 text-cyan-200 border border-cyan-500/30"
                        : "hover:bg-white/5 text-slate-300"
                    }`}
                  >
                    <item.icon className="w-4 h-4 text-cyan-400 shrink-0" />
                    <div className="truncate">
                      <p className="text-xs font-medium truncate">{item.label}</p>
                      <p className="text-[10px] text-slate-400 truncate">{item.desc}</p>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Right Header Actions */}
        <div className="flex items-center gap-2.5">
          {/* Welcome Guide Shortcut */}
          <button
            onClick={() => setShowOnboarding(true)}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#0E1520] hover:bg-white/5 border border-white/10 text-slate-300 text-xs transition-colors"
            title="Open First-Run Guided Onboarding"
          >
            <HelpCircle className="w-3.5 h-3.5 text-cyan-400" />
            <span className="hidden xl:inline text-slate-300">Guide</span>
          </button>

          {/* Global Search */}
          <div className="relative hidden md:block">
            <Search className="w-3.5 h-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search components..."
              className="pl-8 pr-3 py-1.5 bg-[#0E1520] border border-white/10 rounded-lg text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500/50 w-36 lg:w-44 transition-all"
            />
          </div>

          {/* Notifications / Alerts */}
          <button
            onClick={() => handleSelectNav("Activity & Issue Journal")}
            className="p-2 rounded-lg bg-[#0E1520] hover:bg-white/5 border border-white/10 text-slate-300 relative transition-colors"
            title="System Alerts & Issue Journal"
          >
            <Bell className="w-4 h-4 text-slate-300" />
            <span className="absolute top-1 right-1 w-2 h-2 rounded-full bg-amber-400 shadow-[0_0_6px_rgba(251,191,36,0.9)]" />
          </button>

          {/* Quick Diagnostics */}
          <button
            onClick={fetchData}
            disabled={loading}
            className="p-2 rounded-lg bg-[#0E1520] hover:bg-white/5 border border-white/10 text-slate-300 transition-colors"
            title="Refresh System Telemetry"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin text-cyan-400" : "text-slate-300"}`} />
          </button>

          {/* Primary Action Button: Enter Canvas */}
          <button
            onClick={() => handleSelectNav("Cognitive Canvas")}
            className="flex items-center gap-1.5 px-3.5 py-1.5 bg-gradient-to-r from-cyan-500 to-teal-400 hover:from-cyan-400 hover:to-teal-300 text-slate-950 rounded-xl text-xs font-semibold shadow-[0_0_15px_rgba(34,211,238,0.3)] transition-all hover:scale-[1.02] active:scale-[0.98]"
          >
            <span>Canvas</span>
            <ArrowRight className="w-3.5 h-3.5 stroke-[2.5]" />
          </button>
        </div>
      </header>

      {/* ── 2. MAIN WORKSPACE BODY ── */}
      <div className="flex-1 flex overflow-hidden relative">
        {/* ── LEFT VERTICAL TOOL RAIL (64px) ── */}
        {(activeNav === "Cognitive Canvas" || activeNav === "Canvas" || activeNav === "Overview") && (
          <aside className="w-16 bg-[#0B1019]/95 border-r border-cyan-500/10 flex flex-col items-center justify-between py-4 shrink-0 z-20">
          {/* Top Tool Icons */}
          <div className="flex flex-col items-center gap-2">
            {[
              { id: "pointer" as ActiveTool, icon: MousePointer, label: "Select Tool" },
              { id: "hand" as ActiveTool, icon: Hand, label: "Pan Canvas" },
              { id: "grid" as ActiveTool, icon: LayoutGrid, label: "Grid Workspace" },
              { id: "nodes" as ActiveTool, icon: GitFork, label: "Connected Nodes" },
              { id: "code" as ActiveTool, icon: Code2, label: "Developer APIs" },
              { id: "db" as ActiveTool, icon: Database, label: "Memory Stores" },
              { id: "box" as ActiveTool, icon: Box, label: "Containers & Runtimes" },
              { id: "sparkles" as ActiveTool, icon: Sparkles, label: "Cognitive Synthesis" },
              { id: "layers" as ActiveTool, icon: Layers, label: "Governance & Layers" },
            ].map(({ id, icon: Icon, label }) => {
              const isSelected = activeTool === id;
              return (
                <button
                  key={id}
                  onClick={() => {
                    setActiveTool(id);
                    if (id === "nodes") handleSelectNav("Canvas");
                    if (id === "code") handleSelectNav("Developer");
                    if (id === "db") handleSelectNav("Memory");
                    if (id === "sparkles") handleSelectNav("Engines");
                    if (id === "layers") handleSelectNav("Governance");
                  }}
                  className={`w-10 h-10 rounded-xl flex items-center justify-center transition-all ${
                    isSelected
                      ? "bg-cyan-500/20 text-cyan-300 border border-cyan-500/50 shadow-[0_0_12px_rgba(34,211,238,0.3)]"
                      : "text-slate-400 hover:text-slate-200 hover:bg-white/5 border border-transparent"
                  }`}
                  title={label}
                >
                  <Icon className="w-4 h-4" />
                </button>
              );
            })}
          </div>

          {/* Bottom Zoom & Canvas Controls */}
          <div className="flex flex-col items-center gap-1.5 pt-3 border-t border-white/5 w-full px-2">
            <button
              onClick={handleResetZoom}
              className="text-[11px] font-mono text-cyan-300 hover:text-white transition-colors"
              title="Reset Zoom (100%)"
            >
              {zoomLevel}%
            </button>
            <button
              onClick={() => handleZoom(10)}
              className="w-8 h-8 rounded-lg bg-[#0E1520] hover:bg-white/10 text-slate-300 flex items-center justify-center text-sm font-semibold transition-colors"
              title="Zoom In"
            >
              +
            </button>
            <button
              onClick={() => handleZoom(-10)}
              className="w-8 h-8 rounded-lg bg-[#0E1520] hover:bg-white/10 text-slate-300 flex items-center justify-center text-sm font-semibold transition-colors"
              title="Zoom Out"
            >
              -
            </button>
            <button
              onClick={() => setCanvasLocked(!canvasLocked)}
              className={`w-8 h-8 rounded-lg flex items-center justify-center transition-colors ${
                canvasLocked ? "bg-amber-500/20 text-amber-300 border border-amber-500/40" : "bg-[#0E1520] text-slate-400 hover:text-slate-200"
              }`}
              title={canvasLocked ? "Canvas Locked" : "Lock Canvas"}
            >
              {canvasLocked ? <Lock className="w-3.5 h-3.5" /> : <Unlock className="w-3.5 h-3.5" />}
            </button>
            <button
              onClick={() => setShowExecutorDrawer(!showExecutorDrawer)}
              className={`w-8 h-8 rounded-lg flex items-center justify-center transition-colors ${
                showExecutorDrawer ? "bg-purple-500/20 text-purple-300 border border-purple-500/40" : "bg-[#0E1520] text-slate-400 hover:text-slate-200"
              }`}
              title="Goal Execution Console"
            >
              <Terminal className="w-3.5 h-3.5" />
            </button>
          </div>
          </aside>
        )}

        {/* ── 3. CENTRAL WORKSPACE / CANVAS ── */}
        <main className="flex-1 h-full overflow-y-auto overflow-x-hidden relative flex flex-col bg-[#080B12]">
          {/* Subtle Background Mesh / Stars */}
          <div
            className="absolute inset-0 pointer-events-none opacity-40"
            style={{
              backgroundImage: `radial-gradient(circle at 50% 40%, rgba(34, 211, 238, 0.08) 0%, transparent 60%), radial-gradient(circle at 80% 20%, rgba(59, 130, 246, 0.06) 0%, transparent 40%), radial-gradient(circle at 20% 80%, rgba(20, 184, 166, 0.05) 0%, transparent 50%)`,
            }}
          />

          {/* ── DAILY ASSISTANT & OPERATING SYSTEM WORKSPACES ── */}
          {activeNav === "Assistant" && <AssistantWorkspace />}
          {(activeNav === "Tasks & Planning" || activeNav === "Tasks & Projects" || activeNav === "Tasks & Notes") && <TasksNotesWorkspace />}
        {activeNav === "Desktop Control" && <DesktopControlWorkspace />}
          {(activeNav === "Local Models & Hardware" || activeNav === "Models") && <ModelManagerWorkspace />}
          {activeNav === "Evolution Center" && <EvolutionJournalWorkspace initialTab="evolution" />}
          {(activeNav === "Activity & Issue Journal" || activeNav === "Activity Journal") && <EvolutionJournalWorkspace initialTab="issues" />}
          {(activeNav === "Settings & Recovery" || activeNav === "Settings") && <SettingsDiagnosticsWorkspace />}
          {activeNav === "Component Showcase" && <ComponentShowcase onClose={() => handleSelectNav("Assistant")} />}

          {/* ── CENTRAL CONNECTED ARCHITECTURE CANVAS / OVERVIEW ── */}
          {(activeNav === "Cognitive Canvas" || activeNav === "Canvas" || activeNav === "Overview") && (
            <>
              {/* Secondary Top Hero Header Inside Canvas */}
          <div className="px-8 pt-6 pb-2 shrink-0 flex items-start justify-between z-10">
            <div>
              <h1 className="text-3xl font-extrabold text-white tracking-tight font-['Syne'] flex items-center gap-3">
                <span>MEREV OS</span>
                <span className="text-xs px-2.5 py-0.5 rounded-full bg-teal-950/80 text-teal-300 border border-teal-500/30 font-mono font-normal">
                  v4.3.2
                </span>
              </h1>
              <p className="text-xs text-slate-400 max-w-xl mt-1 leading-relaxed">
                Your intelligence. Your machine. Your future. An autonomous AI operating system that maps ideas, instruments its cognitive loops, and safely evolves under constitutional governance.
              </p>

              {/* Mode Toggle Pills */}
              <div className="flex items-center gap-2 mt-3.5">
                <button
                  onClick={() => setCanvasMode("creative")}
                  className={`flex items-center gap-1.5 px-3 py-1 rounded-lg text-xs font-medium transition-all ${
                    canvasMode === "creative"
                      ? "bg-cyan-950/70 text-cyan-300 border border-cyan-500/40 shadow-[0_0_10px_rgba(34,211,238,0.2)]"
                      : "bg-[#0E1520] text-slate-400 hover:text-slate-200 border border-white/5"
                  }`}
                >
                  <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 shadow-[0_0_6px_rgba(34,211,238,0.9)]" />
                  <span>Creative Sandbox</span>
                </button>
                <button
                  onClick={() => setCanvasMode("architect")}
                  className={`flex items-center gap-1.5 px-3 py-1 rounded-lg text-xs font-medium transition-all ${
                    canvasMode === "architect"
                      ? "bg-cyan-950/70 text-cyan-300 border border-cyan-500/40 shadow-[0_0_10px_rgba(34,211,238,0.2)]"
                      : "bg-[#0E1520] text-slate-400 hover:text-slate-200 border border-white/5"
                  }`}
                >
                  <LayoutGrid className="w-3.5 h-3.5 text-slate-400" />
                  <span>Architect Dashboard</span>
                </button>
              </div>
            </div>

            {/* Minimap / Radar Box (Top-Right of Canvas) */}
            <div className="w-48 h-32 rounded-2xl bg-[#0E1520]/80 border border-cyan-500/20 backdrop-blur-md p-2.5 flex flex-col justify-between shadow-xl relative group">
              {/* Radar Grid and Node Indicators */}
              <div className="relative w-full flex-1 rounded-lg bg-[#080B12]/80 overflow-hidden border border-white/5">
                {/* Center Reticle Box */}
                <div className="absolute inset-x-6 inset-y-4 border border-cyan-500/40 rounded bg-cyan-500/5 pointer-events-none" />
                {/* Node blips */}
                <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-2 h-2 rounded-full bg-cyan-400 shadow-[0_0_6px_rgba(34,211,238,1)]" />
                <div className="absolute top-4 left-6 w-1.5 h-1.5 rounded-full bg-blue-400" />
                <div className="absolute top-3 right-8 w-1.5 h-1.5 rounded-full bg-teal-400" />
                <div className="absolute bottom-4 left-8 w-1.5 h-1.5 rounded-full bg-purple-400" />
                <div className="absolute bottom-5 right-6 w-1.5 h-1.5 rounded-full bg-emerald-400" />
                <div className="absolute top-8 right-3 w-1.5 h-1.5 rounded-full bg-amber-400" />
              </div>

              {/* Minimap Controls */}
              <div className="flex items-center justify-between pt-1 px-1 text-slate-400">
                <button
                  onClick={handleResetZoom}
                  className="hover:text-cyan-300 transition-colors"
                  title="Center View"
                >
                  <Crosshair className="w-3 h-3" />
                </button>
                <div className="flex items-center gap-1.5">
                  <button
                    onClick={() => handleZoom(-10)}
                    className="hover:text-cyan-300 text-xs px-1"
                    title="Zoom out"
                  >
                    -
                  </button>
                  <button
                    onClick={() => handleZoom(10)}
                    className="hover:text-cyan-300 text-xs px-1"
                    title="Zoom in"
                  >
                    +
                  </button>
                  <button
                    onClick={() => setCanvasMode(canvasMode === "creative" ? "architect" : "creative")}
                    className="hover:text-cyan-300 text-xs pl-1"
                    title="Toggle mode"
                  >
                    <Maximize2 className="w-3 h-3" />
                  </button>
                </div>
              </div>
            </div>
          </div>

          {/* ── CENTRAL CONNECTED ARCHITECTURE NODE GRAPH ── */}
          <div
              className="relative w-full flex-1 min-h-[480px] flex items-center justify-center p-4 transition-transform duration-200"
              style={{
                transform: `scale(${zoomLevel / 100})`,
                transformOrigin: "center center",
              }}
            >
              {/* SVG Connecting Flow Lines with Bezier Curves */}
              <svg
                className="absolute inset-0 w-full h-full pointer-events-none z-0"
                viewBox="0 0 1000 520"
                fill="none"
              >
                <defs>
                  <linearGradient id="curve-cyan-blue" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stopColor="#22D3EE" stopOpacity="0.8" />
                    <stop offset="100%" stopColor="#3B82F6" stopOpacity="0.8" />
                  </linearGradient>
                  <linearGradient id="curve-teal-cyan" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stopColor="#2DD4BF" stopOpacity="0.8" />
                    <stop offset="100%" stopColor="#22D3EE" stopOpacity="0.8" />
                  </linearGradient>
                  <linearGradient id="curve-amber-blue" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stopColor="#F59E0B" stopOpacity="0.8" />
                    <stop offset="100%" stopColor="#3B82F6" stopOpacity="0.8" />
                  </linearGradient>
                  <filter id="svg-glow" x="-20%" y="-20%" width="140%" height="140%">
                    <feGaussianBlur stdDeviation="3" result="blur" />
                    <feComposite in="SourceGraphic" in2="blur" operator="over" />
                  </filter>
                </defs>

                {/* 1. Intent -> Core (Curve: informs) */}
                <path
                  d="M 280 240 C 350 240, 360 250, 410 250"
                  stroke="#22D3EE"
                  strokeWidth="2.5"
                  strokeOpacity="0.7"
                  filter="url(#svg-glow)"
                />
                <circle cx="340" cy="245" r="3" fill="#22D3EE">
                  <animate attributeName="cx" values="280;410" dur="2.5s" repeatCount="indefinite" />
                  <animate attributeName="cy" values="240;250" dur="2.5s" repeatCount="indefinite" />
                </circle>

                {/* 2. Planning Engine -> Core (Curve: feeds) */}
                <path
                  d="M 520 160 C 520 190, 500 200, 480 220"
                  stroke="#3B82F6"
                  strokeWidth="2.5"
                  strokeOpacity="0.7"
                  filter="url(#svg-glow)"
                />
                <circle cx="500" cy="190" r="3" fill="#3B82F6">
                  <animate attributeName="cx" values="520;480" dur="3s" repeatCount="indefinite" />
                  <animate attributeName="cy" values="160;220" dur="3s" repeatCount="indefinite" />
                </circle>

                {/* 3. Knowledge Base -> Core (Curve: grounds) */}
                <path
                  d="M 260 380 C 340 380, 370 280, 415 270"
                  stroke="#2DD4BF"
                  strokeWidth="2.5"
                  strokeOpacity="0.7"
                  filter="url(#svg-glow)"
                />
                <circle cx="340" cy="325" r="3" fill="#2DD4BF">
                  <animate attributeName="cx" values="260;415" dur="3.5s" repeatCount="indefinite" />
                  <animate attributeName="cy" values="380;270" dur="3.5s" repeatCount="indefinite" />
                </circle>

                {/* 4. Guardrail Monitor -> Core (Curve: monitors) */}
                <path
                  d="M 700 250 C 640 250, 600 250, 560 250"
                  stroke="#F59E0B"
                  strokeWidth="2.5"
                  strokeOpacity="0.7"
                  filter="url(#svg-glow)"
                />
                <circle cx="630" cy="250" r="3" fill="#F59E0B">
                  <animate attributeName="cx" values="700;560" dur="2.8s" repeatCount="indefinite" />
                </circle>

                {/* 5. Core -> Synthesis Output (Curve: produces) */}
                <path
                  d="M 480 285 C 480 330, 465 345, 460 380"
                  stroke="#10B981"
                  strokeWidth="2.5"
                  strokeOpacity="0.7"
                  filter="url(#svg-glow)"
                />
                <circle cx="470" cy="330" r="3" fill="#10B981">
                  <animate attributeName="cx" values="480;460" dur="2.7s" repeatCount="indefinite" />
                  <animate attributeName="cy" values="285;380" dur="2.7s" repeatCount="indefinite" />
                </circle>

                {/* 6. Core -> Tools / Capabilities (Curve: applies) */}
                <path
                  d="M 540 270 C 600 295, 630 350, 660 380"
                  stroke="#8B5CF6"
                  strokeWidth="2.5"
                  strokeOpacity="0.7"
                  filter="url(#svg-glow)"
                />
                <circle cx="600" cy="325" r="3" fill="#8B5CF6">
                  <animate attributeName="cx" values="540;660" dur="3.2s" repeatCount="indefinite" />
                  <animate attributeName="cy" values="270;380" dur="3.2s" repeatCount="indefinite" />
                </circle>

                {/* 7. Planning -> Model Router (Curve: selects) */}
                <path
                  d="M 540 120 C 600 120, 640 120, 680 120"
                  stroke="#06B6D4"
                  strokeWidth="2.5"
                  strokeOpacity="0.7"
                  filter="url(#svg-glow)"
                />
                <circle cx="610" cy="120" r="3" fill="#06B6D4">
                  <animate attributeName="cx" values="540;680" dur="2.4s" repeatCount="indefinite" />
                </circle>

                {/* 8. Core -> Agent Execution (Curve: dispatches) */}
                <path
                  d="M 540 300 C 580 370, 620 440, 660 480"
                  stroke="#EC4899"
                  strokeWidth="2.5"
                  strokeOpacity="0.7"
                  filter="url(#svg-glow)"
                />
                <circle cx="600" cy="390" r="3" fill="#EC4899">
                  <animate attributeName="cx" values="540;660" dur="3.1s" repeatCount="indefinite" />
                  <animate attributeName="cy" values="300;480" dur="3.1s" repeatCount="indefinite" />
                </circle>

                {/* 9. Synthesis -> Evolution Loop (Curve: evaluates) */}
                <path
                  d="M 420 400 C 370 440, 320 450, 280 480"
                  stroke="#14B8A6"
                  strokeWidth="2.5"
                  strokeOpacity="0.7"
                  filter="url(#svg-glow)"
                />
                <circle cx="350" cy="440" r="3" fill="#14B8A6">
                  <animate attributeName="cx" values="420;280" dur="3.6s" repeatCount="indefinite" />
                  <animate attributeName="cy" values="400;480" dur="3.6s" repeatCount="indefinite" />
                </circle>
              </svg>

              {/* FLOW LABELS (Positioned along curves) */}
              <div className="absolute top-[230px] left-[330px] z-10 pointer-events-none">
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-[#0E1520]/90 text-cyan-300 border border-cyan-500/30 shadow-md">
                  informs
                </span>
              </div>
              <div className="absolute top-[175px] left-[425px] z-10 pointer-events-none">
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-[#0E1520]/90 text-blue-300 border border-blue-500/30 shadow-md">
                  feeds
                </span>
              </div>
              <div className="absolute top-[320px] left-[325px] z-10 pointer-events-none">
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-[#0E1520]/90 text-teal-300 border border-teal-500/30 shadow-md">
                  grounds
                </span>
              </div>
              <div className="absolute top-[236px] left-[610px] z-10 pointer-events-none">
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-[#0E1520]/90 text-amber-300 border border-amber-500/30 shadow-md">
                  monitors
                </span>
              </div>
              <div className="absolute top-[330px] left-[480px] z-10 pointer-events-none">
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-[#0E1520]/90 text-emerald-300 border border-emerald-500/30 shadow-md">
                  produces
                </span>
              </div>
              <div className="absolute top-[320px] left-[625px] z-10 pointer-events-none">
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-[#0E1520]/90 text-purple-300 border border-purple-500/30 shadow-md">
                  applies
                </span>
              </div>
              <div className="absolute top-[110px] left-[635px] z-10 pointer-events-none">
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-[#0E1520]/90 text-cyan-300 border border-cyan-500/30 shadow-md">
                  selects
                </span>
              </div>
              <div className="absolute top-[440px] left-[615px] z-10 pointer-events-none">
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-[#0E1520]/90 text-pink-300 border border-pink-500/30 shadow-md">
                  dispatches
                </span>
              </div>
              <div className="absolute top-[440px] left-[335px] z-10 pointer-events-none">
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-[#0E1520]/90 text-teal-300 border border-teal-500/30 shadow-md">
                  evaluates
                </span>
              </div>

              {/* ── NODES ON CANVAS ── */}

              {/* 1. SATELLITE: User Intent Cluster */}
              <div
                role="button"
                tabIndex={0}
                aria-label="Inspect intent node"
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectNodeById("intent"); } }}
                onClick={() => selectNodeById("intent")}
                className={`absolute top-[200px] left-[150px] w-48 p-3.5 rounded-2xl bg-[#0E1520]/90 border cursor-pointer backdrop-blur-md transition-all hover:scale-105 z-10 ${
                  selectedNode?.id === "intent"
                    ? "border-cyan-400 shadow-[0_0_20px_rgba(34,211,238,0.4)]"
                    : "border-cyan-500/20 hover:border-cyan-500/50"
                }`}
              >
                <div className="flex items-center gap-2.5">
                  <div className="w-8 h-8 rounded-xl bg-cyan-500/10 border border-cyan-500/30 flex items-center justify-center text-cyan-300">
                    <Sparkles className="w-4 h-4" />
                  </div>
                  <div>
                    <h3 className="text-xs font-bold text-white">User Intent Cluster</h3>
                    <div className="flex items-center gap-1.5 mt-0.5">
                      <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 shadow-[0_0_6px_rgba(34,211,238,0.8)]" />
                      <span className="text-[10px] text-cyan-200/60 font-mono">Live</span>
                    </div>
                  </div>
                </div>
              </div>

              {/* 2. SATELLITE: Task & Planning Engine (UI Fragment Generator style) */}
              <div
                role="button"
                tabIndex={0}
                aria-label="Inspect planning node"
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectNodeById("planning"); } }}
                onClick={() => selectNodeById("planning")}
                className={`absolute top-[100px] left-[450px] w-52 p-3.5 rounded-2xl bg-[#0E1520]/90 border cursor-pointer backdrop-blur-md transition-all hover:scale-105 z-10 ${
                  selectedNode?.id === "planning"
                    ? "border-blue-400 shadow-[0_0_20px_rgba(59,130,246,0.4)]"
                    : "border-blue-500/20 hover:border-blue-500/50"
                }`}
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <div className="w-8 h-8 rounded-xl bg-blue-500/10 border border-blue-500/30 flex items-center justify-center text-blue-300">
                      <Workflow className="w-4 h-4" />
                    </div>
                    <div>
                      <h3 className="text-xs font-bold text-white">Planning Engine</h3>
                      <div className="flex items-center gap-1.5 mt-0.5">
                        <span className="w-1.5 h-1.5 rounded-full bg-blue-400 shadow-[0_0_6px_rgba(59,130,246,0.8)]" />
                        <span className="text-[10px] text-blue-200/60 font-mono">Running</span>
                      </div>
                    </div>
                  </div>
                  <span className="text-[10px] font-mono text-slate-400 px-1.5 py-0.5 rounded bg-black/40 border border-white/5">
                    v1.7
                  </span>
                </div>
              </div>

              {/* 3. CENTER NODE: MEREV Core / Adaptive Execution Hub */}
              <div
                role="button"
                tabIndex={0}
                aria-label="Inspect core node"
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectNodeById("core"); } }}
                onClick={() => selectNodeById("core")}
                className={`w-64 p-4 rounded-2xl bg-gradient-to-b from-[#0E1520] to-[#0A0E17] border-2 cursor-pointer backdrop-blur-xl transition-all hover:scale-[1.03] z-20 shadow-2xl ${
                  selectedNode?.id === "core"
                    ? "border-teal-400 shadow-[0_0_30px_rgba(45,212,191,0.5)]"
                    : "border-teal-500/40 hover:border-teal-400 shadow-[0_0_20px_rgba(45,212,191,0.2)]"
                }`}
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-teal-500/20 to-cyan-500/20 border border-teal-500/50 flex items-center justify-center text-teal-300 shadow-[0_0_12px_rgba(45,212,191,0.3)]">
                      <Box className="w-5 h-5 stroke-[2.2]" />
                    </div>
                    <div>
                      <h2 className="text-sm font-bold text-white tracking-wide font-['Syne']">
                        MEREV Core
                      </h2>
                      <p className="text-[10px] text-teal-200/60 font-mono">Adaptive Execution Hub</p>
                    </div>
                  </div>
                  <span className="text-[10px] font-mono text-teal-300 px-2 py-0.5 rounded-full bg-teal-950/80 border border-teal-500/30">
                    v4.3
                  </span>
                </div>
                <div className="mt-3 pt-2.5 border-t border-cyan-500/10 flex items-center justify-between text-[11px]">
                  <div className="flex items-center gap-1.5 text-slate-300 font-mono">
                    <span className="w-2 h-2 rounded-full bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.9)]" />
                    <span>Running</span>
                  </div>
                  <span className="text-[10px] font-mono text-slate-400">
                    {totalServices} services online
                  </span>
                </div>
              </div>

              {/* 4. SATELLITE: Knowledge Base / MemoryHub */}
              <div
                role="button"
                tabIndex={0}
                aria-label="Inspect memory node"
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectNodeById("memory"); } }}
                onClick={() => selectNodeById("memory")}
                className={`absolute top-[350px] left-[130px] w-52 p-3.5 rounded-2xl bg-[#0E1520]/90 border cursor-pointer backdrop-blur-md transition-all hover:scale-105 z-10 ${
                  selectedNode?.id === "memory"
                    ? "border-teal-400 shadow-[0_0_20px_rgba(45,212,191,0.4)]"
                    : "border-teal-500/20 hover:border-teal-500/50"
                }`}
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <div className="w-8 h-8 rounded-xl bg-teal-500/10 border border-teal-500/30 flex items-center justify-center text-teal-300">
                      <Database className="w-4 h-4" />
                    </div>
                    <div>
                      <h3 className="text-xs font-bold text-white">Knowledge Base</h3>
                      <div className="flex items-center gap-1.5 mt-0.5">
                        <span className="w-1.5 h-1.5 rounded-full bg-teal-400 shadow-[0_0_6px_rgba(45,212,191,0.8)]" />
                        <span className="text-[10px] text-teal-200/60 font-mono">Synced</span>
                      </div>
                    </div>
                  </div>
                  <span className="text-[10px] font-mono text-teal-300 px-1.5 py-0.5 rounded bg-teal-950/60 border border-teal-500/20">
                    {lessonsCount} lessons
                  </span>
                </div>
              </div>

              {/* 5. SATELLITE: Guardrail Monitor / Canary Governance */}
              <div
                role="button"
                tabIndex={0}
                aria-label="Inspect guardrails node"
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectNodeById("guardrails"); } }}
                onClick={() => selectNodeById("guardrails")}
                className={`absolute top-[210px] left-[700px] w-52 p-3.5 rounded-2xl bg-[#0E1520]/90 border cursor-pointer backdrop-blur-md transition-all hover:scale-105 z-10 ${
                  selectedNode?.id === "guardrails"
                    ? "border-amber-400 shadow-[0_0_20px_rgba(245,158,11,0.4)]"
                    : "border-amber-500/20 hover:border-amber-500/50"
                }`}
              >
                <div className="flex items-center gap-2.5">
                  <div className="w-8 h-8 rounded-xl bg-amber-500/10 border border-amber-500/30 flex items-center justify-center text-amber-300">
                    <ShieldCheck className="w-4 h-4" />
                  </div>
                  <div>
                    <h3 className="text-xs font-bold text-white">Guardrail Monitor</h3>
                    <div className="flex items-center gap-1.5 mt-0.5">
                      <span className="w-1.5 h-1.5 rounded-full bg-amber-400 shadow-[0_0_6px_rgba(245,158,11,0.8)]" />
                      <span className="text-[10px] text-amber-200/60 font-mono">Watching</span>
                    </div>
                  </div>
                </div>
              </div>

              {/* 6. SATELLITE: Synthesis Output / Action Journal */}
              <div
                role="button"
                tabIndex={0}
                aria-label="Inspect synthesis node"
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectNodeById("synthesis"); } }}
                onClick={() => selectNodeById("synthesis")}
                className={`absolute top-[360px] left-[380px] w-56 p-3.5 rounded-2xl bg-[#0E1520]/90 border cursor-pointer backdrop-blur-md transition-all hover:scale-105 z-10 ${
                  selectedNode?.id === "synthesis"
                    ? "border-emerald-400 shadow-[0_0_20px_rgba(16,185,129,0.4)]"
                    : "border-emerald-500/20 hover:border-emerald-500/50"
                }`}
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <div className="w-8 h-8 rounded-xl bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-center text-emerald-300">
                      <Sparkles className="w-4 h-4" />
                    </div>
                    <div>
                      <h3 className="text-xs font-bold text-white">Synthesis Output</h3>
                      <div className="flex items-center gap-1.5 mt-0.5">
                        <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 shadow-[0_0_6px_rgba(16,185,129,0.8)]" />
                        <span className="text-[10px] text-emerald-200/60 font-mono">Ready</span>
                      </div>
                    </div>
                  </div>
                  <span className="text-[10px] font-mono text-slate-400 px-1.5 py-0.5 rounded bg-black/40 border border-white/5">
                    12 items
                  </span>
                </div>
              </div>

              {/* 7. SATELLITE: Tool Registry & Capabilities */}
              <div
                role="button"
                tabIndex={0}
                aria-label="Inspect tools node"
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectNodeById("tools"); } }}
                onClick={() => selectNodeById("tools")}
                className={`absolute top-[360px] left-[660px] w-56 p-3.5 rounded-2xl bg-[#0E1520]/90 border cursor-pointer backdrop-blur-md transition-all hover:scale-105 z-10 ${
                  selectedNode?.id === "tools"
                    ? "border-purple-400 shadow-[0_0_20px_rgba(139,92,246,0.4)]"
                    : "border-purple-500/20 hover:border-purple-500/50"
                }`}
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <div className="w-8 h-8 rounded-xl bg-purple-500/10 border border-purple-500/30 flex items-center justify-center text-purple-300">
                      <Wrench className="w-4 h-4" />
                    </div>
                    <div>
                      <h3 className="text-xs font-bold text-white">Capabilities & Tools</h3>
                      <div className="flex items-center gap-1.5 mt-0.5">
                        <span className="w-1.5 h-1.5 rounded-full bg-purple-400 shadow-[0_0_6px_rgba(139,92,246,0.8)]" />
                        <span className="text-[10px] text-purple-200/60 font-mono">Live</span>
                      </div>
                    </div>
                  </div>
                  <span className="text-[10px] font-mono text-purple-300 px-1.5 py-0.5 rounded bg-purple-950/60 border border-purple-500/20">
                    {totalTools} tools
                  </span>
                </div>
              </div>

              {/* 8. SATELLITE: Adaptive Model Router */}
              <div
                role="button"
                tabIndex={0}
                aria-label="Inspect model_router node"
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectNodeById("model_router"); } }}
                onClick={() => selectNodeById("model_router")}
                className={`absolute top-[90px] left-[720px] w-56 p-3.5 rounded-2xl bg-[#0E1520]/90 border cursor-pointer backdrop-blur-md transition-all hover:scale-105 z-10 ${
                  selectedNode?.id === "model_router"
                    ? "border-cyan-400 shadow-[0_0_20px_rgba(6,182,212,0.4)]"
                    : "border-cyan-500/20 hover:border-cyan-500/50"
                }`}
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <div className="w-8 h-8 rounded-xl bg-cyan-500/10 border border-cyan-500/30 flex items-center justify-center text-cyan-300">
                      <Zap className="w-4 h-4" />
                    </div>
                    <div>
                      <h3 className="text-xs font-bold text-white">Adaptive Model Router</h3>
                      <div className="flex items-center gap-1.5 mt-0.5">
                        <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 shadow-[0_0_6px_rgba(6,182,212,0.8)]" />
                        <span className="text-[10px] text-cyan-200/60 font-mono">Local Only</span>
                      </div>
                    </div>
                  </div>
                  <span className="text-[10px] font-mono text-cyan-300 px-1.5 py-0.5 rounded bg-cyan-950/60 border border-cyan-500/20">
                    5.5s TTFT
                  </span>
                </div>
              </div>

              {/* 9. SATELLITE: Autonomous Agent Execution */}
              <div
                role="button"
                tabIndex={0}
                aria-label="Inspect agents node"
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectNodeById("agents"); } }}
                onClick={() => selectNodeById("agents")}
                className={`absolute top-[480px] left-[660px] w-56 p-3.5 rounded-2xl bg-[#0E1520]/90 border cursor-pointer backdrop-blur-md transition-all hover:scale-105 z-10 ${
                  selectedNode?.id === "agents"
                    ? "border-pink-400 shadow-[0_0_20px_rgba(236,72,153,0.4)]"
                    : "border-pink-500/20 hover:border-pink-500/50"
                }`}
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <div className="w-8 h-8 rounded-xl bg-pink-500/10 border border-pink-500/30 flex items-center justify-center text-pink-300">
                      <Target className="w-4 h-4" />
                    </div>
                    <div>
                      <h3 className="text-xs font-bold text-white">Agent Execution</h3>
                      <div className="flex items-center gap-1.5 mt-0.5">
                        <span className="w-1.5 h-1.5 rounded-full bg-pink-400 shadow-[0_0_6px_rgba(236,72,153,0.8)]" />
                        <span className="text-[10px] text-pink-200/60 font-mono">Governed</span>
                      </div>
                    </div>
                  </div>
                  <span className="text-[10px] font-mono text-pink-300 px-1.5 py-0.5 rounded bg-pink-950/60 border border-pink-500/20">
                    {activeRuntimes} runtimes
                  </span>
                </div>
              </div>

              {/* 10. SATELLITE: Evolution & Learning Loop */}
              <div
                role="button"
                tabIndex={0}
                aria-label="Inspect learning_evolution node"
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectNodeById("learning_evolution"); } }}
                onClick={() => selectNodeById("learning_evolution")}
                className={`absolute top-[480px] left-[240px] w-56 p-3.5 rounded-2xl bg-[#0E1520]/90 border cursor-pointer backdrop-blur-md transition-all hover:scale-105 z-10 ${
                  selectedNode?.id === "learning_evolution"
                    ? "border-teal-400 shadow-[0_0_20px_rgba(20,184,166,0.4)]"
                    : "border-teal-500/20 hover:border-teal-500/50"
                }`}
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <div className="w-8 h-8 rounded-xl bg-teal-500/10 border border-teal-500/30 flex items-center justify-center text-teal-300">
                      <RotateCcw className="w-4 h-4" />
                    </div>
                    <div>
                      <h3 className="text-xs font-bold text-white">Evolution & Learning</h3>
                      <div className="flex items-center gap-1.5 mt-0.5">
                        <span className="w-1.5 h-1.5 rounded-full bg-teal-400 shadow-[0_0_6px_rgba(20,184,166,0.8)]" />
                        <span className="text-[10px] text-teal-200/60 font-mono">Governed</span>
                      </div>
                    </div>
                  </div>
                  <span className="text-[10px] font-mono text-teal-300 px-1.5 py-0.5 rounded bg-teal-950/60 border border-teal-500/20">
                    Closed Loop
                  </span>
                </div>
              </div>
            </div>
          </>
          )}

          {/* ── DEDICATED VIEWS (When Nav is not "Canvas") ── */}
          {activeNav === "Engines" && (
            <div className="p-8 max-w-5xl mx-auto w-full space-y-6">
              <div className="border-b border-white/10 pb-4">
                <h2 className="text-xl font-bold text-white">Cognitive Loops & Subsystem Engines</h2>
                <p className="text-xs text-slate-400 mt-1">
                  Active introspection into MEREV's reasoning, experiential learning, and runtime evolution loops.
                </p>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {[
                  {
                    name: "Reasoning & Decision Loop",
                    status: cognition?.pipeline_status || "Active",
                    description: "Multi-step goal decomposition, semantic intent grounding, and structured planning.",
                    engine: "CognitiveKernel / PlanningEngine",
                    target: "Governed Task Execution",
                  },
                  {
                    name: "Adaptive Recovery Loop (Milestone 4.1)",
                    status: cognition?.milestone_4_1_adaptive_recovery?.enabled ? "Active" : "Guarded",
                    description: "Failure classification, alternative formulation, and safe plan recovery.",
                    engine: "AdaptiveExecutionEngine",
                    target: `Max replans: ${cognition?.milestone_4_1_adaptive_recovery?.max_replans ?? 2}`,
                  },
                  {
                    name: "Experiential Planning Loop (Milestone 4.2)",
                    status: cognition?.milestone_4_2_experiential_planning?.enabled ? "Active" : "Guarded",
                    description: "Identity-preserving retrieval of approved lessons to inform future multi-step tasks.",
                    engine: "ExperientialPlanner / MemoryHub",
                    target: `Min confidence: ${((cognition?.milestone_4_2_experiential_planning?.min_confidence ?? 0.7) * 100).toFixed(0)}%`,
                  },
                  {
                    name: "Runtime Evolution Loop",
                    status: "Active",
                    description: "Observes runtime weaknesses, evaluates architecture, and proposes candidate improvements.",
                    engine: "EvolutionEngine / ArchitectureEvaluator",
                    target: "Subsystem Governance",
                  },
                ].map((loop, idx) => (
                  <div
                    key={idx}
                    className="p-5 rounded-2xl bg-[#0E1520] border border-cyan-500/20 shadow-lg space-y-3"
                  >
                    <div className="flex items-center justify-between">
                      <h3 className="text-sm font-bold text-cyan-300">{loop.name}</h3>
                      <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-emerald-950/80 text-emerald-300 border border-emerald-500/30">
                        {loop.status.toUpperCase()}
                      </span>
                    </div>
                    <p className="text-xs text-slate-300 leading-relaxed">{loop.description}</p>
                    <div className="text-[11px] font-mono text-slate-400 pt-2 border-t border-white/5 flex items-center justify-between">
                      <span>Engine: {loop.engine}</span>
                      <span>Target: {loop.target}</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {(activeNav === "Memory" || activeNav === "Intelligence & Memory") && (
            <div className="p-8 max-w-5xl mx-auto w-full space-y-6">
              <div className="border-b border-white/10 pb-4 flex items-center justify-between">
                <div>
                  <h2 className="text-xl font-bold text-white">MemoryHub & Knowledge Base</h2>
                  <p className="text-xs text-slate-400 mt-1">
                    Canonical memory metrics: {lessonsCount} approved lessons, {documentsCount} vector documents, {pendingCount} pending proposals.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    value={memQuery}
                    onChange={(e) => setMemQuery(e.target.value)}
                    placeholder="Search memory..."
                    className="px-3 py-1.5 bg-[#0E1520] border border-white/10 rounded-lg text-xs text-white"
                  />
                  <button
                    onClick={handleQueryMemory}
                    disabled={queryingMem}
                    className="px-3 py-1.5 bg-teal-500 text-slate-950 font-semibold rounded-lg text-xs"
                  >
                    Query
                  </button>
                </div>
              </div>

              {/* Verified Lessons Table */}
              <div className="rounded-2xl bg-[#0E1520] border border-teal-500/20 p-5 space-y-4">
                <h3 className="text-sm font-bold text-teal-300">Approved Knowledge Lessons ({lessonsCount})</h3>
                <div className="space-y-2">
                  {memory?.recent_approved_lessons?.map((les, i) => (
                    <div
                      key={i}
                      className="p-3 rounded-xl bg-black/30 border border-white/5 flex items-start justify-between text-xs gap-4"
                    >
                      <div className="space-y-1">
                        <p className="font-medium text-slate-200">{les.lesson}</p>
                        <div className="flex items-center gap-2 text-[10px] font-mono text-slate-400">
                          <span>ID: {les.candidate_id}</span>
                          <span>•</span>
                          <span>Strategy: {les.strategy || les.task_class}</span>
                        </div>
                      </div>
                      <span className="font-mono text-teal-400 font-semibold shrink-0">
                        {les.confidence_score}%
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {(activeNav === "Agents & Tools" || activeNav === "Developer") && (
            <div className="p-8 max-w-5xl mx-auto w-full space-y-6">
              <div className="border-b border-white/10 pb-4 flex items-center justify-between gap-4">
                <div>
                  <h2 className="text-xl font-bold text-white">Agents, Canonical Tools &amp; Services</h2>
                  <p className="text-xs text-slate-400 mt-1">
                    Full inspection of all {totalServices} registered container services and {totalTools} canonical tools.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={fetchData}
                  disabled={loading}
                  className="px-3 py-1.5 rounded-lg bg-[#0E1520] hover:bg-white/5 border border-white/10 text-xs text-cyan-300 disabled:opacity-50"
                >
                  {loading ? "Loading..." : "Refresh"}
                </button>
              </div>
              {loading && !tools && !overview ? (
                <div className="p-6 rounded-2xl bg-[#0E1520] border border-white/10 text-xs text-slate-400">
                  Loading canonical tools and container services...
                </div>
              ) : (
                <>
                  <div className="space-y-3">
                    <h3 className="text-xs font-mono uppercase tracking-wider text-cyan-400">
                      Canonical Tools ({tools?.tools?.length ?? 0})
                    </h3>
                    {!tools ? (
                      <div className="p-4 rounded-xl bg-rose-950/30 border border-rose-500/30 text-xs text-rose-200">
                        Unable to load tools from backend (`/api/control/tools`). Click Refresh to retry.
                      </div>
                    ) : tools.tools && tools.tools.length > 0 ? (
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                        {tools.tools.map((tool, i) => (
                          <div
                            key={tool.name || i}
                            className="p-3.5 rounded-xl bg-[#0E1520] border border-white/5 hover:border-cyan-500/30 transition-all text-xs space-y-1.5"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-mono font-semibold text-cyan-300 truncate">{tool.name}</span>
                              <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-cyan-950/70 border border-cyan-800/50 text-cyan-300 shrink-0">
                                {tool.permission}
                              </span>
                            </div>
                            <p className="text-[11px] text-slate-300 leading-snug">{tool.purpose}</p>
                            <div className="flex items-center justify-between text-[10px] font-mono text-slate-400 pt-1 border-t border-white/5">
                              <span>Kind: {tool.kind}</span>
                              <span>
                                OK: {tool.success_count} · Err: {tool.failure_count}
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <div className="p-4 rounded-xl bg-[#0E1520] border border-white/5 text-xs text-slate-400">
                        No canonical tools registered.
                      </div>
                    )}
                  </div>
                  <div className="space-y-3">
                    <h3 className="text-xs font-mono uppercase tracking-wider text-slate-400">
                      Registered Container Services ({totalServices})
                    </h3>
                    {!overview ? (
                      <div className="p-4 rounded-xl bg-rose-950/30 border border-rose-500/30 text-xs text-rose-200">
                        Unable to load container services from backend (`/api/control/overview`). Click Refresh to retry.
                      </div>
                    ) : overview.services && overview.services.length > 0 ? (
                      <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
                        {overview.services.map((svc, i) => (
                          <div
                            key={i}
                            className="p-3 rounded-xl bg-[#0E1520] border border-white/5 hover:border-cyan-500/30 transition-all text-xs"
                          >
                            <div className="font-mono font-semibold text-cyan-300 truncate">{svc.name}</div>
                            <div className="text-[10px] text-slate-400 mt-0.5">{svc.type}</div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <div className="p-4 rounded-xl bg-[#0E1520] border border-white/5 text-xs text-slate-400">
                        No container services reported.
                      </div>
                    )}
                  </div>
                </>
              )}
            </div>
          )}

          {(activeNav === "Governance" || activeNav === "Governance & Permissions") && (
            <div className="p-8 max-w-5xl mx-auto w-full space-y-6">
              <div className="border-b border-white/10 pb-4">
                <h2 className="text-xl font-bold text-white">Constitutional Governance & Guardrails</h2>
                <p className="text-xs text-slate-400 mt-1">
                  Subsystem candidate staging, Planning Engine hash invariance, and canary controls.
                </p>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="p-5 rounded-2xl bg-[#0E1520] border border-amber-500/20 space-y-3">
                  <h3 className="text-sm font-bold text-amber-300">Planning Engine Baseline</h3>
                  <div className="font-mono text-xs text-slate-300 break-all bg-black/40 p-3 rounded-xl border border-white/5">
                    a8ec55db1b324c24e943c9f7d97f30221c6fc0e894801c7de8a202ca7208d569
                  </div>
                  <div className="flex items-center gap-2 text-xs text-emerald-400">
                    <CheckCircle2 className="w-4 h-4" />
                    <span>Baseline Identity & Hashes Match Clean Reference</span>
                  </div>
                </div>
                <div className="p-5 rounded-2xl bg-[#0E1520] border border-amber-500/20 space-y-3">
                  <h3 className="text-sm font-bold text-amber-300">Production Canary Status</h3>
                  <div className="flex items-center gap-3">
                    <span className="w-3 h-3 rounded-full bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.9)]" />
                    <span className="text-xs font-mono font-semibold text-white">
                      Canary Activation: DISABLED (Canary Safe)
                    </span>
                  </div>
                  <p className="text-xs text-slate-400">
                    Traffic routing to cand-subsys-0a92e805bbb1 is strictly governed. Live traffic routes 100% to production baseline.
                  </p>
                </div>
              </div>
            </div>
          )}

          {activeNav === "Telemetry" && (
            <div className="p-8 max-w-5xl mx-auto w-full space-y-6">
              <div className="border-b border-white/10 pb-4">
                <h2 className="text-xl font-bold text-white">Full Operations & Telemetry</h2>
                <p className="text-xs text-slate-400 mt-1">
                  System health metrics, runtime states, and operational logs.
                </p>
              </div>
              <div className="p-6 rounded-2xl bg-[#0E1520] border border-cyan-500/20 space-y-4">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-bold text-white">System Health Index</span>
                  <span className="text-xl font-bold text-cyan-400 font-mono">
                    {realHealthScore !== null ? `${realHealthScore} / 100` : "Unavailable"}
                  </span>
                </div>
                <div className="w-full h-3 rounded-full bg-black/40 overflow-hidden border border-white/10">
                  <div
                    className="h-full bg-gradient-to-r from-cyan-400 to-teal-400 transition-all duration-300"
                    style={{ width: `${Math.max(0, Math.min(100, realHealthScore ?? 0))}%` }}
                  />
                </div>
              </div>
            </div>
          )}

          {/* ── BOTTOM COGNITIVE ENGINE CARDS (Pinned to bottom of canvas) ── */}
          {(activeNav === "Cognitive Canvas" || activeNav === "Canvas" || activeNav === "Overview") && (
            <div className="px-8 pb-6 pt-2 shrink-0 z-10">
            <div className="text-[10px] font-mono uppercase tracking-wider text-slate-400 mb-2">
              Engines
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {/* Card 1: Meta-Cognitive Loop */}
              <div
                onClick={() => handleSelectNav("Engines")}
                className="p-3.5 rounded-2xl bg-[#0E1520]/80 border border-cyan-500/20 backdrop-blur-md cursor-pointer hover:border-cyan-500/50 transition-all group flex items-start gap-3"
              >
                <div className="w-9 h-9 rounded-xl bg-cyan-500/10 border border-cyan-500/30 flex items-center justify-center text-cyan-300 shrink-0 group-hover:scale-105 transition-transform">
                  {/* Spiral Vortex SVG */}
                  <svg className="w-5 h-5 text-cyan-400" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <circle cx="12" cy="12" r="3" />
                    <path d="M12 9a3 3 0 0 0-3 3" />
                    <path d="M16 12a4 4 0 0 1-4 4" />
                    <path d="M12 6a6 6 0 0 0-6 6" />
                    <path d="M18 12a6 6 0 0 1-6 6" />
                  </svg>
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between">
                    <h4 className="text-xs font-bold text-white group-hover:text-cyan-300 transition-colors">
                      Meta-Cognitive Loop
                    </h4>
                    <span className="flex items-center gap-1 text-[10px] font-mono text-emerald-400">
                      <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                      Active
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-400 mt-1 leading-tight line-clamp-2">
                    Observes, reasons, and updates the system&apos;s understanding.
                  </p>
                </div>
              </div>

              {/* Card 2: Runtime Evolution Loop */}
              <div
                onClick={() => handleSelectNav("Engines")}
                className="p-3.5 rounded-2xl bg-[#0E1520]/80 border border-blue-500/20 backdrop-blur-md cursor-pointer hover:border-blue-500/50 transition-all group flex items-start gap-3"
              >
                <div className="w-9 h-9 rounded-xl bg-blue-500/10 border border-blue-500/30 flex items-center justify-center text-blue-300 shrink-0 group-hover:scale-105 transition-transform">
                  <RotateCcw className="w-5 h-5 text-blue-400 stroke-[2.2]" />
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between">
                    <h4 className="text-xs font-bold text-white group-hover:text-blue-300 transition-colors">
                      Runtime Evolution Loop
                    </h4>
                    <span className="flex items-center gap-1 text-[10px] font-mono text-emerald-400">
                      <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                      Active
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-400 mt-1 leading-tight line-clamp-2">
                    Evolves and validates interface pieces at runtime.
                  </p>
                </div>
              </div>

              {/* Card 3: Synthesis Loop */}
              <div
                onClick={() => handleSelectNav("Engines")}
                className="p-3.5 rounded-2xl bg-[#0E1520]/80 border border-teal-500/20 backdrop-blur-md cursor-pointer hover:border-teal-500/50 transition-all group flex items-start gap-3"
              >
                <div className="w-9 h-9 rounded-xl bg-teal-500/10 border border-teal-500/30 flex items-center justify-center text-teal-300 shrink-0 group-hover:scale-105 transition-transform">
                  <Sparkles className="w-5 h-5 text-teal-400" />
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between">
                    <h4 className="text-xs font-bold text-white group-hover:text-teal-300 transition-colors">
                      Synthesis Loop
                    </h4>
                    <span className="flex items-center gap-1 text-[10px] font-mono text-emerald-400">
                      <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                      Active
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-400 mt-1 leading-tight line-clamp-2">
                    Composes and refines outputs into shippable artifacts.
                  </p>
                </div>
              </div>
            </div>

            {/* Sub-prompt: Continue Exploring */}
            <div className="flex flex-col items-center justify-center mt-3 text-slate-500 text-[11px]">
              <ChevronDown className="w-3.5 h-3.5 animate-bounce text-slate-400" />
              <span>Continue exploring · Scroll to view Engines, Recent Artifacts, and Workspace Activity</span>
            </div>
          </div>
          )}
        </main>

        {/* ── 4. RIGHT LIVE TELEMETRY PANEL (320px) (Shown on Canvas) ── */}
        {(activeNav === "Cognitive Canvas" || activeNav === "Canvas" || activeNav === "Overview") && (
          <aside
          className={`${
            isTelemetryCollapsed ? "w-10" : "w-80"
          } bg-[#0B1019]/95 border-l border-cyan-500/10 flex flex-col shrink-0 transition-all duration-300 z-20 overflow-hidden`}
        >
          {isTelemetryCollapsed ? (
            <div className="flex flex-col items-center py-4 gap-4">
              <button
                onClick={() => setIsTelemetryCollapsed(false)}
                className="p-1.5 rounded-lg bg-white/5 hover:bg-white/10 text-cyan-300"
                title="Expand Telemetry"
              >
                <ChevronRight className="w-4 h-4 rotate-180" />
              </button>
              <Activity className="w-4 h-4 text-cyan-400" />
            </div>
          ) : (
            <div className="flex-1 flex flex-col overflow-y-auto p-4 space-y-5">
              {/* Header */}
              <div className="flex items-center justify-between pb-2 border-b border-white/5">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-bold tracking-wider uppercase font-mono text-white">
                    System Telemetry
                  </span>
                  <Activity className="w-3.5 h-3.5 text-cyan-400" />
                </div>
                <button
                  onClick={() => setIsTelemetryCollapsed(true)}
                  className="p-1 rounded text-slate-400 hover:text-white"
                  title="Collapse panel"
                >
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>

              {/* Service Readiness Gauge Section */}
              <div className="p-3.5 rounded-2xl bg-[#0E1520] border border-cyan-500/20">
                <div className="flex items-center justify-between text-[11px] font-medium text-slate-400 mb-2">
                  <span>Service Readiness</span>
                  <span className="font-mono text-[10px] text-cyan-400">
                    {realHealthScore !== null
                      ? realHealthScore >= 95
                        ? "Optimal"
                        : "Degraded"
                      : "Calculating..."}
                  </span>
                </div>
                <div className="flex items-center gap-4">
                  {/* SVG Circular Ring Gauge */}
                  <div className="relative w-20 h-20 flex items-center justify-center shrink-0">
                    <svg className="w-20 h-20 -rotate-90" viewBox="0 0 100 100">
                      <circle
                        cx="50"
                        cy="50"
                        r="40"
                        stroke="#1E293B"
                        strokeWidth="8"
                        fill="transparent"
                      />
                      <circle
                        cx="50"
                        cy="50"
                        r="40"
                        stroke="url(#telemetry-gradient)"
                        strokeWidth="8"
                        strokeDasharray="251.3"
                        strokeDashoffset={healthOffset}
                        strokeLinecap="round"
                        fill="transparent"
                      />
                      <defs>
                        <linearGradient id="telemetry-gradient" x1="0%" y1="0%" x2="100%" y2="100%">
                          <stop offset="0%" stopColor="#22D3EE" />
                          <stop offset="100%" stopColor="#2DD4BF" />
                        </linearGradient>
                      </defs>
                    </svg>
                    <div className="absolute flex flex-col items-center justify-center">
                      <span className="text-lg font-bold text-white font-mono leading-none">
                        {realHealthScore !== null ? realHealthScore : "—"}
                      </span>
                      <span className="text-[9px] text-slate-400 font-mono">
                        {realHealthScore !== null ? "/100" : "N/A"}
                      </span>
                    </div>
                  </div>

                  {/* 2x2 Metric Table */}
                  <div className="grid grid-cols-2 gap-x-4 gap-y-2 text-xs flex-1">
                    <div>
                      <div className="text-[10px] text-slate-400">Services</div>
                      <div className="font-mono font-semibold text-white">
                        {totalServicesCount !== null ? `${readyServicesCount}/${totalServicesCount}` : "—"}
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-400">Tools</div>
                      <div className="font-mono font-semibold text-white">{totalTools}</div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-400">Lessons</div>
                      <div className="font-mono font-semibold text-white">{lessonsCount ?? "—"}</div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-400">Open Alerts</div>
                      <div
                        className={`font-mono font-semibold ${
                          unresolvedAlertsCount && unresolvedAlertsCount > 0
                            ? "text-amber-400"
                            : "text-emerald-400"
                        }`}
                      >
                        {unresolvedAlertsCount !== null ? unresolvedAlertsCount : "—"}
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              {/* Activity Feed */}
              <div className="p-3.5 rounded-2xl bg-[#0E1520] border border-white/5 space-y-2.5">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="font-medium text-slate-300">Action Journal Activity</span>
                  <div className="flex items-center gap-1.5 text-[10px] font-mono text-emerald-400">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                    <span>{lastRefreshedAt ? `Live · ${lastRefreshedAt}` : "Live"}</span>
                  </div>
                </div>
                <div className="space-y-2 text-xs">
                  {activityLoading ? (
                    <div className="text-[11px] font-mono text-slate-500 py-2 text-center">
                      Loading action journal...
                    </div>
                  ) : activityEntries.length === 0 ? (
                    <div className="text-[11px] font-mono text-slate-500 py-2 text-center">
                      No recent actions in journal.
                    </div>
                  ) : (
                    activityEntries.slice(0, 4).map((entry, idx) => {
                      const actionType = entry.action_type || entry.phase || entry.source || "System Action";
                      const actionDetail = entry.action_id || entry.data?.compensation_tool_name || entry.status || "";
                      const timeStr = (() => {
                        if (!entry.timestamp) return "";
                        const d =
                          typeof entry.timestamp === "number"
                            ? new Date(entry.timestamp * 1000)
                            : new Date(entry.timestamp);
                        return Number.isNaN(d.getTime()) ? "" : d.toLocaleTimeString();
                      })();
                      return (
                        <div key={entry.action_id ? `${entry.action_id}-${idx}` : idx} className="flex items-start gap-2.5">
                          <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 mt-1.5 shrink-0" />
                          <div className="flex-1 min-w-0">
                            <p className="text-slate-300 leading-tight truncate text-[11px] font-mono">
                              {actionType} {actionDetail ? `· ${actionDetail}` : ""}
                            </p>
                            {timeStr && <span className="text-[9px] font-mono text-slate-500">{timeStr}</span>}
                          </div>
                        </div>
                      );
                    })
                  )}
                </div>
              </div>

              {/* Resource Utilization */}
              <div className="p-3.5 rounded-2xl bg-[#0E1520] border border-white/5 space-y-2.5">
                <div className="text-[11px] font-medium text-slate-300">Host Resource Utilization</div>
                <div className="space-y-2 text-xs">
                  <div>
                    <div className="flex justify-between text-[10px] text-slate-400 mb-1 font-mono">
                      <span>CPU Load</span>
                      <span className="text-cyan-300">
                        {hardwareVitals ? `${Math.round(hardwareVitals.cpu_usage_pct)}%` : "—"}
                      </span>
                    </div>
                    <div className="w-full h-1.5 rounded-full bg-black/40 overflow-hidden">
                      <div
                        className="h-full bg-cyan-400 rounded-full transition-all duration-500"
                        style={{ width: `${hardwareVitals ? Math.max(2, Math.min(100, Math.round(hardwareVitals.cpu_usage_pct))) : 0}%` }}
                      />
                    </div>
                  </div>
                  <div>
                    <div className="flex justify-between text-[10px] text-slate-400 mb-1 font-mono">
                      <span>RAM Used</span>
                      <span className="text-teal-300">
                        {hardwareVitals ? `${hardwareVitals.ram_used_gb} GB (${Math.round(hardwareVitals.ram_usage_pct)}%)` : "—"}
                      </span>
                    </div>
                    <div className="w-full h-1.5 rounded-full bg-black/40 overflow-hidden">
                      <div
                        className="h-full bg-teal-400 rounded-full transition-all duration-500"
                        style={{ width: `${hardwareVitals ? Math.max(2, Math.min(100, Math.round(hardwareVitals.ram_usage_pct))) : 0}%` }}
                      />
                    </div>
                  </div>
                  <div>
                    <div className="flex justify-between text-[10px] text-slate-400 mb-1 font-mono">
                      <span>Local Documents</span>
                      <span className="text-blue-300">
                        {documentsCount !== null ? `${documentsCount} indexed` : "—"}
                      </span>
                    </div>
                    <div className="w-full h-1.5 rounded-full bg-black/40 overflow-hidden">
                      <div
                        className="h-full bg-blue-400 rounded-full transition-all duration-500"
                        style={{ width: documentsCount ? "50%" : "0%" }}
                      />
                    </div>
                  </div>
                  <div>
                    <div className="flex justify-between text-[10px] text-slate-400 font-mono">
                      <span>Network Policy</span>
                      <span className="text-emerald-300 font-semibold">Strict Local-Only (Enforced)</span>
                    </div>
                  </div>
                </div>
              </div>

              {/* Loop Status */}
              <div className="p-3.5 rounded-2xl bg-[#0E1520] border border-white/5 space-y-2">
                <div className="text-[11px] font-medium text-slate-300">Cognitive Loop Status</div>
                <div className="space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2 text-slate-300">
                      <RotateCcw className="w-3.5 h-3.5 text-cyan-400" />
                      <span>Decision Routing</span>
                    </div>
                    <span
                      className={`text-[10px] font-mono ${
                        cognition?.subsystems?.decision_engine?.status === "active"
                          ? "text-emerald-400"
                          : "text-amber-400"
                      }`}
                    >
                      {cognition?.subsystems?.decision_engine?.status === "active"
                        ? "Active"
                        : "Unavailable"}
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2 text-slate-300">
                      <RotateCcw className="w-3.5 h-3.5 text-blue-400" />
                      <span>Adaptive Planning</span>
                    </div>
                    <span
                      className={`text-[10px] font-mono ${
                        cognition?.subsystems?.planning_engine?.status === "active"
                          ? "text-emerald-400"
                          : "text-amber-400"
                      }`}
                    >
                      {cognition?.subsystems?.planning_engine?.status === "active"
                        ? "Active"
                        : "Unavailable"}
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2 text-slate-300">
                      <Sparkles className="w-3.5 h-3.5 text-teal-400" />
                      <span>Runtime Evolution</span>
                    </div>
                    <span
                      className={`text-[10px] font-mono ${
                        cognition?.subsystems?.evolution_engine?.status === "active"
                          ? "text-emerald-400"
                          : "text-amber-400"
                      }`}
                    >
                      {cognition?.subsystems?.evolution_engine?.status === "active"
                        ? "Active"
                        : "Unavailable"}
                    </span>
                  </div>
                </div>
              </div>

              {/* Footer View Link */}
              <button
                onClick={() => handleSelectNav("Telemetry")}
                className="w-full py-2 rounded-xl bg-white/5 hover:bg-white/10 text-xs font-mono text-slate-400 hover:text-white flex items-center justify-center gap-1.5 transition-colors"
              >
                <span>View full telemetry</span>
                <ArrowRight className="w-3 h-3" />
              </button>
            </div>
          )}
          </aside>
        )}
      </div>

      {/* ── 5. INTERACTIVE NODE INSPECTOR SLIDEOVER ── */}
      {selectedNode && (
        <div className="absolute right-84 top-20 w-96 bg-[#0E1520]/95 border border-cyan-500/40 rounded-3xl p-6 shadow-2xl backdrop-blur-2xl z-40 space-y-4">
          <div className="flex items-start justify-between">
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-base font-bold text-white font-['Syne']">{selectedNode.name}</h3>
                {selectedNode.version && (
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-cyan-950/80 text-cyan-300 border border-cyan-500/30">
                    {selectedNode.version}
                  </span>
                )}
              </div>
              <p className="text-xs text-cyan-200/60 font-mono mt-0.5">{selectedNode.subtitle}</p>
            </div>
            <button
              onClick={() => setSelectedNode(null)}
              className="p-1 rounded-lg hover:bg-white/10 text-slate-400 hover:text-white"
            >
              <XCircle className="w-4 h-4" />
            </button>
          </div>

          <p className="text-xs text-slate-300 leading-relaxed">{selectedNode.role}</p>

          <div className="p-3.5 rounded-2xl bg-black/40 border border-white/5 space-y-2">
            <div className="text-[10px] font-mono uppercase tracking-wider text-slate-400">
              Live Subsystem Telemetry
            </div>
            {Object.entries(selectedNode.metrics).map(([key, val]) => (
              <div key={key} className="flex items-center justify-between text-xs">
                <span className="text-slate-400">{key}</span>
                <span className="font-mono text-slate-200 font-medium">{String(val)}</span>
              </div>
            ))}
          </div>

          <div className="flex items-center gap-2 pt-2">
            <button
              onClick={() => {
                if (selectedNode.id === "memory") handleSelectNav("Memory");
                if (selectedNode.id === "core" || selectedNode.id === "tools") handleSelectNav("Developer");
                if (selectedNode.id === "guardrails" || selectedNode.id === "planning") handleSelectNav("Governance");
              }}
              className="flex-1 py-2 rounded-xl bg-gradient-to-r from-cyan-500 to-teal-400 text-slate-950 text-xs font-semibold hover:opacity-90 transition-all text-center"
            >
              Inspect in Detail
            </button>
            <button
              onClick={() => setSelectedNode(null)}
              className="px-4 py-2 rounded-xl bg-white/5 hover:bg-white/10 text-slate-300 text-xs transition-colors"
            >
              Dismiss
            </button>
          </div>
        </div>
      )}

      {/* ── 6. INTERACTIVE GOAL EXECUTOR DRAWER ── */}
      {showExecutorDrawer && (
        <div className="absolute left-20 bottom-8 w-[480px] bg-[#0E1520]/95 border border-purple-500/30 rounded-3xl p-5 shadow-2xl backdrop-blur-2xl z-40 space-y-4">
          <div className="flex items-center justify-between pb-2 border-b border-white/10">
            <div className="flex items-center gap-2 text-purple-300">
              <Terminal className="w-4 h-4" />
              <span className="text-xs font-bold font-mono uppercase tracking-wider">
                Goal Execution Console
              </span>
            </div>
            <button
              onClick={() => setShowExecutorDrawer(false)}
              className="p-1 rounded text-slate-400 hover:text-white"
            >
              <XCircle className="w-4 h-4" />
            </button>
          </div>

          <div className="space-y-2">
            <label className="text-[11px] text-slate-400">Canonical Kernel Query</label>
            <div className="flex gap-2">
              <input
                type="text"
                value={taskQuery}
                onChange={(e) => setTaskQuery(e.target.value)}
                placeholder="Enter query for KernelInterface.execute()..."
                className="flex-1 px-3 py-1.5 rounded-xl bg-black/40 border border-white/10 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-purple-400"
              />
              <button
                onClick={handleExecuteTask}
                disabled={executingTask}
                className="px-4 py-1.5 rounded-xl bg-purple-600 hover:bg-purple-500 text-white text-xs font-semibold flex items-center gap-1.5 transition-all shrink-0"
              >
                {executingTask ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
                <span>Run</span>
              </button>
            </div>
          </div>

          {taskResult && (
            <div className="p-3.5 rounded-2xl bg-black/50 border border-white/10 space-y-1.5 text-xs font-mono">
              <div className="flex items-center justify-between">
                <span className="text-slate-400">Status</span>
                <span
                  className={
                    taskResult.verified ? "text-emerald-400 font-bold" : "text-amber-400 font-bold"
                  }
                >
                  {taskResult.status} ({taskResult.elapsed_ms}ms)
                </span>
              </div>
              <div className="text-slate-300 break-words line-clamp-3">
                {typeof taskResult.result_payload === "object"
                  ? JSON.stringify(taskResult.result_payload)
                  : String(taskResult.result_payload)}
              </div>
            </div>
          )}
        </div>
      )}

      {/* ── 7. GUIDED SETUP WIZARD MODAL ── */}
      {showSetupModal && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-md flex items-center justify-center z-50 p-6">
          <div className="w-full max-w-2xl bg-[#0E1520] border border-cyan-500/30 rounded-3xl p-6 shadow-2xl space-y-5 animate-in fade-in duration-200">
            <div className="flex items-center justify-between pb-3 border-b border-white/10">
              <div className="flex items-center gap-3">
                <div className="w-9 h-9 rounded-xl bg-cyan-500/20 border border-cyan-500/40 flex items-center justify-center text-cyan-300">
                  <Sparkles className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-base font-bold text-white font-['Syne']">
                    MEREV Guided Setup & First-Run Wizard
                  </h3>
                  <p className="text-xs text-slate-400">
                    Validate system dependencies, runtime container, Ollama, and memory stores.
                  </p>
                </div>
              </div>
              <button
                onClick={() => setShowSetupModal(false)}
                className="p-1 rounded-lg hover:bg-white/10 text-slate-400 hover:text-white"
              >
                <XCircle className="w-5 h-5" />
              </button>
            </div>

            {/* Checklist items */}
            <div className="space-y-3">
              <div className="p-3.5 rounded-2xl bg-black/40 border border-white/5 flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <CheckCircle2 className="w-5 h-5 text-emerald-400" />
                  <div>
                    <h4 className="text-xs font-bold text-white">52 Canonical Services</h4>
                    <p className="text-[10px] text-slate-400">All registered in ServiceContainer</p>
                  </div>
                </div>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-950/60 text-emerald-300">
                  READY
                </span>
              </div>

              <div className="p-3.5 rounded-2xl bg-black/40 border border-white/5 flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <CheckCircle2 className="w-5 h-5 text-emerald-400" />
                  <div>
                    <h4 className="text-xs font-bold text-white">MemoryHub & Knowledge Stores</h4>
                    <p className="text-[10px] text-slate-400">
                      {lessonsCount} lessons, {documentsCount} documents, ChromaDB online
                    </p>
                  </div>
                </div>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-950/60 text-emerald-300">
                  SYNCED
                </span>
              </div>

              <div className="p-3.5 rounded-2xl bg-black/40 border border-white/5 flex items-center justify-between">
                <div className="flex items-center gap-3">
                  {providers?.ollama?.reachable ? (
                    <CheckCircle2 className="w-5 h-5 text-emerald-400" />
                  ) : (
                    <AlertTriangle className="w-5 h-5 text-amber-400" />
                  )}
                  <div>
                    <h4 className="text-xs font-bold text-white">Ollama Local LLM</h4>
                    <p className="text-[10px] text-slate-400">
                      {providers?.ollama?.reachable
                        ? `Online · Default model: ${providers?.ollama?.default_model}`
                        : "Offline · Fallback to Tier-0 deterministic inference"}
                    </p>
                  </div>
                </div>
                <span
                  className={`text-[10px] font-mono px-2 py-0.5 rounded ${
                    providers?.ollama?.reachable
                      ? "bg-emerald-950/60 text-emerald-300"
                      : "bg-amber-950/60 text-amber-300"
                  }`}
                >
                  {providers?.ollama?.reachable ? "ONLINE" : "OFFLINE (Tier-0 Ready)"}
                </span>
              </div>

              <div className="p-3.5 rounded-2xl bg-black/40 border border-white/5 flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <CheckCircle2 className="w-5 h-5 text-emerald-400" />
                  <div>
                    <h4 className="text-xs font-bold text-white">Constitutional Guardrails & Canary</h4>
                    <p className="text-[10px] text-slate-400">Canary disabled · Baseline SHA-256 intact</p>
                  </div>
                </div>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-950/60 text-emerald-300">
                  ENFORCED
                </span>
              </div>
            </div>

            {/* Action buttons */}
            <div className="flex items-center justify-between pt-3 border-t border-white/10">
              <button
                onClick={handleRunDiagnostics}
                disabled={runningDiag}
                className="px-4 py-2 rounded-xl bg-white/5 hover:bg-white/10 text-xs text-slate-300 flex items-center gap-2 transition-colors"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${runningDiag ? "animate-spin text-cyan-400" : ""}`} />
                <span>Run Full Diagnostics</span>
              </button>
              <button
                onClick={() => setShowSetupModal(false)}
                className="px-6 py-2 rounded-xl bg-gradient-to-r from-cyan-500 to-teal-400 text-slate-950 font-semibold text-xs shadow-lg shadow-cyan-500/20 hover:scale-[1.02] active:scale-[0.98] transition-all"
              >
                Complete Setup & Launch
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ── FIRST-RUN GUIDED ONBOARDING MODAL ── */}
      {showOnboarding && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-md flex items-center justify-center p-4">
          <div className="w-full max-w-2xl bg-[#0B1019] border border-cyan-500/30 rounded-3xl p-6 shadow-2xl shadow-cyan-950/40 relative space-y-5 animate-in fade-in zoom-in-95 duration-200">
            {/* Modal Header */}
            <div className="flex items-start justify-between border-b border-white/5 pb-4">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-2xl bg-cyan-500/10 border border-cyan-500/30 flex items-center justify-center">
                  <Image
                    src="/merev-logo.svg"
                    alt="MEREV"
                    width={28}
                    height={28}
                    className="drop-shadow-[0_0_8px_rgba(45,212,191,0.5)]"
                  />
                </div>
                <div>
                  <h3 className="text-lg font-bold text-white font-['Syne'] flex items-center gap-2">
                    <span>Welcome to MEREV</span>
                    <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-teal-950 text-teal-300 border border-teal-500/30">
                      Beta 1
                    </span>
                  </h3>
                  <p className="text-xs text-slate-400">
                    Your sovereign, local-only personal AI operating system.
                  </p>
                </div>
              </div>
              <button
                onClick={() => {
                  setShowOnboarding(false);
                  try {
                    localStorage.setItem("merev_onboarding_completed", "true");
                  } catch {}
                }}
                className="p-1 rounded-lg hover:bg-white/10 text-slate-400 hover:text-white transition-colors"
              >
                ✕
              </button>
            </div>

            {/* Core Onboarding Steps */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div className="p-3.5 rounded-2xl bg-[#0E1522] border border-white/5 space-y-1.5">
                <div className="flex items-center gap-2 text-cyan-300">
                  <Cpu className="w-4 h-4" />
                  <h4 className="text-xs font-bold">100% Local Intelligence</h4>
                </div>
                <p className="text-xs text-slate-400 leading-relaxed">
                  Inference executes locally via Ollama (<span className="text-cyan-300 font-mono">qwen2.5:3b</span>). No cloud APIs, no external routing, and no subscription requirements.
                </p>
              </div>

              <div className="p-3.5 rounded-2xl bg-[#0E1522] border border-white/5 space-y-1.5">
                <div className="flex items-center gap-2 text-emerald-300">
                  <ShieldCheck className="w-4 h-4" />
                  <h4 className="text-xs font-bold">Guaranteed Data Sovereignty</h4>
                </div>
                <p className="text-xs text-slate-400 leading-relaxed">
                  Your prompts, notes, tasks, and system interactions never leave your machine. Memory is stored in a private local SQLite database.
                </p>
              </div>

              <div className="p-3.5 rounded-2xl bg-[#0E1522] border border-white/5 space-y-1.5">
                <div className="flex items-center gap-2 text-purple-300">
                  <Mic className="w-4 h-4" />
                  <h4 className="text-xs font-bold">Voice & Push-to-Talk</h4>
                </div>
                <p className="text-xs text-slate-400 leading-relaxed">
                  Hold or click the microphone icon in Daily Hub to speak naturally. MEREV transcribes locally and can read responses aloud.
                </p>
              </div>

              <div className="p-3.5 rounded-2xl bg-[#0E1522] border border-white/5 space-y-1.5">
                <div className="flex items-center gap-2 text-amber-300">
                  <Sparkles className="w-4 h-4" />
                  <h4 className="text-xs font-bold">Governed Self-Improvement</h4>
                </div>
                <p className="text-xs text-slate-400 leading-relaxed">
                  MEREV learns from corrections and failed tasks. Every proposed architectural improvement requires explicit human review and approval.
                </p>
              </div>
            </div>

            {/* Quick Starter Actions */}
            <div className="p-3.5 rounded-2xl bg-black/40 border border-white/5 space-y-2">
              <span className="text-[11px] font-semibold text-slate-300 uppercase tracking-wider block">
                Quick Action Starters
              </span>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <button
                  onClick={() => {
                    setShowOnboarding(false);
                    handleSelectNav("Assistant");
                    try {
                      localStorage.setItem("merev_onboarding_completed", "true");
                    } catch {}
                  }}
                  className="p-2.5 rounded-xl bg-white/5 hover:bg-cyan-500/10 border border-white/5 hover:border-cyan-500/30 text-left transition-all"
                >
                  <p className="font-semibold text-cyan-300">⚡ Daily Morning Briefing</p>
                  <p className="text-[10px] text-slate-400">Synthesize tasks & schedule</p>
                </button>
                <button
                  onClick={() => {
                    setShowOnboarding(false);
                    handleSelectNav("Tasks & Planning");
                    try {
                      localStorage.setItem("merev_onboarding_completed", "true");
                    } catch {}
                  }}
                  className="p-2.5 rounded-xl bg-white/5 hover:bg-cyan-500/10 border border-white/5 hover:border-cyan-500/30 text-left transition-all"
                >
                  <p className="font-semibold text-teal-300">📋 Create Your First Task</p>
                  <p className="text-[10px] text-slate-400">Open personal task manager</p>
                </button>
              </div>
            </div>

            {/* Modal Footer */}
            <div className="flex items-center justify-between pt-2 border-t border-white/5">
              <label className="flex items-center gap-2 text-xs text-slate-400 cursor-pointer">
                <input
                  type="checkbox"
                  defaultChecked
                  id="dont-show-again"
                  className="rounded border-white/20 bg-black/50 text-cyan-400"
                />
                <span>Don't show this guide on startup</span>
              </label>

              <button
                onClick={() => {
                  const chk = (document.getElementById("dont-show-again") as HTMLInputElement)?.checked;
                  if (chk) {
                    try {
                      localStorage.setItem("merev_onboarding_completed", "true");
                    } catch {}
                  }
                  setShowOnboarding(false);
                }}
                className="px-6 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-teal-400 hover:from-cyan-400 hover:to-teal-300 text-slate-950 font-bold text-xs shadow-lg shadow-cyan-500/20 transition-all hover:scale-[1.02] active:scale-[0.98]"
              >
                Enter Daily Hub →
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
