import difflib
import os
import time


_PATCH_ROOT = os.path.join(
    "workspace",
    "runtime",
    "patches"
)


class PatchManager:

    def __init__(self):

        os.makedirs(
            _PATCH_ROOT,
            exist_ok=True
        )

    # ---------------------------------------------------------
    # CREATE PATCH
    # ---------------------------------------------------------

    def create_patch(
        self,
        original_text: str,
        modified_text: str,
        patch_name: str,
    ):

        timestamp = int(time.time())

        patch_filename = (
            f"{patch_name}_{timestamp}.patch"
        )

        patch_path = os.path.join(
            _PATCH_ROOT,
            patch_filename
        )

        diff = difflib.unified_diff(
            original_text.splitlines(
                keepends=True
            ),
            modified_text.splitlines(
                keepends=True
            ),
            fromfile="original",
            tofile="modified",
        )

        diff_text = "".join(diff)

        with open(
            patch_path,
            "w",
            encoding="utf-8"
        ) as f:

            f.write(diff_text)

        return {
            "patch_name": patch_filename,
            "patch_path": patch_path,
            "created_at": timestamp,
            "diff_size": len(diff_text),
        }

    # ---------------------------------------------------------
    # APPLY FULL REPLACEMENT
    # ---------------------------------------------------------

    def apply_full_replacement(
        self,
        target_file: str,
        new_content: str,
    ):

        try:

            os.makedirs(
                os.path.dirname(
                    target_file
                ),
                exist_ok=True
            )

            with open(
                target_file,
                "w",
                encoding="utf-8"
            ) as f:

                f.write(new_content)

            return True

        except Exception as e:

            print(
                "[PatchManager] "
                f"Apply failed: {e}"
            )

            return False

    # ---------------------------------------------------------
    # READ PATCH
    # ---------------------------------------------------------

    def read_patch(
        self,
        patch_path: str,
    ):

        if not os.path.exists(patch_path):

            return None

        try:

            with open(
                patch_path,
                "r",
                encoding="utf-8"
            ) as f:

                return f.read()

        except Exception as e:

            print(
                "[PatchManager] "
                f"Read failed: {e}"
            )

            return None

    # ---------------------------------------------------------
    # LIST PATCHES
    # ---------------------------------------------------------

    def list_patches(self):

        if not os.path.exists(
            _PATCH_ROOT
        ):

            return []

        return sorted(
            os.listdir(_PATCH_ROOT)
        )