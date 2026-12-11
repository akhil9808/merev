import time
from dataclasses import dataclass, field


@dataclass
class TaskRuntime:

    task_id: str
    task_name: str

    workspace_path: str

    status: str = "created"

    created_at: float = field(
        default_factory=time.time
    )

    started_at: float = 0.0

    completed_at: float = 0.0

    failed_at: float = 0.0

    last_heartbeat: float = 0.0

    error_message: str = ""

    metadata: dict = field(
        default_factory=dict
    )

    # ---------------------------------------------------------
    # START
    # ---------------------------------------------------------

    def start(self):

        self.status = "running"

        self.started_at = time.time()

        self.last_heartbeat = time.time()

    # ---------------------------------------------------------
    # HEARTBEAT
    # ---------------------------------------------------------

    def heartbeat(self):

        self.last_heartbeat = time.time()

    # ---------------------------------------------------------
    # COMPLETE
    # ---------------------------------------------------------

    def complete(self):

        self.status = "completed"

        self.completed_at = time.time()

    # ---------------------------------------------------------
    # FAIL
    # ---------------------------------------------------------

    def fail(
        self,
        error_message: str,
    ):

        self.status = "failed"

        self.failed_at = time.time()

        self.error_message = error_message

    # ---------------------------------------------------------
    # SERIALIZE
    # ---------------------------------------------------------

    def to_dict(self):

        return {
            "task_id": self.task_id,
            "task_name": self.task_name,
            "workspace_path": self.workspace_path,
            "status": self.status,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "failed_at": self.failed_at,
            "last_heartbeat": self.last_heartbeat,
            "error_message": self.error_message,
            "metadata": self.metadata,
        }