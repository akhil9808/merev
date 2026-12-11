"use client";

import React, { useState, useEffect, useRef } from "react";
import {
  api,
  AssistantSession,
  ChatMessage,
  DurableJobRecord,
  PersonalTask,
  DailyBriefing,
} from "@/lib/utils/api";
import { parseInlineMarkdown, parseMarkdownBlocks } from "@/lib/utils/markdown";
import {
  extractSessionJobIds,
  isTerminalJobStatus,
  startBoundedJobPoller,
} from "@/lib/utils/jobPolling";
import {
  Send,
  Plus,
  Trash2,
  Sparkles,
  Bot,
  User,
  CheckCircle2,
  Clock,
  Cpu,
  Shield,
  Layers,
  Wrench,
  ChevronDown,
  ChevronRight,
  FileText,
  Calendar,
  Search,
  RefreshCw,
  AlertTriangle,
  ArrowRight,
  Check,
  Copy,
  Mic,
  MicOff,
  Volume2,
  VolumeX,
  Square,
} from "lucide-react";

export default function AssistantWorkspace() {
  // Session states
  const [sessions, setSessions] = useState<Array<{ session_id: string; title: string; updated_at: string; message_count: number }>>([]);
  const [activeSessionId, setActiveSessionId] = useState<string>("");
  const [activeSession, setActiveSession] = useState<AssistantSession | null>(null);
  const [loadingSessions, setLoadingSessions] = useState<boolean>(true);
  const [backendError, setBackendError] = useState<string | null>(null);

  // Chat input & interaction states
  const [inputMessage, setInputMessage] = useState<string>("");
  const [isSending, setIsSending] = useState<boolean>(false);
  const [phaseStatus, setPhaseStatus] = useState<string>("Idle");
  const [activeModel, setActiveModel] = useState<string>("qwen2.5:3b");
  const [expandedThoughts, setExpandedThoughts] = useState<Record<number, boolean>>({});
  const [jobStates, setJobStates] = useState<Record<string, DurableJobRecord>>({});
  const [jobErrors, setJobErrors] = useState<Record<string, string>>({});
  const [cancellingJobs, setCancellingJobs] = useState<Record<string, boolean>>({});
  const jobStatesRef = useRef<Record<string, DurableJobRecord>>({});
  jobStatesRef.current = jobStates;

  // Quick Hub states
  const [tasks, setTasks] = useState<PersonalTask[]>([]);
  const [quickTaskTitle, setQuickTaskTitle] = useState<string>("");
  const [briefingModal, setBriefingModal] = useState<DailyBriefing | null>(null);
  const [generatingBriefing, setGeneratingBriefing] = useState<boolean>(false);
  const [hardware, setHardware] = useState<any>(null);
  const [modelRuntime, setModelRuntime] = useState<any>(null);

  const messagesEndRef = useRef<HTMLDivElement>(null);

  // Voice interaction states
  const [isRecording, setIsRecording] = useState<boolean>(false);
  const [isPlayingAudio, setIsPlayingAudio] = useState<boolean>(false);
  const [activeAudioElement, setActiveAudioElement] = useState<HTMLAudioElement | null>(null);
  const [autoSpeak, setAutoSpeak] = useState<boolean>(false);
  const recognitionRef = useRef<any>(null);

  // Copy to clipboard states
  const [copiedMessageIndex, setCopiedMessageIndex] = useState<number | null>(null);
  const [copiedArtifactKey, setCopiedArtifactKey] = useState<string | null>(null);
  const [copiedCodeKey, setCopiedCodeKey] = useState<string | null>(null);
  const [copiedModalBriefing, setCopiedModalBriefing] = useState<boolean>(false);
  const [copyFeedbackNotice, setCopyFeedbackNotice] = useState<string | null>(null);

  const copyToClipboard = async (text: string): Promise<boolean> => {
    if (!text) return false;
    // 1. Try modern navigator.clipboard API
    if (typeof navigator !== "undefined" && navigator.clipboard && window.isSecureContext) {
      try {
        await navigator.clipboard.writeText(text);
        return true;
      } catch (err) {
        console.warn("navigator.clipboard.writeText error, attempting execCommand fallback:", err);
      }
    }

    // 2. Fallback via hidden textarea
    try {
      const textArea = document.createElement("textarea");
      textArea.value = text;
      textArea.style.position = "fixed";
      textArea.style.left = "-999999px";
      textArea.style.top = "-999999px";
      textArea.setAttribute("readonly", "");
      document.body.appendChild(textArea);
      textArea.focus();
      textArea.select();
      const successful = document.execCommand("copy");
      document.body.removeChild(textArea);
      return successful;
    } catch (err) {
      console.error("Clipboard copy fallback failed:", err);
      return false;
    }
  };

  const handleCopyMessage = async (content: string | undefined, idx: number, e?: React.MouseEvent) => {
    if (e) e.stopPropagation();
    if (!content) return;
    const success = await copyToClipboard(content);
    if (success) {
      setCopiedMessageIndex(idx);
      setCopyFeedbackNotice(null);
      setTimeout(() => setCopiedMessageIndex(null), 2000);
    } else {
      setCopyFeedbackNotice("Clipboard permission denied. Please select text manually and press Ctrl+C.");
      setTimeout(() => setCopyFeedbackNotice(null), 4000);
    }
  };

  const handleCopyArtifact = async (content: string | undefined, key: string, e?: React.MouseEvent) => {
    if (e) e.stopPropagation();
    if (!content) return;
    const success = await copyToClipboard(content);
    if (success) {
      setCopiedArtifactKey(key);
      setCopyFeedbackNotice(null);
      setTimeout(() => setCopiedArtifactKey(null), 2000);
    } else {
      setCopyFeedbackNotice("Clipboard copy failed. Please select text manually and press Ctrl+C.");
      setTimeout(() => setCopyFeedbackNotice(null), 4000);
    }
  };

  const handleCopyCode = async (code: string | undefined, key: string, e?: React.MouseEvent) => {
    if (e) e.stopPropagation();
    if (!code) return;
    const success = await copyToClipboard(code);
    if (success) {
      setCopiedCodeKey(key);
      setCopyFeedbackNotice(null);
      setTimeout(() => setCopiedCodeKey(null), 2000);
    } else {
      setCopyFeedbackNotice("Code copy failed. Please select code manually and press Ctrl+C.");
      setTimeout(() => setCopyFeedbackNotice(null), 4000);
    }
  };

  const handleCopyModalBriefing = async (content: string | undefined, e?: React.MouseEvent) => {
    if (e) e.stopPropagation();
    if (!content) return;
    const success = await copyToClipboard(content);
    if (success) {
      setCopiedModalBriefing(true);
      setCopyFeedbackNotice(null);
      setTimeout(() => setCopiedModalBriefing(false), 2000);
    } else {
      setCopyFeedbackNotice("Briefing copy failed. Please select text manually and press Ctrl+C.");
      setTimeout(() => setCopyFeedbackNotice(null), 4000);
    }
  };

  const renderInlineTokens = (text: string, keyPrefix: string) => {
    const tokens = parseInlineMarkdown(text);
    return tokens.map((tok, i) => {
      const k = `${keyPrefix}-${i}`;
      if (tok.type === "bold") {
        return <strong key={k} className="font-semibold text-white">{tok.value}</strong>;
      }
      if (tok.type === "italic") {
        return <em key={k} className="italic text-slate-300">{tok.value}</em>;
      }
      if (tok.type === "code") {
        return (
          <code key={k} className="px-1.5 py-0.5 rounded bg-black/50 border border-white/10 text-cyan-300 font-mono text-[11px]">
            {tok.value}
          </code>
        );
      }
      if (tok.type === "link") {
        return (
          <a
            key={k}
            href={tok.href}
            target="_blank"
            rel="noopener noreferrer"
            className="text-cyan-400 underline underline-offset-2 hover:text-cyan-300 break-all"
          >
            {tok.label}
          </a>
        );
      }
      return <React.Fragment key={k}>{tok.value}</React.Fragment>;
    });
  };

  const renderMessageContent = (content: string, msgIdx: number) => {
    if (!content) return null;
    const blocks = parseMarkdownBlocks(content);
    if (blocks.length === 0) {
      return <div className="whitespace-pre-wrap select-text leading-relaxed">{content}</div>;
    }

    return (
      <div className="space-y-2 select-text">
        {blocks.map((block, bIdx) => {
          const bKey = `${msgIdx}-b-${bIdx}`;
          if (block.type === "code") {
            const codeKey = `${msgIdx}-block-${bIdx}`;
            const isCodeCopied = copiedCodeKey === codeKey;
            return (
              <div key={bKey} className="my-2.5 rounded-xl bg-black/70 border border-white/10 overflow-hidden font-mono text-[11px] select-text shadow-inner">
                <div className="flex items-center justify-between px-3 py-1.5 bg-white/5 border-b border-white/5 text-[10px] text-slate-400">
                  <span className="uppercase tracking-wider text-cyan-400 font-semibold">{block.lang}</span>
                  <button
                    type="button"
                    onClick={(e) => handleCopyCode(block.code, codeKey, e)}
                    className="flex items-center gap-1 text-slate-400 hover:text-cyan-300 transition-colors text-[10px] py-0.5 px-1.5 rounded hover:bg-white/5"
                    title="Copy code to clipboard"
                  >
                    {isCodeCopied ? (
                      <>
                        <Check className="w-3 h-3 text-emerald-400" />
                        <span className="text-emerald-400 font-medium">Copied!</span>
                      </>
                    ) : (
                      <>
                        <Copy className="w-3 h-3 text-slate-400" />
                        <span>Copy Code</span>
                      </>
                    )}
                  </button>
                </div>
                <pre className="p-3.5 overflow-x-auto text-slate-200 leading-normal select-text">
                  <code>{block.code}</code>
                </pre>
              </div>
            );
          }
          if (block.type === "heading") {
            const cls =
              block.level === 1
                ? "text-sm font-bold text-white border-b border-white/10 pb-1 pt-1"
                : block.level === 2
                  ? "text-xs font-bold text-cyan-300 pt-1"
                  : "text-xs font-semibold text-slate-100";
            return (
              <div key={bKey} className={cls}>
                {renderInlineTokens(block.content, bKey)}
              </div>
            );
          }
          if (block.type === "hr") {
            return <hr key={bKey} className="border-white/10 my-2" />;
          }
          if (block.type === "blockquote") {
            return (
              <blockquote
                key={bKey}
                className="pl-3 border-l-2 border-cyan-500/40 text-slate-300 italic space-y-1 my-1"
              >
                {block.lines.map((ln, lIdx) => (
                  <p key={`${bKey}-q-${lIdx}`} className="leading-relaxed">
                    {renderInlineTokens(ln, `${bKey}-q-${lIdx}`)}
                  </p>
                ))}
              </blockquote>
            );
          }
          if (block.type === "list") {
            const ListTag = block.ordered ? "ol" : "ul";
            return (
              <ListTag
                key={bKey}
                className={`space-y-1 pl-4 ${block.ordered ? "list-decimal" : "list-disc"} marker:text-cyan-400`}
              >
                {block.items.map((item, iIdx) => (
                  <li
                    key={`${bKey}-li-${iIdx}`}
                    style={item.indent > 0 ? { marginLeft: `${Math.min(item.indent, 4) * 12}px` } : undefined}
                    className="leading-relaxed text-slate-200"
                  >
                    {renderInlineTokens(item.content, `${bKey}-li-${iIdx}`)}
                  </li>
                ))}
              </ListTag>
            );
          }
          if (block.type === "table") {
            return (
              <div key={bKey} className="overflow-x-auto rounded-lg border border-white/10 my-2">
                <table className="w-full text-left border-collapse text-[11px]">
                  <thead className="bg-white/5 text-cyan-300 font-semibold">
                    <tr>
                      {block.headers.map((h, hIdx) => (
                        <th key={`${bKey}-th-${hIdx}`} className="px-2.5 py-1.5 border-b border-white/10">
                          {renderInlineTokens(h, `${bKey}-th-${hIdx}`)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/5">
                    {block.rows.map((row, rIdx) => (
                      <tr key={`${bKey}-tr-${rIdx}`} className="hover:bg-white/[0.02]">
                        {row.map((cell, cIdx) => (
                          <td key={`${bKey}-td-${rIdx}-${cIdx}`} className="px-2.5 py-1.5 text-slate-300">
                            {renderInlineTokens(cell, `${bKey}-td-${rIdx}-${cIdx}`)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          }
          return (
            <div key={bKey} className="whitespace-pre-wrap leading-relaxed">
              {renderInlineTokens(block.content, bKey)}
            </div>
          );
        })}
      </div>
    );
  };

  // Poll active durable background jobs referenced in the current session
  const sessionJobIds = extractSessionJobIds(activeSession?.messages);
  const sessionJobKey = sessionJobIds.join(",");

  useEffect(() => {
    if (!sessionJobKey) return;
    const ids = sessionJobKey.split(",").filter(Boolean);
    const poller = startBoundedJobPoller<DurableJobRecord>({
      jobIds: ids,
      fetchJob: (jobId) => api.getJobStatus(jobId),
      onUpdate: (job) => {
        setJobStates((prev) => ({ ...prev, [job.job_id]: job }));
        setJobErrors((prev) => {
          if (!prev[job.job_id]) return prev;
          const next = { ...prev };
          delete next[job.job_id];
          return next;
        });
      },
      onError: (jobId, err) => {
        setJobErrors((prev) => ({ ...prev, [jobId]: err.message }));
      },
      intervalMs: 3000,
      maxAttempts: 240,
      initialStates: jobStatesRef.current,
    });
    return () => {
      poller.stop();
    };
  }, [activeSessionId, sessionJobKey]);

  const handleCancelJob = async (jobId: string) => {
    if (cancellingJobs[jobId]) return;
    setCancellingJobs((prev) => ({ ...prev, [jobId]: true }));
    try {
      const res = await api.cancelJob(jobId, "Cancelled by user from Assistant UI");
      if (res?.job) {
        setJobStates((prev) => ({ ...prev, [jobId]: res.job }));
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setJobErrors((prev) => ({ ...prev, [jobId]: `Cancel failed: ${msg}` }));
    } finally {
      setCancellingJobs((prev) => ({ ...prev, [jobId]: false }));
    }
  };

  // Initialize browser SpeechRecognition if available
  useEffect(() => {
    if (typeof window !== "undefined") {
      const SpeechRecognition =
        (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
      if (SpeechRecognition) {
        const reco = new SpeechRecognition();
        reco.continuous = false;
        reco.interimResults = false;
        reco.lang = "en-US";
        reco.onresult = (event: any) => {
          const transcript = event.results?.[0]?.[0]?.transcript;
          if (transcript) {
            setInputMessage(transcript);
            setIsRecording(false);
          }
        };
        reco.onerror = (e: any) => {
          console.warn("Speech recognition notice:", e);
          setIsRecording(false);
        };
        reco.onend = () => {
          setIsRecording(false);
        };
        recognitionRef.current = reco;
      }
    }
  }, []);

  const toggleRecording = () => {
    if (isRecording) {
      if (recognitionRef.current) recognitionRef.current.stop();
      setIsRecording(false);
    } else {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.start();
          setIsRecording(true);
        } catch (err) {
          console.warn("Could not start recognition:", err);
          setIsRecording(false);
        }
      } else {
        alert("Speech recognition is not supported in this browser. Please type your message or use a supported browser.");
      }
    }
  };

  const handleSpeakText = async (text: string) => {
    if (isPlayingAudio) {
      stopAudio();
      return;
    }

    try {
      setIsPlayingAudio(true);
      const res = await api.synthesizeVoice(text);
      if (res.audio_url) {
        const audio = new Audio(res.audio_url);
        audio.onended = () => setIsPlayingAudio(false);
        audio.onerror = () => setIsPlayingAudio(false);
        setActiveAudioElement(audio);
        audio.play();
      } else if (typeof window !== "undefined" && "speechSynthesis" in window) {
        const clean = text.replace(/[#*_`]/g, "");
        const utter = new SpeechSynthesisUtterance(clean);
        utter.onend = () => setIsPlayingAudio(false);
        utter.onerror = () => setIsPlayingAudio(false);
        window.speechSynthesis.speak(utter);
      } else {
        setIsPlayingAudio(false);
      }
    } catch (err) {
      console.error("Speak error:", err);
      setIsPlayingAudio(false);
    }
  };

  const stopAudio = () => {
    if (activeAudioElement) {
      activeAudioElement.pause();
      setActiveAudioElement(null);
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    setIsPlayingAudio(false);
  };

  // Load sessions and quick hub data
  useEffect(() => {
    loadSessions();
    loadTasks();
    loadActiveModel();
    loadHardware();
  }, []);

  const loadHardware = async () => {
    try {
      const hw = await api.getHardware();
      if (hw) {
        setHardware(hw);
      }
    } catch {
      // fallback
    }
  };

  const loadActiveModel = async () => {
    try {
      const cat: any = await api.getModelsCatalog();
      if (cat?.active_model) {
        setActiveModel(cat.active_model);
      }
      if (cat?.runtime_status) {
        setModelRuntime(cat.runtime_status);
      }
    } catch {
      // fallback
    }
  };

  const loadSessions = async () => {
    setLoadingSessions(true);
    setBackendError(null);
    try {
      const res = await api.listAssistantSessions();
      setSessions(res.sessions || []);
      if (res.sessions && res.sessions.length > 0) {
        // Load first session
        const firstId = res.sessions[0].session_id;
        setActiveSessionId(firstId);
        await loadSessionMessages(firstId);
      } else {
        // Start a fresh session
        const newId = `session-${Date.now()}`;
        setActiveSessionId(newId);
        setActiveSession({
          session_id: newId,
          title: "New Conversation",
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          messages: [],
        });
      }
    } catch (err) {
      console.error("Failed to load sessions:", err);
      setBackendError(
        err instanceof Error
          ? `Daily Hub backend connection error: ${err.message}`
          : "Daily Hub backend connection failed."
      );
    } finally {
      setLoadingSessions(false);
    }
  };

  const loadSessionMessages = async (sid: string) => {
    try {
      const sess = await api.getAssistantSession(sid);
      setActiveSession(sess);
      setActiveSessionId(sid);
      scrollToBottom();
    } catch (err) {
      console.error("Failed to load session:", err);
    }
  };

  const loadTasks = async () => {
    try {
      const res = await api.getPersonalTasks("pending");
      setTasks(res.tasks || []);
    } catch (err) {
      console.error("Failed to load tasks:", err);
    }
  };

  const scrollToBottom = () => {
    setTimeout(() => {
      messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }, 100);
  };

  const handleNewChat = () => {
    const newId = `session-${Date.now()}`;
    setActiveSessionId(newId);
    setActiveSession({
      session_id: newId,
      title: "New Conversation",
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      messages: [],
    });
  };

  const handleDeleteSession = async (sid: string, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await api.deleteAssistantSession(sid);
      const remaining = sessions.filter((s) => s.session_id !== sid);
      setSessions(remaining);
      if (activeSessionId === sid) {
        if (remaining.length > 0) {
          loadSessionMessages(remaining[0].session_id);
        } else {
          handleNewChat();
        }
      }
    } catch (err) {
      console.error("Failed to delete session:", err);
    }
  };

  const handleSendMessage = async (textToSend?: string) => {
    const message = (textToSend ?? inputMessage).trim();
    if (!message || isSending) return;

    setInputMessage("");
    setIsSending(true);
    setPhaseStatus(`Thinking with ${activeModel}...`);

    // Optimistically append user message to UI
    const userMsg: ChatMessage = {
      role: "user",
      content: message,
      timestamp: new Date().toISOString(),
    };

    setActiveSession((prev) =>
      prev
        ? {
            ...prev,
            messages: [...prev.messages, userMsg],
          }
        : null
    );
    scrollToBottom();

    try {
      const resp = await api.assistantChat(message, activeSessionId, activeModel);
      
      const assistantMsg: ChatMessage = {
        role: "assistant",
        content: resp.reply,
        timestamp: new Date().toISOString(),
        thought_steps: resp.thought_steps,
        tools_used: resp.tools_used,
        model_used: activeModel,
        latency_ms: resp.latency_ms,
        status: resp.status,
        artifacts: resp.artifacts,
      };

      setActiveSession((prev) =>
        prev
          ? {
              ...prev,
              messages: [...prev.messages, assistantMsg],
            }
          : null
      );

      // Auto-speak response if enabled
      if (autoSpeak && resp.reply) {
        handleSpeakText(resp.reply);
      }

      // Refresh sessions list in background to update title
      api.listAssistantSessions().then((res) => setSessions(res.sessions || []));
      // Refresh tasks if tasks tool was run
      if (resp.tools_used?.includes("task_manager") || resp.tools_used?.includes("daily_planner")) {
        loadTasks();
      }
    } catch (err: any) {
      const errorMsg: ChatMessage = {
        role: "assistant",
        content: `Error communicating with local assistant: ${err.message || err}. Ensure host Ollama is active on 127.0.0.1:11434.`,
        timestamp: new Date().toISOString(),
        status: "failed",
      };
      setActiveSession((prev) =>
        prev
          ? {
              ...prev,
              messages: [...prev.messages, errorMsg],
            }
          : null
      );
    } finally {
      setIsSending(false);
      setPhaseStatus("Idle");
      scrollToBottom();
    }
  };

  const handleToggleTask = async (taskId: string, currentStatus: string) => {
    const newStatus = currentStatus === "completed" ? "pending" : "completed";
    try {
      await api.updatePersonalTask(taskId, { status: newStatus });
      loadTasks();
    } catch (err) {
      console.error("Failed to update task:", err);
    }
  };

  const handleAddQuickTask = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!quickTaskTitle.trim()) return;
    try {
      await api.createPersonalTask({
        title: quickTaskTitle.trim(),
        priority: "medium",
        category: "work",
      });
      setQuickTaskTitle("");
      loadTasks();
    } catch (err) {
      console.error("Failed to create task:", err);
    }
  };

  const handleGenerateBriefing = async () => {
    setGeneratingBriefing(true);
    try {
      const b = await api.getDailyBriefing(activeModel);
      setBriefingModal(b);
    } catch (err) {
      console.error("Failed to generate briefing:", err);
    } finally {
      setGeneratingBriefing(false);
    }
  };

  return (
    <div className="flex w-full h-[calc(100vh-64px)] bg-[#070B11] text-slate-200 overflow-hidden">
      {/* ───────────────────────────────────────────────────────────── */}
      {/* 1. LEFT SIDEBAR: CONVERSATION HISTORY                         */}
      {/* ───────────────────────────────────────────────────────────── */}
      <div className="w-64 border-r border-white/5 bg-[#0A0F18]/90 flex flex-col shrink-0">
        {/* New Chat Button */}
        <div className="p-3 border-b border-white/5">
          <button
            onClick={handleNewChat}
            className="w-full flex items-center justify-center gap-2 py-2 px-3 rounded-xl bg-gradient-to-r from-cyan-500/20 to-blue-500/20 hover:from-cyan-500/30 hover:to-blue-500/30 border border-cyan-500/40 text-cyan-300 text-xs font-medium shadow-[0_0_15px_rgba(34,211,238,0.15)] transition-all"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>New Conversation</span>
          </button>
        </div>

        {/* Sessions List */}
        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {loadingSessions ? (
            <div className="p-4 text-center text-xs text-slate-500">Loading history...</div>
          ) : sessions.length === 0 ? (
            <div className="p-4 text-center text-xs text-slate-500">No past sessions yet</div>
          ) : (
            sessions.map((sess) => {
              const isSelected = sess.session_id === activeSessionId;
              return (
                <div
                  key={sess.session_id}
                  onClick={() => loadSessionMessages(sess.session_id)}
                  className={`group flex items-center justify-between p-2.5 rounded-lg cursor-pointer text-xs transition-all ${
                    isSelected
                      ? "bg-cyan-500/10 border border-cyan-500/30 text-cyan-200"
                      : "text-slate-400 hover:bg-white/5 hover:text-slate-200"
                  }`}
                >
                  <div className="truncate pr-2">
                    <p className="font-medium truncate">{sess.title}</p>
                    <p className="text-[10px] text-slate-500 mt-0.5">
                      {sess.message_count} messages
                    </p>
                  </div>
                  <button
                    onClick={(e) => handleDeleteSession(sess.session_id, e)}
                    className="opacity-0 group-hover:opacity-100 p-1 hover:text-rose-400 text-slate-500 transition-opacity"
                    title="Delete session"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              );
            })
          )}
        </div>

        {/* Bottom Model & Status Badge */}
        <div className="p-3 border-t border-white/5 bg-black/20 text-[11px] text-slate-400 flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 min-w-0">
            <span
              className={`w-2 h-2 rounded-full shrink-0 ${
                modelRuntime?.inference_state === "loaded_ready" || modelRuntime?.inference_state === "ready"
                  ? "bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.8)]"
                  : modelRuntime?.inference_state === "blocked" || modelRuntime?.inference_state === "ollama_offline"
                  ? "bg-amber-400 shadow-[0_0_8px_rgba(251,191,36,0.8)]"
                  : "bg-slate-400"
              }`}
            />
            <span className="font-mono text-slate-300 truncate">{activeModel}</span>
          </div>
          <span
            className={`text-[10px] font-mono shrink-0 ${
              modelRuntime?.inference_state === "loaded_ready"
                ? "text-emerald-400"
                : modelRuntime?.inference_state === "ready"
                ? "text-cyan-400"
                : modelRuntime?.inference_state === "blocked" || modelRuntime?.inference_state === "ollama_offline"
                ? "text-amber-300"
                : "text-slate-400"
            }`}
          >
            {modelRuntime?.inference_state === "loaded_ready"
              ? "LOADED (LOCAL)"
              : modelRuntime?.inference_state === "ready"
              ? "READY (LOCAL)"
              : modelRuntime?.inference_state === "blocked"
              ? "BLOCKED"
              : modelRuntime?.inference_state === "ollama_offline"
              ? "OLLAMA OFFLINE"
              : "CHECKING..."}
          </span>
        </div>
      </div>

      {/* ───────────────────────────────────────────────────────────── */}
      {/* 2. CENTER: MAIN CHAT INTERACTION & REASONING STREAM           */}
      {/* ───────────────────────────────────────────────────────────── */}
      <div className="flex-1 min-w-0 flex flex-col bg-[#070B11] overflow-hidden">
        {/* Chat Status Header */}
        <div className="min-h-11 px-4 py-1.5 border-b border-white/5 bg-[#090E17]/60 flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex items-center gap-2 min-w-0">
            <Bot className="w-4 h-4 text-cyan-400 shrink-0" />
            <span className="font-medium text-slate-200 truncate">{activeSession?.title || "Conversation"}</span>
            <span className="text-slate-500 font-mono text-[10px] truncate">({activeSessionId})</span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Auto-Speak Toggle */}
            <button
              onClick={() => setAutoSpeak(!autoSpeak)}
              className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[11px] font-mono transition-all ${
                autoSpeak
                  ? "bg-purple-950/70 border-purple-500/50 text-purple-300 shadow-[0_0_8px_rgba(168,85,247,0.3)]"
                  : "bg-white/5 border-white/10 text-slate-400 hover:text-slate-200"
              }`}
              title={autoSpeak ? "Auto-speak enabled (Click to mute)" : "Auto-speak disabled (Click to enable spoken responses)"}
            >
              {autoSpeak ? <Volume2 className="w-3 h-3 text-purple-400" /> : <VolumeX className="w-3 h-3" />}
              <span>{autoSpeak ? "Voice: Active" : "Voice: Muted"}</span>
            </button>

            {/* Phase Status Pill */}
            <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-white/5 border border-white/10 text-[11px]">
              <span
                className={`w-1.5 h-1.5 rounded-full ${
                  isSending ? "bg-amber-400 animate-pulse" : "bg-emerald-400"
                }`}
              />
              <span className="text-slate-300 font-mono">{phaseStatus}</span>
            </div>

            {/* Privacy Guarantee Pill */}
            <div className="flex items-center gap-1 px-2.5 py-1 rounded-full bg-cyan-950/40 border border-cyan-800/40 text-[11px] text-cyan-300">
              <Shield className="w-3 h-3 text-cyan-400" />
              <span>Offline Verified</span>
            </div>
          </div>
        </div>

        {/* Message Stream */}
        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {backendError && (
            <div
              role="alert"
              className="max-w-4xl mx-auto px-4 py-2.5 rounded-xl bg-red-950/60 border border-red-500/40 text-red-200 text-xs flex items-center justify-between gap-2"
            >
              <span>{backendError}</span>
              <button
                onClick={() => void loadSessions()}
                className="px-2.5 py-1 rounded-lg bg-red-500/20 hover:bg-red-500/30 border border-red-400/40 text-red-100 shrink-0"
              >
                Retry
              </button>
            </div>
          )}
          {(!activeSession || activeSession.messages.length === 0) && (
            <div className="max-w-4xl mx-auto py-6 px-2 space-y-6">
              {/* Daily Operating System Greeting Banner */}
              <div className="p-6 rounded-2xl bg-gradient-to-br from-[#0E1524] to-[#0A0F1A] border border-cyan-500/20 shadow-2xl relative overflow-hidden">
                <div className="absolute top-0 right-0 w-80 h-80 bg-cyan-500/5 rounded-full blur-3xl pointer-events-none" />
                <div className="flex items-start justify-between relative z-10">
                  <div className="space-y-2">
                    <div className="flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.8)]" />
                      <span className="text-[11px] font-mono text-cyan-300 uppercase tracking-wider">
                        Sovereign OS Active · 100% Offline
                      </span>
                    </div>
                    <h2 className="text-2xl font-bold text-white tracking-tight font-['Syne']">
                      Welcome to MEREV Daily Hub
                    </h2>
                    <p className="text-xs text-slate-300 max-w-xl leading-relaxed">
                      Your autonomous personal AI operating system. Reason, plan tasks, query persistent memory, and execute tools locally with zero external network leakage.
                    </p>
                  </div>
                  <div className="hidden sm:flex flex-col items-end gap-1.5 text-right font-mono text-[11px]">
                    <span className="px-2.5 py-1 rounded-full bg-cyan-950/70 text-cyan-300 border border-cyan-500/30">
                      Model: {activeModel}
                    </span>
                    <span className="text-slate-400 text-[10px]">
                      Compute: {hardware?.cpu_logical_cores ? `${hardware.cpu_logical_cores} Cores · AMD Ryzen 7` : 'CPU (16 Threads)'}
                    </span>
                  </div>
                </div>

                {/* Key Pillars Badges */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-5 border-t border-white/5 mt-5">
                  <div className="p-2.5 rounded-xl bg-black/40 border border-white/5 flex items-center gap-2.5">
                    <Cpu className="w-4 h-4 text-cyan-400 shrink-0" />
                    <div className="truncate">
                      <p className="text-[11px] font-semibold text-slate-200">Local Inference</p>
                      <p className="text-[9px] text-slate-400 truncate">Ollama · Zero Cloud APIs</p>
                    </div>
                  </div>
                  <div className="p-2.5 rounded-xl bg-black/40 border border-white/5 flex items-center gap-2.5">
                    <Shield className="w-4 h-4 text-emerald-400 shrink-0" />
                    <div className="truncate">
                      <p className="text-[11px] font-semibold text-slate-200">Total Privacy</p>
                      <p className="text-[9px] text-slate-400 truncate">Loopback Sandbox</p>
                    </div>
                  </div>
                  <div className="p-2.5 rounded-xl bg-black/40 border border-white/5 flex items-center gap-2.5">
                    <Layers className="w-4 h-4 text-purple-400 shrink-0" />
                    <div className="truncate">
                      <p className="text-[11px] font-semibold text-slate-200">Persistent Memory</p>
                      <p className="text-[9px] text-slate-400 truncate">Cross-Session SQLite</p>
                    </div>
                  </div>
                  <div className="p-2.5 rounded-xl bg-black/40 border border-white/5 flex items-center gap-2.5">
                    <Mic className="w-4 h-4 text-amber-400 shrink-0" />
                    <div className="truncate">
                      <p className="text-[11px] font-semibold text-slate-200">Voice Ready</p>
                      <p className="text-[9px] text-slate-400 truncate">Push-to-Talk & TTS</p>
                    </div>
                  </div>
                </div>
              </div>

              {/* Daily Operating Actions Grid */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {/* Morning Briefing Quick Launch Card */}
                <div className="p-5 rounded-2xl bg-[#0E1522] border border-white/5 hover:border-cyan-500/30 transition-all space-y-3">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <Sparkles className="w-4 h-4 text-cyan-400" />
                      <h3 className="text-xs font-bold text-white">Daily Morning Briefing</h3>
                    </div>
                    <span className="text-[10px] font-mono text-cyan-400 px-2 py-0.5 rounded-full bg-cyan-950/80 border border-cyan-800">
                      Recommended
                    </span>
                  </div>
                  <p className="text-xs text-slate-400 leading-relaxed">
                    Synthesize today's schedule, pending tasks, system health, and suggested priorities into a cohesive summary.
                  </p>
                  <button
                    onClick={handleGenerateBriefing}
                    disabled={generatingBriefing}
                    className="w-full py-2 px-3 rounded-xl bg-gradient-to-r from-cyan-600/30 to-blue-600/30 hover:from-cyan-600/40 hover:to-blue-600/40 border border-cyan-500/40 text-cyan-200 text-xs font-medium transition-all shadow-[0_0_12px_rgba(34,211,238,0.15)] flex items-center justify-center gap-2"
                  >
                    <Sparkles className={`w-3.5 h-3.5 ${generatingBriefing ? "animate-spin" : ""}`} />
                    <span>{generatingBriefing ? "Synthesizing Briefing..." : "Generate Today's Briefing"}</span>
                  </button>
                </div>

                {/* Priority Queue Card */}
                <div className="p-5 rounded-2xl bg-[#0E1522] border border-white/5 hover:border-teal-500/30 transition-all space-y-3">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <CheckCircle2 className="w-4 h-4 text-teal-400" />
                      <h3 className="text-xs font-bold text-white">Active Priorities</h3>
                    </div>
                    <span className="text-[10px] font-mono text-teal-300 px-2 py-0.5 rounded-full bg-teal-950/80 border border-teal-800">
                      {tasks.length} pending
                    </span>
                  </div>
                  <div className="space-y-1.5 min-h-[56px]">
                    {tasks.length === 0 ? (
                      <p className="text-xs text-slate-500 py-2">No pending tasks. You're all caught up!</p>
                    ) : (
                      tasks.slice(0, 2).map((t) => (
                        <div
                          key={t.task_id}
                          onClick={() => handleToggleTask(t.task_id, t.status)}
                          className="flex items-center gap-2 p-1.5 rounded-lg bg-black/30 hover:bg-white/5 cursor-pointer text-xs"
                        >
                          <div className="w-3.5 h-3.5 rounded border border-teal-500/50 flex items-center justify-center shrink-0">
                            {t.status === "completed" && <Check className="w-2.5 h-2.5 text-teal-400" />}
                          </div>
                          <span className="text-slate-200 truncate flex-1">{t.title}</span>
                          <span className="text-[9px] font-mono text-slate-500">{t.priority}</span>
                        </div>
                      ))
                    )}
                  </div>
                  <button
                    onClick={() => handleSendMessage("What are my pending tasks and high-priority actions?")}
                    className="w-full py-2 px-3 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-slate-300 text-xs font-medium transition-all flex items-center justify-center gap-2"
                  >
                    <span>Inspect Pending Tasks</span>
                    <ArrowRight className="w-3 h-3 text-slate-400" />
                  </button>
                </div>
              </div>

              {/* Quick Action Starter Prompts */}
              <div className="space-y-2">
                <span className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider block">
                  Suggested Starter Prompts
                </span>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  <button
                    onClick={() => handleSendMessage("Plan my day based on current pending tasks and priorities.")}
                    className="p-3 rounded-xl bg-[#0B1019] hover:bg-cyan-500/10 border border-white/5 hover:border-cyan-500/30 text-left transition-all group"
                  >
                    <p className="text-xs font-semibold text-cyan-300 group-hover:text-cyan-200">⚡ Plan My Day</p>
                    <p className="text-[10px] text-slate-400 mt-0.5">Synthesize tasks and daily focus plan</p>
                  </button>
                  <button
                    onClick={() => handleSendMessage("What do you remember about my system architecture and lessons?")}
                    className="p-3 rounded-xl bg-[#0B1019] hover:bg-cyan-500/10 border border-white/5 hover:border-cyan-500/30 text-left transition-all group"
                  >
                    <p className="text-xs font-semibold text-purple-300 group-hover:text-purple-200">🧠 Recall System Memory</p>
                    <p className="text-[10px] text-slate-400 mt-0.5">Query persistent memory and lessons</p>
                  </button>
                  <button
                    onClick={() => handleSendMessage("Calculate (4096 / 16) * 3 + 250")}
                    className="p-3 rounded-xl bg-[#0B1019] hover:bg-cyan-500/10 border border-white/5 hover:border-cyan-500/30 text-left transition-all group"
                  >
                    <p className="text-xs font-semibold text-emerald-300 group-hover:text-emerald-200">🧮 Fast Math Calculator</p>
                    <p className="text-[10px] text-slate-400 mt-0.5">Deterministic arithmetic calculation</p>
                  </button>
                  <button
                    onClick={() => handleSendMessage("Research WebAssembly memory sandboxing and security guarantees")}
                    className="p-3 rounded-xl bg-[#0B1019] hover:bg-cyan-500/10 border border-white/5 hover:border-cyan-500/30 text-left transition-all group"
                  >
                    <p className="text-xs font-semibold text-sky-300 group-hover:text-sky-200">🔬 Autonomous Research</p>
                    <p className="text-[10px] text-slate-400 mt-0.5">Multi-source investigation with citations</p>
                  </button>
                  <button
                    onClick={() => handleSendMessage("Plan a step by step database migration strategy with risk analysis")}
                    className="p-3 rounded-xl bg-[#0B1019] hover:bg-cyan-500/10 border border-white/5 hover:border-cyan-500/30 text-left transition-all group"
                  >
                    <p className="text-xs font-semibold text-indigo-300 group-hover:text-indigo-200">📋 Inspectable Plan</p>
                    <p className="text-[10px] text-slate-400 mt-0.5">Synthesize inspectable plan with risk criteria</p>
                  </button>
                  <button
                    onClick={() => handleSendMessage("Explain how MEREV achieves 100% data sovereignty without cloud APIs.")}
                    className="p-3 rounded-xl bg-[#0B1019] hover:bg-cyan-500/10 border border-white/5 hover:border-cyan-500/30 text-left transition-all group"
                  >
                    <p className="text-xs font-semibold text-amber-300 group-hover:text-amber-200">🛡️ Verify Data Sovereignty</p>
                    <p className="text-[10px] text-slate-400 mt-0.5">Inspect local-only offline guarantee</p>
                  </button>
                </div>
              </div>
            </div>
          )}

          {activeSession?.messages.map((msg, idx) => {
            const isUser = msg.role === "user";
            const thoughtsOpen = expandedThoughts[idx] ?? false;

            return (
              <div
                key={idx}
                className={`flex gap-3 max-w-3xl ${
                  isUser ? "ml-auto justify-end" : "mr-auto justify-start"
                }`}
              >
                {!isUser && (
                  <div className="w-7 h-7 rounded-lg bg-cyan-950/60 border border-cyan-500/40 flex items-center justify-center shrink-0 mt-0.5">
                    <Bot className="w-4 h-4 text-cyan-300" />
                  </div>
                )}

                <div
                  className={`rounded-2xl p-4 text-xs leading-relaxed ${
                    isUser
                      ? "bg-gradient-to-r from-cyan-600/30 to-blue-600/30 border border-cyan-500/40 text-cyan-100 shadow-[0_0_15px_rgba(34,211,238,0.1)]"
                      : "bg-[#0E1523]/90 border border-white/10 text-slate-200 shadow-lg"
                  }`}
                >
                  {/* Message Header for Assistant */}
                  {!isUser && (
                    <div className="flex items-center justify-between pb-1.5 mb-2 border-b border-white/5">
                      <div className="flex items-center gap-2">
                        <span className="text-[10px] font-mono text-cyan-400">MEREV Sovereign AI</span>
                        {msg.status && msg.status !== "completed" && (
                          <span
                            data-testid="assistant-msg-status"
                            className={`text-[9px] font-mono uppercase px-1.5 py-0.5 rounded border ${
                              msg.status === "failed" || msg.status === "unavailable"
                                ? "bg-rose-950/70 border-rose-500/40 text-rose-300"
                                : msg.status === "partial" || msg.status === "degraded"
                                  ? "bg-amber-950/70 border-amber-500/40 text-amber-300"
                                  : "bg-slate-800 border-white/10 text-slate-300"
                            }`}
                          >
                            {msg.status}
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={(e) => handleCopyMessage(msg.content, idx, e)}
                          className="p-1 px-1.5 rounded hover:bg-white/10 text-slate-400 hover:text-cyan-300 transition-colors flex items-center gap-1 text-[10px] font-mono"
                          title="Copy complete response to clipboard"
                        >
                          {copiedMessageIndex === idx ? (
                            <>
                              <Check className="w-3 h-3 text-emerald-400" />
                              <span className="text-emerald-400 font-medium">Copied!</span>
                            </>
                          ) : (
                            <>
                              <Copy className="w-3 h-3 text-slate-400" />
                              <span>Copy</span>
                            </>
                          )}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleSpeakText(msg.content)}
                          className="p-1 px-1.5 rounded hover:bg-white/10 text-slate-400 hover:text-cyan-300 transition-colors flex items-center gap-1 text-[10px] font-mono"
                          title="Speak response aloud"
                        >
                          <Volume2 className="w-3 h-3 text-cyan-400" />
                          <span>Listen</span>
                        </button>
                      </div>
                    </div>
                  )}

                  {/* Message Content with Code Block Rendering & Manual Text Selection */}
                  <div className="select-text">
                    {renderMessageContent(msg.content, idx)}
                  </div>

                  {/* Generated Artifacts */}
                  {msg.artifacts && msg.artifacts.length > 0 && (
                    <div className="mt-3 pt-3 border-t border-white/10 space-y-2 select-text">
                      <p className="text-[10px] font-mono uppercase tracking-wider text-cyan-400">
                        Generated Artifacts ({msg.artifacts.length})
                      </p>
                      {msg.artifacts.map((art, aIdx) => {
                        const liveJob = art.type === "job_reference" && art.job_id ? jobStates[art.job_id] : undefined;
                        const jobStatus = liveJob?.status || "queued";
                        const jobPct = Math.max(0, Math.min(100, Math.round((liveJob?.progress ?? 0) * 100)));
                        const latestUpdate = liveJob?.progress_updates?.[liveJob.progress_updates.length - 1];
                        const jobResultText =
                          liveJob?.result == null
                            ? null
                            : typeof liveJob.result === "string"
                              ? liveJob.result
                              : liveJob.result.response ||
                                liveJob.result.reply ||
                                liveJob.result.diagnostics_summary ||
                                liveJob.result.output ||
                                JSON.stringify(liveJob.result, null, 2);

                        return (
                          <div
                            key={aIdx}
                            className="p-2.5 rounded-lg bg-black/40 border border-white/10 text-slate-300 font-mono text-[11px] select-text"
                          >
                            <div className="flex items-center justify-between mb-1">
                              <span className="font-semibold text-cyan-300">{art.name}</span>
                              <div className="flex items-center gap-1.5">
                                {art.content && (
                                  <button
                                    type="button"
                                    onClick={(e) => handleCopyArtifact(art.content, `${idx}-${aIdx}`, e)}
                                    className="px-1.5 py-0.5 rounded hover:bg-white/10 text-slate-400 hover:text-cyan-300 transition-colors flex items-center gap-1 text-[9px] font-mono"
                                    title="Copy artifact content to clipboard"
                                  >
                                    {copiedArtifactKey === `${idx}-${aIdx}` ? (
                                      <>
                                        <Check className="w-2.5 h-2.5 text-emerald-400" />
                                        <span className="text-emerald-400">Copied</span>
                                      </>
                                    ) : (
                                      <>
                                        <Copy className="w-2.5 h-2.5" />
                                        <span>Copy</span>
                                      </>
                                    )}
                                  </button>
                                )}
                                <span className="text-[9px] px-1.5 py-0.5 rounded bg-cyan-950 border border-cyan-800 text-cyan-400">
                                  {art.type}
                                </span>
                              </div>
                            </div>

                            {art.type === "job_reference" && art.job_id && (
                              <div className="mt-2 space-y-2 border-t border-white/5 pt-2">
                                <div className="flex items-center justify-between gap-2 text-[10px]">
                                  <div className="flex items-center gap-2">
                                    <span
                                      data-testid={`job-status-${art.job_id}`}
                                      className={`px-1.5 py-0.5 rounded uppercase font-semibold border ${
                                        jobStatus === "completed"
                                          ? "bg-emerald-950/70 border-emerald-500/40 text-emerald-300"
                                          : jobStatus === "failed"
                                            ? "bg-rose-950/70 border-rose-500/40 text-rose-300"
                                            : jobStatus === "cancelled"
                                              ? "bg-amber-950/70 border-amber-500/40 text-amber-300"
                                              : "bg-cyan-950/70 border-cyan-500/40 text-cyan-300"
                                      }`}
                                    >
                                      {jobStatus}
                                    </span>
                                    <span className="text-slate-400">
                                      Stage: <span className="text-slate-200">{liveJob?.current_stage || "queued"}</span> ({jobPct}%)
                                    </span>
                                  </div>
                                  {!isTerminalJobStatus(jobStatus) && !jobErrors[art.job_id] && (
                                    <button
                                      type="button"
                                      disabled={Boolean(cancellingJobs[art.job_id])}
                                      onClick={() => handleCancelJob(art.job_id!)}
                                      className="px-2 py-0.5 rounded bg-rose-950/60 hover:bg-rose-900/70 disabled:opacity-50 border border-rose-500/30 text-rose-300 text-[9px] transition-colors"
                                    >
                                      {cancellingJobs[art.job_id] ? "Cancelling..." : "Cancel"}
                                    </button>
                                  )}
                                </div>

                                <div className="w-full h-1.5 rounded-full bg-white/10 overflow-hidden">
                                  <div
                                    className={`h-full transition-all duration-300 ${
                                      jobStatus === "failed"
                                        ? "bg-rose-400"
                                        : jobStatus === "cancelled"
                                          ? "bg-amber-400"
                                          : jobStatus === "completed"
                                            ? "bg-emerald-400"
                                            : "bg-cyan-400"
                                    }`}
                                    style={{ width: `${jobPct}%` }}
                                  />
                                </div>

                                {latestUpdate?.message && (
                                  <div className="text-[10px] text-slate-400">
                                    {latestUpdate.message}
                                  </div>
                                )}

                                {(liveJob?.error || jobErrors[art.job_id]) && (
                                  <div className="p-2 rounded bg-rose-950/40 border border-rose-500/30 text-[10px] text-rose-200 whitespace-pre-wrap">
                                    Error: {liveJob?.error || jobErrors[art.job_id]}
                                  </div>
                                )}

                                {jobStatus === "completed" && jobResultText && (
                                  <div className="p-2.5 rounded bg-black/50 border border-emerald-500/20 text-[11px] text-slate-200 font-sans">
                                    {renderMessageContent(jobResultText, idx * 100 + aIdx + 1)}
                                  </div>
                                )}
                              </div>
                            )}

                            {art.content && (
                              <div className="mt-1 p-2 rounded bg-black/50 text-[10px] text-slate-400 whitespace-pre-wrap max-h-48 overflow-y-auto select-text font-mono">
                                {art.content}
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}

                  {/* Expandable Reasoning Process */}
                  {!isUser && (msg.thought_steps?.length || msg.latency_ms || msg.tools_used?.length) && (
                    <div className="mt-3 pt-2 border-t border-white/5">
                      <button
                        onClick={() =>
                          setExpandedThoughts((prev) => ({
                            ...prev,
                            [idx]: !thoughtsOpen,
                          }))
                        }
                        className="flex items-center gap-1.5 text-[10px] text-slate-400 hover:text-cyan-300 transition-colors font-mono"
                      >
                        {thoughtsOpen ? (
                          <ChevronDown className="w-3 h-3" />
                        ) : (
                          <ChevronRight className="w-3 h-3" />
                        )}
                        <span>Reasoning & Execution Trace</span>
                        {msg.latency_ms && (
                          <span className="text-slate-500">({(msg.latency_ms / 1000).toFixed(2)}s)</span>
                        )}
                        {msg.tools_used && msg.tools_used.length > 0 && (
                          <span className="px-1.5 py-0.2 rounded bg-purple-950/60 border border-purple-800/40 text-purple-300 text-[9px]">
                            {msg.tools_used.join(", ")}
                          </span>
                        )}
                      </button>

                      {thoughtsOpen && (
                        <div className="mt-2 p-2.5 rounded-xl bg-black/50 border border-white/5 space-y-1 text-[11px] font-mono text-slate-400">
                          {msg.thought_steps?.map((step, sIdx) => (
                            <div key={sIdx} className="flex items-center gap-1.5">
                              <span className="w-1 h-1 rounded-full bg-cyan-400" />
                              <span>{step}</span>
                            </div>
                          ))}
                          <div className="pt-1 text-[10px] text-slate-500 flex items-center justify-between border-t border-white/5 mt-1">
                            <span>Model: {msg.model_used || activeModel}</span>
                            <span>Latency: {msg.latency_ms ? `${msg.latency_ms}ms` : "sub-second"}</span>
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>

                {isUser && (
                  <div className="w-7 h-7 rounded-lg bg-blue-950/60 border border-blue-500/40 flex items-center justify-center shrink-0 mt-0.5">
                    <User className="w-4 h-4 text-blue-300" />
                  </div>
                )}
              </div>
            );
          })}
          <div ref={messagesEndRef} />
        </div>

        {/* Quick Action Chips & Input Box */}
        <div className="p-3 border-t border-white/5 bg-[#090E17]/80 space-y-2">
          {/* Quick Action Chips */}
          <div className="flex items-center gap-1.5 overflow-x-auto pb-1 text-xs">
            <button
              onClick={() => handleSendMessage("Generate daily briefing")}
              disabled={isSending}
              className="px-2.5 py-1 rounded-lg bg-white/5 hover:bg-cyan-500/10 border border-white/10 hover:border-cyan-500/30 text-slate-300 hover:text-cyan-200 shrink-0 transition-all flex items-center gap-1 text-[11px]"
            >
              <Sparkles className="w-3 h-3 text-cyan-400" />
              <span>Daily Briefing</span>
            </button>
            <button
              onClick={() => handleSendMessage("What are my pending tasks?")}
              disabled={isSending}
              className="px-2.5 py-1 rounded-lg bg-white/5 hover:bg-cyan-500/10 border border-white/10 hover:border-cyan-500/30 text-slate-300 hover:text-cyan-200 shrink-0 transition-all flex items-center gap-1 text-[11px]"
            >
              <CheckCircle2 className="w-3 h-3 text-emerald-400" />
              <span>My Tasks</span>
            </button>
            <button
              onClick={() => handleSendMessage("Calculate (125 * 8) + 450")}
              disabled={isSending}
              className="px-2.5 py-1 rounded-lg bg-white/5 hover:bg-cyan-500/10 border border-white/10 hover:border-cyan-500/30 text-slate-300 hover:text-cyan-200 shrink-0 transition-all flex items-center gap-1 text-[11px]"
            >
              <Wrench className="w-3 h-3 text-purple-400" />
              <span>Math Calc</span>
            </button>
            <button
              onClick={() => handleSendMessage("What do you remember about my system codename?")}
              disabled={isSending}
              className="px-2.5 py-1 rounded-lg bg-white/5 hover:bg-cyan-500/10 border border-white/10 hover:border-cyan-500/30 text-slate-300 hover:text-cyan-200 shrink-0 transition-all flex items-center gap-1 text-[11px]"
            >
              <Layers className="w-3 h-3 text-amber-400" />
              <span>Memory Recall</span>
            </button>
          </div>

          {/* Prompt Input Field */}
          <div className="flex items-center gap-2">
            {/* Push-to-Talk Microphone Button */}
            <button
              type="button"
              onClick={toggleRecording}
              className={`p-2 rounded-xl border transition-all ${
                isRecording
                  ? "bg-red-500/20 border-red-500 text-red-300 animate-pulse shadow-[0_0_15px_rgba(239,68,68,0.5)]"
                  : "bg-white/5 hover:bg-white/10 border-white/10 text-slate-400 hover:text-cyan-300"
              }`}
              title={isRecording ? "Listening... Click to stop" : "Push-to-talk: Speak to MEREV"}
            >
              {isRecording ? <MicOff className="w-3.5 h-3.5" /> : <Mic className="w-3.5 h-3.5" />}
            </button>

            {/* Stop Audio Button (When speaking) */}
            {isPlayingAudio && (
              <button
                type="button"
                onClick={stopAudio}
                className="px-2.5 py-1.5 rounded-xl bg-amber-500/20 border border-amber-500 text-amber-300 text-xs font-mono flex items-center gap-1 animate-pulse"
                title="Stop speaking"
              >
                <Square className="w-3 h-3 fill-current" />
                <span className="text-[10px]">Stop Audio</span>
              </button>
            )}

            <input
              type="text"
              value={inputMessage}
              onChange={(e) => setInputMessage(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleSendMessage();
                }
              }}
              placeholder={isRecording ? "Listening to your voice..." : `Ask MEREV or instruct actions... (Enter to send)`}
              disabled={isSending}
              className={`flex-1 py-2 px-3.5 rounded-xl bg-black/50 border focus:outline-none focus:ring-1 text-xs text-slate-200 placeholder-slate-500 transition-all ${
                isRecording
                  ? "border-red-500/50 ring-red-500/30"
                  : "border-white/10 focus:border-cyan-500/50 focus:ring-cyan-500/30"
              }`}
            />
            <button
              onClick={() => handleSendMessage()}
              disabled={isSending || !inputMessage.trim()}
              className="p-2 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 disabled:opacity-40 disabled:cursor-not-allowed text-white shadow-[0_0_15px_rgba(34,211,238,0.3)] transition-all shrink-0"
            >
              <Send className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* ───────────────────────────────────────────────────────────── */}
      {/* 3. RIGHT SIDEBAR: QUICK PERSONAL HUB & DAILY TASKS            */}
      {/* ───────────────────────────────────────────────────────────── */}
      <div className="w-72 border-l border-white/5 bg-[#0A0F18]/80 flex flex-col shrink-0 overflow-y-auto p-3 space-y-4">
        {/* Quick Task Hub */}
        <div className="p-3 rounded-2xl bg-[#0E1522] border border-white/5 space-y-3 shadow-lg">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 text-cyan-400" />
              <span className="text-xs font-semibold text-slate-200">Daily Tasks</span>
            </div>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-cyan-950 border border-cyan-800 text-cyan-300">
              {tasks.length} pending
            </span>
          </div>

          {/* Quick Add Form */}
          <form onSubmit={handleAddQuickTask} className="flex gap-1.5">
            <input
              type="text"
              value={quickTaskTitle}
              onChange={(e) => setQuickTaskTitle(e.target.value)}
              placeholder="Add personal task..."
              className="flex-1 py-1.5 px-2.5 rounded-lg bg-black/40 border border-white/10 text-[11px] text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500/40"
            />
            <button
              type="submit"
              className="px-2 py-1 rounded-lg bg-cyan-500/20 hover:bg-cyan-500/30 text-cyan-300 border border-cyan-500/40 text-xs transition-all"
            >
              <Plus className="w-3 h-3" />
            </button>
          </form>

          {/* Tasks List */}
          <div className="space-y-1.5 max-h-48 overflow-y-auto">
            {tasks.length === 0 ? (
              <p className="text-[11px] text-slate-500 text-center py-2">No pending tasks</p>
            ) : (
              tasks.slice(0, 6).map((t) => (
                <div
                  key={t.task_id}
                  onClick={() => handleToggleTask(t.task_id, t.status)}
                  className="flex items-start gap-2 p-1.5 rounded-lg hover:bg-white/5 cursor-pointer transition-colors group"
                >
                  <div className="w-3.5 h-3.5 rounded border border-slate-500 mt-0.5 flex items-center justify-center shrink-0 group-hover:border-cyan-400">
                    {t.status === "completed" && <Check className="w-2.5 h-2.5 text-cyan-400" />}
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-[11px] text-slate-300 truncate">{t.title}</p>
                    <span className="text-[9px] text-slate-500 font-mono">{t.category}</span>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Daily Briefing Card */}
        <div className="p-3 rounded-2xl bg-[#0E1522] border border-white/5 space-y-2.5 shadow-lg">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-200">Morning Briefing</span>
            <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
          </div>
          <p className="text-[11px] text-slate-400 leading-relaxed">
            Synthesize tasks, system state, and recommended focus schedule into a structured brief.
          </p>
          <button
            onClick={handleGenerateBriefing}
            disabled={generatingBriefing}
            className="w-full py-1.5 px-3 rounded-xl bg-gradient-to-r from-blue-600/30 to-cyan-600/30 hover:from-blue-600/40 hover:to-cyan-600/40 border border-blue-500/40 text-blue-200 text-xs font-medium transition-all shadow-[0_0_12px_rgba(59,130,246,0.2)]"
          >
            {generatingBriefing ? "Synthesizing..." : "View Today's Briefing"}
          </button>
        </div>

        {/* System Sovereign Health */}
        <div className="p-3 rounded-2xl bg-[#0E1522] border border-white/5 space-y-2 shadow-lg text-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-200">System Sovereignty</span>
            <Shield className="w-3.5 h-3.5 text-emerald-400" />
          </div>
          <div className="space-y-1.5 text-[11px] font-mono text-slate-400">
            <div className="flex justify-between">
              <span>Compute Mode:</span>
              <span className="text-cyan-300">
                {modelRuntime?.execution_mode === "gpu_offload"
                  ? "GPU + CPU Hybrid"
                  : hardware?.cpu_logical_cores
                  ? `CPU (${hardware.cpu_logical_cores}T)`
                  : "CPU Threaded"}
              </span>
            </div>
            <div className="flex justify-between">
              <span>Accelerator:</span>
              <span
                className={
                  modelRuntime?.execution_mode === "gpu_offload" && hardware?.gpu_status === "ONLINE"
                    ? "text-emerald-400"
                    : "text-amber-400"
                }
              >
                {modelRuntime?.execution_mode === "gpu_offload" && hardware?.gpu_status === "ONLINE"
                  ? "RTX 3050 GPU Offload"
                  : hardware?.gpu_name
                  ? "CPU Fallback"
                  : "Direct CPU"}
              </span>
            </div>
            <div className="flex justify-between">
              <span>Ollama Server:</span>
              <span className={modelRuntime?.ollama_running ? "text-emerald-400" : "text-red-400"}>
                {modelRuntime ? (modelRuntime.ollama_running ? "Running" : "Offline") : "Checking..."}
              </span>
            </div>
            <div className="flex justify-between">
              <span>Total / Avail RAM:</span>
              <span className="text-slate-200">
                {modelRuntime?.ram_total_gb ?? hardware?.ram_total_gb ?? "—"} GB /{" "}
                {modelRuntime?.ram_available_gb ?? hardware?.ram_available_gb ?? "—"} GB
              </span>
            </div>
            <div className="flex justify-between">
              <span>VRAM Free / Total:</span>
              <span className="text-slate-200">
                {modelRuntime?.vram_free_gb ?? hardware?.vram_free_gb ?? "—"} GB /{" "}
                {modelRuntime?.vram_total_gb ?? hardware?.vram_total_gb ?? "—"} GB
              </span>
            </div>
            <div className="flex justify-between">
              <span>MEREV Private WS:</span>
              <span className="text-slate-200">
                {modelRuntime?.merev_private_mb != null
                  ? `${modelRuntime.merev_private_mb} MB`
                  : modelRuntime?.merev_working_set_mb != null
                  ? `${modelRuntime.merev_working_set_mb} MB`
                  : "—"}
              </span>
            </div>
            <div className="flex justify-between">
              <span>Ollama Memory:</span>
              <span className="text-slate-200">
                {modelRuntime?.ollama_rss_mb != null ? `${modelRuntime.ollama_rss_mb} MB` : "—"}
              </span>
            </div>
            <div className="flex justify-between">
              <span>Pressure / Act / Def:</span>
              <span className="text-cyan-300">
                {modelRuntime?.budget_mode || "—"} ·{" "}
                {Array.isArray(modelRuntime?.active_operations) ? modelRuntime.active_operations.length : 0} ·{" "}
                {modelRuntime?.pending_deferred_count ?? 0}
              </span>
            </div>
            <div className="flex justify-between">
              <span>Configured Model:</span>
              <span className="text-cyan-300 truncate max-w-[130px]">{activeModel}</span>
            </div>
            <div className="flex justify-between">
              <span>Model State:</span>
              <span
                className={
                  modelRuntime?.model_loaded
                    ? "text-emerald-400"
                    : modelRuntime?.model_installed
                    ? "text-cyan-300"
                    : "text-amber-400"
                }
              >
                {modelRuntime
                  ? modelRuntime.model_loaded
                    ? "Loaded in VRAM"
                    : modelRuntime.model_installed
                    ? "Installed (Idle)"
                    : "Not Installed"
                  : "Checking..."}
              </span>
            </div>
            <div className="flex justify-between">
              <span>Inference Gate:</span>
              <span className={modelRuntime?.admission_ready ? "text-emerald-400" : "text-amber-400"}>
                {modelRuntime
                  ? modelRuntime.admission_ready
                    ? `Admitted (${modelRuntime.execution_mode})`
                    : "Blocked"
                  : "Checking..."}
              </span>
            </div>
            {modelRuntime && !modelRuntime.admission_ready && modelRuntime.admission_reason && (
              <div className="pt-1 text-[10px] text-amber-300 leading-snug break-words">
                {modelRuntime.admission_reason}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Copy Feedback Notice Banner */}
      {copyFeedbackNotice && (
        <div className="fixed bottom-20 left-1/2 -translate-x-1/2 z-50 px-4 py-2 rounded-xl bg-amber-950/90 border border-amber-500/50 text-amber-200 text-xs shadow-2xl flex items-center gap-2 font-mono animate-fade-in backdrop-blur-md">
          <AlertTriangle className="w-3.5 h-3.5 text-amber-400 shrink-0" />
          <span>{copyFeedbackNotice}</span>
        </div>
      )}

      {/* Briefing Modal */}
      {briefingModal && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="w-full max-w-xl max-h-[85vh] rounded-2xl bg-[#0B101A] border border-cyan-500/30 shadow-[0_0_50px_rgba(34,211,238,0.2)] flex flex-col overflow-hidden">
            <div className="p-4 border-b border-white/10 flex items-center justify-between bg-[#0E1523]">
              <div className="flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-cyan-400" />
                <h3 className="text-sm font-semibold text-slate-100">{briefingModal.title}</h3>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={(e) => handleCopyModalBriefing(briefingModal.markdown_content, e)}
                  className="px-2.5 py-1 rounded-lg bg-cyan-500/20 hover:bg-cyan-500/30 border border-cyan-500/40 text-cyan-300 flex items-center gap-1.5 text-xs font-mono transition-colors"
                  title="Copy full briefing markdown"
                >
                  {copiedModalBriefing ? (
                    <>
                      <Check className="w-3 h-3 text-emerald-400" />
                      <span className="text-emerald-400 font-medium">Copied!</span>
                    </>
                  ) : (
                    <>
                      <Copy className="w-3 h-3" />
                      <span>Copy Briefing</span>
                    </>
                  )}
                </button>
                <button
                  onClick={() => setBriefingModal(null)}
                  className="text-slate-400 hover:text-white text-xs font-mono px-2 py-1"
                >
                  ✕ Close
                </button>
              </div>
            </div>
            <div className="flex-1 overflow-y-auto p-5 text-xs text-slate-300 whitespace-pre-wrap leading-relaxed font-mono select-text">
              {briefingModal.markdown_content}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
