import os
from datetime import datetime


class StateQuery:

    def __init__(self, memory):
        self.memory = memory

    # -----------------------------
    # FILE INDEX (REAL)
    # -----------------------------
    def index_directory(self, path):
        files = []

        for root, _, filenames in os.walk(path):
            for f in filenames:
                full_path = os.path.join(root, f)
                try:
                    files.append({
                        "name": f,
                        "path": full_path,
                        "size": os.path.getsize(full_path),
                        "modified": datetime.fromtimestamp(
                            os.path.getmtime(full_path)
                        ).isoformat()
                    })
                except:
                    continue

        self.memory.set("files", files)
        return files

    def get_files(self):
        return self.memory.get("files") or []

    def find_file(self, name):
        return [f for f in self.get_files() if name.lower() in f["name"].lower()]

    def file_exists(self, name):
        return len(self.find_file(name)) > 0

    def get_recent_files(self, limit=5):
        files = self.get_files()
        files.sort(key=lambda x: x["modified"], reverse=True)
        return files[:limit]