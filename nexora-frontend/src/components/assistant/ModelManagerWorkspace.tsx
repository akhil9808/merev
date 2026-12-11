"use client";

import React, { useState, useEffect } from "react";
import {
  api,
  ModelCatalogItem,
  ModelBenchmarkResult,
} from "@/lib/utils/api";
import {
  Cpu,
  Zap,
  CheckCircle2,
  AlertTriangle,
  Play,
  RotateCcw,
  Layers,
  HardDrive,
  Activity,
  ShieldAlert,
  Server,
  Sparkles,
} from "lucide-react";

export default function ModelManagerWorkspace() {
  const [catalog, setCatalog] = useState<ModelCatalogItem[]>([]);
  const [activeModel, setActiveModel] = useState<string>("qwen2.5:3b");
  const [loadingCatalog, setLoadingCatalog] = useState<boolean>(true);

  // Benchmarking state
  const [selectedBenchmarkModel, setSelectedBenchmarkModel] = useState<string>("qwen2.5:3b");
  const [benchmarking, setBenchmarking] = useState<boolean>(false);
  const [benchmarkResult, setBenchmarkResult] = useState<ModelBenchmarkResult | null>(null);

  // Unload state
  const [unloading, setUnloading] = useState<boolean>(false);
  const [unloadMessage, setUnloadMessage] = useState<string>("");

  useEffect(() => {
    loadCatalog();
  }, []);

  const loadCatalog = async () => {
    setLoadingCatalog(true);
    try {
      const res = await api.getModelsCatalog();
      setCatalog(res.models || []);
      if (res.active_model) {
        setActiveModel(res.active_model);
      }
    } catch (err) {
      console.error("Failed to load models catalog:", err);
    } finally {
      setLoadingCatalog(false);
    }
  };

  const handleSelectModel = async (modelName: string) => {
    try {
      const res = await api.selectModel(modelName, true);
      setActiveModel(res.active_model);
      loadCatalog();
    } catch (err) {
      console.error("Failed to select model:", err);
    }
  };

  const handleRunBenchmark = async () => {
    if (!selectedBenchmarkModel) return;
    setBenchmarking(true);
    setBenchmarkResult(null);
    try {
      const res = await api.benchmarkModel(selectedBenchmarkModel, 25);
      setBenchmarkResult(res.benchmark);
    } catch (err) {
      console.error("Benchmark error:", err);
    } finally {
      setBenchmarking(false);
    }
  };

  const handleUnloadModels = async () => {
    setUnloading(true);
    try {
      const res = await api.unloadModels();
      setUnloadMessage(`Successfully evicted ${res.count} model(s) from system RAM.`);
      setTimeout(() => setUnloadMessage(""), 4000);
      loadCatalog();
    } catch (err) {
      console.error("Failed to unload models:", err);
    } finally {
      setUnloading(false);
    }
  };

  return (
    <div className="flex flex-col w-full h-[calc(100vh-64px)] bg-[#070B11] text-slate-200 overflow-hidden p-6 space-y-6">
      {/* Header Banner */}
      <div className="flex items-center justify-between bg-[#0E1523] border border-white/5 p-4 rounded-2xl shadow-lg">
        <div>
          <div className="flex items-center gap-2">
            <Cpu className="w-5 h-5 text-cyan-400" />
            <h2 className="text-sm font-bold text-slate-100">Local Model Lifecycle & Benchmarking</h2>
          </div>
          <p className="text-xs text-slate-400 mt-1">
            MEREV operates with 12 locally installed Ollama models. Select active models, benchmark real performance, and evict idle models to prevent RAM paging.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={handleUnloadModels}
            disabled={unloading}
            className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-rose-500/10 hover:bg-rose-500/20 border border-rose-500/30 text-rose-300 text-xs font-medium transition-all"
            title="Evict idle models from RAM using Ollama keep_alive: 0"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <span>{unloading ? "Unloading..." : "Reclaim RAM (Unload All)"}</span>
          </button>
        </div>
      </div>

      {unloadMessage && (
        <div className="p-3 rounded-xl bg-emerald-950/40 border border-emerald-500/40 text-emerald-300 text-xs font-mono">
          {unloadMessage}
        </div>
      )}

      {/* Main Grid: Catalog (Left) + Benchmark Tool (Right) */}
      <div className="flex-1 flex gap-6 overflow-hidden">
        {/* Left: Model Catalog */}
        <div className="flex-1 flex flex-col border border-white/5 bg-[#090E17]/60 rounded-2xl p-4 overflow-hidden shadow-lg">
          <div className="flex items-center justify-between pb-3 mb-3 border-b border-white/5 text-xs">
            <span className="font-semibold text-slate-200">
              Installed Models Catalog ({catalog.length} Available)
            </span>
            <span className="text-[11px] font-mono text-cyan-400">
              Active: {activeModel}
            </span>
          </div>

          <div className="flex-1 overflow-y-auto space-y-2.5 pr-1">
            {loadingCatalog ? (
              <div className="p-8 text-center text-xs text-slate-500">Scanning local models...</div>
            ) : (
              catalog.map((m) => {
                const isActive = m.name === activeModel;
                return (
                  <div
                    key={m.name}
                    className={`p-3 rounded-xl border transition-all ${
                      isActive
                        ? "bg-cyan-500/10 border-cyan-500/40 shadow-[0_0_15px_rgba(34,211,238,0.15)]"
                        : "bg-[#0E1522] border-white/5 hover:border-white/10"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-xs text-slate-100">{m.name}</span>
                        {isActive && (
                          <span className="px-2 py-0.5 rounded-full bg-cyan-950 border border-cyan-800 text-cyan-300 text-[10px] font-mono">
                            ACTIVE
                          </span>
                        )}
                      </div>

                      <div className="flex items-center gap-2">
                        {/* Suitability Badge */}
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold ${
                            m.suitability === "OPTIMAL"
                              ? "bg-emerald-950 border border-emerald-800 text-emerald-300"
                              : m.suitability === "TIGHT"
                              ? "bg-amber-950 border border-amber-800 text-amber-300"
                              : "bg-rose-950 border border-rose-800 text-rose-300"
                          }`}
                        >
                          {m.suitability}
                        </span>

                        {!isActive && (
                          <button
                            onClick={() => handleSelectModel(m.name)}
                            className="px-2.5 py-1 rounded-lg bg-white/5 hover:bg-cyan-500/20 border border-white/10 hover:border-cyan-500/30 text-xs text-slate-300 hover:text-cyan-200 transition-all font-mono"
                          >
                            Activate
                          </button>
                        )}
                      </div>
                    </div>

                    <div className="grid grid-cols-4 gap-2 mt-2 pt-2 border-t border-white/5 text-[11px] font-mono text-slate-400">
                      <div>
                        <span className="text-slate-600 block text-[9px] uppercase">Size:</span>
                        <span>{m.size_gb} GB</span>
                      </div>
                      <div>
                        <span className="text-slate-600 block text-[9px] uppercase">Parameters:</span>
                        <span>{m.parameter_size || "Unknown"}</span>
                      </div>
                      <div>
                        <span className="text-slate-600 block text-[9px] uppercase">Family:</span>
                        <span>{m.family || "GGUF"}</span>
                      </div>
                      <div>
                        <span className="text-slate-600 block text-[9px] uppercase">Fit Note:</span>
                        <span className="truncate block" title={m.suitability_note}>{m.suitability_note}</span>
                      </div>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* Right: Real Benchmark Panel */}
        <div className="w-80 flex flex-col border border-white/5 bg-[#090E17]/60 rounded-2xl p-4 shadow-lg space-y-4">
          <div className="flex items-center gap-2 pb-2 border-b border-white/5">
            <Zap className="w-4 h-4 text-amber-400" />
            <h3 className="text-xs font-semibold text-slate-200">Real Model Benchmarking</h3>
          </div>

          <p className="text-xs text-slate-400 leading-relaxed">
            Run a standardized 25-token inference test to measure actual latency and tokens/second on this host machine.
          </p>

          <div>
            <label className="block text-[11px] text-slate-400 mb-1">Target Model:</label>
            <select
              value={selectedBenchmarkModel}
              onChange={(e) => setSelectedBenchmarkModel(e.target.value)}
              className="w-full py-2 px-2.5 rounded-lg bg-black/40 border border-white/10 text-xs text-slate-200 focus:outline-none"
            >
              {catalog.map((m) => (
                <option key={m.name} value={m.name}>
                  {m.name} ({m.size_gb} GB)
                </option>
              ))}
            </select>
          </div>

          <button
            onClick={handleRunBenchmark}
            disabled={benchmarking}
            className="w-full py-2 px-3 rounded-xl bg-gradient-to-r from-amber-500 to-orange-600 hover:from-amber-400 hover:to-orange-500 disabled:opacity-50 text-white font-medium text-xs shadow-[0_0_15px_rgba(245,158,11,0.2)] transition-all flex items-center justify-center gap-1.5"
          >
            <Play className="w-3.5 h-3.5 fill-white" />
            <span>{benchmarking ? "Executing Benchmark..." : "Run Test Benchmark"}</span>
          </button>

          {/* Benchmark Results Display */}
          {benchmarkResult && (
            <div className="p-3.5 rounded-xl bg-[#0E1522] border border-amber-500/30 space-y-2 text-xs font-mono">
              <div className="flex justify-between text-slate-400 text-[11px]">
                <span>Speed:</span>
                <span className="font-bold text-amber-300">
                  {benchmarkResult.tokens_per_second} tok/s
                </span>
              </div>
              <div className="flex justify-between text-slate-400 text-[11px]">
                <span>Total Latency:</span>
                <span className="text-slate-200">{benchmarkResult.total_latency_seconds}s</span>
              </div>
              <div className="flex justify-between text-slate-400 text-[11px]">
                <span>Tokens Generated:</span>
                <span className="text-slate-200">{benchmarkResult.tokens_generated}</span>
              </div>
              <div className="flex justify-between text-slate-400 text-[11px]">
                <span>Memory Fit:</span>
                <span className="text-emerald-400">{benchmarkResult.memory_tier_fit}</span>
              </div>
              <div className="pt-2 border-t border-white/5 text-[10px] text-slate-400">
                <span className="text-slate-600 block">Sample Output:</span>
                <p className="mt-1 italic truncate">{benchmarkResult.response_sample}...</p>
              </div>
            </div>
          )}

          {/* Hardware Diagnostic Note */}
          <div className="p-3 rounded-xl bg-cyan-950/30 border border-cyan-800/40 text-[11px] text-slate-400 space-y-1">
            <span className="font-bold text-cyan-300 block">Host Inference Architecture</span>
            <p>
              Inference is currently executed using the AMD Ryzen 7 5800H CPU.
              The 3B model class (qwen2.5:3b) executes at ~11.5 tok/s without memory contention.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
