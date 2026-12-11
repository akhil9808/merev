import json
import os
import time
import uuid
from dataclasses import dataclass, field
from threading import Lock
from typing import Callable, List, Optional


_QUEUE_PATH = os.path.join(
    "data",
    "runtime_queue.json"
)


@dataclass
class QueuedTask:

    task_id: str
    agent_name: str
    worker_name: str

    args: list = field(
        default_factory=list
    )

    kwargs: dict = field(
        default_factory=dict
    )

    metadata: dict = field(
        default_factory=dict
    )

    status: str = "pending"

    retry_count: int = 0

    max_retries: int = 3

    enqueued_at: float = field(
        default_factory=time.time
    )

    scheduled_at: float = 0.0

    completed_at: float = 0.0

    failed_at: float = 0.0

    error_message: str = ""

    # ---------------------------------------------------------
    # SERIALIZE
    # ---------------------------------------------------------

    def to_dict(self):

        return {
            "task_id": self.task_id,
            "agent_name": self.agent_name,
            "worker_name": self.worker_name,
            "args": self.args,
            "kwargs": self.kwargs,
            "metadata": self.metadata,
            "status": self.status,
            "retry_count": self.retry_count,
            "max_retries": self.max_retries,
            "enqueued_at": self.enqueued_at,
            "scheduled_at": self.scheduled_at,
            "completed_at": self.completed_at,
            "failed_at": self.failed_at,
            "error_message": self.error_message,
        }

    # ---------------------------------------------------------
    # DESERIALIZE
    # ---------------------------------------------------------

    @classmethod
    def from_dict(cls, data: dict):

        return cls(
            task_id=data.get("task_id", ""),
            agent_name=data.get("agent_name", ""),
            worker_name=data.get("worker_name", ""),
            args=data.get("args", []),
            kwargs=data.get("kwargs", {}),
            metadata=data.get("metadata", {}),
            status=data.get("status", "pending"),
            retry_count=data.get("retry_count", 0),
            max_retries=data.get("max_retries", 3),
            enqueued_at=data.get("enqueued_at", 0.0),
            scheduled_at=data.get("scheduled_at", 0.0),
            completed_at=data.get("completed_at", 0.0),
            failed_at=data.get("failed_at", 0.0),
            error_message=data.get("error_message", ""),
        )


