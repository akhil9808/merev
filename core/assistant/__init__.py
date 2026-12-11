"""
MEREV Assistant Subsystem.

Phase 4.7 Deliverable:
Integrates conversation sessions, personal tasks, daily planning,
personal notes, model catalog & benchmarking, and governed agent execution.
"""

from core.assistant.session_store import (
    ChatMessage,
    AssistantSession,
    AssistantSessionStore,
    get_assistant_session_store,
)
from core.assistant.daily_planner import (
    PersonalTask,
    DailyPlanner,
    get_daily_planner,
)
from core.assistant.storage_auditor import (
    LocalStorageAuditor,
    get_storage_auditor,
    TaskAuditReport,
    NotesAuditReport,
    BriefingVerificationReport,
)
from core.assistant.personal_notes import (
    NoteMetadata,
    PersonalNotesManager,
    get_personal_notes_manager,
)
from core.assistant.local_model_manager import (
    ModelBenchmarkResult,
    LocalModelManager,
    get_local_model_manager,
)
from core.assistant.agent_governance_service import (
    WorkflowStep,
    ApprovalRequest,
    AgentWorkflowRecord,
    AgentGovernanceService,
    get_agent_governance_service,
)

__all__ = [
    "ChatMessage",
    "AssistantSession",
    "AssistantSessionStore",
    "get_assistant_session_store",
    "PersonalTask",
    "DailyPlanner",
    "get_daily_planner",
    "LocalStorageAuditor",
    "get_storage_auditor",
    "TaskAuditReport",
    "NotesAuditReport",
    "BriefingVerificationReport",
    "NoteMetadata",
    "PersonalNotesManager",
    "get_personal_notes_manager",
    "ModelBenchmarkResult",
    "LocalModelManager",
    "get_local_model_manager",
    "WorkflowStep",
    "ApprovalRequest",
    "AgentWorkflowRecord",
    "AgentGovernanceService",
    "get_agent_governance_service",
    "LocalVoiceService",
    "get_local_voice_service",
    "LocalBackupService",
    "get_local_backup_service",
    "IssueEntry",
    "IssueJournalService",
    "get_issue_journal",
]

from core.assistant.local_voice_service import (
    LocalVoiceService,
    get_local_voice_service,
)
from core.assistant.backup_service import (
    LocalBackupService,
    get_local_backup_service,
)
from core.assistant.issue_journal import (
    IssueEntry,
    IssueJournalService,
    get_issue_journal,
)
