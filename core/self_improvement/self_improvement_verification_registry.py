from __future__ import annotations

from types import MappingProxyType
from typing import Mapping

from core.completion.contracts import CompletionContract


class SelfImprovementVerificationRegistry:
    """
    System-owned registry of authoritative self-improvement
    verification definitions.

    The registry maps a trusted verification_id to an immutable
    CompletionContract.

    Registration is intended only for bootstrap/system composition.
    Proposal generation, proposal storage, approval callers, and
    LLM-generated content must never receive a registration API.
    """

    def __init__(
        self,
        definitions: Mapping[str, CompletionContract] | None = None,
    ) -> None:
        source = dict(definitions or {})

        for verification_id, contract in source.items():
            self._validate_registration(
                verification_id,
                contract,
            )

        self._definitions = MappingProxyType(source)

    @staticmethod
    def _validate_registration(
        verification_id: str,
        contract: CompletionContract,
    ) -> None:
        if (
            not isinstance(verification_id, str)
            or not verification_id.strip()
        ):
            raise ValueError(
                "verification_id must be a non-empty string"
            )

        if not isinstance(contract, CompletionContract):
            raise TypeError(
                "verification contract must be CompletionContract"
            )

    def resolve(
        self,
        verification_id: str,
    ) -> CompletionContract:
        if (
            not isinstance(verification_id, str)
            or not verification_id.strip()
        ):
            raise ValueError(
                "verification_id must be a non-empty string"
            )

        contract = self._definitions.get(
            verification_id.strip()
        )

        if contract is None:
            raise KeyError(
                f"Unknown self-improvement verification_id: "
                f"{verification_id!r}"
            )

        return contract

    def contains(
        self,
        verification_id: str,
    ) -> bool:
        if not isinstance(verification_id, str):
            return False

        return verification_id.strip() in self._definitions

    def verification_ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._definitions))

    def snapshot(self) -> Mapping[str, CompletionContract]:
        return self._definitions
