from core.self_improvement.weakness_detector import (
    WeaknessDetector,
)

from core.self_improvement.improvement_generator import (
    ImprovementGenerator,
)

from core.self_improvement.architecture_evaluator import (
    ArchitectureEvaluator,
)

from core.self_improvement.improvement_proposal_synthesizer import (
    ImprovementProposalSynthesizer,
)

from core.self_improvement.capability_gap_detector import (
    CapabilityGapDetector,
)


class EvolutionEngine:

    def __init__(self):

        self.detector = (
            WeaknessDetector()
        )

        self.generator = (
            ImprovementGenerator()
        )

        self.evaluator = (
            ArchitectureEvaluator()
        )

        self.gap_detector = (
            CapabilityGapDetector()
        )

        print(
            "[EvolutionEngine] Ready"
        )

    # ---------------------------------------------------------
    # EVOLVE
    # ---------------------------------------------------------

    def evolve(
        self,
        state: dict,
    ) -> dict:

        weaknesses = (
            self.detector.detect(
                state
            )
        )

        improvements = (
            self.generator.generate(
                weaknesses
            )
        )

        evaluation = (
            self.evaluator.evaluate(
                state
            )
        )

        return {
            "weaknesses":
                weaknesses,

            "improvements":
                improvements,

            "evaluation":
                evaluation,
        }

    # ---------------------------------------------------------
    # CAPABILITY GAP DISCOVERY
    # ---------------------------------------------------------

    def discover_capability_gaps(
        self,
        memory_hub,
        execution_records=None,
    ) -> list[dict]:
        """Discover capability gaps from execution traces and stage them into MemoryHub."""
        if execution_records is None:
            execution_records = getattr(memory_hub, "episodic_memory", [])
        return self.gap_detector.detect_and_stage(
            memory_hub,
            execution_records,
        )

    # ---------------------------------------------------------
    # APPROVED LEARNING â†’ PROPOSALS
    # ---------------------------------------------------------

    def propose_from_approved_learning(
        self,
        memory_hub,
    ) -> list[dict]:
        """
        Build reviewable improvement proposals from
        approved experience lessons.

        Proposal generation does not grant execution
        authority.
        """

        if not hasattr(
            memory_hub,
            "get_approved_experience_lessons",
        ):
            raise TypeError(
                "memory_hub must expose "
                "get_approved_experience_lessons()."
            )

        lessons = (
            memory_hub.get_approved_experience_lessons()
        )

        synthesizer = (
            ImprovementProposalSynthesizer()
        )

        return synthesizer.synthesize(
            lessons
        )

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def stage_approved_learning_proposals(
        self,
        memory_hub,
        proposal_store,
    ) -> list[dict]:
        """
        Synthesize proposals from approved lessons and
        persist them in pending_review state.

        This method never executes a proposal.
        """

        if not hasattr(
            proposal_store,
            "add",
        ):
            raise TypeError(
                "proposal_store must expose add()."
            )

        proposals = (
            self.propose_from_approved_learning(
                memory_hub
            )
        )

        stored = []

        for proposal in proposals:

            proposal_id = str(
                proposal.get(
                    "proposal_id",
                    ""
                )
            ).strip()

            if not proposal_id:
                evidence = proposal.get(
                    "evidence",
                    {},
                )

                candidate_id = str(
                    evidence.get(
                        "candidate_id",
                        ""
                    )
                ).strip()

                proposal_id = (
                    f"improvement-{candidate_id}"
                    if candidate_id
                    else ""
                )

            if not proposal_id:
                continue

            record = dict(proposal)
            record["proposal_id"] = proposal_id

            stored.append(
                proposal_store.add(
                    record
                )
            )

        return stored

    # ---------------------------------------------------------
    # CLOSED-LOOP SELF-DEVELOPMENT CYCLE
    # ---------------------------------------------------------

    def run_governed_self_development_cycle(
        self,
        *,
        memory_hub,
        learning_approval_service,
        proposal_store,
        implementation_generator,
        promotion_gate,
        tool_registry,
        lifecycle_manager,
        learning_coordinator,
        sample_execution_input: str = "sample cycle input",
    ) -> dict:
        """
        Execute one complete, closed-loop self-development and operational learning cycle:
        OBSERVE -> LEARN -> GAP -> PROPOSE -> APPROVE -> DEVELOP -> VERIFY -> PROMOTE -> REGISTER -> CANARY -> EXECUTE -> EVALUATE.
        """
        import time

        cycle_report: dict = {
            "cycle_status": "started",
            "stages_completed": [],
            "gap_detected": None,
            "proposal_id": None,
            "candidate_id": None,
            "promotion_status": None,
            "registration_status": None,
            "execution_assessment": None,
        }

        # 1. Discover capability gaps from memory traces
        staged_lessons = self.discover_capability_gaps(memory_hub)
        if not staged_lessons:
            cycle_report["cycle_status"] = "no_gaps_detected"
            return cycle_report

        cycle_report["stages_completed"].append("gap_discovery")
        candidate_lesson = staged_lessons[0]
        candidate_id = candidate_lesson["candidate_id"]
        cycle_report["gap_detected"] = candidate_id

        # 2. Approve learning candidate via governance
        if hasattr(learning_approval_service, "approve_learning"):
            approved_lesson = learning_approval_service.approve_learning(candidate_id)
        elif hasattr(learning_approval_service, "approve_learning_candidates"):
            app_res = learning_approval_service.approve_learning_candidates([candidate_id])
            app_list = app_res.get("approved", []) if isinstance(app_res, dict) else app_res
            approved_lesson = app_list[0] if app_list else None
        else:
            approved_lesson = None

        if not approved_lesson:
            cycle_report["cycle_status"] = "learning_approval_failed"
            return cycle_report
        cycle_report["stages_completed"].append("learning_approved")

        # 3. Stage reviewable proposal
        staged_proposals = self.stage_approved_learning_proposals(memory_hub, proposal_store)
        if not staged_proposals:
            cycle_report["cycle_status"] = "proposal_synthesis_failed"
            return cycle_report
        cycle_report["stages_completed"].append("proposal_synthesized")
        proposal = staged_proposals[0]
        proposal_id = proposal["proposal_id"]
        cycle_report["proposal_id"] = proposal_id

        # 4. Approve proposal and bind verification ID
        target_file = proposal["target_file"]
        verification_id = proposal.get("verification_id", "canary-safety-v2")
        approved_prop = proposal_store.approve(
            proposal_id=proposal_id,
            target_file=target_file,
            verification_id=verification_id,
            reason="Governed cycle approval",
        )
        if not approved_prop or approved_prop.get("status") != "approved":
            cycle_report["cycle_status"] = "proposal_approval_failed"
            return cycle_report
        cycle_report["stages_completed"].append("proposal_approved")

        # 5. Synthesize, sandbox-test, and verify implementation
        module_name = proposal.get("spec", {}).get("suggested_tool_name") or target_file.split("/")[-1].replace(".py", "")
        if lifecycle_manager:
            from core.self_improvement.tool_lifecycle_manager import ToolLifecycleState
            lifecycle_manager.transition(
                module_name,
                ToolLifecycleState.GENERATED,
                reason="Autonomous tool code synthesis initiated",
                target_file=target_file,
            )

        candidate = implementation_generator.generate_and_verify(approved_prop)
        if candidate.get("status") != "candidate_validated":
            cycle_report["cycle_status"] = "generation_or_verification_failed"
            cycle_report["failure_details"] = candidate
            return cycle_report
        cycle_report["stages_completed"].append("code_generated_and_verified")
        cycle_report["candidate_id"] = candidate["candidate_id"]

        if lifecycle_manager:
            from core.self_improvement.tool_lifecycle_manager import ToolLifecycleState
            lifecycle_manager.transition(
                module_name,
                ToolLifecycleState.VERIFIED,
                reason="Sandbox contract and companion tests passed",
                target_file=target_file,
                provenance=candidate.get("provenance"),
            )
            # VERIFIED is not APPROVED. The generated candidate still needs human approval.# 6. Request and authorize governed promotion
        promotion_req = promotion_gate.request(
            candidate=candidate,
            reason="Autonomous capability ready for promotion",
        )
        cycle_report["promotion_status"] = "pending_human_approval"
        cycle_report["approval_status"] = "pending_human_approval"
        cycle_report["candidate_status"] = "candidate_validated"
        cycle_report["target_file"] = target_file
        cycle_report["cycle_status"] = "pending_human_approval"
        cycle_report["approval_required"] = True
        cycle_report["promotion_request"] = {
            "candidate_id": promotion_req.candidate_id,
            "proposal_id": promotion_req.proposal_id,
            "target_file": promotion_req.target_file,
            "reason": promotion_req.reason,
        }
        cycle_report["stages_completed"].append("awaiting_human_approval")
        return cycle_report
    def summary(self) -> dict:

        return {
            "systems": [
                "weakness_detector",
                "improvement_generator",
                "architecture_evaluator",
                "improvement_proposal_synthesizer",
                "capability_gap_detector",
            ]
        }