class RuntimeQueue:

    _lock = Lock()

    def __init__(self):

        os.makedirs(
            os.path.dirname(_QUEUE_PATH),
            exist_ok=True
        )

        self._queue = self._load()

    # ---------------------------------------------------------
    # LOAD
    # ---------------------------------------------------------

    def _load(self):

        if not os.path.exists(_QUEUE_PATH):

            return []

        try:

            with open(
                _QUEUE_PATH,
                "r",
                encoding="utf-8"
            ) as f:

                data = json.load(f)

            if not isinstance(data, list):

                return []

            return [
                QueuedTask.from_dict(item)
                for item in data
            ]

        except Exception as e:

            print(
                "[RuntimeQueue] "
                f"Load failed: {e}"
            )

            return []

    # ---------------------------------------------------------
    # SAVE
    # ---------------------------------------------------------

    def _save(self):

        try:

            with self._lock:

                temp_path = (
                    _QUEUE_PATH + ".tmp"
                )

                with open(
                    temp_path,
                    "w",
                    encoding="utf-8"
                ) as f:

                    json.dump(
                        [
                            task.to_dict()
                            for task in self._queue
                        ],
                        f,
                        indent=2
                    )

                os.replace(
                    temp_path,
                    _QUEUE_PATH
                )

        except Exception as e:

            print(
                "[RuntimeQueue] "
                f"Save failed: {e}"
            )

    # ---------------------------------------------------------
    # RELOAD
    # ---------------------------------------------------------

    def reload(self):

        self._queue = self._load()

    # ---------------------------------------------------------
    # ENQUEUE
    # ---------------------------------------------------------

    def enqueue(
        self,
        agent_name: str,
        worker_name: str,
        args: Optional[list] = None,
        kwargs: Optional[dict] = None,
        metadata: Optional[dict] = None,
        max_retries: int = 3,
    ):

        self.reload()

        if len(self._queue) >= 100:

            raise RuntimeError(
                "Runtime queue is full"
            )
        task_id = (
            f"{agent_name}_"
            f"{uuid.uuid4().hex[:8]}"
        )

        task = QueuedTask(
            task_id=task_id,
            agent_name=agent_name,
            worker_name=worker_name,
            args=args or [],
            kwargs=kwargs or {},
            metadata=metadata or {},
            max_retries=max_retries,
        )

        self._queue.append(task)

        self._save()

        print(
            "[RuntimeQueue] "
            f"Enqueued: {task_id}"
        )

        return task

    # ---------------------------------------------------------
    # DEQUEUE
    # ---------------------------------------------------------

    def dequeue(self):

        self.reload()

        for task in self._queue:

            if task.status == "pending":

                task.status = "scheduled"

                task.scheduled_at = time.time()

                self._save()

                return task

        return None

    # ---------------------------------------------------------
    # PEEK
    # ---------------------------------------------------------

    def peek(self):

        self.reload()

        for task in self._queue:

            if task.status == "pending":

                return task

        return None

    # ---------------------------------------------------------
    # MARK COMPLETED
    # ---------------------------------------------------------

    def mark_completed(
        self,
        task_id: str,
    ):

        self.reload()

        for task in self._queue:

            if task.task_id == task_id:

                task.status = "completed"

                task.completed_at = time.time()

                self._save()

                return True

        return False

    # ---------------------------------------------------------
    # MARK FAILED
    # ---------------------------------------------------------

    def mark_failed(
        self,
        task_id: str,
        error_message: str,
    ):

        self.reload()

        for task in self._queue:

            if task.task_id == task_id:

                task.error_message = (
                    error_message
                )

                if (
                    task.retry_count
                    < task.max_retries
                ):

                    task.retry_count += 1

                    task.status = "pending"

                    task.scheduled_at = 0.0

                    print(
                        "[RuntimeQueue] "
                        f"Retry {task.retry_count}/"
                        f"{task.max_retries} "
                        f"for: {task_id}"
                    )

                else:

                    task.status = "failed"

                    task.failed_at = time.time()

                    print(
                        "[RuntimeQueue] "
                        f"Max retries reached: "
                        f"{task_id}"
                    )

                self._save()

                return True

        return False

    # ---------------------------------------------------------
    # GET
    # ---------------------------------------------------------

    def get_task(
        self,
        task_id: str,
    ):

        self.reload()

        for task in self._queue:

            if task.task_id == task_id:

                return task

        return None

    # ---------------------------------------------------------
    # LIST PENDING
    # ---------------------------------------------------------

    def list_pending(self):

        self.reload()

        return [
            task
            for task in self._queue
            if task.status == "pending"
        ]

    # ---------------------------------------------------------
    # LIST SCHEDULED
    # ---------------------------------------------------------

    def list_scheduled(self):

        self.reload()

        return [
            task
            for task in self._queue
            if task.status == "scheduled"
        ]

    # ---------------------------------------------------------
    # LIST ALL
    # ---------------------------------------------------------

    def list_all(self):

        self.reload()

        return list(self._queue)

    # ---------------------------------------------------------
    # SIZE
    # ---------------------------------------------------------

    def pending_count(self):

        self.reload()

        return sum(
            1
            for task in self._queue
            if task.status == "pending"
        )

    # ---------------------------------------------------------
    # PURGE COMPLETED
    # ---------------------------------------------------------

    def purge_completed(self):

        self.reload()

        before = len(self._queue)

        self._queue = [
            task
            for task in self._queue
            if task.status
            not in ["completed", "failed"]
        ]

        removed = before - len(self._queue)

        if removed > 0:

            self._save()

        return removed

    # ---------------------------------------------------------
    # CLEAR
    # ---------------------------------------------------------

    def clear(self):

        self._queue = []

        self._save()
