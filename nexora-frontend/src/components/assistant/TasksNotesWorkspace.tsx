"use client";

import React, { useState, useEffect } from "react";
import {
  api,
  PersonalTask,
  PersonalNote,
} from "@/lib/utils/api";
import {
  CheckCircle2,
  FileText,
  Search,
  Plus,
  Trash2,
  Edit2,
  Clock,
  Tag,
  FolderSearch,
  Check,
  Calendar,
  AlertCircle,
  FileCode,
  HardDrive,
} from "lucide-react";

export default function TasksNotesWorkspace() {
  const [activeSubTab, setActiveSubTab] = useState<"tasks" | "notes" | "files">("tasks");

  // Tasks state
  const [tasks, setTasks] = useState<PersonalTask[]>([]);
  const [taskFilter, setTaskFilter] = useState<string>("all");
  const [taskPriorityFilter, setTaskPriorityFilter] = useState<string>("all");
  const [newTaskTitle, setNewTaskTitle] = useState<string>("");
  const [newTaskDesc, setNewTaskDesc] = useState<string>("");
  const [newTaskPriority, setNewTaskPriority] = useState<string>("medium");
  const [newTaskCategory, setNewTaskCategory] = useState<string>("work");
  const [editingTaskId, setEditingTaskId] = useState<string | null>(null);
  const [editingTaskTitle, setEditingTaskTitle] = useState<string>("");
  const [editingTaskPriority, setEditingTaskPriority] = useState<string>("medium");

  // Notes state
  const [notes, setNotes] = useState<PersonalNote[]>([]);
  const [selectedNoteId, setSelectedNoteId] = useState<string>("");
  const [selectedNoteContent, setSelectedNoteContent] = useState<string>("");
  const [selectedNoteTitle, setSelectedNoteTitle] = useState<string>("");
  const [isEditingNote, setIsEditingNote] = useState<boolean>(false);
  const [noteSearchQuery, setNoteSearchQuery] = useState<string>("");

  // File search state
  const [fileSearchQuery, setFileSearchQuery] = useState<string>(".md");
  const [fileResults, setFileResults] = useState<Array<{ name: string; path: string; size_kb: number; modified: string; extension: string }>>([]);
  const [isSearchingFiles, setIsSearchingFiles] = useState<boolean>(false);

  useEffect(() => {
    loadTasks();
    loadNotes();
  }, []);

  const loadTasks = async () => {
    try {
      const res = await api.getPersonalTasks();
      setTasks(res.tasks || []);
    } catch (err) {
      console.error("Failed to load tasks:", err);
    }
  };

  const loadNotes = async () => {
    try {
      const res = await api.getPersonalNotes();
      const list = res.notes || [];
      setNotes(list);
      if (list.length > 0 && !selectedNoteId) {
        handleSelectNote(list[0].note_id);
      }
    } catch (err) {
      console.error("Failed to load notes:", err);
    }
  };

  const handleSelectNote = async (nid: string) => {
    try {
      const note = await api.getPersonalNote(nid);
      setSelectedNoteId(nid);
      setSelectedNoteTitle(note.title);
      setSelectedNoteContent(note.content || "");
      setIsEditingNote(false);
    } catch (err) {
      console.error("Failed to get note:", err);
    }
  };

  const [isCreatingTask, setIsCreatingTask] = useState(false);

  const handleCreateTask = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTaskTitle.trim() || isCreatingTask) return;
    setIsCreatingTask(true);
    try {
      await api.createPersonalTask({
        title: newTaskTitle.trim(),
        description: newTaskDesc.trim(),
        priority: newTaskPriority,
        category: newTaskCategory,
      });
      setNewTaskTitle("");
      setNewTaskDesc("");
      loadTasks();
    } catch (err) {
      console.error("Failed to add task:", err);
    } finally {
      setIsCreatingTask(false);
    }
  };

  const handleToggleTaskStatus = async (taskId: string, currentStatus: string) => {
    const newStatus = currentStatus === "completed" ? "pending" : "completed";
    try {
      await api.updatePersonalTask(taskId, { status: newStatus });
      loadTasks();
    } catch (err) {
      console.error("Failed to toggle task:", err);
    }
  };

  const handleDeleteTask = async (taskId: string) => {
    try {
      await api.deletePersonalTask(taskId);
      loadTasks();
    } catch (err) {
      console.error("Failed to delete task:", err);
    }
  };

  const handleStartEditTask = (t: PersonalTask) => {
    setEditingTaskId(t.task_id);
    setEditingTaskTitle(t.title);
    setEditingTaskPriority(t.priority || "medium");
  };

  const handleSaveTaskEdit = async (taskId: string) => {
    if (!editingTaskTitle.trim()) return;
    try {
      await api.updatePersonalTask(taskId, {
        title: editingTaskTitle.trim(),
        priority: editingTaskPriority as "low" | "medium" | "high" | "urgent",
      });
      setEditingTaskId(null);
      loadTasks();
    } catch (err) {
      console.error("Failed to update task:", err);
    }
  };

  const handleCancelEditTask = () => {
    setEditingTaskId(null);
  };

  const handleSaveNote = async () => {
    if (!selectedNoteTitle.trim()) return;
    try {
      const saved = await api.savePersonalNote({
        title: selectedNoteTitle.trim(),
        content: selectedNoteContent,
        note_id: selectedNoteId || undefined,
      });
      setIsEditingNote(false);
      loadNotes();
      setSelectedNoteId(saved.note.note_id);
    } catch (err) {
      console.error("Failed to save note:", err);
    }
  };

  const handleNewNote = () => {
    setSelectedNoteId("");
    setSelectedNoteTitle("Untitled Note");
    setSelectedNoteContent("# Untitled Note\n\nWrite your thoughts here...");
    setIsEditingNote(true);
  };

  const handleDeleteNote = async (nid: string) => {
    try {
      await api.deletePersonalNote(nid);
      loadNotes();
    } catch (err) {
      console.error("Failed to delete note:", err);
    }
  };

  const handleFileSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!fileSearchQuery.trim()) return;
    setIsSearchingFiles(true);
    try {
      const res = await api.searchLocalFiles(fileSearchQuery.trim());
      setFileResults(res.matches || []);
    } catch (err) {
      console.error("File search error:", err);
    } finally {
      setIsSearchingFiles(false);
    }
  };

  const filteredTasks = tasks.filter((t) => {
    if (taskFilter === "pending" && t.status !== "pending") return false;
    if (taskFilter === "completed" && t.status !== "completed") return false;
    if (taskPriorityFilter !== "all" && t.priority !== taskPriorityFilter) return false;
    return true;
  });

  return (
    <div className="flex flex-col w-full h-[calc(100vh-64px)] bg-[#070B11] text-slate-200 overflow-hidden">
      {/* Sub-navigation Header */}
      <div className="h-12 border-b border-white/5 bg-[#090E17]/80 px-6 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <button
            onClick={() => setActiveSubTab("tasks")}
            className={`px-3.5 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-all ${
              activeSubTab === "tasks"
                ? "bg-cyan-500/20 text-cyan-300 border border-cyan-500/40"
                : "text-slate-400 hover:text-white hover:bg-white/5"
            }`}
          >
            <CheckCircle2 className="w-3.5 h-3.5" />
            <span>Tasks & Reminders ({tasks.filter((t) => t.status === "pending").length})</span>
          </button>

          <button
            onClick={() => setActiveSubTab("notes")}
            className={`px-3.5 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-all ${
              activeSubTab === "notes"
                ? "bg-purple-500/20 text-purple-300 border border-purple-500/40"
                : "text-slate-400 hover:text-white hover:bg-white/5"
            }`}
          >
            <FileText className="w-3.5 h-3.5" />
            <span>Personal Notes ({notes.length})</span>
          </button>

          <button
            onClick={() => setActiveSubTab("files")}
            className={`px-3.5 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-all ${
              activeSubTab === "files"
                ? "bg-blue-500/20 text-blue-300 border border-blue-500/40"
                : "text-slate-400 hover:text-white hover:bg-white/5"
            }`}
          >
            <FolderSearch className="w-3.5 h-3.5" />
            <span>Local File Search</span>
          </button>
        </div>

        <div className="text-[11px] text-slate-500 font-mono">
          Local Storage: data/personal_tasks.json & data/personal_notes/
        </div>
      </div>

      {/* ───────────────────────────────────────────────────────────── */}
      {/* SUB-VIEW 1: TASKS & REMINDERS                                 */}
      {/* ───────────────────────────────────────────────────────────── */}
      {activeSubTab === "tasks" && (
        <div className="flex-1 flex overflow-hidden">
          {/* Left: Tasks List */}
          <div className="flex-1 flex flex-col border-r border-white/5 p-6 overflow-hidden">
            {/* Filters */}
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2 text-xs">
                <span className="text-slate-400">Status:</span>
                {(["all", "pending", "completed"] as const).map((st) => (
                  <button
                    key={st}
                    onClick={() => setTaskFilter(st)}
                    className={`px-2.5 py-1 rounded-md text-[11px] font-mono capitalize transition-all ${
                      taskFilter === st
                        ? "bg-cyan-500/20 text-cyan-300 border border-cyan-500/40"
                        : "bg-white/5 text-slate-400 hover:text-white"
                    }`}
                  >
                    {st}
                  </button>
                ))}
              </div>

              <div className="flex items-center gap-2 text-xs">
                <span className="text-slate-400">Priority:</span>
                {(["all", "urgent", "high", "medium", "low"] as const).map((pr) => (
                  <button
                    key={pr}
                    onClick={() => setTaskPriorityFilter(pr)}
                    className={`px-2 py-0.5 rounded text-[10px] font-mono capitalize transition-all ${
                      taskPriorityFilter === pr
                        ? "bg-purple-500/20 text-purple-300 border border-purple-500/40"
                        : "text-slate-400 hover:text-white"
                    }`}
                  >
                    {pr}
                  </button>
                ))}
              </div>
            </div>

            {/* Task Cards Grid */}
            <div className="flex-1 overflow-y-auto space-y-2 pr-1">
              {filteredTasks.length === 0 ? (
                <div className="p-8 text-center text-slate-500 text-xs">
                  No tasks matching the selected filters.
                </div>
              ) : (
                filteredTasks.map((t) => (
                  <div
                    key={t.task_id}
                    className="p-3.5 rounded-xl bg-[#0E1522] border border-white/5 hover:border-white/10 flex items-start justify-between gap-3 transition-all"
                  >
                    {editingTaskId === t.task_id ? (
                      <div className="flex-1 space-y-2">
                        <input
                          type="text"
                          value={editingTaskTitle}
                          onChange={(e) => setEditingTaskTitle(e.target.value)}
                          className="w-full bg-[#151D2A] border border-cyan-500/40 rounded-lg px-2.5 py-1 text-xs text-slate-200 focus:outline-none"
                          placeholder="Task title..."
                          autoFocus
                        />
                        <div className="flex items-center justify-between">
                          <select
                            value={editingTaskPriority}
                            onChange={(e) => setEditingTaskPriority(e.target.value)}
                            className="bg-[#151D2A] border border-white/10 rounded px-2 py-0.5 text-[10px] font-mono text-slate-300"
                          >
                            <option value="urgent">Urgent</option>
                            <option value="high">High</option>
                            <option value="medium">Medium</option>
                            <option value="low">Low</option>
                          </select>
                          <div className="flex items-center gap-1.5">
                            <button
                              onClick={() => handleSaveTaskEdit(t.task_id)}
                              className="px-2 py-0.5 rounded bg-cyan-600 hover:bg-cyan-500 text-white text-[10px] font-medium"
                            >
                              Save
                            </button>
                            <button
                              onClick={handleCancelEditTask}
                              className="px-2 py-0.5 rounded bg-white/10 hover:bg-white/20 text-slate-400 text-[10px]"
                            >
                              Cancel
                            </button>
                          </div>
                        </div>
                      </div>
                    ) : (
                      <>
                        <div className="flex items-start gap-3">
                          <button
                            onClick={() => handleToggleTaskStatus(t.task_id, t.status)}
                            className={`w-4 h-4 rounded border mt-0.5 flex items-center justify-center shrink-0 transition-all ${
                              t.status === "completed"
                                ? "bg-cyan-500 border-cyan-400 text-black"
                                : "border-slate-500 hover:border-cyan-400"
                            }`}
                          >
                            {t.status === "completed" && <Check className="w-3 h-3 stroke-[3]" />}
                          </button>

                          <div>
                            <p
                              className={`text-xs font-medium ${
                                t.status === "completed" ? "line-through text-slate-500" : "text-slate-200"
                              }`}
                            >
                              {t.title}
                            </p>
                            {t.description && (
                              <p className="text-[11px] text-slate-400 mt-0.5">{t.description}</p>
                            )}
                            <div className="flex items-center gap-2 mt-2">
                              <span
                                className={`px-1.5 py-0.5 rounded text-[9px] font-mono uppercase ${
                                  t.priority === "urgent" || t.priority === "high"
                                    ? "bg-rose-950/60 border border-rose-800/40 text-rose-300"
                                    : t.priority === "medium"
                                    ? "bg-cyan-950/60 border border-cyan-800/40 text-cyan-300"
                                    : "bg-slate-800/60 border border-slate-700/40 text-slate-400"
                                }`}
                              >
                                {t.priority}
                              </span>
                              <span className="text-[10px] text-slate-500 font-mono">
                                {t.category}
                              </span>
                            </div>
                          </div>
                        </div>

                        <div className="flex items-center gap-1">
                          <button
                            onClick={() => handleStartEditTask(t)}
                            className="text-slate-500 hover:text-cyan-400 p-1 transition-colors"
                            title="Edit task"
                          >
                            <Edit2 className="w-3.5 h-3.5" />
                          </button>
                          <button
                            onClick={() => handleDeleteTask(t.task_id)}
                            className="text-slate-500 hover:text-rose-400 p-1 transition-colors"
                            title="Delete task"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Right: Add New Task Form */}
          <div className="w-80 p-6 bg-[#090E17]/60 flex flex-col">
            <h3 className="text-xs font-semibold text-slate-200 mb-4 flex items-center gap-1.5">
              <Plus className="w-3.5 h-3.5 text-cyan-400" />
              <span>Create Personal Task</span>
            </h3>

            <form onSubmit={handleCreateTask} className="space-y-3.5 text-xs">
              <div>
                <label className="block text-[11px] text-slate-400 mb-1">Task Title *</label>
                <input
                  type="text"
                  value={newTaskTitle}
                  onChange={(e) => setNewTaskTitle(e.target.value)}
                  placeholder="e.g. Audit weekly memory lessons"
                  className="w-full py-2 px-3 rounded-lg bg-black/40 border border-white/10 text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500/40"
                  required
                />
              </div>

              <div>
                <label className="block text-[11px] text-slate-400 mb-1">Description (optional)</label>
                <textarea
                  value={newTaskDesc}
                  onChange={(e) => setNewTaskDesc(e.target.value)}
                  placeholder="Additional context or requirements..."
                  rows={3}
                  className="w-full py-2 px-3 rounded-lg bg-black/40 border border-white/10 text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500/40 resize-none"
                />
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-[11px] text-slate-400 mb-1">Priority</label>
                  <select
                    value={newTaskPriority}
                    onChange={(e) => setNewTaskPriority(e.target.value)}
                    className="w-full py-2 px-2.5 rounded-lg bg-black/40 border border-white/10 text-slate-300 focus:outline-none"
                  >
                    <option value="low">Low</option>
                    <option value="medium">Medium</option>
                    <option value="high">High</option>
                    <option value="urgent">Urgent</option>
                  </select>
                </div>

                <div>
                  <label className="block text-[11px] text-slate-400 mb-1">Category</label>
                  <select
                    value={newTaskCategory}
                    onChange={(e) => setNewTaskCategory(e.target.value)}
                    className="w-full py-2 px-2.5 rounded-lg bg-black/40 border border-white/10 text-slate-300 focus:outline-none"
                  >
                    <option value="work">Work</option>
                    <option value="personal">Personal</option>
                    <option value="system">System</option>
                    <option value="learning">Learning</option>
                  </select>
                </div>
              </div>

              <button
                type="submit"
                disabled={isCreatingTask}
                className="w-full py-2 px-4 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 disabled:opacity-50 text-white font-medium text-xs shadow-[0_0_15px_rgba(34,211,238,0.3)] transition-all mt-4"
              >
                {isCreatingTask ? "Adding..." : "Add Task"}
              </button>
            </form>
          </div>
        </div>
      )}

      {/* ───────────────────────────────────────────────────────────── */}
      {/* SUB-VIEW 2: PERSONAL NOTES                                    */}
      {/* ───────────────────────────────────────────────────────────── */}
      {activeSubTab === "notes" && (
        <div className="flex-1 flex overflow-hidden">
          {/* Notes Sidebar */}
          <div className="w-72 border-r border-white/5 bg-[#090E17]/60 flex flex-col p-4">
            <button
              onClick={handleNewNote}
              className="w-full flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl bg-purple-500/20 hover:bg-purple-500/30 border border-purple-500/40 text-purple-300 text-xs font-medium mb-3 transition-all"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Create New Note</span>
            </button>

            <div className="flex-1 overflow-y-auto space-y-1.5">
              {notes.map((n) => {
                const isSelected = n.note_id === selectedNoteId;
                return (
                  <div
                    key={n.note_id}
                    onClick={() => handleSelectNote(n.note_id)}
                    className={`p-2.5 rounded-xl cursor-pointer text-xs transition-all ${
                      isSelected
                        ? "bg-purple-500/10 border border-purple-500/40 text-purple-200"
                        : "text-slate-400 hover:bg-white/5 hover:text-slate-200"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <p className="font-semibold truncate">{n.title}</p>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          handleDeleteNote(n.note_id);
                        }}
                        className="text-slate-500 hover:text-rose-400 p-0.5"
                      >
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </div>
                    {n.preview && (
                      <p className="text-[10px] text-slate-500 mt-1 line-clamp-2">{n.preview}</p>
                    )}
                    <span className="text-[9px] text-slate-600 font-mono mt-1 block">
                      {n.word_count} words
                    </span>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Note Editor / Preview */}
          <div className="flex-1 flex flex-col p-6 overflow-hidden">
            {isEditingNote ? (
              <div className="flex-1 flex flex-col space-y-3">
                <div className="flex items-center justify-between">
                  <input
                    type="text"
                    value={selectedNoteTitle}
                    onChange={(e) => setSelectedNoteTitle(e.target.value)}
                    placeholder="Note Title..."
                    className="text-base font-bold bg-transparent border-b border-white/10 pb-1 text-slate-100 focus:outline-none focus:border-purple-500"
                  />
                  <button
                    onClick={handleSaveNote}
                    className="px-3.5 py-1.5 rounded-lg bg-purple-600 hover:bg-purple-500 text-white text-xs font-medium transition-all"
                  >
                    Save Note
                  </button>
                </div>
                <textarea
                  value={selectedNoteContent}
                  onChange={(e) => setSelectedNoteContent(e.target.value)}
                  placeholder="Markdown content..."
                  className="flex-1 p-4 rounded-xl bg-black/40 border border-white/5 text-xs text-slate-300 font-mono leading-relaxed resize-none focus:outline-none focus:border-purple-500/40"
                />
              </div>
            ) : (
              <div className="flex-1 flex flex-col overflow-hidden">
                <div className="flex items-center justify-between mb-4 pb-2 border-b border-white/5">
                  <h2 className="text-base font-bold text-slate-100">{selectedNoteTitle}</h2>
                  <button
                    onClick={() => setIsEditingNote(true)}
                    className="px-3 py-1.5 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 text-xs font-medium text-slate-300 transition-all"
                  >
                    Edit Note
                  </button>
                </div>
                <div className="flex-1 overflow-y-auto p-4 rounded-xl bg-black/30 border border-white/5 text-xs text-slate-300 font-mono whitespace-pre-wrap leading-relaxed">
                  {selectedNoteContent || "Select or create a note to view."}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ───────────────────────────────────────────────────────────── */}
      {/* SUB-VIEW 3: LOCAL FILE SEARCH                                 */}
      {/* ───────────────────────────────────────────────────────────── */}
      {activeSubTab === "files" && (
        <div className="flex-1 flex flex-col p-6 overflow-hidden">
          <form onSubmit={handleFileSearch} className="flex gap-2 mb-4">
            <div className="relative flex-1">
              <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
              <input
                type="text"
                value={fileSearchQuery}
                onChange={(e) => setFileSearchQuery(e.target.value)}
                placeholder="Search local files by name, extension (.md, .py), or keyword..."
                className="w-full py-2 pl-9 pr-3 rounded-xl bg-black/40 border border-white/10 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-blue-500"
              />
            </div>
            <button
              type="submit"
              disabled={isSearchingFiles}
              className="px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium transition-all"
            >
              {isSearchingFiles ? "Searching..." : "Search Files"}
            </button>
          </form>

          <div className="flex-1 overflow-y-auto space-y-2">
            {fileResults.length === 0 ? (
              <div className="p-8 text-center text-slate-500 text-xs">
                No search results. Enter a query above to scan local workspace files safely.
              </div>
            ) : (
              fileResults.map((f, idx) => (
                <div
                  key={idx}
                  className="p-3 rounded-xl bg-[#0E1522] border border-white/5 flex items-center justify-between text-xs"
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <FileCode className="w-4 h-4 text-blue-400 shrink-0" />
                    <div className="min-w-0 truncate">
                      <p className="font-semibold text-slate-200 truncate">{f.name}</p>
                      <p className="text-[10px] text-slate-500 truncate font-mono">{f.path}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-4 text-[11px] font-mono text-slate-400 shrink-0">
                    <span>{f.size_kb} KB</span>
                    <span className="text-slate-600">{f.extension}</span>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
