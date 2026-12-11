"""
Nexora AI OS — core/file_intelligence/__init__.py
==================================================
Package entry point and unified FileIntelligenceBridge.

The bridge is the single surface the rest of Nexora touches.
AgentLoop, DecisionEngine, and tool registry all go through here.

Usage from AgentLoop:
    from core.file_intelligence import FileIntelligenceBridge
    bridge = FileIntelligenceBridge()

    # Analyze a file
    result = bridge.analyze("/path/to/file.pdf")

    # Organize after analysis
    result = bridge.analyze_and_organize("/path/to/file.pdf")

    # Search indexed files
    records = bridge.search("machine learning papers")

    # Start background watcher
    bridge.start_watcher()

Public API surface (what AgentLoop/tools should use):
    bridge.analyze(path) → FileAnalysisResult
    bridge.analyze_and_organize(path) → dict
    bridge.organize(path, dry_run=False) → OrganizationResult
    bridge.search(query) → list[FileIndexRecord]
    bridge.rollback(operation_id) → (bool, str)
    bridge.review_queue_summary() → str
    bridge.summary() → str
    bridge.start_watcher(template_ids=None)
    bridge.stop_watcher()
"""

from core.file_intelligence.templates import (
    TemplateRegistry,
    FolderTemplate,
    BUILTIN_TEMPLATES,
    apply_case,
    render_naming_structure,
    validate_template,
)

from core.file_intelligence.metadata import (
    FileMetadata,
    extract_metadata,
    detect_mime_type,
    get_semantic_category,
    compute_file_hash,
)

from core.file_intelligence.analyzer import (
    FileAnalyzer,
    FileAnalysisResult,
)

from core.file_intelligence.classifier import (
    FileClassifier,
    ClassificationDecision,
    ClassificationAction,
    ReviewQueue,
)

from core.file_intelligence.organizer import (
    FileOrganizer,
    FileOperation,
    OrganizationResult,
    FileOperationLog,
)

from core.file_intelligence.watcher import (
    FileWatcher,
    FileEvent,
)

from core.file_intelligence.state_mapper import (
    StateMapper,
    FileIndexStore,
    FileIndexRecord,
)

from core.file_intelligence.context_engine import (
    ContextEngine,
)


# ---------------------------------------------------------------------------
# UNIFIED BRIDGE
# ---------------------------------------------------------------------------

