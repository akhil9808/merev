import json
import os
import time
from threading import Lock

from core.runtime.task_runtime import (
    TaskRuntime
)


_REGISTRY_PATH = os.path.join(
    "data",
    "runtime_registry.json"
)


class RuntimeRegistry:

    _lock = Lock()

    def __init__(self):

        os.makedirs(
            os.path.dirname(
                _REGISTRY_PATH
            ),
            exist_ok=True
        )

        self._registry = self._load()

    # ---------------------------------------------------------
    # LOAD
    # ---------------------------------------------------------

    def _load(self):

        if not os.path.exists(
            _REGISTRY_PATH
        ):

            return {}

        try:

            with open(
                _REGISTRY_PATH,
                "r",
                encoding="utf-8"
            ) as f:

                data = json.load(f)

            if not isinstance(data, dict):

                return {}

            return data

        except Exception as e:

            print(
                "[RuntimeRegistry] "
                f"Load failed: {e}"
            )

            return {}

    # ---------------------------------------------------------
    # SAVE
    # ---------------------------------------------------------

    def _save(self):

        try:

            with self._lock:

                temp_path = (
                    _REGISTRY_PATH + ".tmp"
                )

                with open(
                    temp_path,
                    "w",
                    encoding="utf-8"
                ) as f:

                    json.dump(
                        self._registry,
                        f,
                        indent=2
                    )

                os.replace(
                    temp_path,
                    _REGISTRY_PATH
                )

        except Exception as e:

            print(
                "[RuntimeRegistry] "
                f"Save failed: {e}"
            )

    # ---------------------------------------------------------
    # RELOAD
    # ---------------------------------------------------------

    def reload(self):

        self._registry = self._load()

    # ---------------------------------------------------------
    # REGISTER
    # ---------------------------------------------------------

    def register_runtime(
        self,
        runtime: TaskRuntime,
    ):

        self.reload()

        self._registry[
            runtime.task_id
        ] = runtime.to_dict()

        self._save()

    # ---------------------------------------------------------
    # UPDATE
    # ---------------------------------------------------------

    def update_runtime(
        self,
        runtime: TaskRuntime,
    ):

        self.reload()

        self._registry[
            runtime.task_id
        ] = runtime.to_dict()

        self._save()

    # ---------------------------------------------------------
    # REMOVE
    # ---------------------------------------------------------

    def remove_runtime(
        self,
        task_id: str,
    ):

        self.reload()

        if task_id in self._registry:

            del self._registry[
                task_id
            ]

            self._save()

            return True

        return False

    # ---------------------------------------------------------
    # GET
    # ---------------------------------------------------------

    def get_runtime(
        self,
        task_id: str,
    ):

        self.reload()

        data = self._registry.get(
            task_id
        )

        if not data:

            return None

        return TaskRuntime(
            task_id=data.get(
                "task_id",
                ""
            ),

            task_name=data.get(
                "task_name",
                ""
            ),

            workspace_path=data.get(
                "workspace_path",
                ""
            ),

            status=data.get(
                "status",
                "created"
            ),

            created_at=data.get(
                "created_at",
                0.0
            ),

            started_at=data.get(
                "started_at",
                0.0
            ),

            completed_at=data.get(
                "completed_at",
                0.0
            ),

            failed_at=data.get(
                "failed_at",
                0.0
            ),

            last_heartbeat=data.get(
                "last_heartbeat",
                0.0
            ),

            error_message=data.get(
                "error_message",
                ""
            ),

            metadata=data.get(
                "metadata",
                {}
            ),
        )

    # ---------------------------------------------------------
    # LIST
    # ---------------------------------------------------------

    def list_runtimes(self):

        self.reload()

        return sorted(
            self._registry.keys()
        )

    # ---------------------------------------------------------
    # EXISTS
    # ---------------------------------------------------------

    def runtime_exists(
        self,
        task_id: str,
    ):

        self.reload()

        return (
            task_id in self._registry
        )

    # ---------------------------------------------------------
    # CLEAR STALE
    # ---------------------------------------------------------

    def clear_stale_runtimes(
        self,
        max_age_hours: int = 24,
    ):

        self.reload()

        now = time.time()

        removed = []

        for task_id, runtime in list(
            self._registry.items()
        ):

            heartbeat = runtime.get(
                "last_heartbeat",
                0
            )

            age_hours = (
                now - heartbeat
            ) / 3600

            if (
                heartbeat > 0
                and age_hours > max_age_hours
            ):

                removed.append(task_id)

                del self._registry[
                    task_id
                ]

        if removed:

            self._save()

        return removed

    # ---------------------------------------------------------
    # EXPORT
    # ---------------------------------------------------------

    def export_registry(self):

        self.reload()

        return dict(
            self._registry
        )