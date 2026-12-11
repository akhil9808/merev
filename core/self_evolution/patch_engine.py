import difflib
import json
import os
import time


class PatchEngine:
    """
    Handles patch generation and tracking.
    """

    def __init__(self):
        self.patch_dir = "data/self_evolution"
        os.makedirs(self.patch_dir, exist_ok=True)

    def generate_diff(
        self,
        original_text: str,
        updated_text: str,
        filename: str,
    ) -> str:

        diff = difflib.unified_diff(
            original_text.splitlines(),
            updated_text.splitlines(),
            fromfile=f"original/{filename}",
            tofile=f"updated/{filename}",
            lineterm="",
        )

        return "\n".join(diff)

    def save_patch(
        self,
        filename: str,
        diff_text: str,
        metadata: dict | None = None,
    ) -> str:

        timestamp = int(time.time())

        patch_path = os.path.join(
            self.patch_dir,
            f"patch_{timestamp}.json"
        )

        payload = {
            "created_at": timestamp,
            "filename": filename,
            "diff": diff_text,
            "metadata": metadata or {},
        }

        with open(patch_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)

        print(f"[PatchEngine] Patch saved: {patch_path}")

        return patch_path