from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
from pathlib import Path

from core.self_improvement.self_modification_policy import (
    SelfModificationPolicy,
)


class SelfModificationMutationAuthority:
    """
    Canonical source mutation authority.

    Live promotion requires an independent allowlist.
    Rehearsal promotion is explicitly scoped to temporary
    test targets and never changes the live auto-upgrade policy.
    """

    def __init__(
        self,
        backup_root: str = ".backups/self_modification",
        rehearsal: bool = False,
    ) -> None:

        self._backup_root = os.path.abspath(
            backup_root
        )

        self._rehearsal = bool(
            rehearsal
        )

        os.makedirs(
            self._backup_root,
            exist_ok=True,
        )

    def promote_candidate(
        self,
        request,
    ) -> dict:

        candidate = request.candidate

        if candidate.get(
            "status"
        ) != "candidate_validated":
            raise ValueError(
                "candidate must be candidate_validated"
            )

        target_file = os.path.abspath(
            str(
                candidate.get(
                    "target_file",
                    "",
                )
            )
        )

        if not target_file:
            raise ValueError(
                "target_file is required"
            )

        # Phase 2 Governance: Production promotion requires cryptographic HumanApprovalReceipt
        if not (
            self._rehearsal
            and self._is_rehearsal_target(target_file)
        ):
            receipt = getattr(request, "approval_receipt", None) or candidate.get("approval_receipt")
            if not receipt:
                raise PermissionError(
                    "production promotion is blocked: explicit human approval "
                    "for this exact candidate is required"
                )
            from core.self_improvement.human_approval_receipt import (
                HumanApprovalReceipt,
                HumanApprovalReceiptValidator,
            )
            if isinstance(receipt, dict):
                receipt = HumanApprovalReceipt.from_dict(receipt)
            code_payload = str(
                candidate.get("code") or candidate.get("patch_code") or ""
            )
            valid, reason = HumanApprovalReceiptValidator.validate(
                receipt, candidate, code_payload
            )
            if not valid:
                raise PermissionError(
                    f"production promotion is blocked: {reason}"
                )

        allowed, reason = (
            SelfModificationPolicy.explain(
                target_file
            )
        )

        if not allowed:

            if not (
                self._rehearsal
                and self._is_rehearsal_target(
                    target_file
                )
            ):
                raise PermissionError(
                    reason
                )

        if candidate.get(
            "promotion",
            {},
        ).get(
            "allowed",
            False,
        ) is not True:
            raise ValueError(
                "candidate promotion authority is disabled"
            )

        target_exists = os.path.isfile(target_file)
        is_tool, _ = SelfModificationPolicy.is_valid_generated_tool_target(target_file)

        if not target_exists and not is_tool:
            raise FileNotFoundError(target_file)

        code_payload = str(
            candidate.get("code") or candidate.get("patch_code") or ""
        )

        if not code_payload.strip():
            raise ValueError(
                "candidate patch_code is empty"
            )

        backup_path = None

        if target_exists:
            with open(
                target_file,
                "r",
                encoding="utf-8",
            ) as handle:
                original = handle.read()

            original_hash = hashlib.sha256(
                original.encode("utf-8")
            ).hexdigest()

            expected_hash = str(
                candidate.get(
                    "original_sha256",
                    "",
                )
            ).strip()

            if (
                expected_hash
                and expected_hash != original_hash
            ):
                raise ValueError(
                    "target changed after candidate validation"
                )

            backup_path = self._backup_path(
                candidate.get(
                    "candidate_id",
                    "candidate",
                ),
                target_file,
            )

            os.makedirs(
                os.path.dirname(
                    backup_path
                ),
                exist_ok=True,
            )

            shutil.copy2(
                target_file,
                backup_path,
            )

            if is_tool and candidate.get("code"):
                combined = candidate["code"]
            else:
                combined = (
                    original.rstrip()
                    + "\n\n# === NEXORA CANDIDATE PATCH ===\n"
                    + code_payload.rstrip()
                    + "\n"
                )
        else:
            # New tool creation in tools/generated_tools/
            os.makedirs(os.path.dirname(target_file), exist_ok=True)
            combined = code_payload

        temporary = None

        try:

            with tempfile.NamedTemporaryFile(
                mode="w",
                suffix=".py",
                delete=False,
                encoding="utf-8",
                dir=os.path.dirname(
                    target_file
                ),
            ) as handle:

                handle.write(
                    combined
                )

                temporary = handle.name

            os.replace(
                temporary,
                target_file,
            )

            passed, reason = (
                self._compile_file(
                    target_file
                )
            )

            if not passed:

                self.rollback_candidate(
                    request
                )

                return {
                    "candidate_id":
                        candidate.get(
                            "candidate_id"
                        ),
                    "status":
                        "rolled_back",
                    "promoted":
                        False,
                    "rollback_available":
                        True,
                    "reason":
                        reason,
                    "backup_path":
                        backup_path,
                }

            return {
                "candidate_id":
                    candidate.get(
                        "candidate_id"
                    ),
                "status":
                    "promoted",
                "promoted":
                    True,
                "rollback_available":
                    True,
                "target_file":
                    target_file,
                "backup_path":
                    backup_path,
                "reason":
                    (
                        "promotion and compile validation passed"
                    ),
                "rehearsal":
                    self._rehearsal,
            }

        except Exception as exc:

            if (
                temporary
                and os.path.exists(
                    temporary
                )
            ):
                try:
                    os.remove(
                        temporary
                    )
                except OSError:
                    pass

            if os.path.exists(
                backup_path
            ):
                try:
                    self.rollback_candidate(
                        request
                    )
                except Exception:
                    pass

            raise RuntimeError(
                f"promotion failed: {exc}"
            ) from exc

    def rollback_candidate(
        self,
        request,
    ) -> dict:

        candidate = request.candidate

        target_file = os.path.abspath(
            str(
                candidate.get(
                    "target_file",
                    "",
                )
            )
        )

        backup_path = self._backup_path(
            candidate.get(
                "candidate_id",
                "candidate",
            ),
            target_file,
        )

        if not os.path.isfile(
            backup_path
        ):
            is_tool, _ = SelfModificationPolicy.is_valid_generated_tool_target(target_file)
            if is_tool and os.path.isfile(target_file):
                try:
                    os.remove(target_file)
                    return {
                        "candidate_id":
                            candidate.get(
                                "candidate_id"
                            ),
                        "status":
                            "rolled_back",
                        "rolled_back":
                            True,
                        "backup_path":
                            None,
                        "rehearsal":
                            self._rehearsal,
                    }
                except Exception as e:
                    return {
                        "candidate_id":
                            candidate.get(
                                "candidate_id"
                            ),
                        "status":
                            "rollback_failed",
                        "rolled_back":
                            False,
                        "reason":
                            f"failed to remove newly created tool: {e}",
                    }

            return {
                "candidate_id":
                    candidate.get(
                        "candidate_id"
                    ),
                "status":
                    "rollback_failed",
                "rolled_back":
                    False,
                "reason":
                    "backup not found",
            }

        shutil.copy2(
            backup_path,
            target_file,
        )

        return {
            "candidate_id":
                candidate.get(
                    "candidate_id"
                ),
            "status":
                "rolled_back",
            "rolled_back":
                True,
            "backup_path":
                backup_path,
            "rehearsal":
                self._rehearsal,
        }

    def _is_rehearsal_target(
        self,
        target_file: str,
    ) -> bool:

        normalized = os.path.abspath(
            target_file
        )

        # Rehearsal mode is deliberately limited to
        # caller-provided temporary pytest directories.
        temp_root = os.path.abspath(
            tempfile.gettempdir()
        )

        if not (
            normalized.startswith(
                temp_root + os.sep
            )
        ):
            return False

        if SelfModificationPolicy.is_protected(
            target_file
        ):
            return False

        return True

    def _backup_path(
        self,
        candidate_id: str,
        target_file: str,
    ) -> str:

        safe_candidate = "".join(
            char
            if char.isalnum()
            else "_"
            for char in str(
                candidate_id
            )
        )

        filename = Path(
            target_file
        ).name

        return os.path.join(
            self._backup_root,
            (
                f"{safe_candidate}_"
                f"{filename}.bak"
            ),
        )

    @staticmethod
    def _compile_file(
        target_file: str,
    ) -> tuple[bool, str]:

        try:

            with open(
                target_file,
                "r",
                encoding="utf-8",
            ) as handle:
                source = handle.read()

            compile(
                source,
                target_file,
                "exec",
            )

            return (
                True,
                "compile passed",
            )

        except Exception as exc:

            return (
                False,
                f"compile failed: {exc}",
            )