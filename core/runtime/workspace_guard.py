import os
from pathlib import Path


# =========================================================
# WORKSPACE GUARD
# =========================================================

class WorkspaceGuard:

    def __init__(
        self,
        workspace_root: str = None,
    ):

        # Default to current working directory when no
        # explicit root is supplied (e.g. by PermissionManager
        # which resolves the root at validate time via the
        # policy's allowed_paths, not at construction).

        self.workspace_root = os.path.abspath(
            workspace_root or os.getcwd()
        )

    # =====================================================
    # NORMALIZE
    # =====================================================

    def normalize_path(
        self,
        path: str,
    ):

        return os.path.abspath(
            os.path.normpath(path)
        )

    # =====================================================
    # IS INSIDE WORKSPACE
    # =====================================================

    def is_inside_workspace(
        self,
        path: str,
    ):

        normalized = self.normalize_path(
            path
        )

        try:

            common = os.path.commonpath(
                [
                    self.workspace_root,
                    normalized
                ]
            )

            return (
                common
                == self.workspace_root
            )

        except Exception:

            return False

    # =====================================================
    # VALIDATE ACCESS
    # =====================================================

    def validate_access(
        self,
        path: str,
    ):

        normalized = self.normalize_path(
            path
        )

        if not self.is_inside_workspace(
            normalized
        ):

            raise PermissionError(
                "[WorkspaceGuard] "
                f"Path escape detected: "
                f"{path}"
            )

        return normalized

    # =====================================================
    # VALIDATE WORKSPACE PATH
    # Canonical entry point used by PermissionManager.
    # Validates that path is contained within workspace_root
    # without blocking system keyword paths — that check
    # is left to validate_safe_write for write operations.
    # =====================================================

    def validate_workspace_path(
        self,
        path: str,
    ):

        return self.validate_access(path)

    # =====================================================
    # SAFE JOIN
    # =====================================================

    def safe_join(
        self,
        *parts,
    ):

        joined = os.path.join(
            self.workspace_root,
            *parts
        )

        return self.validate_access(
            joined
        )

    # =====================================================
    # BLOCK SYSTEM PATHS
    # =====================================================

    def is_system_path(
        self,
        path: str,
    ):

        normalized = self.normalize_path(
            path
        ).lower()

        blocked_keywords = [

            "windows",
            "system32",
            "program files",
            "programdata",

            ".ssh",
            ".git",

            "appdata",

            "/etc",
            "/usr",
            "/bin",
            "/root",

        ]

        return any(
            keyword in normalized
            for keyword in blocked_keywords
        )

    # =====================================================
    # VALIDATE SAFE WRITE
    # =====================================================

    def validate_safe_write(
        self,
        path: str,
    ):

        normalized = self.validate_access(
            path
        )

        if self.is_system_path(
            normalized
        ):

            raise PermissionError(
                "[WorkspaceGuard] "
                f"Blocked system path: "
                f"{path}"
            )

        return normalized

    # =====================================================
    # VALIDATE SAFE DELETE
    # =====================================================

    def validate_safe_delete(
        self,
        path: str,
    ):

        normalized = self.validate_safe_write(
            path
        )

        protected_names = [

            "windows",
            "system32",
            "users",
            "program files",
            ".git",

        ]

        lowered = normalized.lower()

        for name in protected_names:

            if lowered.endswith(name):

                raise PermissionError(
                    "[WorkspaceGuard] "
                    f"Protected delete blocked: "
                    f"{path}"
                )

        return normalized

    # =====================================================
    # FILE EXISTS
    # =====================================================

    def exists(
        self,
        path: str,
    ):

        validated = self.validate_access(
            path
        )

        return os.path.exists(
            validated
        )

    # =====================================================
    # ENSURE DIRECTORY
    # =====================================================

    def ensure_directory(
        self,
        path: str,
    ):

        validated = self.validate_access(
            path
        )

        os.makedirs(
            validated,
            exist_ok=True
        )

        return validated

    # =====================================================
    # LIST FILES
    # =====================================================

    def list_files(
        self,
        path: str = None,
    ):

        target = (
            path
            or self.workspace_root
        )

        validated = self.validate_access(
            target
        )

        files = []

        for root, _, filenames in os.walk(
            validated
        ):

            for filename in filenames:

                files.append(
                    os.path.join(
                        root,
                        filename
                    )
                )

        return files

    # =====================================================
    # WORKSPACE SIZE
    # =====================================================

    def workspace_size_bytes(self):

        total = 0

        for file_path in self.list_files():

            try:

                total += os.path.getsize(
                    file_path
                )

            except Exception:

                pass

        return total

    # =====================================================
    # FILE COUNT
    # =====================================================

    def file_count(self):

        return len(
            self.list_files()
        )
