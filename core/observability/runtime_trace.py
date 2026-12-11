import json
import os
import time
from threading import Lock


_TRACE_PATH = os.path.join(
    "data",
    "observability",
    "event_trace.json"
)


class EventTrace:

    _lock = Lock()

    def __init__(self):

        os.makedirs(
            os.path.dirname(_TRACE_PATH),
            exist_ok=True
        )

        if not os.path.exists(_TRACE_PATH):

            with open(
                _TRACE_PATH,
                "w",
                encoding="utf-8"
            ) as f:

                json.dump([], f)

    # ---------------------------------------------------------
    # LOAD
    # ---------------------------------------------------------

    def _load(self):

        try:

            with open(
                _TRACE_PATH,
                "r",
                encoding="utf-8"
            ) as f:

                return json.load(f)

        except Exception:

            return []

    # ---------------------------------------------------------
    # SAVE
    # ---------------------------------------------------------

    def _save(
        self,
        data
    ):

        with self._lock:

            with open(
                _TRACE_PATH,
                "w",
                encoding="utf-8"
            ) as f:

                json.dump(
                    data,
                    f,
                    indent=2
                )

    # ---------------------------------------------------------
    # TRACE EVENT
    # ---------------------------------------------------------

    def trace_event(
        self,
        event_name: str,
        payload=None,
        source: str = "",
        depth: int = 0,
    ):

        data = self._load()

        entry = {
            "timestamp": time.time(),
            "event_name": event_name,
            "source": source,
            "depth": depth,
            "payload": payload or {},
        }

        data.append(entry)

        self._save(data)

    # ---------------------------------------------------------
    # LIST EVENTS
    # ---------------------------------------------------------

    def list_events(self):

        return self._load()

    # ---------------------------------------------------------
    # CLEAR
    # ---------------------------------------------------------

    def clear(self):

        self._save([])