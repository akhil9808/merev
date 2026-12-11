import os
from typing import List


# =========================================================
# FILESYSTEM GUARD
# =========================================================

class FilesystemGuard:

    def __init__(self):

        # -------------------------------------------------
        # BLOCKED EXECUTABLES
        # -------------------------------------------------

        self.blocked_extensions = {

            ".exe",
            ".dll",
            ".sys",
            ".bat",
            ".cmd",
            ".ps1",
            ".msi",

        }

        # -------------------------------------------------
        # SAFE TEXT FILES
        # -------------------------------------------------

        self.allowed_text_extensions = {

            ".txt",
            ".md",
            ".json",
            ".yaml",
            ".yml",
            ".py",
            ".js",
            ".ts",
            ".html",
            ".css",
            ".csv",

        }

        # -------------------------------------------------
        # PROTECTED FILES
        # -------------------------------------------------

        self.protected_filenames = {

            ".env",

            "id_rsa",
            "id_ed25519",

            "config.sys",

            ".gitconfig",

            "credentials.json",

        }

    # =====================================================
    # EXTENSION
    # =====================================================

    def get_extension(
        self,
        path: str,
    ):

        return os.path.splitext(
            path
        )[1].lower()

    # =====================================================
    # FILENAME
    # =====================================================

    def get_filename(
        self,
        path: str,
    ):

        return os.path.basename(
            path
        ).lower()

    # =====================================================
    # BLOCKED EXTENSION
    # =====================================================

    def is_blocked_extension(
        self,
        path: str,
    ):

        ext = self.get_extension(
            path
        )

        return (
            ext
            in self.blocked_extensions
        )

    # =====================================================
    # PROTECTED FILE
    # =====================================================

    def is_protected_file(
        self,
        path: str,
    ):

        filename = self.get_filename(
            path
        )

        return (
            filename
            in self.protected_filenames
        )

    # =====================================================
    # SAFE TEXT FILE
    # =====================================================

    def is_allowed_text_file(
        self,
        path: str,
    ):

        ext = self.get_extension(
            path
        )

        return (
            ext
            in self.allowed_text_extensions
        )

    # =====================================================
    # VALIDATE READ
    # =====================================================

    def validate_read(
        self,
        path: str,
    ):

        if self.is_blocked_extension(
            path
        ):

            raise PermissionError(
                "[FilesystemGuard] "
                f"Blocked extension: "
                f"{path}"
            )

        if self.is_protected_file(
            path
        ):

            raise PermissionError(
                "[FilesystemGuard] "
                f"Protected file blocked: "
                f"{path}"
            )

        return True

    # =====================================================
    # VALIDATE WRITE
    # =====================================================

    def validate_write(
        self,
        path: str,
    ):

        if self.is_blocked_extension(
            path
        ):

            raise PermissionError(
                "[FilesystemGuard] "
                f"Blocked write extension: "
                f"{path}"
            )

        if self.is_protected_file(
            path
        ):

            raise PermissionError(
                "[FilesystemGuard] "
                f"Protected file blocked: "
                f"{path}"
            )

        return True

    # =====================================================
    # VALIDATE DELETE
    # =====================================================

    def validate_delete(
        self,
        path: str,
    ):

        if self.is_protected_file(
            path
        ):

            raise PermissionError(
                "[FilesystemGuard] "
                f"Protected delete blocked: "
                f"{path}"
            )

        return True

    # =====================================================
    # FILTER SAFE FILES
    # =====================================================

    def filter_safe_files(
        self,
        files: List[str],
    ):

        safe = []

        for path in files:

            try:

                self.validate_read(
                    path
                )

                safe.append(path)

            except Exception:

                continue

        return safe

    # =====================================================
    # SUMMARY
    # =====================================================

    def summary(self):

        return {

            "blocked_extensions": sorted(
                list(
                    self.blocked_extensions
                )
            ),

            "allowed_text_extensions": sorted(
                list(
                    self.allowed_text_extensions
                )
            ),

            "protected_filenames": sorted(
                list(
                    self.protected_filenames
                )
            ),

        }