"use client";

import React, { useState, useEffect, useRef } from "react";
import dynamic from "next/dynamic";
import { CognitiveZoomProvider } from "@/store/useCognitiveZoom";
import { api } from "@/lib/utils/api";

const BrainScene = dynamic(() => import("../brain/BrainScene"), { ssr: false });

const SPARKLINE_SEEDS: Record<string, number[]> = {
  neural: [3,7,5,9,2,8,6,4,10,3,7,5,8,2,9,5,7,3,8,6], latency: [5,6,4,7,5,6,5,4,6,5,7,4,6,5,5,6,4,5,7,5],
  nodes: [4,6,8,5,7,9,6,8,4,7,5,9,6,8,7,5,9,6,7,8], pathways: [7,5,8,4,6,9,3,7,5,8,6,4,9,5,7,3,8,6,5,7],
};

function Sparkline({ color, id }: { color: string; id: string }) {
  const seed = SPARKLINE_SEEDS[id] ?? SPARKLINE_SEEDS.neural;
  const [pts, setPts] = useState<number[]>(seed);
  useEffect(() => { const t = setInterval(() => setPts(p => [...p.slice(1), Math.random() * 10 + 2]), 500); return () => clearInterval(t); }, []);
  const w = 62, h = 18; const min = Math.min(...pts), max = Math.max(...pts); const range = max - min || 1;
  const d = pts.map((v, i) => `${i === 0 ? "M" : "L"} ${(i / (pts.length - 1)) * w} ${h - ((v - min) / range) * h}`).join(" ");
  return <svg width={w} height={h} style={{ display: "block", overflow: "visible", marginTop: 4 }}><path d={d} stroke={color} strokeWidth="1.2" fill="none" opacity="0.65" /></svg>;
}

function HUDMetrics() {
  const metrics = [
    { label: "NEURAL", value: "98.2", unit: "%", color: "#c084fc", id: "neural" },
    { label: "LATENCY", value: "14", unit: "ms", color: "#34d399", id: "latency" },
    { label: "NODES", value: "2.4K", unit: "", color: "#60a5fa", id: "nodes" },
    { label: "PATHWAYS", value: "847", unit: "", color: "#22d3ee", id: "pathways" },
  ];
  return (
    <div>
      <p style={{ fontSize: "0.5rem", letterSpacing: "0.22em", color: "rgba(255,255,255,0.4)", marginBottom: "0.8rem", fontWeight: 600 }}>SYSTEM METRICS</p>
      <div style={{ display: "flex", alignItems: "flex-end", gap: "1.8rem" }}>
        {metrics.map((m) => (
          <div key={m.label} style={{ display: "flex", flexDirection: "column" }}>
            <span style={{ fontSize: "0.5rem", letterSpacing: "0.22em", color: "rgba(255,255,255,0.4)", marginBottom: "4px" }}>{m.label}</span>
            <span style={{ fontFamily: "'Syne', sans-serif", fontSize: "1.2rem", fontWeight: 700, color: m.color, letterSpacing: "0.02em", lineHeight: 1 }}>
              {m.value}<span style={{ fontSize: "0.6rem", color: "rgba(255,255,255,0.5)", marginLeft: 2 }}>{m.unit}</span>
            </span>
            <Sparkline color={m.color} id={m.id} />
          </div>
        ))}
      </div>
    </div>
  );
}

