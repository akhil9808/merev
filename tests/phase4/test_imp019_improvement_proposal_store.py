from tempfile import TemporaryDirectory

from core.self_improvement.improvement_proposal_store import (
    ImprovementProposalStore,
)

from core.self_improvement.self_modification_policy import (
    SelfModificationPolicy,
)

from core.self_improvement.self_improvement_verification_registry import (
    SelfImprovementVerificationRegistry,
)
from core.self_improvement.trusted_verification_definitions import (
    TRUSTED_VERIFICATION_DEFINITIONS,
)

def make_verification_registry():
    return SelfImprovementVerificationRegistry(
        TRUSTED_VERIFICATION_DEFINITIONS
    )


def make_proposal(
    proposal_id="proposal-001",
):
    return {
        "proposal_id": proposal_id,
        "proposal_kind": "experience_improvement",
        "source": "approved_experience_lesson",
        "spec": {
            "improvement": (
                "Investigate research workflow improvement."
            ),
            "target_system": "general_system",
            "execution_mode": "unsupported",
        },
        "evidence": {
            "candidate_id": "lesson-001",
            "supporting_experience_ids": [
                "e1",
                "e2",
                "e3",
                "e4",
            ],
            "sample_size": 4,
            "confidence_score": 75,
        },
    }


def test_add_persists_pending_review():
    with TemporaryDirectory() as tmpdir:

        path = (
            f"{tmpdir}/proposals.json"
        )

        store = (
            ImprovementProposalStore(
                path
            )
        )

        stored = store.add(
            make_proposal()
        )

        assert stored["status"] == (
            "pending_review"
        )

        assert len(
            store.list_pending()
        ) == 1

        reloaded = (
            ImprovementProposalStore(
                path
            )
        )

        assert reloaded.get(
            "proposal-001"
        )["status"] == (
            "pending_review"
        )


def test_duplicate_proposal_id_does_not_create_duplicate():
    with TemporaryDirectory() as tmpdir:

        path = (
            f"{tmpdir}/proposals.json"
        )

        store = (
            ImprovementProposalStore(
                path
            )
        )

        store.add(
            make_proposal()
        )

        store.add(
            make_proposal()
        )

        assert store.count() == {
            "pending": 1,
            "approved": 0,
            "rejected": 0,
            "total": 1,
        }


def test_approve_changes_only_review_state():
    with TemporaryDirectory() as tmpdir:

        path = (
            f"{tmpdir}/proposals.json"
        )

        store = (
            ImprovementProposalStore(
                path,
                verification_registry=(
                    make_verification_registry()
                ),
            )
        )

        original = store.add(
            make_proposal()
        )

        approved = store.approve(
            "proposal-001",
            "review accepted",
            verification_id="canary-safety-v2",
        )

        assert approved[
            "status"
        ] == "approved"

        assert approved[
            "spec"
        ] == original["spec"]

        assert (
            approved["review_reason"]
            == "review accepted"
        )

        assert (
            store.list_pending()
            == []
        )


def test_reject_changes_only_review_state():
    with TemporaryDirectory() as tmpdir:

        path = (
            f"{tmpdir}/proposals.json"
        )

        store = (
            ImprovementProposalStore(
                path
            )
        )

        store.add(
            make_proposal()
        )

        rejected = store.reject(
            "proposal-001",
            "insufficient evidence",
        )

        assert rejected[
            "status"
        ] == "rejected"

        assert (
            rejected["review_reason"]
            == "insufficient evidence"
        )

        assert store.count() == {
            "pending": 0,
            "approved": 0,
            "rejected": 1,
            "total": 1,
        }


def test_unknown_proposal_returns_none():
    with TemporaryDirectory() as tmpdir:

        store = (
            ImprovementProposalStore(
                f"{tmpdir}/proposals.json"
            )
        )

        assert store.get(
            "missing"
        ) is None

        assert store.approve(
            "missing"
        ) is None

        assert store.reject(
            "missing"
        ) is None


def test_store_never_executes_proposal():
    with TemporaryDirectory() as tmpdir:

        store = (
            ImprovementProposalStore(
                f"{tmpdir}/proposals.json"
            )
        )

        stored = store.add(
            make_proposal()
        )

        assert stored[
            "spec"
        ]["execution_mode"] == (
            "unsupported"
        )

        assert "handler" not in stored
        assert "execute" not in stored

def test_approval_can_bind_explicit_allowlisted_target(tmp_path):

    store = ImprovementProposalStore(
        path=str(
            tmp_path
            / "proposals.json"
        ),
        verification_registry=(
            make_verification_registry()
        ),
    )

    proposal = {
        "proposal_id":
            "imp022-target-bind",
        "source":
            "approved_experience_lesson",
        "status":
            "pending_review",
        "spec": {
            "execution_mode":
                "unsupported",
            "improvement":
                "canary improvement",
        },
    }

    store.add(
        proposal
    )

    approved = store.approve(
        proposal["proposal_id"],
        reason="explicit canary binding",
        target_file=(
            "core/self_improvement/"
            "self_upgrade_canary.py"
        ),
        verification_id="canary-safety-v2",
    )

    assert approved["status"] == "approved"

    assert approved[
        "target_file"
    ] == (
        "core/self_improvement/"
        "self_upgrade_canary.py"
    )


def test_approval_rejects_non_allowlisted_target(tmp_path):

    store = ImprovementProposalStore(
        path=str(
            tmp_path
            / "proposals.json"
        )
    )

    proposal = {
        "proposal_id":
            "imp022-target-reject",
        "source":
            "approved_experience_lesson",
        "status":
            "pending_review",
        "spec": {
            "execution_mode":
                "unsupported",
            "improvement":
                "unsafe target binding",
        },
    }

    store.add(
        proposal
    )

    import pytest

    with pytest.raises(
        ValueError,
        match="not eligible",
    ):
        store.approve(
            proposal["proposal_id"],
            target_file="core/memory.py",
        )

    stored = store.get(
        proposal["proposal_id"]
    )

    assert stored["status"] == (
        "pending_review"
    )


def test_approval_without_target_remains_backward_compatible(tmp_path):

    store = ImprovementProposalStore(
        path=str(
            tmp_path
            / "proposals.json"
        ),
        verification_registry=(
            make_verification_registry()
        ),
    )

    proposal = {
        "proposal_id":
            "imp022-no-target",
        "source":
            "approved_experience_lesson",
        "status":
            "pending_review",
        "spec": {
            "execution_mode":
                "unsupported",
            "improvement":
                "ordinary reviewed proposal",
        },
    }

    store.add(
        proposal
    )

    approved = store.approve(
        proposal["proposal_id"],
        reason="ordinary approval",
        verification_id="canary-safety-v2",
    )

    assert approved["status"] == "approved"
    assert (
        "target_file"
        not in approved
    )


def test_list_returns_all_proposals_without_mutation(tmp_path):

    store = ImprovementProposalStore(
        path=str(
            tmp_path
            / "proposals.json"
        )
    )

    first = make_proposal(
        "proposal-list-001"
    )

    second = make_proposal(
        "proposal-list-002"
    )

    store.add(first)
    store.add(second)

    items = store.list()

    assert {
        item["proposal_id"]
        for item in items
    } == {
        "proposal-list-001",
        "proposal-list-002",
    }

    items[0]["status"] = (
        "mutated-copy"
    )

    stored = store.get(
        items[0]["proposal_id"]
    )

    assert stored["status"] != (
        "mutated-copy"
    )
