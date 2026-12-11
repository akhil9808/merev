"""
Nexora AI OS — Automation / AutoLearner
========================================
Master orchestrator for the autonomous learning system.

Integrates:
    KnowledgeIngestor   — fetch and index external knowledge
    LearningQueue       — persistent priority job queue
    SourceRegistry      — SQLite source provenance tracker
    LearningScheduler   — background periodic learning loop
    SessionManager      — session memory, context window, goals

Public API
----------
    learner = AutoLearner()

    learner.enqueue_github("https://github.com/owner/repo")
    learner.enqueue_youtube("https://www.youtube.com/watch?v=ID")
    learner.enqueue_url("https://example.com/article")
    learner.enqueue_browser_history(limit=200)

    learner.start()           # begin background scheduler
    learner.stop()            # graceful shutdown
    learner.learn_next()      # process one job synchronously
    learner.run_learning_cycle()  # process all pending jobs now
    learner.auto_expand_topics()  # enqueue related topics
"""

from __future__ import annotations

import time

from core.automation.learning_queue    import LearningQueue
from core.automation.source_registry   import SourceRegistry
from core.automation.learning_scheduler import LearningScheduler
from core.learning.knowledge_ingestor  import KnowledgeIngestor
from core.session.session_manager      import SessionManager


# ---------------------------------------------------------------------------
# URL SOURCE-TYPE DETECTION
# ---------------------------------------------------------------------------

def _detect_source_type(url: str) -> str:
    """
    Infer the correct source_type from a URL.

    Rules
    -----
    - github.com          -> "github"
    - youtube.com         -> "youtube"
    - youtu.be            -> "youtube"
    - everything else     -> "web"
    """

    lower = url.lower()

    if "github.com" in lower:
        return "github"

    if "youtube.com" in lower or "youtu.be" in lower:
        return "youtube"

    return "web"


# ---------------------------------------------------------------------------
# TOPIC EXPANSION MAP
# Ontology-driven expansion used by auto_expand_topics().
# No LLM dependency — pure keyword mapping.
# ---------------------------------------------------------------------------

_EXPANSION_MAP: dict[str, list[str]] = {

    "langchain": [
        "https://python.langchain.com/docs/",
        "https://github.com/langchain-ai/langchain",
    ],

    "langgraph": [
        "https://github.com/langchain-ai/langgraph",
    ],

    "retrieval augmented generation": [
        "https://github.com/facebookresearch/faiss",
    ],

    "rag": [
        "https://github.com/facebookresearch/faiss",
    ],

    "vector database": [
        "https://github.com/chroma-core/chroma",
        "https://github.com/pinecone-io/pinecone-python-client",
    ],

    "embeddings": [
        "https://github.com/openai/openai-python",
    ],

    "openai": [
        "https://github.com/openai/openai-python",
        "https://platform.openai.com/docs/introduction",
    ],

    "anthropic": [
        "https://github.com/anthropics/anthropic-sdk-python",
        "https://docs.anthropic.com/",
    ],

    "large language model": [
        "https://github.com/karpathy/nanoGPT",
    ],

    "ai agent": [
        "https://github.com/langchain-ai/langchain",
        "https://github.com/microsoft/autogen",
    ],

    "multi-agent system": [
        "https://github.com/microsoft/autogen",
    ],

    "nexora": [
        "https://github.com/anthropics/anthropic-sdk-python",
    ],

    "ai operating system": [
        "https://github.com/microsoft/autogen",
    ],
}


