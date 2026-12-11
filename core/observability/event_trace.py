import json
import os
import time

from core.observability.serialization import (
    safe_serialize
)


class EventTrace:

    def __init__(self):

        self.storage_dir = os.path.join(
            "data",
            "observability",
        )

        os.makedirs(
            self.storage_dir,
            exist_ok=True,
        )

        self.storage_path = os.path.join(
            self.storage_dir,
            "event_trace.json",
        )

    # ---------------------------------------------------------
    # LOAD
    # ---------------------------------------------------------

    def _load(self):

        if not os.path.exists(
            self.storage_path
        ):

            return []

        try:

            with open(
                self.storage_path,
                "r",
                encoding="utf-8",
            ) as file:

                return json.load(file)

        except Exception:

            return []

    # ---------------------------------------------------------
    # SAVE
    # ---------------------------------------------------------

    def _save(
        self,
        data,
    ):

        with open(
            self.storage_path,
            "w",
            encoding="utf-8",
        ) as file:

            json.dump(
                safe_serialize(data),
                file,
                indent=2,
            )

    # ---------------------------------------------------------
    # TRACE EVENT
    # ---------------------------------------------------------

    def trace_event(
        self,
        event_name: str,
        payload=None,
        source="system",
        depth=0,
    ):

        data = self._load()

        event = {
            "timestamp": time.time(),
            "event_name": event_name,
            "source": source,
            "depth": depth,
            "payload": safe_serialize(
                payload or {}
            ),
        }

        data.append(event)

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