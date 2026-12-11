"""
MEREV Agentic Capabilities & Real-World Execution Infrastructure.
"""

from .context import (
    AgenticContext,
    ActionRiskLevel,
    TaskStatus,
    ApprovalRequiredError,
    TaskCancelledError,
    ResourceLimitExceededError,
)
from .computer_control import LaptopControlEngine, WindowInfo
from .desktop_task_engine import (
    DesktopTaskExecutor,
    DesktopTaskStep,
    classify_action_risk,
    plan_desktop_task,
)
from .web_research import WebResearchEngine, ResearchSource
from .knowledge_bridge import KnowledgeAcquisitionBridge
from .job_discovery import JobDiscoveryEngine, JobOpportunity, USER_JOB_PROFILE
from .job_application import JobApplicationAgent
from .unified_service import UnifiedAgenticService

__all__ = [
    "AgenticContext",
    "ActionRiskLevel",
    "TaskStatus",
    "ApprovalRequiredError",
    "TaskCancelledError",
    "ResourceLimitExceededError",
    "LaptopControlEngine",
    "WindowInfo",
    "DesktopTaskExecutor",
    "DesktopTaskStep",
    "classify_action_risk",
    "plan_desktop_task",
    "WebResearchEngine",
    "ResearchSource",
    "KnowledgeAcquisitionBridge",
    "JobDiscoveryEngine",
    "JobOpportunity",
    "USER_JOB_PROFILE",
    "JobApplicationAgent",
    "UnifiedAgenticService",
]
