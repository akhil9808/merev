import json
import os
import time


_CHECKPOINT_PATH = os.path.join(
    "data",
    "scan_checkpoint.json"
)


class ScanCheckpoint:

    def __init__(self):

        os.makedirs(
            os.path.dirname(_CHECKPOINT_PATH),
            exist_ok=True,
        )

        self._data = self._load()

        # Keep a set mirror of the scanned_files list for O(1) lookups.
        # The list is preserved in self._data for JSON serialisation compat.
        self._scanned_set: set = set(
            self._data.get("scanned_files", [])
        )

    # ---------------------------------------------------------
    # LOAD
    # ---------------------------------------------------------

    def _load(self) -> dict:

        if not os.path.exists(_CHECKPOINT_PATH):

            return {
                "scanned_files": [],
                "last_scan_time": 0,
            }

        try:

            with open(
                _CHECKPOINT_PATH,
                "r",
                encoding="utf-8",
            ) as f:

                return json.load(f)

        except Exception as e:

            print(
                "[ScanCheckpoint] "
                f"Load failed: {e}"
            )

            return {
                "scanned_files": [],
                "last_scan_time": 0,
            }

    # ---------------------------------------------------------
    # SAVE
    # ---------------------------------------------------------

    def _save(self):

        try:

            with open(
                _CHECKPOINT_PATH,
                "w",
                encoding="utf-8",
            ) as f:

                json.dump(self._data, f, indent=2)

        except Exception as e:

            print(
                "[ScanCheckpoint] "
                f"Save failed: {e}"
            )

    # ---------------------------------------------------------
    # ADD FILE
    # ---------------------------------------------------------

    def add_scanned_file(
        self,
        file_path: str,
    ):

        if file_path in self._scanned_set:
            return

        self._scanned_set.add(file_path)

        scanned = self._data.get("scanned_files", [])
        scanned.append(file_path)

        self._data["scanned_files"] = scanned
        self._data["last_scan_time"] = time.time()

        self._save()

    # ---------------------------------------------------------
    # CHECK  (O(1) via set)
    # ---------------------------------------------------------

    def already_scanned(
        self,
        file_path: str,
    ) -> bool:

        return file_path in self._scanned_set

    # ---------------------------------------------------------
    # MARK SCANNED
    # ---------------------------------------------------------

    def mark_scanned(
        self,
        file_path: str,
    ):

        self.add_scanned_file(file_path)

        self._data["last_scan_time"] = time.time()

        self._save()    

    # ---------------------------------------------------------
    # COUNT
    # ---------------------------------------------------------

    def scanned_count(self) -> int:

        return len(self._scanned_set)

    # ---------------------------------------------------------
    # CLEAR
    # ---------------------------------------------------------

    def clear(self):

        self._scanned_set = set()

        self._data = {
            "scanned_files": [],
            "last_scan_time": 0,
        }

        self._save()

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "scanned_files": self.scanned_count(),
            "last_scan_time": self._data.get(
                "last_scan_time", 0
            ),
        }