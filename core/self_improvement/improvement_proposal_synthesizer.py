from __future__ import annotations

import re
from collections.abc import Iterable

from core.execution.improvement_contract import ImprovementSpec


class ImprovementProposalSynthesizer:
    """
    Convert approved experience lessons into reviewable
    ImprovementSpec records.

    This layer proposes improvements only.
    It never assigns executable authority.
    """

    def synthesize(
        self,
        lessons: Iterable[dict],
    ) -> list[dict]:

        proposals: list[dict] = []

        for lesson in lessons or ():

            if not isinstance(
                lesson,
                dict,
            ):
                continue

            if lesson.get("status") != "approved":
                continue

            if lesson.get("type") != "experience_lesson":
                continue

            candidate_id = str(
                lesson.get(
                    "candidate_id",
                    "",
                )
            ).strip()

            if not candidate_id:
                continue

            claim = str(
                lesson.get(
                    "lesson",
                    lesson.get(
                        "claim",
                        "",
                    ),
                )
            ).strip()

            if not claim:
                continue

            subject = str(
                lesson.get(
                    "subject",
                    "",
                )
            ).strip()

            if not subject:
                subject = "observed experience pattern"

            metadata = dict(lesson.get("metadata", {}) or {})
            gap_type = str(metadata.get("gap_type") or "").strip()
            tool_name = str(metadata.get("suggested_tool_name") or "").strip()
            target_cap = str(metadata.get("target_capability") or "").strip()

            is_tool_gap = (
                subject.startswith("capability_gap:")
                or gap_type in ("missing_tool", "tool_error")
                or bool(tool_name)
            )

            evidence = {
                "candidate_id": candidate_id,
                "supporting_experience_ids": list(
                    lesson.get(
                        "supporting_experience_ids",
                        [],
                    )
                    or []
                ),
                "sample_size": lesson.get(
                    "sample_size",
                    0,
                ),
                "success_count": lesson.get(
                    "success_count",
                    0,
                ),
                "failure_count": lesson.get(
                    "failure_count",
                    0,
                ),
                "success_rate": lesson.get(
                    "success_rate",
                    0.0,
                ),
                "confidence_score": lesson.get(
                    "confidence_score",
                    0,
                ),
            }

            if is_tool_gap and tool_name:
                # Sanitize module name: strictly snake_case, max 48 chars, starts with alpha
                clean_name = re.sub(r"[^a-zA-Z0-9_]+", "_", tool_name).strip("_").lower()[:48]
                if not clean_name or not clean_name[0].isalpha():
                    clean_name = f"tool_{clean_name}"[:48].strip("_")

                target_file = f"tools/generated_tools/{clean_name}.py"
                purpose = f"Provide '{target_cap or clean_name}' capability via governed tool '{clean_name}'"

                spec = ImprovementSpec.governed_tool_creation(
                    improvement=f"Develop tool '{clean_name}' to resolve capability gap: {claim}",
                    tool_name=clean_name,
                    description=purpose,
                )
                spec_dict = spec.to_dict()

                proposal = dict(spec_dict)
                proposal["spec"] = dict(spec_dict)
                proposal["proposal_kind"] = "tool_creation"
                proposal["status"] = "proposed"
                proposal["source"] = "approved_experience_lesson"
                proposal["target_file"] = target_file
                proposal["target_system"] = "tool_system"
                proposal["module_name"] = clean_name
                proposal["tool_purpose"] = purpose
                proposal["tool_description"] = claim
                proposal["risk_classification"] = "low"
                proposal["verification_id"] = "canary-safety-v2"
                proposal["evidence"] = evidence
                proposal["implementation_requirements"] = {
                    "language": "python",
                    "target_file": target_file,
                    "module_name": clean_name,
                    "required_capability": target_cap or "tool_execute",
                    "interface": "must export run(input_data: str) -> str | dict and required_capability: str",
                    "safety_rules": [
                        "no os.system, subprocess, eval, exec",
                        "no infinite loops",
                        "deterministic execution",
                    ],
                }
                proposal["verification_requirements"] = {
                    "syntax_validation": "ast.parse",
                    "semantic_validation": "SemanticCompatibilityValidator",
                    "sandbox_rehearsal": True,
                    "verification_id": "canary-safety-v2",
                }
                proposal["provenance"] = {
                    "source": "approved_experience_lesson",
                    "candidate_id": candidate_id,
                    "supporting_experience_ids": list(evidence["supporting_experience_ids"]),
                    "created_from_gap": True,
                    "target_capability": target_cap,
                }
            elif subject.startswith("cognitive_weakness:") or metadata.get("weakness_id"):
                affected_subsystem = str(metadata.get("affected_subsystem") or self._target_system(subject)).strip()
                category = str(metadata.get("category") or "cognitive_weakness").strip()
                root_cause = str(metadata.get("root_cause_hypothesis") or "").strip()
                proposed_improvement = str(metadata.get("proposed_improvement") or claim).strip()
                target_file = f"core/{affected_subsystem}.py"

                spec = ImprovementSpec(
                    improvement=f"Resolve cognitive weakness in {affected_subsystem}: {proposed_improvement}",
                    target_system=affected_subsystem,
                    capability=category,
                    execution_mode="unsupported",
                    source="cognitive_weakness_detector",
                    metadata={
                        "weakness_id": metadata.get("weakness_id"),
                        "category": category,
                        "affected_subsystem": affected_subsystem,
                    },
                )
                spec_dict = spec.to_dict()
                proposal = dict(spec_dict)
                proposal["spec"] = dict(spec_dict)
                proposal["proposal_kind"] = "cognitive_improvement"
                proposal["status"] = "proposed"
                proposal["source"] = "approved_cognitive_weakness"
                proposal["target_file"] = target_file
                proposal["target_system"] = affected_subsystem
                proposal["weakness_category"] = category
                proposal["root_cause_hypothesis"] = root_cause
                proposal["proposed_improvement"] = proposed_improvement
                proposal["expected_benefit"] = f"Remediates recurrent {category} in {affected_subsystem}"
                proposal["potential_risks"] = [
                    "Subsystem behavioral regression",
                    "Requires manual architectural review before core modification",
                ]
                proposal["verification_requirements"] = {
                    "syntax_validation": "ast.parse",
                    "regression_verification": f"tests/{affected_subsystem}/",
                    "requires_manual_approval": True,
                }
                proposal["rollback_considerations"] = (
                    "Core modifications are privileged; revert to previous version if baseline metrics regress."
                )
                proposal["evidence"] = evidence
                proposal["provenance"] = {
                    "source": "approved_cognitive_weakness",
                    "candidate_id": candidate_id,
                    "weakness_id": metadata.get("weakness_id"),
                    "supporting_experience_ids": list(evidence["supporting_experience_ids"]),
                    "category": category,
                }
            else:
                target_system = self._target_system(
                    subject
                )

                spec = ImprovementSpec.unsupported(
                    improvement=(
                        f"Investigate improvement opportunity "
                        f"based on approved lesson: {claim}"
                    ),
                    target_system=target_system,
                )

                spec_dict = spec.to_dict()

                proposal = dict(spec_dict)
                proposal["spec"] = dict(
                    spec_dict
                )
                proposal["proposal_kind"] = (
                    "experience_improvement"
                )
                proposal["status"] = (
                    "proposed"
                )
                proposal["source"] = (
                    "approved_experience_lesson"
                )
                proposal["target_file"] = (
                    "core/self_improvement/self_upgrade_canary.py"
                )
                proposal["evidence"] = evidence
                proposal["provenance"] = {
                    "source": "approved_experience_lesson",
                    "candidate_id": candidate_id,
                    "supporting_experience_ids": list(evidence["supporting_experience_ids"]),
                }

            proposals.append(
                proposal
            )

        return proposals

    @staticmethod
    def _target_system(
        subject: str,
    ) -> str:

        lowered = subject.lower()

        if "memory" in lowered:
            return "memory_system"

        if "reflection" in lowered:
            return "reflection_system"

        if "planning" in lowered:
            return "planning_system"

        if "tool" in lowered:
            return "tool_system"

        if "ontology" in lowered:
            return "ontology_system"

        if "execution" in lowered:
            return "execution_system"

        return "general_system"
