import os
import json
import uuid
import time

CHECKPOINT_DIR = "data/checkpoints"
os.makedirs(CHECKPOINT_DIR, exist_ok=True)


class CheckpointManager:
    def create_task(self, goal):
        task_id = str(uuid.uuid4())

        payload = {
            "task_id": task_id,
            "goal": goal,
            "created_at": time.time(),
            "completed_steps": [],
            "pending_steps": [],
            "failed_steps": []
        }

        self._save(task_id, payload)
        return task_id

    def save_step(
        self,
        task_id,
        completed=None,
        pending=None,
        failed=None
    ):
        data = self.load(task_id)

        if completed:
            data["completed_steps"].append(completed)

        if pending is not None:
            data["pending_steps"] = pending

        if failed:
            data["failed_steps"].append(failed)

        self._save(task_id, data)

    def load(self, task_id):
        path = os.path.join(
            CHECKPOINT_DIR,
            f"{task_id}.json"
        )

        if not os.path.exists(path):
            return None

        with open(path, "r") as f:
            return json.load(f)

    def _save(self, task_id, data):
        path = os.path.join(
            CHECKPOINT_DIR,
            f"{task_id}.json"
        )

        with open(path, "w") as f:
            json.dump(data, f, indent=2)