class FileIntelligenceBridge:
    """
    Single integration surface for all file intelligence capabilities.
    This is what AgentLoop's _is_file_request() path dispatches to.

    Design: lazy-init all components on first use to avoid startup cost
    when file intelligence is not needed in a given session.
    """

    _instance = None  # Singleton — one bridge per Nexora process

    def __new__(cls, memory_hub=None, state_manager=None):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self, memory_hub=None, state_manager=None):
        if self._initialized:
            return
        self._initialized = True

        self._memory_hub = memory_hub
        self._state_manager = state_manager

        # Lazy-initialized components
        self._registry: TemplateRegistry = None
        self._analyzer: FileAnalyzer = None
        self._classifier: FileClassifier = None
        self._organizer: FileOrganizer = None
        self._state_mapper: StateMapper = None
        self._context_engine: ContextEngine = None
        self._watcher: FileWatcher = None

        print("[FileIntelligenceBridge] Ready")

    # ------------------------------------------------------------------
    # LAZY INIT
    # ------------------------------------------------------------------

    def _ensure_initialized(self):
        if self._registry is None:
            self._registry = TemplateRegistry()
        if self._state_mapper is None:
            self._state_mapper = StateMapper(
                memory_hub=self._memory_hub,
                state_manager=self._state_manager,
            )
        if self._context_engine is None:
            self._context_engine = ContextEngine(
                state_mapper=self._state_mapper,
                memory_hub=self._memory_hub,
            )
        if self._analyzer is None:
            self._analyzer = FileAnalyzer(template_registry=self._registry)
        if self._classifier is None:
            self._classifier = FileClassifier(template_registry=self._registry)
        if self._organizer is None:
            self._organizer = FileOrganizer(template_registry=self._registry)

    # ------------------------------------------------------------------
    # ANALYZE
    # ------------------------------------------------------------------

    def analyze(self, file_path: str, force_reanalysis: bool = False) -> FileAnalysisResult:
        """
        Full 6-stage analysis of a single file.
        Injects current session/project context automatically.
        """
        self._ensure_initialized()

        # Build context from current session state
        context = self._context_engine.build_context(file_path=file_path)

        result = self._analyzer.analyze(
            file_path,
            context=context,
            force_reanalysis=force_reanalysis,
        )

        # Record in state mapper
        self._state_mapper.record_analysis(result)

        return result

    # ------------------------------------------------------------------
    # ANALYZE + ORGANIZE (full pipeline)
    # ------------------------------------------------------------------

    def analyze_and_organize(
        self,
        file_path: str,
        dry_run: bool = False,
        force_reanalysis: bool = False,
    ) -> dict:
        """
        Full pipeline: analyze → classify → organize (or queue for review).
        Returns a summary dict suitable for AgentLoop response.
        """
        self._ensure_initialized()

        # Step 1: Analyze
        analysis = self.analyze(file_path, force_reanalysis=force_reanalysis)

        if not analysis.file_metadata:
            return {
                "success": False,
                "file": file_path,
                "error": "Analysis failed — could not extract metadata",
            }

        # Step 2: Classify
        decision = self._classifier.classify(analysis)

        # Step 3: Organize or report
        if decision.action == ClassificationAction.AUTO_ORGANIZE:
            org_result = self._organizer.organize(decision, dry_run=dry_run)
            if org_result.success:
                self._state_mapper.record_organization(org_result, analysis)

            return {
                "success": org_result.success,
                "file": file_path,
                "action": "organized" if not dry_run else "dry_run",
                "new_path": org_result.new_path,
                "category": analysis.category,
                "confidence": analysis.confidence,
                "title": analysis.title,
                "tags": analysis.tags,
                "template": analysis.selected_template_name,
                "error": org_result.error,
            }

        elif decision.action == ClassificationAction.REVIEW_QUEUE:
            return {
                "success": True,
                "file": file_path,
                "action": "queued_for_review",
                "category": analysis.category,
                "confidence": analysis.confidence,
                "title": analysis.title,
                "reason": decision.reason,
            }

        else:
            return {
                "success": False,
                "file": file_path,
                "action": decision.action,
                "reason": decision.reason,
                "category": analysis.category,
                "confidence": analysis.confidence,
            }

    # ------------------------------------------------------------------
    # ORGANIZE (given an existing decision)
    # ------------------------------------------------------------------

    def organize(
        self,
        file_path: str,
        dry_run: bool = False,
    ) -> OrganizationResult:
        """
        Re-analyze and organize a specific file.
        Convenience wrapper for when you already have a path.
        """
        self._ensure_initialized()
        analysis = self.analyze(file_path)
        decision = self._classifier.classify(analysis)
        return self._organizer.organize(decision, dry_run=dry_run)

    # ------------------------------------------------------------------
    # ROLLBACK
    # ------------------------------------------------------------------

    def rollback(self, operation_id: str) -> tuple:
        self._ensure_initialized()
        return self._organizer.rollback(operation_id)

    def rollback_last(self) -> tuple:
        self._ensure_initialized()
        return self._organizer.rollback_last()

    # ------------------------------------------------------------------
    # SEARCH
    # ------------------------------------------------------------------

    def search(self, query: str, max_results: int = 10) -> list:
        self._ensure_initialized()
        return self._state_mapper.search_files(query, max_results)

    def search_summary(self, query: str) -> str:
        """Returns a formatted string of search results for AgentLoop."""
        results = self.search(query)
        if not results:
            return f"No indexed files found matching: {query}"
        lines = [f"Found {len(results)} file(s) matching '{query}':"]
        for r in results:
            lines.append(f"  • {r.title or r.file_name} [{r.category}] → {r.file_path}")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # REVIEW QUEUE
    # ------------------------------------------------------------------

    def review_queue_summary(self) -> str:
        self._ensure_initialized()
        return self._classifier.review_queue_summary()

    def list_pending_reviews(self) -> list:
        self._ensure_initialized()
        return self._classifier.list_pending_reviews()

    def approve_review(self, file_path: str) -> dict:
        self._ensure_initialized()
        decision = self._classifier.approve_from_queue(file_path)
        if not decision:
            return {"success": False, "error": "Not found in review queue"}
        result = self._organizer.organize(decision)
        return {"success": result.success, "new_path": result.new_path, "error": result.error}

    # ------------------------------------------------------------------
    # WATCHER
    # ------------------------------------------------------------------

    def start_watcher(
        self,
        template_ids: list = None,
        on_event=None,
    ):
        """
        Start background file watcher for all watchable templates (or subset).
        on_event: optional callback(FileEvent) called synchronously per event.
        If not provided, watcher posts to internal queue consumable via poll_events().
        """
        self._ensure_initialized()
        if self._watcher and self._watcher._running:
            print("[FileIntelligenceBridge] Watcher already running")
            return

        def _auto_handler(event: FileEvent):
            """Default handler: analyze and organize each new file."""
            try:
                print(f"[FileWatcher] New file detected: {event.file_name}")
                result = self.analyze_and_organize(event.file_path)
                action = result.get("action", "unknown")
                print(f"[FileWatcher] {event.file_name} → {action}")
            except Exception as e:
                print(f"[FileWatcher] Handler error: {e}")

        handler = on_event or _auto_handler
        self._watcher = FileWatcher(
            template_registry=self._registry,
            on_event=handler,
        )
        self._watcher.start(template_ids=template_ids)

    def stop_watcher(self):
        if self._watcher:
            self._watcher.stop()

    def poll_watcher_events(self) -> list:
        """
        Non-blocking poll for watcher events (for sync AgentLoop integration).
        Returns list of ready FileEvents.
        """
        if self._watcher:
            return self._watcher.poll_events()
        return []

    # ------------------------------------------------------------------
    # STATUS / SUMMARY
    # ------------------------------------------------------------------

    def summary(self) -> str:
        self._ensure_initialized()
        lines = [
            self._state_mapper.summary(),
            "",
            self._organizer.operation_summary(5),
            "",
            self.review_queue_summary(),
        ]
        if self._watcher:
            ws = self._watcher.status()
            lines.append(f"\nWatcher: {'running' if ws['running'] else 'stopped'} "
                         f"({len(ws['watched_templates'])} templates, "
                         f"{ws['pending_events']} pending events)")
        return "\n".join(lines)

    def context_summary(self) -> str:
        self._ensure_initialized()
        return self._context_engine.summary()

    def template_summary(self) -> str:
        self._ensure_initialized()
        return self._registry.summary()

    # ------------------------------------------------------------------
    # TOOL REGISTRY INTERFACE
    # Called by ToolRegistry.execute("file_intelligence", input_data)
    # ------------------------------------------------------------------

    def run(self, input_data: str) -> str:
        """
        Tool-compatible run() interface.
        Parses input_data as a file path or command and returns string result.

        Commands:
          /path/to/file.ext           → analyze and organize
          search: <query>             → search indexed files
          rollback: <operation_id>    → rollback a file move
          rollback_last               → rollback most recent move
          review                      → show review queue
          summary                     → show full status summary
          context                     → show context engine state
          templates                   → list templates
          dry_run: /path/to/file.ext  → preview without moving
        """
        data = input_data.strip()

        if not data:
            return self.summary()

        if data.lower() == "summary":
            return self.summary()

        if data.lower() == "context":
            return self.context_summary()

        if data.lower() == "templates":
            return self.template_summary()

        if data.lower() == "review":
            pending = self.list_pending_reviews()
            if not pending:
                return "Review queue is empty."
            lines = [f"Pending reviews ({len(pending)}):"]
            for item in pending:
                d = item.get("decision", {})
                a = item.get("analysis_summary", {})
                lines.append(
                    f"  • {os.path.basename(d.get('file_path', '?'))} "
                    f"[{a.get('category', '?')}] "
                    f"conf={a.get('confidence', 0):.2f}"
                )
            return "\n".join(lines)

        if data.lower() == "rollback_last":
            ok, msg = self.rollback_last()
            return msg

        if data.lower().startswith("rollback:"):
            op_id = data[9:].strip()
            ok, msg = self.rollback(op_id)
            return msg

        if data.lower().startswith("search:"):
            query = data[7:].strip()
            return self.search_summary(query)

        if data.lower().startswith("dry_run:"):
            path = data[8:].strip()
            result = self.analyze_and_organize(path, dry_run=True)
            return self._format_result(result)

        # Default: treat as file path
        if os.path.exists(data):
            result = self.analyze_and_organize(data)
            return self._format_result(result)

        # Path doesn't exist but looks like a search query
        return self.search_summary(data)

    def _format_result(self, result: dict) -> str:
        """Format analyze_and_organize result as a human-readable string."""
        if not result.get("success") and result.get("action") not in (
            "queued_for_review", "dry_run"
        ):
            return (
                f"[FileIntelligence] Could not organize: "
                f"{result.get('error') or result.get('reason', 'unknown error')}"
            )

        lines = [
            f"File: {os.path.basename(result.get('file', '?'))}",
            f"Title: {result.get('title', '?')}",
            f"Category: {result.get('category', '?')}",
            f"Confidence: {result.get('confidence', 0):.0%}",
            f"Action: {result.get('action', '?')}",
        ]

        if result.get("new_path"):
            lines.append(f"Moved to: {result['new_path']}")
        if result.get("tags"):
            lines.append(f"Tags: {', '.join(result['tags'][:5])}")
        if result.get("reason"):
            lines.append(f"Reason: {result['reason']}")

        return "\n".join(lines)


# Convenience re-export
__all__ = [
    "FileIntelligenceBridge",
    "FileAnalyzer",
    "FileAnalysisResult",
    "FileClassifier",
    "ClassificationDecision",
    "ClassificationAction",
    "FileOrganizer",
    "OrganizationResult",
    "FileWatcher",
    "FileEvent",
    "StateMapper",
    "FileIndexRecord",
    "ContextEngine",
    "TemplateRegistry",
    "FolderTemplate",
    "FileMetadata",
]
