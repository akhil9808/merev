import json
import os
import time
from typing import Any

STATE_FILE = "data/state.json"

STATUS_IDLE = "idle"
STATUS_RUNNING = "running"
STATUS_WAITING = "waiting"
STATUS_ERROR = "error"
STATUS_DONE = "done"


class StateManager:

    def __init__(self, state_file: str = STATE_FILE):
        self.state_file = state_file
        os.makedirs(os.path.dirname(state_file), exist_ok=True)
        self._state = self._load()

    def _load(self):
        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except:
                pass
        return self._default_state()

    def _default_state(self):
        return {
            "status": STATUS_IDLE,
            "session_id": None,
            "intent": None,
            "user_input": None,
            "steps": [],
            "step_index": 0,
            "results": [],
            "retry_count": 0,
            "error": None,
            "final_answer": None,
            "started_at": None,
            "updated_at": None,
        }

    def _save(self):
        self._state["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        with open(self.state_file, "w", encoding="utf-8") as f:
            json.dump(self._state, f, indent=2)

    # ----------------------
    # SAFE ACCESSORS
    # ----------------------
    def get_retry_count(self):
        return self._state.get("retry_count", 0)

    def get_step_index(self):
        return self._state.get("step_index", 0)

    # ----------------------
    # LIFECYCLE
    # ----------------------
    def start(self, session_id, intent, user_input):
        self._state.update({
            "status": STATUS_RUNNING,
            "session_id": session_id,
            "intent": intent,
            "user_input": user_input,
            "steps": [],
            "step_index": 0,
            "results": [],
            "retry_count": 0,
            "error": None,
            "final_answer": None,
            "started_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        })
        self._save()

    def set_done(self):
        self._state["status"] = STATUS_DONE
        self._save()

    def set_error(self, msg):
        self._state["status"] = STATUS_ERROR
        self._state["error"] = msg
        self._save()

    def set_idle(self):
        self._state["status"] = STATUS_IDLE
        self._save()

    # ----------------------
    # EXECUTION
    # ----------------------
    def set_steps(self, steps):
        self._state["steps"] = steps
        self._state["step_index"] = 0
        self._save()

    def set_step_index(self, index):
        self._state["step_index"] = index
        self._save()

    def record_result(self, step, tool, status, output):
        self._state["results"].append({
            "step": step,
            "tool": tool,
            "status": status,
            "output": output
        })
        self._state["retry_count"] = 0
        self._save()

    def increment_retry(self):
        self._state["retry_count"] += 1
        self._save()
        return self._state["retry_count"]

    def reset_retry(self):
        self._state["retry_count"] = 0
        self._save()

    def set_final_answer(self, answer):
        self._state["final_answer"] = answer
        self._save()

    @property
    def retry_count(self):
        return self._state.get("retry_count", 0)        