function ReasoningTraceWidget() {
  const steps = [
    { num: "01", label: "PERCEIVE", desc: "Input tokenised", status: "done" },
    { num: "02", label: "RETRIEVE", desc: "Context loaded", status: "done" },
    { num: "03", label: "REASON", desc: "Chain forming", status: "active" },
    { num: "04", label: "SYNTHESISE", desc: "Awaiting input", status: "pending" }
  ];
  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column" }}>
      <span style={{ fontSize: "0.55rem", letterSpacing: "0.15em", color: "rgba(255,255,255,0.5)", marginBottom: "12px" }}>REASONING TRACE</span>
      <div style={{ display: "flex", flexDirection: "column", gap: "8px", position: "relative" }}>
        <div style={{ position: "absolute", left: "3px", top: "4px", bottom: "10px", width: "1px", background: "rgba(255,255,255,0.1)" }} />
        {steps.map((s, i) => (
          <div key={i} style={{ display: "flex", alignItems: "flex-start", gap: "10px", position: "relative" }}>
            <div style={{ width: "7px", height: "7px", borderRadius: "50%", background: s.status === "done" ? "#10b981" : s.status === "active" ? "#8b5cf6" : "transparent", border: s.status === "pending" ? "1px solid rgba(255,255,255,0.3)" : "none", zIndex: 2, marginTop: "3px" }} />
            <div style={{ display: "flex", flexDirection: "column", gap: "2px" }}>
              <div style={{ display: "flex", gap: "6px", alignItems: "center" }}><span style={{ fontSize: "0.5rem", color: "rgba(255,255,255,0.4)" }}>{s.num}</span><span style={{ fontSize: "0.55rem", letterSpacing: "0.1em", color: s.status === "active" ? "#c4b5fd" : "rgba(255,255,255,0.6)" }}>{s.label}</span></div>
              <span style={{ fontSize: "0.65rem", color: s.status === "active" ? "white" : "rgba(255,255,255,0.5)" }}>{s.desc}</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function SystemVitalsWidget() {
  const vitals = [
    { label: "CORTICAL ENGINE", val: "Local", color: "#a855f7", fill: "0%" },
    { label: "MEMORY FABRIC", val: "Local", color: "#3b82f6", fill: "0%" },
    { label: "ATTENTION HEADS", val: "Standby", color: "#06b6d4", fill: "0%" },
    { label: "INFERENCE CORE", val: "Ollama", color: "#8b5cf6", fill: "0%" },
  ];
  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: "8px" }}>
      <span style={{ fontSize: "0.55rem", letterSpacing: "0.15em", color: "rgba(255,255,255,0.5)", marginBottom: "4px" }}>SYSTEM VITALS</span>
      {vitals.map((v, i) => (
        <div key={i} style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.5rem", letterSpacing: "0.05em", color: "rgba(255,255,255,0.6)" }}><span>{v.label}</span><span style={{ color: v.color }}>{v.val}</span></div>
          <div style={{ height: "3px", width: "100%", background: "rgba(255,255,255,0.05)" }}><div style={{ width: v.fill, height: "100%", background: v.color }} /></div>
        </div>
      ))}
    </div>
  );
}

/* --- FULLY FUNCTIONAL DYNAMIC CHAT INTERFACE --- */
function ChatInterface({ expanded, messages, chatInput, setChatInput, onSend, isTyping }: any) {
  const messagesEndRef = useRef<HTMLDivElement>(null);

  // FIX: Auto-scroll to bottom whenever a new message is added or AI starts typing
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isTyping, expanded]);

  return (
    <div style={{ display: "flex", flexDirection: "column", flex: 1, minHeight: 0, overflow: "hidden", paddingTop: expanded ? "0px" : "12px", borderTop: expanded ? "none" : "1px solid rgba(255,255,255,0.05)" }}>
      
      {/* SCROLLABLE MESSAGE LIST */}
      <div style={{ flex: 1, overflowY: "auto", display: "flex", flexDirection: "column", gap: "14px", paddingRight: "4px" }}>
        
        {/* FIX: This invisible spacer forces messages to start at the bottom of the container */}
        <div style={{ flex: 1, minHeight: "1px" }}></div> 

        {messages.map((msg: any) => {
          if (msg.role === "system" && expanded) {
            return (
              <div key={msg.id} style={{ display: "flex", gap: "12px", maxWidth: "90%" }}>
                <img src="/merev-logo.svg" alt="MEREV" style={{ width: 28, height: 28, objectFit: "contain", flexShrink: 0, borderRadius: "4px" }} />
                <div style={{ background: "rgba(255,255,255,0.03)", border: "1px solid rgba(255,255,255,0.05)", borderRadius: "0 12px 12px 12px", padding: "12px 16px" }}>
                   <p style={{ fontSize: "0.75rem", color: "rgba(255,255,255,0.7)", lineHeight: 1.6 }}>{msg.text}</p>
                </div>
              </div>
            );
          }
          if (msg.role === "user") {
            return (
              <div key={msg.id} style={{ display: "flex", gap: "12px", alignSelf: "flex-end", maxWidth: "85%" }}>
                <div style={{ background: "rgba(124,58,237,0.15)", border: "1px solid rgba(124,58,237,0.3)", borderRadius: "12px 0 12px 12px", padding: "12px 16px" }}>
                  <p style={{ fontSize: "0.75rem", color: "rgba(255,255,255,0.9)", lineHeight: 1.5 }}>{msg.text}</p>
                </div>
                <div style={{ width: 28, height: 28, borderRadius: "50%", border: "1px solid rgba(255,255,255,0.2)", display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0 }}><span style={{ fontSize: "12px" }}>👤</span></div>
              </div>
            );
          }
          if (msg.role === "ai") {
            return (
              <div key={msg.id} style={{ display: "flex", gap: "12px", maxWidth: "90%" }}>
                <img src="/merev-logo.svg" alt="MEREV" style={{ width: 28, height: 28, objectFit: "contain", flexShrink: 0, borderRadius: "4px" }} />
                <div style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}><span style={{ fontSize: "0.55rem", color: "rgba(255,255,255,0.4)" }}>{msg.time}</span><span style={{ fontSize: "0.55rem", color: "rgba(255,255,255,0.3)" }}>✓✓</span></div>
                  <div style={{ background: "rgba(255,255,255,0.03)", border: "1px solid rgba(255,255,255,0.05)", borderRadius: "0 12px 12px 12px", padding: "12px 16px" }}>
                    <p style={{ fontSize: "0.75rem", color: "rgba(255,255,255,0.7)", lineHeight: 1.6 }}>{msg.text}</p>
                  </div>
                </div>
              </div>
            );
          }
          return null;
        })}

        {/* TYPING INDICATOR */}
        {isTyping && (
          <div style={{ display: "flex", gap: "12px", maxWidth: "90%" }}>
             <img src="/merev-logo.svg" alt="MEREV" style={{ width: 28, height: 28, objectFit: "contain", flexShrink: 0, borderRadius: "4px" }} />
             <div style={{ background: "rgba(255,255,255,0.03)", border: "1px solid rgba(255,255,255,0.05)", borderRadius: "0 12px 12px 12px", padding: "12px 16px" }}>
                <p style={{ fontSize: "0.75rem", color: "rgba(255,255,255,0.4)", fontStyle: "italic" }}>Processing cognitive matrix...</p>
             </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* INPUT AREA */}
      <div style={{ flexShrink: 0, marginTop: "12px" }}>
        <div style={{ display: "flex", alignItems: "center", background: "rgba(255,255,255,0.05)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: "99px", padding: "8px 8px 8px 16px" }}>
          
          {/* FIX: Bind input state and listen for Enter Key */}
          <input 
            type="text" 
            value={chatInput}
            onChange={(e) => setChatInput(e.target.value)}
            onKeyDown={(e) => { if(e.key === "Enter") onSend(); }}
            placeholder="Query the cognitive matrix..." 
            style={{ flex: 1, background: "transparent", border: "none", outline: "none", color: "white", fontSize: "0.75rem" }} 
          />
          
          {/* FIX: Bind click listener to Send button */}
          <div onClick={onSend} style={{ width: 28, height: 28, borderRadius: "50%", background: "#8b5cf6", display: "flex", alignItems: "center", justifyContent: "center", cursor: "pointer", flexShrink: 0, transition: "transform 0.1s active:scale-90" }}>
            <span style={{ color: "white", fontSize: "12px", transform: "rotate(-45deg)", marginLeft: "2px", marginBottom: "2px" }}>➤</span>
          </div>
        </div>
        <div style={{ textAlign: "center", marginTop: "8px" }}><span style={{ fontSize: "0.5rem", letterSpacing: "0.1em", color: "rgba(255,255,255,0.3)" }}>↵ SEND · ⇧↵ NEW LINE</span></div>
      </div>
    </div>
  );
}

export default function CoreLayout() {
  const [panelOpen, setPanelOpen] = useState(true);
  const [activeTab, setActiveTab] = useState<"cognition" | "dialogue">("cognition");
  
  // FIX: Dynamic Chat State
  const [chatInput, setChatInput] = useState("");
  const [isTyping, setIsTyping] = useState(false);
  const [messages, setMessages] = useState([
    { id: 1, role: "system", text: "System initialized. How can I assist you with your cognitive workflows today?" },
    { id: 2, role: "user", text: "Analyze the current cognitive state and system performance." },
    { id: 3, role: "ai", text: "Neural pathways engaged. Processing your query across the cognitive matrix — all synaptic relays are synchronized and primed.", time: "15:31" }
  ]);

  // Real Task Execution through Canonical Kernel
  const handleSend = async () => {
    if (!chatInput.trim() || isTyping) return;
    const query = chatInput.trim();
    const newUserMsg = { id: Date.now(), role: "user", text: query };
    setMessages((prev) => [...prev, newUserMsg]);
    setChatInput("");
    setIsTyping(true);

    try {
      const res = await api.executeTask(query);
      const text = typeof res.result_payload === "object"
        ? JSON.stringify(res.result_payload, null, 2)
        : String(res.result_payload || res.error || "Execution completed.");
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now() + 1,
          role: "ai",
          text,
          time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
        }
      ]);
    } catch (err: any) {
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now() + 1,
          role: "ai",
          text: `[Kernel execution note] ${err?.message || err}. (Deterministic Tier-0 operational).`,
          time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
        }
      ]);
    } finally {
      setIsTyping(false);
    }
  };

  return (
    <CognitiveZoomProvider>
      <main style={{ width: "100vw", height: "100vh", background: "#020109", position: "relative", overflow: "hidden", fontFamily: "'DM Sans', sans-serif" }}>
        
        {/* BACKGROUND 3D CANVAS */}
        <div style={{ position: "absolute", inset: 0, zIndex: 0 }}>
          <BrainScene panelOpen={panelOpen} />
        </div>

        {/* FOREGROUND OVERLAY */}
        <div style={{ position: "absolute", inset: 0, zIndex: 10, display: "flex", pointerEvents: "none" }}>
          
          <div style={{ flex: 1, position: "relative" }}>
            <header style={{ position: "absolute", top: 0, left: 0, right: 0, display: "flex", alignItems: "flex-start", justifyContent: "space-between", padding: "2rem 3rem", pointerEvents: "auto" }}>
              <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
                <div style={{ display: "flex", alignItems: "center", gap: "14px" }}>
                  <img src="/merev-logo.svg" alt="MEREV Logo" style={{ width: 36, height: 36, objectFit: "contain", filter: "drop-shadow(0 0 12px rgba(45,212,191,0.6))" }} />
                  <div style={{ display: "flex", flexDirection: "column" }}>
                    <span style={{ fontFamily: "'Syne', sans-serif", fontSize: "1.3rem", fontWeight: 800, letterSpacing: "0.3em", color: "white", lineHeight: 1 }}>MEREV</span>
                    <span style={{ fontSize: "0.45rem", letterSpacing: "0.2em", color: "rgba(255,255,255,0.5)", marginTop: "4px" }}>MEREV OS - v4.3.2</span>
                  </div>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: "8px", marginTop: "4px" }}><div style={{ width: "6px", height: "6px", borderRadius: "50%", background: "#14b8a6", boxShadow: "0 0 8px #14b8a6" }} /><span style={{ fontSize: "0.55rem", letterSpacing: "0.15em", color: "#2dd4bf" }}>MEREV ONLINE</span></div>
              </div>
              <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: "6px", marginTop: "8px" }}>
                <span style={{ fontSize: "0.5rem", letterSpacing: "0.2em", color: "rgba(255,255,255,0.4)" }}>COGNITIVE OPERATING SYSTEM</span>
                <span style={{ fontFamily: "'Syne', sans-serif", fontSize: "0.55rem", letterSpacing: "0.15em", color: "rgba(255,255,255,0.3)" }}>BUILD 2.4.0 · STABLE</span>
              </div>
            </header>

            <div style={{ position: "absolute", bottom: "3.5rem", left: "50%", transform: "translateX(-50%)", pointerEvents: "auto" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "8px", padding: "8px 24px", borderRadius: "99px", background: "rgba(16,185,129,0.05)", border: "1px solid rgba(16,185,129,0.2)" }}>
                <div style={{ width: 6, height: 6, borderRadius: "50%", background: "#10b981", boxShadow: "0 0 8px #10b981" }} />
                <span style={{ fontSize: "0.55rem", letterSpacing: "0.2em", color: "rgba(255,255,255,0.5)" }}>NEURAL PROCESSING ACTIVE</span>
              </div>
            </div>

            <div style={{ position: "absolute", bottom: "1.5rem", left: "3rem", pointerEvents: "auto" }}><HUDMetrics /></div>

            {!panelOpen && (
              <button onClick={() => setPanelOpen(true)} style={{ position: "absolute", right: "24px", top: "2rem", background: "rgba(124,58,237,0.15)", border: "1px solid rgba(124,58,237,0.3)", borderRadius: "8px", padding: "10px 14px", color: "white", cursor: "pointer", display: "flex", alignItems: "center", gap: "8px", backdropFilter: "blur(4px)", pointerEvents: "auto" }}>
                <span style={{ fontSize: "0.6rem", letterSpacing: "0.1em" }}>OPEN HUD</span><span>◂</span>
              </button>
            )}
            
            <div style={{ position: "absolute", bottom: 0, left: 0, right: 0, height: "24px", display: "flex", alignItems: "center", padding: "0 24px", gap: "2rem" }}>
              <span style={{ fontSize: "0.45rem", letterSpacing: "0.2em", color: "#c4b5fd" }}>PREFRONTAL CORTEX · ACTIVE</span>
              <span style={{ fontSize: "0.45rem", letterSpacing: "0.2em", color: "rgba(255,255,255,0.4)" }}>SYNAPTIC RELAY ████████ 84%</span>
              <span style={{ fontSize: "0.45rem", letterSpacing: "0.2em", color: "#34d399" }}>MEMORY CONSOLIDATION · RUNNING</span>
              <span style={{ fontSize: "0.45rem", letterSpacing: "0.2em", color: "#60a5fa" }}>TEMPORAL LOBE SCAN · COMPLETE</span>
              <span style={{ fontSize: "0.45rem", letterSpacing: "0.2em", color: "#c4b5fd" }}>NEURAL ENTROPY · 0.042</span>
            </div>
          </div>

          {/* RIGHT SIDE UI PANEL */}
          <div style={{ width: panelOpen ? "400px" : "0px", transition: "width 0.4s cubic-bezier(0.16, 1, 0.3, 1)", flexShrink: 0, background: "rgba(5,2,10,0.85)", borderLeft: "1px solid rgba(255,255,255,0.05)", display: "flex", flexDirection: "column", overflow: "hidden", backdropFilter: "blur(16px)", pointerEvents: "auto" }}>
            <div style={{ minWidth: "400px", height: "100%", display: "flex", flexDirection: "column" }}>
              
              <div style={{ padding: "16px 24px", borderBottom: "1px solid rgba(255,255,255,0.05)", flexShrink: 0 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "16px" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
                    <img src="/merev-logo.svg" alt="MEREV Logo" style={{ width: 28, height: 28, objectFit: "contain" }} />
                    <div style={{ display: "flex", flexDirection: "column" }}><span style={{ color: "white", fontSize: "0.85rem", fontWeight: 700, letterSpacing: "0.1em" }}>MEREV</span><span style={{ fontSize: "0.45rem", letterSpacing: "0.1em", color: "rgba(255,255,255,0.4)" }}>MEREV OS · v4.3.2</span></div>
                  </div>
                  <div style={{ display: "flex", alignItems: "center", gap: "16px" }}><span style={{ fontSize: "0.5rem", letterSpacing: "0.1em", color: "#2dd4bf" }}>MEREV ONLINE</span><button onClick={() => setPanelOpen(false)} style={{ background: "transparent", color: "rgba(255,255,255,0.5)", border: "none", cursor: "pointer", fontSize: "16px" }}>✕</button></div>
                </div>
                
                <div style={{ display: "flex", gap: "32px", borderBottom: "1px solid rgba(255,255,255,0.05)" }}>
                  <button onClick={() => setActiveTab("cognition")} style={{ paddingBottom: "8px", border: "none", borderBottom: activeTab === "cognition" ? "2px solid white" : "2px solid transparent", background: "none", color: activeTab === "cognition" ? "white" : "rgba(255,255,255,0.4)", fontSize: "0.55rem", letterSpacing: "0.1em", fontWeight: 600, cursor: "pointer", transition: "all 0.2s" }}>
                    COGNITION
                  </button>
                  <button onClick={() => setActiveTab("dialogue")} style={{ paddingBottom: "8px", border: "none", borderBottom: activeTab === "dialogue" ? "2px solid white" : "2px solid transparent", background: "none", display: "flex", alignItems: "center", gap: "6px", color: activeTab === "dialogue" ? "white" : "rgba(255,255,255,0.4)", fontSize: "0.55rem", letterSpacing: "0.1em", fontWeight: 600, cursor: "pointer", transition: "all 0.2s" }}>
                    DIALOGUE <div style={{ background: "rgba(255,255,255,0.1)", padding: "2px 6px", borderRadius: "4px", fontSize: "0.45rem", color: "white" }}>3</div>
                  </button>
                </div>
              </div>

              <div style={{ padding: "16px 24px", display: "flex", flexDirection: "column", gap: "16px", flex: 1, overflow: "hidden" }}>
                {activeTab === "cognition" ? (
                  <>
                    <div style={{ display: "flex", flexDirection: "column", gap: "16px", flexShrink: 0 }}>
                      <div style={{ background: "rgba(255,255,255,0.02)", border: "1px solid rgba(255,255,255,0.05)", borderRadius: "8px", padding: "12px 16px" }}>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "8px" }}>
                          <div style={{ display: "flex", alignItems: "center", gap: "8px" }}><div style={{ width: 6, height: 6, borderRadius: "50%", background: "#14b8a6", boxShadow: "0 0 8px #14b8a6" }} /><span style={{ fontSize: "0.55rem", letterSpacing: "0.15em", color: "#2dd4bf" }}>MEREV IS THINKING</span></div>
                          <div style={{ display: "flex", gap: "2px", height: "12px", alignItems: "flex-end" }}>{[0.4, 0.8, 0.5, 1, 0.6, 0.9, 0.3].map((h, i) => <div key={i} style={{ width: "2px", height: `${h * 100}%`, background: "#8b5cf6" }} />)}</div>
                        </div>
                        <p style={{ fontSize: "0.65rem", color: "rgba(255,255,255,0.6)", fontStyle: "italic" }}>Resolving semantic context from prior tokens...</p>
                      </div>

                      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "20px" }}>
                        <ReasoningTraceWidget />
                        <SystemVitalsWidget />
                      </div>

                      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "20px", borderTop: "1px solid rgba(255,255,255,0.05)", paddingTop: "16px" }}>
                        <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: "8px" }}>
                          <span style={{ fontSize: "0.55rem", letterSpacing: "0.15em", color: "rgba(255,255,255,0.5)" }}>MEMORY SURFACE</span>
                          <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
                            <div style={{ display: "flex", alignItems: "flex-start", gap: "6px" }}><div style={{ width: 6, height: 6, borderRadius: "50%", background: "#3b82f6", marginTop: "3px" }}/><div style={{ display: "flex", flexDirection: "column" }}><span style={{ fontSize: "0.5rem", color: "white" }}>EPISODIC</span><span style={{ fontSize: "0.55rem", color: "rgba(255,255,255,0.5)" }}>Prior context: session initiated 00:00</span></div></div>
                            <div style={{ display: "flex", alignItems: "flex-start", gap: "6px" }}><div style={{ width: 6, height: 6, borderRadius: "50%", background: "#a855f7", marginTop: "3px" }}/><div style={{ display: "flex", flexDirection: "column" }}><span style={{ fontSize: "0.5rem", color: "white" }}>SEMANTIC</span><span style={{ fontSize: "0.55rem", color: "white" }}>Domain: MEREV <span style={{ color:"rgba(255,255,255,0.5)" }}>cognitive architecture</span></span></div></div>
                            <div style={{ display: "flex", alignItems: "flex-start", gap: "6px" }}><div style={{ width: 6, height: 6, borderRadius: "50%", background: "#10b981", marginTop: "3px" }}/><div style={{ display: "flex", flexDirection: "column" }}><span style={{ fontSize: "0.5rem", color: "white" }}>PROCEDURAL</span><span style={{ fontSize: "0.55rem", color: "rgba(255,255,255,0.5)" }}>Loaded: reasoning + synthesis protocols</span></div></div>
                          </div>
                        </div>
                        <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: "8px" }}>
                          <span style={{ fontSize: "0.55rem", letterSpacing: "0.15em", color: "rgba(255,255,255,0.5)" }}>AMBIENT SIGNALS</span>
                          <div style={{ display: "flex", flexDirection: "column", gap: "6px", fontSize: "0.55rem", color: "rgba(255,255,255,0.5)" }}><span>→ No anomalies detected</span><span>→ Confidence: ±0.8%</span><span>→ Context window: 78%</span><span>→ Next token: HIGH <br/> <span style={{ paddingLeft: "12px" }}>ENTROPY region</span></span></div>
                        </div>
                      </div>
                    </div>
                    
                    {/* PASS STATE TO CHAT */}
                    <ChatInterface expanded={false} messages={messages} chatInput={chatInput} setChatInput={setChatInput} onSend={handleSend} isTyping={isTyping} />
                  </>
                ) : (
                  <ChatInterface expanded={true} messages={messages} chatInput={chatInput} setChatInput={setChatInput} onSend={handleSend} isTyping={isTyping} />
                )}
              </div>
            </div>
          </div>
        </div>
      </main>
    </CognitiveZoomProvider>
  );
}