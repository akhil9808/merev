"use client";

import React, { useState, useEffect } from "react";
import { api } from "@/lib/utils/api";
import {
  Sparkles,
  Zap,
  Shield,
  Activity,
  CheckCircle2,
  XCircle,
  Clock,
  Play,
  RotateCcw,
  RefreshCw,
  Search,
  Filter,
  ArrowRight,
  AlertTriangle,
  FileCode,
  Layers,
  ChevronRight,
} from "lucide-react";

interface EvolutionJournalWorkspaceProps {
  initialTab?: "evolution" | "issues" | "journal";
}

/**
 * Validates and formats timestamps safely for user display (DEF-02).
 * Returns null for missing, null, undefined, or unparseable timestamps.
 */
export function formatTimestamp(ts?: string | number | null): string | null {
  if (ts === null || ts === undefined || ts === "") return null;
  const parsed = new Date(ts);
  if (isNaN(parsed.getTime())) return null;
  return parsed.toLocaleString();
}

/**
 * Safe, reusable renderer for structured proposal specifications (DEF-01).
 * Safely handles strings, arrays, dictionary objects, null/undefined, and malformed inputs.
 * Never renders raw [object Object] and avoids React fatal child crashes.
 */
export function ProposalSpecRenderer({
  spec,
  description,
  targetFile,
}: {
  spec: any;
  description?: string;
  targetFile?: string;
}) {
  const narrative =
    typeof description === "string" && description.trim()
      ? description.trim()
      : typeof spec === "string" && spec.trim()
      ? spec.trim()
      : typeof spec === "object" && spec !== null && typeof spec.improvement === "string" && spec.improvement.trim()
      ? spec.improvement.trim()
      : null;

  const isObject = typeof spec === "object" && spec !== null && !Array.isArray(spec);
  const target = isObject ? (spec.target_system || targetFile) : targetFile;
  const capability = isObject && spec.capability && spec.capability !== "none" ? spec.capability : null;
  const executionMode = isObject && spec.execution_mode ? spec.execution_mode : null;
  const source = isObject && spec.source ? spec.source : null;

  const excludedKeys = new Set(["improvement", "target_system", "capability", "execution_mode", "source", "metadata"]);
  const extraKeys = isObject ? Object.keys(spec).filter((k) => !excludedKeys.has(k)) : [];

  return (
    <div className="space-y-2 text-xs">
      <p className="text-slate-300 leading-relaxed">
        {narrative || "Autonomous improvement suggestion synthesized from execution outcomes."}
      </p>

      {(target || capability || executionMode || source || Array.isArray(spec)) && (
        <div className="flex flex-wrap items-center gap-1.5 pt-1">
          {target && (
            <span className="inline-flex items-center gap-1 text-[10px] font-mono px-2 py-0.5 rounded-md bg-white/5 border border-white/10 text-cyan-300">
              <FileCode className="w-3 h-3 text-cyan-400 shrink-0" />
              <span>Target: {String(target)}</span>
            </span>
          )}
          {capability && (
            <span className="inline-flex items-center gap-1 text-[10px] font-mono px-2 py-0.5 rounded-md bg-white/5 border border-white/10 text-purple-300">
              <Zap className="w-3 h-3 text-purple-400 shrink-0" />
              <span>Cap: {String(capability)}</span>
            </span>
          )}
          {executionMode && (
            <span className="inline-flex items-center gap-1 text-[10px] font-mono px-2 py-0.5 rounded-md bg-white/5 border border-white/10 text-slate-300">
              <Layers className="w-3 h-3 text-slate-400 shrink-0" />
              <span>Mode: {String(executionMode)}</span>
            </span>
          )}
          {source && (
            <span className="inline-flex items-center gap-1 text-[10px] font-mono px-2 py-0.5 rounded-md bg-white/5 border border-white/10 text-emerald-300">
              <Sparkles className="w-3 h-3 text-emerald-400 shrink-0" />
              <span>Source: {String(source)}</span>
            </span>
          )}
          {Array.isArray(spec) && (
            <span className="inline-flex items-center gap-1 text-[10px] font-mono px-2 py-0.5 rounded-md bg-white/5 border border-white/10 text-amber-300">
              <span>Items: {spec.map((item) => (typeof item === "object" ? JSON.stringify(item) : String(item))).join(", ")}</span>
            </span>
          )}
        </div>
      )}

      {extraKeys.length > 0 && (
        <div className="flex flex-wrap gap-1.5 pt-1">
          {extraKeys.map((k) => {
            const val = spec[k];
            const strVal = typeof val === "object" ? JSON.stringify(val) : String(val);
            return (
              <span
                key={k}
                className="text-[10px] font-mono px-2 py-0.5 rounded-md bg-black/40 border border-white/5 text-slate-400"
              >
                {k}: {strVal}
              </span>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default function EvolutionJournalWorkspace({
  initialTab = "evolution",
}: EvolutionJournalWorkspaceProps) {
  const [subTab, setSubTab] = useState<"evolution" | "issues" | "journal">(initialTab);

  // Evolution state
  const [proposals, setProposals] = useState<any[]>([]);
  const [loadingProposals, setLoadingProposals] = useState<boolean>(true);
  const [generatingProposal, setGeneratingProposal] = useState<boolean>(false);
  const [experimentResult, setExperimentResult] = useState<any | null>(null);
  const [runningExperiment, setRunningExperiment] = useState<string | null>(null);

  // Issues Journal state
  const [issues, setIssues] = useState<any[]>([]);
  const [loadingIssues, setLoadingIssues] = useState<boolean>(true);
  const [issueFilter, setIssueFilter] = useState<"all" | "unresolved" | "resolved">("all");
  const [issueSearch, setIssueSearch] = useState<string>("");
  const [selectedIssueToResolve, setSelectedIssueToResolve] = useState<any | null>(null);
  const [resolutionNotes, setResolutionNotes] = useState<string>("");
  const [resolvingIssue, setResolvingIssue] = useState<boolean>(false);

  // Journal state
  const [journalEntries, setJournalEntries] = useState<any[]>([]);
  const [loadingJournal, setLoadingJournal] = useState<boolean>(true);
  const [phaseFilter, setPhaseFilter] = useState<string>("all");
  const [journalSearch, setJournalSearch] = useState<string>("");

  useEffect(() => {
    loadProposals();
    loadIssues();
    loadJournal();
  }, []);

  useEffect(() => {
    if (initialTab) {
      setSubTab(initialTab);
    }
  }, [initialTab]);

  const loadIssues = async () => {
    setLoadingIssues(true);
    try {
      const res = await api.getIssues();
      setIssues(res.issues || []);
    } catch (err) {
      console.error("Failed to load issues journal:", err);
    } finally {
      setLoadingIssues(false);
    }
  };

  const handleResolveIssue = async (issueId: string) => {
    if (!issueId) return;
    setResolvingIssue(true);
    try {
      await api.resolveIssue(issueId, resolutionNotes || "Resolved by operator in Control Center");
      setSelectedIssueToResolve(null);
      setResolutionNotes("");
      await loadIssues();
    } catch (err) {
      console.error("Failed to resolve issue:", err);
    } finally {
      setResolvingIssue(false);
    }
  };

  const loadProposals = async () => {
    setLoadingProposals(true);
    try {
      const res = await api.getEvolutionProposals();
      setProposals(res.proposals || []);
    } catch (err) {
      console.error("Failed to load evolution proposals:", err);
    } finally {
      setLoadingProposals(false);
    }
  };

  const loadJournal = async () => {
    setLoadingJournal(true);
    try {
      const res = await api.getActivityJournal(100);
      setJournalEntries(res.entries || []);
    } catch (err) {
      console.error("Failed to load activity journal:", err);
    } finally {
      setLoadingJournal(false);
    }
  };

  const handleReview = async (id: string, status: string) => {
    try {
      await api.reviewEvolutionProposal(id, status, `User manual review: ${status}`);
      await loadProposals();
    } catch (err) {
      console.error("Failed to review proposal:", err);
    }
  };

  const handleGenerateProposal = async () => {
    setGeneratingProposal(true);
    try {
      await api.generateEvolutionProposal();
      await loadProposals();
    } catch (err) {
      console.error("Failed to generate proposal:", err);
    } finally {
      setGeneratingProposal(false);
    }
  };

  const handleRunExperiment = async (id: string) => {
    setRunningExperiment(id);
    try {
      const res = await api.runEvolutionExperiment(id);
      setExperimentResult(res);
    } catch (err) {
      console.error("Failed to run experiment:", err);
    } finally {
      setRunningExperiment(null);
    }
  };

  // Filter journal entries
  const filteredJournal = journalEntries.filter((e) => {
    const matchesPhase = phaseFilter === "all" || e.phase === phaseFilter;
    const matchesSearch =
      !journalSearch ||
      JSON.stringify(e).toLowerCase().includes(journalSearch.toLowerCase());
    return matchesPhase && matchesSearch;
  });

  const unresolvedCount = issues.filter((i) => !i.resolved).length;
  const filteredIssues = issues.filter((i) => {
    const matchesStatus =
      issueFilter === "all" ||
      (issueFilter === "unresolved" && !i.resolved) ||
      (issueFilter === "resolved" && i.resolved);
    const matchesSearch =
      !issueSearch ||
      JSON.stringify(i).toLowerCase().includes(issueSearch.toLowerCase());
    return matchesStatus && matchesSearch;
  });

  return (
    <div className="flex-1 flex flex-col bg-[#070B11] overflow-hidden text-slate-200">
      {/* Top Header & Sub-Tab Bar */}
      <div className="h-14 px-6 border-b border-white/5 bg-[#090E17]/80 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1.5 p-1 rounded-xl bg-black/40 border border-white/5">
            <button
              onClick={() => setSubTab("evolution")}
              className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-2 transition-all ${
                subTab === "evolution"
                  ? "bg-cyan-950/70 text-cyan-300 border border-cyan-500/40 shadow-[0_0_12px_rgba(34,211,238,0.2)]"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
              <span>Evolution Center</span>
              <span className="text-[10px] font-mono px-1.5 py-0.2 rounded bg-black/50 text-cyan-300">
                {proposals.length}
              </span>
            </button>

            <button
              onClick={() => setSubTab("issues")}
              className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-2 transition-all ${
                subTab === "issues"
                  ? "bg-amber-950/70 text-amber-300 border border-amber-500/40 shadow-[0_0_12px_rgba(245,158,11,0.2)]"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <AlertTriangle className="w-3.5 h-3.5 text-amber-400" />
              <span>Issue & Feedback Journal</span>
              <span className={`text-[10px] font-mono px-1.5 py-0.2 rounded ${
                unresolvedCount > 0 ? "bg-amber-500/20 text-amber-300 font-bold" : "bg-black/50 text-slate-400"
              }`}>
                {unresolvedCount > 0 ? `${unresolvedCount} active` : issues.length}
              </span>
            </button>

            <button
              onClick={() => setSubTab("journal")}
              className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-2 transition-all ${
                subTab === "journal"
                  ? "bg-teal-950/70 text-teal-300 border border-teal-500/40 shadow-[0_0_12px_rgba(20,184,166,0.2)]"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <Activity className="w-3.5 h-3.5 text-teal-400" />
              <span>Activity Journal</span>
              <span className="text-[10px] font-mono px-1.5 py-0.2 rounded bg-black/50 text-teal-300">
                {journalEntries.length}
              </span>
            </button>
          </div>
        </div>

        <div className="flex items-center gap-3">
          {subTab === "evolution" ? (
            <button
              onClick={handleGenerateProposal}
              disabled={generatingProposal}
              className="flex items-center gap-2 px-3.5 py-1.5 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold transition-all shadow-[0_0_15px_rgba(34,211,238,0.3)] disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${generatingProposal ? "animate-spin" : ""}`} />
              <span>Synthesize Improvement Suggestion</span>
            </button>
          ) : subTab === "issues" ? (
            <button
              onClick={loadIssues}
              disabled={loadingIssues}
              className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 text-slate-300 text-xs transition-colors"
              title="Refresh issues"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loadingIssues ? "animate-spin text-amber-400" : ""}`} />
              <span>Refresh Issues</span>
            </button>
          ) : (
            <button
              onClick={loadJournal}
              disabled={loadingJournal}
              className="p-2 rounded-xl bg-white/5 hover:bg-white/10 text-slate-300 transition-colors"
              title="Refresh journal"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loadingJournal ? "animate-spin text-teal-400" : ""}`} />
            </button>
          )}
        </div>
      </div>

      {/* ───────────────────────────────────────────────────────────── */}
      {/* SUB-VIEW 1: EVOLUTION CENTER & SUGGESTION INBOX               */}
      {/* ───────────────────────────────────────────────────────────── */}
      {subTab === "evolution" && (
        <div className="flex-1 overflow-y-auto p-6 space-y-6 max-w-6xl mx-auto w-full">
          {/* Header Description */}
          <div className="flex items-center justify-between pb-3 border-b border-white/5">
            <div>
              <h2 className="text-lg font-bold text-white flex items-center gap-2">
                <span>Autonomous Self-Improvement & Governance</span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-emerald-950/80 text-emerald-300 border border-emerald-500/30">
                  Governed Sandbox
                </span>
              </h2>
              <p className="text-xs text-slate-400 mt-1">
                Inspect capability gaps detected by MEREV, review suggested enhancements, run isolated sandbox experiments, and approve bounded tool promotions.
              </p>
            </div>
          </div>

          {/* Experiment Result Banner */}
          {experimentResult && (
            <div className="p-4 rounded-2xl bg-gradient-to-r from-emerald-950/60 to-cyan-950/60 border border-emerald-500/30 space-y-2 animate-in fade-in">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-emerald-300 flex items-center gap-1.5">
                  <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                  Sandbox Experiment Passed: {experimentResult.proposal_id}
                </span>
                <span className="text-[10px] font-mono text-emerald-400">
                  Delta: {experimentResult.performance_delta}
                </span>
              </div>
              <div className="grid grid-cols-4 gap-2 text-[11px] font-mono text-slate-300 pt-1">
                <div>Isolation: <span className="text-emerald-400">{experimentResult.sandbox_isolation}</span></div>
                <div>Static Checks: <span className="text-emerald-400">{experimentResult.static_checks}</span></div>
                <div>Security: <span className="text-emerald-400">{experimentResult.security_boundary}</span></div>
                <div>Promotion: <span className="text-cyan-300">Ready for Human Approval</span></div>
              </div>
            </div>
          )}

          {/* Proposals Grid */}
          <div className="space-y-3">
            <div className="text-xs font-mono uppercase tracking-wider text-slate-400">
              Suggestion Inbox & Proposal Queue ({proposals.length})
            </div>

            {loadingProposals ? (
              <div className="p-12 text-center text-xs text-slate-500">
                Loading self-improvement suggestions...
              </div>
            ) : proposals.length === 0 ? (
              <div className="p-12 rounded-2xl bg-[#0E1520] border border-white/5 text-center text-xs text-slate-500">
                No active improvement proposals in inbox.
              </div>
            ) : (
              proposals.map((prop, idx) => {
                const pid = prop.proposal_id || prop.id || `prop-${idx}`;
                const status = prop.status || "pending_review";
                const isApproved = status === "approved";
                const isRejected = status === "rejected";

                return (
                  <div
                    key={pid}
                    className="p-4 rounded-2xl bg-[#0E1520] border border-white/10 hover:border-cyan-500/30 transition-all space-y-3"
                  >
                    <div className="flex items-start justify-between gap-4">
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <h3 className="text-sm font-semibold text-white">
                            {(typeof prop.title === "string" && prop.title.trim()) ||
                              (typeof prop.spec === "object" && prop.spec !== null && typeof prop.spec.improvement === "string" && prop.spec.improvement.trim()) ||
                              (typeof prop.description === "string" && prop.description.slice(0, 60)) ||
                              pid}
                          </h3>
                          <span
                            className={`text-[10px] font-mono px-2 py-0.5 rounded-full border ${
                              isApproved
                                ? "bg-emerald-950/80 text-emerald-300 border-emerald-500/40"
                                : isRejected
                                ? "bg-red-950/80 text-red-300 border-red-500/40"
                                : "bg-amber-950/80 text-amber-300 border-amber-500/40"
                            }`}
                          >
                            {status.toUpperCase()}
                          </span>
                          {prop.risk_level && (
                            <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-white/5 text-slate-400">
                              Risk: {prop.risk_level}
                            </span>
                          )}
                        </div>
                        <div className="mt-2">
                          <ProposalSpecRenderer
                            spec={prop.spec}
                            description={prop.description}
                            targetFile={prop.target_file}
                          />
                        </div>
                      </div>

                      {/* Action Buttons */}
                      <div className="flex items-center gap-2 shrink-0">
                        <button
                          onClick={() => handleRunExperiment(pid)}
                          disabled={runningExperiment === pid}
                          className="px-3 py-1.5 rounded-xl bg-purple-950/80 hover:bg-purple-900 border border-purple-500/30 text-purple-300 text-xs font-semibold flex items-center gap-1.5 transition-all"
                        >
                          <Play className={`w-3.5 h-3.5 ${runningExperiment === pid ? "animate-spin" : ""}`} />
                          <span>Run Sandbox Test</span>
                        </button>
                        <button
                          onClick={() => handleReview(pid, "approved")}
                          disabled={isApproved}
                          className="px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-40 text-white text-xs font-semibold flex items-center gap-1 transition-all"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          <span>Approve</span>
                        </button>
                        <button
                          onClick={() => handleReview(pid, "rejected")}
                          disabled={isRejected}
                          className="px-3 py-1.5 rounded-xl bg-red-950/80 hover:bg-red-900 border border-red-500/30 text-red-300 text-xs font-semibold flex items-center gap-1 transition-all"
                        >
                          <XCircle className="w-3.5 h-3.5" />
                          <span>Reject</span>
                        </button>
                      </div>
                    </div>

                    {prop.expected_benefit && (
                      <div className="text-[11px] font-mono text-cyan-300/80 bg-cyan-950/30 border border-cyan-800/30 rounded-xl px-3 py-1.5 flex items-center gap-2">
                        <Zap className="w-3 h-3 text-cyan-400 shrink-0" />
                        <span>Expected Benefit: {prop.expected_benefit}</span>
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}

      {/* ───────────────────────────────────────────────────────────── */}
      {/* SUB-VIEW 2: ISSUE & FEEDBACK JOURNAL                          */}
      {/* ───────────────────────────────────────────────────────────── */}
      {subTab === "issues" && (
        <div className="flex-1 flex flex-col p-6 max-w-6xl mx-auto w-full space-y-4 overflow-hidden">
          {/* Header & Metrics Strip */}
          <div className="flex items-start justify-between pb-3 border-b border-white/5 shrink-0">
            <div>
              <h2 className="text-lg font-bold text-white flex items-center gap-2">
                <span>Issue & Feedback Journal</span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-amber-950/80 text-amber-300 border border-amber-500/30">
                  Audit Trail
                </span>
              </h2>
              <p className="text-xs text-slate-400 mt-1 max-w-3xl">
                Persistent, inspectable log of system anomalies, degraded execution states, and user feedback.
                Each entry records what occurred, the underlying root cause, and MEREV's actionable recommendation.
              </p>
            </div>

            {/* Quick Metrics */}
            <div className="flex items-center gap-3">
              <div className="px-3 py-1.5 rounded-xl bg-[#0E1520] border border-white/5 text-center">
                <div className="text-[10px] text-slate-500 uppercase font-mono">Total Issues</div>
                <div className="text-sm font-bold text-white font-mono">{issues.length}</div>
              </div>
              <div className="px-3 py-1.5 rounded-xl bg-amber-950/30 border border-amber-500/30 text-center">
                <div className="text-[10px] text-amber-300 uppercase font-mono">Unresolved</div>
                <div className="text-sm font-bold text-amber-400 font-mono">{unresolvedCount}</div>
              </div>
            </div>
          </div>

          {/* Filters and Search Bar */}
          <div className="flex items-center justify-between gap-4 shrink-0">
            <div className="flex items-center gap-2">
              <span className="text-xs text-slate-400 font-mono">Status:</span>
              {(["all", "unresolved", "resolved"] as const).map((status) => (
                <button
                  key={status}
                  onClick={() => setIssueFilter(status)}
                  className={`px-3 py-1 rounded-lg text-xs font-medium capitalize transition-all ${
                    issueFilter === status
                      ? "bg-amber-950 text-amber-300 border border-amber-500/40 font-semibold"
                      : "bg-[#0E1520] text-slate-400 hover:text-slate-200 border border-white/5"
                  }`}
                >
                  {status}
                </button>
              ))}
            </div>

            <div className="relative w-72">
              <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                value={issueSearch}
                onChange={(e) => setIssueSearch(e.target.value)}
                placeholder="Search issues, symptoms, root cause..."
                className="w-full pl-9 pr-3 py-1.5 rounded-xl bg-black/40 border border-white/10 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-amber-500"
              />
            </div>
          </div>

          {/* Issues List */}
          <div className="flex-1 overflow-y-auto space-y-3 pr-1">
            {loadingIssues ? (
              <div className="p-12 text-center text-xs text-slate-500">Loading issue journal...</div>
            ) : filteredIssues.length === 0 ? (
              <div className="p-12 rounded-2xl bg-[#0E1520] border border-white/5 text-center text-xs text-slate-500">
                No matching issues in journal. All operations nominal.
              </div>
            ) : (
              filteredIssues.map((issue) => {
                const isCrit = issue.severity === "critical";
                const isHigh = issue.severity === "high";
                const isMed = issue.severity === "medium";
                const isResolved = issue.resolved;

                return (
                  <div
                    key={issue.id}
                    className={`p-4 rounded-2xl bg-[#0E1520]/90 border transition-all ${
                      isResolved
                        ? "border-white/5 opacity-80"
                        : isCrit
                        ? "border-red-500/40 bg-red-950/10"
                        : isHigh
                        ? "border-amber-500/40 bg-amber-950/10"
                        : "border-cyan-500/20"
                    }`}
                  >
                    {/* Top Row: Severity, Title, Component, Timestamp, Resolve Action */}
                    <div className="flex items-start justify-between gap-4">
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-mono uppercase font-bold tracking-wider ${
                              isCrit
                                ? "bg-red-950 text-red-300 border border-red-500/40"
                                : isHigh
                                ? "bg-amber-950 text-amber-300 border border-amber-500/40"
                                : isMed
                                ? "bg-blue-950 text-blue-300 border border-blue-500/40"
                                : "bg-slate-800 text-slate-300 border border-slate-700"
                            }`}
                          >
                            {issue.severity || "info"}
                          </span>
                          <span className="text-xs font-mono px-2 py-0.5 rounded bg-black/40 text-cyan-300 border border-cyan-500/20">
                            {issue.component || "system"}
                          </span>
                          <h3 className="text-sm font-semibold text-white">{issue.title}</h3>
                        </div>
                        <div className="text-[11px] font-mono text-slate-500">
                          {issue.id}{formatTimestamp(issue.timestamp) ? ` · ${formatTimestamp(issue.timestamp)}` : ""}
                        </div>
                      </div>

                      {/* Status / Resolution button */}
                      <div>
                        {isResolved ? (
                          <span className="flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-950/70 text-emerald-300 border border-emerald-500/30 text-xs font-medium">
                            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                            <span>Resolved</span>
                          </span>
                        ) : (
                          <button
                            onClick={() => setSelectedIssueToResolve(issue)}
                            className="px-3 py-1 rounded-xl bg-amber-600 hover:bg-amber-500 text-slate-950 text-xs font-semibold shadow-md transition-all"
                          >
                            Resolve Issue
                          </button>
                        )}
                      </div>
                    </div>

                    {/* Explanatory Triad: What, Why, Recommendation */}
                    <div className="mt-3.5 grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
                      <div className="p-3 rounded-xl bg-black/30 border border-white/5 space-y-1">
                        <div className="text-[10px] uppercase font-mono text-slate-400 font-semibold flex items-center gap-1.5">
                          <AlertTriangle className="w-3 h-3 text-amber-400" />
                          <span>What Happened</span>
                        </div>
                        <p className="text-slate-300 leading-relaxed text-[11px]">{issue.what_happened}</p>
                      </div>

                      <div className="p-3 rounded-xl bg-black/30 border border-white/5 space-y-1">
                        <div className="text-[10px] uppercase font-mono text-slate-400 font-semibold flex items-center gap-1.5">
                          <Layers className="w-3 h-3 text-blue-400" />
                          <span>Why It Happened</span>
                        </div>
                        <p className="text-slate-300 leading-relaxed text-[11px]">{issue.why_it_happened}</p>
                      </div>

                      <div className="p-3 rounded-xl bg-black/30 border border-cyan-500/20 space-y-1 bg-cyan-950/10">
                        <div className="text-[10px] uppercase font-mono text-cyan-300 font-semibold flex items-center gap-1.5">
                          <Sparkles className="w-3 h-3 text-cyan-400" />
                          <span>MEREV Recommendation</span>
                        </div>
                        <p className="text-cyan-200/90 leading-relaxed text-[11px]">{issue.recommendation}</p>
                      </div>
                    </div>

                    {/* Resolved notes if already resolved */}
                    {isResolved && issue.resolution_notes && (
                      <div className="mt-2.5 px-3 py-1.5 rounded-xl bg-emerald-950/20 border border-emerald-500/20 text-[11px] font-mono text-emerald-300/80">
                        Resolution Notes{formatTimestamp(issue.resolved_at) ? ` (${formatTimestamp(issue.resolved_at)})` : ""}: {issue.resolution_notes}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>

          {/* Resolve Issue Modal Dialog */}
          {selectedIssueToResolve && (
            <div className="fixed inset-0 bg-black/70 backdrop-blur-sm z-50 flex items-center justify-center p-4">
              <div className="w-full max-w-md rounded-2xl bg-[#0E1520] border border-amber-500/30 p-5 space-y-4 shadow-2xl">
                <div className="flex items-center justify-between border-b border-white/10 pb-3">
                  <h3 className="text-sm font-bold text-white flex items-center gap-2">
                    <CheckCircle2 className="w-4 h-4 text-amber-400" />
                    <span>Resolve Issue: {selectedIssueToResolve.title}</span>
                  </h3>
                  <button
                    onClick={() => setSelectedIssueToResolve(null)}
                    className="text-slate-400 hover:text-white text-xs font-mono"
                  >
                    ✕
                  </button>
                </div>

                <div className="space-y-1.5">
                  <label className="text-xs text-slate-400 font-mono">Operator Resolution Notes</label>
                  <textarea
                    rows={3}
                    value={resolutionNotes}
                    onChange={(e) => setResolutionNotes(e.target.value)}
                    placeholder="Describe how the issue was verified, fixed, or mitigated..."
                    className="w-full p-2.5 rounded-xl bg-black/40 border border-white/10 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-amber-500"
                  />
                </div>

                <div className="flex items-center justify-end gap-2 pt-2">
                  <button
                    onClick={() => setSelectedIssueToResolve(null)}
                    className="px-3 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 text-xs text-slate-300"
                  >
                    Cancel
                  </button>
                  <button
                    onClick={() => handleResolveIssue(selectedIssueToResolve.id)}
                    disabled={resolvingIssue}
                    className="px-4 py-1.5 rounded-xl bg-amber-600 hover:bg-amber-500 text-slate-950 text-xs font-semibold disabled:opacity-50"
                  >
                    {resolvingIssue ? "Saving..." : "Confirm Resolution"}
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* ───────────────────────────────────────────────────────────── */}
      {/* SUB-VIEW 3: DURABLE ACTIVITY JOURNAL                          */}
      {/* ───────────────────────────────────────────────────────────── */}
      {subTab === "journal" && (
        <div className="flex-1 flex flex-col p-6 max-w-6xl mx-auto w-full space-y-4 overflow-hidden">
          {/* Filters Bar */}
          <div className="flex items-center justify-between gap-4 shrink-0">
            <div className="flex items-center gap-2">
              <span className="text-xs text-slate-400 font-mono">Phase Filter:</span>
              {["all", "execution_succeeded", "authorized", "execution_failed", "confirmed"].map((phase) => (
                <button
                  key={phase}
                  onClick={() => setPhaseFilter(phase)}
                  className={`px-2.5 py-1 rounded-lg text-xs font-mono transition-all ${
                    phaseFilter === phase
                      ? "bg-teal-950 text-teal-300 border border-teal-500/40"
                      : "bg-[#0E1520] text-slate-400 hover:text-slate-200 border border-white/5"
                  }`}
                >
                  {phase}
                </button>
              ))}
            </div>

            <div className="relative w-64">
              <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                value={journalSearch}
                onChange={(e) => setJournalSearch(e.target.value)}
                placeholder="Search action journal..."
                className="w-full pl-9 pr-3 py-1.5 rounded-xl bg-black/40 border border-white/10 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-teal-500"
              />
            </div>
          </div>

          {/* Journal Entries List */}
          <div className="flex-1 overflow-y-auto space-y-2 pr-1">
            {loadingJournal ? (
              <div className="p-12 text-center text-xs text-slate-500">Loading action journal...</div>
            ) : filteredJournal.length === 0 ? (
              <div className="p-12 rounded-2xl bg-[#0E1520] border border-white/5 text-center text-xs text-slate-500">
                No matching journal entries.
              </div>
            ) : (
              filteredJournal.map((entry, idx) => {
                const phase = entry.phase || "unknown";
                const isSuccess = phase.includes("succeeded");
                const isFailed = phase.includes("failed");

                return (
                  <div
                    key={idx}
                    className="p-3 rounded-xl bg-[#0E1520]/80 border border-white/5 hover:border-teal-500/20 font-mono text-xs flex items-center justify-between gap-4 transition-all"
                  >
                    <div className="flex items-center gap-3">
                      <span
                        className={`w-2 h-2 rounded-full ${
                          isSuccess ? "bg-emerald-400" : isFailed ? "bg-red-400" : "bg-cyan-400"
                        }`}
                      />
                      <span className="text-slate-300 font-semibold">{entry.action_id || "action"}</span>
                      <span
                        className={`px-2 py-0.5 rounded text-[10px] ${
                          isSuccess
                            ? "bg-emerald-950 text-emerald-300 border border-emerald-800/40"
                            : isFailed
                            ? "bg-red-950 text-red-300 border border-red-800/40"
                            : "bg-black/50 text-slate-400 border border-white/5"
                        }`}
                      >
                        {phase}
                      </span>
                    </div>

                    <div className="flex items-center gap-4 text-slate-500 text-[11px]">
                      <span>seq #{entry.sequence}</span>
                      <span>
                        {(() => {
                          if (!entry.observed_at_utc) return "";
                          const d = new Date(entry.observed_at_utc);
                          return Number.isNaN(d.getTime()) ? "Unknown time" : d.toLocaleTimeString();
                        })()}
                      </span>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}
    </div>
  );
}
