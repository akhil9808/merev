"""
MEREV Unified Agentic Service.

Single entrypoint connecting Laptop Control, Web Research, Knowledge Acquisition,
Job Discovery, and Job Application workflows under a common governance,
cancellation, and resource-monitoring fabric.
"""

from __future__ import annotations

import datetime
import time
from typing import Any, Dict, List, Optional
from .context import AgenticContext, ActionRiskLevel, ApprovalRequiredError, TaskCancelledError
from .computer_control import LaptopControlEngine
from .web_research import WebResearchEngine
from .knowledge_bridge import KnowledgeAcquisitionBridge
from .job_discovery import JobDiscoveryEngine, JobOpportunity
from .job_application import JobApplicationAgent


class UnifiedAgenticService:
    """
    Unified agentic infrastructure facade.
    """

    _instance: Optional[UnifiedAgenticService] = None

    @classmethod
    def get_instance(cls) -> UnifiedAgenticService:
        if cls._instance is None:
            cls._instance = UnifiedAgenticService()
        return cls._instance

    def __init__(self) -> None:
        self.computer_control = LaptopControlEngine()
        self.web_research = WebResearchEngine()
        self.knowledge_bridge = KnowledgeAcquisitionBridge()
        self.job_discovery = JobDiscoveryEngine()
        self.job_application = JobApplicationAgent()

    def create_context(self, task_id: Optional[str] = None, objective: str = "") -> AgenticContext:
        tid = task_id or f"TASK-{int(time.time()*1000)}"
        return AgenticContext(task_id=tid, objective=objective)

    # ─────────────────────────────────────────────────────────────
    # WORKFLOW 1: Laptop & Computer Use
    # ─────────────────────────────────────────────────────────────

    def execute_computer_action(
        self,
        action: str,
        params: Optional[Dict[str, Any]] = None,
        context: Optional[AgenticContext] = None,
    ) -> Dict[str, Any]:
        """Observes desktop, executes UI action, and verifies outcome."""
        return self.computer_control.execute_command(action, params or {}, context=context)

    # ─────────────────────────────────────────────────────────────
    # WORKFLOW 2: Multi-step Research & Knowledge Acquisition
    # ─────────────────────────────────────────────────────────────

    def research_and_learn(
        self,
        topic: str,
        store_to_memory: bool = True,
        context: Optional[AgenticContext] = None,
    ) -> Dict[str, Any]:
        """Researches a real-world topic, extracts cross-checked facts, and updates KnowledgeStore."""
        report = self.web_research.research_topic(topic, max_queries=2, sources_per_query=3, context=context)

        knowledge_res = None
        if store_to_memory and report.get("facts"):
            knowledge_res = self.knowledge_bridge.store_research_knowledge(
                topic=topic,
                facts=report["facts"],
                sources=report["sources"],
                confidence=0.85,
                context=context,
            )

        return {
            "topic": topic,
            "research_report": report,
            "knowledge_stored": knowledge_res,
        }

    # ─────────────────────────────────────────────────────────────
    # WORKFLOW 3: Job Discovery & Fit Evaluation
    # ─────────────────────────────────────────────────────────────

    def find_matching_jobs(
        self,
        keywords: Optional[List[str]] = None,
        locations: Optional[List[str]] = None,
        context: Optional[AgenticContext] = None,
    ) -> List[Dict[str, Any]]:
        """Discovers vacancies across sources and filters strictly per Akhil's criteria."""
        jobs = self.job_discovery.discover_jobs(keywords, locations, context=context)
        return [j.to_dict() for j in jobs]

    # ─────────────────────────────────────────────────────────────
    # WORKFLOW 4: Job Application Preparation & Submission
    # ─────────────────────────────────────────────────────────────

    def prepare_job_application(
        self,
        job_id: str,
        context: Optional[AgenticContext] = None,
    ) -> Dict[str, Any]:
        """Prepares truthful tailored application and form fields without fabrication."""
        job = self.job_discovery.known_jobs.get(job_id)
        if not job:
            return {"success": False, "error": f"Job ID '{job_id}' not found."}

        tailored = self.job_application.generate_tailored_application(job)
        form_data = self.job_application.prepare_form_data(job, tailored)
        job.application_status = "DRAFTED"
        job.dossier = {
            "tailored_application": tailored,
            "form_data": form_data,
            "drafted_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }
        self.job_discovery._save_jobs()

        return {
            "success": True,
            "job": job.to_dict(),
            "tailored_application": tailored,
            "form_data": form_data,
        }

    def submit_job_application(
        self,
        job_id: str,
        approval_token: Optional[str] = None,
        context: Optional[AgenticContext] = None,
    ) -> Dict[str, Any]:
        """Submits application under explicit human approval gate."""
        job = self.job_discovery.known_jobs.get(job_id)
        if not job:
            return {"success": False, "error": f"Job ID '{job_id}' not found."}

        tailored = self.job_application.generate_tailored_application(job)
        form_data = self.job_application.prepare_form_data(job, tailored)

        res = self.job_application.execute_application_submission(
            job=job,
            form_data=form_data,
            approval_token=approval_token,
            context=context,
        )
        self.job_discovery._save_jobs()
        return res