class AutoLearner:

    def __init__(
        self,
        scheduler_interval: int = 60,
        github_token: str = "",
        session_manager=None,
    ):
        """
        Parameters
        ----------
        scheduler_interval : Seconds between automatic learning cycles
        github_token       : Optional GitHub personal access token
        """

        self._queue    = LearningQueue()
        self._registry = SourceRegistry()
        self._ingestor = KnowledgeIngestor(
            github_token=github_token,
        )
        self._session = (
            session_manager
            if session_manager is not None
            else SessionManager()
        )

        self._scheduler = LearningScheduler(
            queue=self._queue,
            callback=self._on_job,
            interval_seconds=scheduler_interval,
        )

        print(
            "[AutoLearner] Ready"
        )

    # ---------------------------------------------------------
    # ENQUEUE GITHUB
    # ---------------------------------------------------------

    def enqueue_github(
        self,
        repo_url: str,
        priority: str = "normal",
    ) -> bool:
        """
        Add a GitHub repository to the learning queue.
        """

        return self._queue.add(
            source_type="github",
            source_url=repo_url,
            priority=priority,
        )

    # ---------------------------------------------------------
    # ENQUEUE YOUTUBE
    # ---------------------------------------------------------

    def enqueue_youtube(
        self,
        video_url: str,
        priority:  str = "normal",
    ) -> bool:
        """
        Add a YouTube video to the learning queue.
        """

        return self._queue.add(
            source_type="youtube",
            source_url=video_url,
            priority=priority,
        )

    # ---------------------------------------------------------
    # ENQUEUE URL
    # ---------------------------------------------------------

    def enqueue_url(
        self,
        url:      str,
        priority: str = "normal",
    ) -> bool:
        """
        Add a web URL to the learning queue.
        """

        return self._queue.add(
            source_type="web",
            source_url=url,
            priority=priority,
        )

    # ---------------------------------------------------------
    # ENQUEUE BROWSER HISTORY
    # ---------------------------------------------------------

    def enqueue_browser_history(
        self,
        browser:  str = "",
        limit:    int = 500,
        priority: str = "low",
    ):
        """
        Ingest browser history directly (not via the queue).

        Browser history produces many entries so it is ingested
        immediately rather than queued individually.
        """

        print(
            "[AutoLearner] Ingesting browser history — limit:",
            limit,
        )

        results = self._ingestor.ingest_browser_history(
            browser=browser,
            limit=limit,
        )

        for result in results:

            if result.success:

                self._registry.register_success(
                    source_url=result.source_url,
                    source_type="browser",
                    title=result.title,
                    content_hash=result.content_hash,
                )

                self._update_session(result)

            elif not result.skipped and result.error:

                self._registry.register_failure(
                    source_url=result.source_url,
                    source_type="browser",
                    error=result.error,
                )

    # ---------------------------------------------------------
    # START
    # ---------------------------------------------------------

    def start(self):
        """
        Start the background learning scheduler.
        """

        self._scheduler.start()

        print(
            "[AutoLearner] Background scheduler started"
        )

    # ---------------------------------------------------------
    # STOP
    # ---------------------------------------------------------

    def stop(self):
        """
        Gracefully stop the background scheduler.
        """

        self._scheduler.stop()

        print(
            "[AutoLearner] Stopped"
        )

    # ---------------------------------------------------------
    # LEARN NEXT
    # ---------------------------------------------------------

    def learn_next(self) -> bool:
        """
        Pop and process the next pending job synchronously.

        Returns True if a job was processed, False if queue is empty.
        """

        job = self._queue.pop_next()

        if job is None:
            print(
                "[AutoLearner] learn_next: queue empty"
            )
            return False

        self._process_job(job)
        return True

    # ---------------------------------------------------------
    # RUN LEARNING CYCLE
    # ---------------------------------------------------------

    def run_learning_cycle(self):
        """
        Process all currently pending jobs synchronously.
        Equivalent to one full scheduler cycle without the sleep.
        """

        self._scheduler.run_cycle()

    # ---------------------------------------------------------
    # AUTO EXPAND TOPICS
    # ---------------------------------------------------------

    def auto_expand_topics(self):
        """
        Inspect recent session concepts and enqueue related learning
        sources using the built-in ontology expansion map.

        No LLM is used — expansion is pure keyword lookup.
        """

        context = self._session.memory.get_context()

        concepts = [
            c.lower()
            for c in context.get("concepts", [])
        ]

        enqueued_count = 0

        for concept in concepts:

            related_urls = _EXPANSION_MAP.get(
                concept,
                [],
            )

            for url in related_urls:

                added = self._queue.add(
                    source_type=_detect_source_type(url),
                    source_url=url,
                    priority="low",
                )

                if added:
                    enqueued_count += 1

        print(
            "[AutoLearner] auto_expand_topics: enqueued",
            enqueued_count,
            "new sources from",
            len(concepts),
            "concepts",
        )

    # ---------------------------------------------------------
    # INTERNAL — JOB CALLBACK (called by scheduler)
    # ---------------------------------------------------------

    def _on_job(
        self,
        source_type: str,
        source_url:  str,
    ):
        """
        Scheduler callback.  Pops the specific job matching
        source_url and processes it.
        """

        # The scheduler calls us with the job data from get_pending().
        # We need to find the actual job to get its job_id so we can
        # mark it complete or failed.

        job = None

        for j in self._queue.jobs:

            if (
                j.get("source_url") == source_url
                and j.get("status") == "processing"
            ):
                job = j
                break

        if job is None:

            # pop_next was already called inside run_cycle;
            # in case the job is still pending, pop it now.
            job = self._queue.pop_next()

        if job is None:
            return

        self._process_job(job)

    # ---------------------------------------------------------
    # INTERNAL — PROCESS JOB
    # ---------------------------------------------------------

    def _process_job(
        self,
        job: dict,
    ):
        """
        Dispatch a single job to KnowledgeIngestor, then register
        the result and update session memory.
        """

        source_type = job.get("source_type", "")
        source_url  = job.get("source_url",  "")
        job_id      = job.get("job_id",      "")

        print(
            "[AutoLearner] Processing:",
            source_type,
            source_url,
        )

        try:

            result = self._ingestor.ingest(
                source_type=source_type,
                url=source_url,
            )

        except Exception as e:

            error_msg = str(e)

            print(
                "[AutoLearner] Ingestor raised exception:",
                error_msg,
            )

            self._queue.mark_failed(
                job_id=job_id,
                error=error_msg,
            )

            self._registry.register_failure(
                source_url=source_url,
                source_type=source_type,
                error=error_msg,
            )

            return

        # -------------------------------------------------------
        # SKIPPED — already ingested
        # -------------------------------------------------------

        if result.skipped:

            print(
                "[AutoLearner] Skipped (already ingested):",
                source_url,
            )

            self._queue.mark_complete(
                job_id=job_id
            )

            return

        # -------------------------------------------------------
        # FAILURE
        # -------------------------------------------------------

        if not result.success:

            print(
                "[AutoLearner] Ingestion failed:",
                source_url,
                "—",
                result.error,
            )

            self._queue.mark_failed(
                job_id=job_id,
                error=result.error,
            )

            self._registry.register_failure(
                source_url=source_url,
                source_type=source_type,
                error=result.error,
            )

            return

        # -------------------------------------------------------
        # SUCCESS
        # -------------------------------------------------------

        self._queue.mark_complete(
            job_id=job_id
        )

        self._registry.register_success(
            source_url=source_url,
            source_type=source_type,
            title=result.title,
            content_hash=result.content_hash,
        )

        self._update_session(result)

        print(
            "[AutoLearner] Ingested:",
            source_url,
            f"— {result.chunk_count} chunks",
            f"({result.duration_ms} ms)",
        )

    # ---------------------------------------------------------
    # INTERNAL — UPDATE SESSION
    # ---------------------------------------------------------

    def _update_session(
        self,
        result,
    ):
        """
        Push ingestion result data into SessionMemory and ContextWindow.
        """

        # Add ingested title as a concept
        if result.title:

            self._session.memory.add_concepts(
                [result.title]
            )

        # Add category as a concept
        if result.category:

            self._session.memory.add_concepts(
                [result.category]
            )

        # Add an observation into the context window
        observation = (
            f"Ingested [{result.source_type}] {result.source_url}"
            + (
                f" — {result.title}"
                if result.title else ""
            )
            + (
                f" ({result.chunk_count} chunks)"
                if result.chunk_count else ""
            )
        )

        self._session.context.add(
            "system",
            observation,
        )

        self._session.memory.add_thought(
            observation
        )

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "queue":     self._queue.summary(),
            "registry":  self._registry.summary(),
            "scheduler": self._scheduler.summary(),
            "session":   self._session.get_session_state(),
        }