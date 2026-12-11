"""
IMP-009 canonical LearningEngine regression suite.

Validates:
- canonical immutable contracts
- canonical ingestion delegation and duplicate propagation
- episodic-to-semantic consolidation
- MemoryHub pending-review gateway
- reflection-driven reliability learning
- heuristics proposal generation
- execution/provider/tool dependency isolation
"""

import ast
from dataclasses import FrozenInstanceError
from pathlib import Path

from core.capabilities.registry import (
    CapabilityRegistry,
    CapabilitySchema,
)

from core.learning_engine import (
    ConsolidationPayload,
    HeuristicsProposal,
    IngestionResult,
    LearningEngine,
)

from core.reflection.reflection_engine import (
    FailureAnalysis,
    QualityScore,
    ReflectionRecord,
)


ROOT = Path(__file__).resolve().parents[2]

LEARNING_ENGINE_PATH = (
    ROOT
    / "core"
    / "learning_engine.py"
)


# ============================================================
# TEST HELPERS
# ============================================================

class FakeIngestionResult:

    def __init__(
        self,
        *,
        source_id,
        source_url,
        success,
        duplicate,
        content_length,
        status,
    ):
        self.source_id = source_id
        self.source_url = source_url
        self.success = success
        self.duplicate = duplicate
        self.content_length = content_length
        self.status = status


class FakeIngestor:

    def __init__(self):
        self.calls = []
        self.duplicate = False

    def ingest(
        self,
        *,
        source_type,
        url,
        raw,
        force,
    ):
        self.calls.append(
            {
                "source_type": source_type,
                "url": url,
                "raw": raw,
                "force": force,
            }
        )

        duplicate = self.duplicate

        self.duplicate = True

        return FakeIngestionResult(
            source_id="source-001",
            source_url=url,
            success=not duplicate,
            duplicate=duplicate,
            content_length=42,
            status=(
                "duplicate"
                if duplicate
                else "ingested"
            ),
        )


class FakeMemoryConsolidator:

    def __init__(self):
        self.calls = []

    def consolidate(
        self,
        concepts,
    ):
        self.calls.append(
            list(concepts)
        )

        return {
            "capability routing": {
                "count": 2,
                "importance": 1.0,
            },
            "memory gateway": {
                "count": 1,
                "importance": 0.5,
            },
        }


class FakeMemoryHub:

    def __init__(self):
        self.staged = []

    def stage_learning(
        self,
        item,
    ):
        staged = dict(item)

        staged["status"] = (
            "pending_review"
        )

        self.staged.append(
            staged
        )

        return True


def build_registry():

    registry = CapabilityRegistry()

    registry.register_capability(
        CapabilitySchema(
            capability_type="web_search",
            input_schema={
                "type": "object",
            },
            output_schema={
                "type": "object",
            },
        )
    )

    registry.register_tool(
        "tool_reliable",
        "web_search",
        "provider_a",
        reliability=0.90,
        cost_coefficient=1.0,
    )

    registry.register_tool(
        "tool_unreliable",
        "web_search",
        "provider_b",
        reliability=0.40,
        cost_coefficient=0.5,
    )

    return registry


# ============================================================
# TESTS
# ============================================================

def test_canonical_contracts_are_immutable():

    ingestion = IngestionResult(
        source_id="source-001",
        source_url="https://example.com",
        ingested=True,
        duplicate=False,
        content_length=10,
        status="ingested",
    )

    consolidation = ConsolidationPayload(
        scanned_records=1,
        promoted_records=0,
        pending_review_records=1,
        semantic_record_ids=(
            "semantic:1",
        ),
    )

    proposal = HeuristicsProposal(
        capability_updates=(),
        tool_priority_updates=(),
        planning_template_updates=(),
        evidence_count=0,
    )

    for obj, attribute in (
        (
            ingestion,
            "status",
        ),
        (
            consolidation,
            "promoted_records",
        ),
        (
            proposal,
            "evidence_count",
        ),
    ):
        try:
            setattr(
                obj,
                attribute,
                None,
            )
        except FrozenInstanceError:
            continue

        raise AssertionError(
            f"{type(obj).__name__} "
            "must be immutable."
        )


def test_ingestion_delegates_to_canonical_ingestor():

    engine = LearningEngine()

    ingestor = FakeIngestor()

    engine._ingestor = ingestor

    result = engine.ingest_content(
        source_type="url",
        source_url=(
            "https://example.com/docs"
        ),
        raw={
            "content": "hello",
        },
        force=False,
    )

    assert isinstance(
        result,
        IngestionResult,
    )

    assert len(
        ingestor.calls
    ) == 1

    assert (
        ingestor.calls[0][
            "source_type"
        ]
        == "url"
    )

    assert (
        result.source_url
        == "https://example.com/docs"
    )

    assert result.ingested is True

    assert result.duplicate is False


def test_duplicate_ingestion_is_propagated():

    engine = LearningEngine()

    ingestor = FakeIngestor()

    engine._ingestor = ingestor

    first = engine.ingest_content(
        source_type="url",
        source_url=(
            "https://example.com/docs"
        ),
    )

    second = engine.ingest_content(
        source_type="url",
        source_url=(
            "https://example.com/docs"
        ),
    )

    assert first.duplicate is False

    assert second.duplicate is True

    assert second.ingested is False

    assert second.status == "duplicate"

    assert len(
        ingestor.calls
    ) == 2


def test_consolidation_uses_memoryhub_gateway():

    hub = FakeMemoryHub()

    consolidator = (
        FakeMemoryConsolidator()
    )

    engine = LearningEngine(
        memory_hub=hub,
        memory_consolidator=(
            consolidator
        ),
    )

    result = (
        engine
        .consolidate_episodic_memory(
            [
                {
                    "trace_id": "trace-001",
                    "concepts": [
                        "capability routing",
                        "memory gateway",
                    ],
                },
                {
                    "trace_id": "trace-002",
                    "concepts": [
                        "capability routing",
                    ],
                },
            ]
        )
    )

    assert isinstance(
        result,
        ConsolidationPayload,
    )

    assert result.scanned_records == 2

    assert result.promoted_records == 0

    assert (
        result.pending_review_records
        == 2
    )

    assert len(
        hub.staged
    ) == 2

    for record in hub.staged:

        assert (
            record["status"]
            == "pending_review"
        )

        assert (
            record["type"]
            == "semantic"
        )

        assert record[
            "evidence_ids"
        ]


def test_reflection_updates_capability_rating():

    registry = build_registry()

    engine = LearningEngine(
        capability_registry=registry,
    )

    before = next(
        candidate
        for candidate
        in registry.discover_candidates(
            "web_search"
        )
        if candidate.tool_id
        == "tool_unreliable"
    )

    reflection = ReflectionRecord(
        trace_id="trace-rating",
        quality_score=QualityScore(
            overall_score=1.0,
            confidence_score=1.0,
            usefulness_score=1.0,
            efficiency_score=1.0,
            schema_compliance_score=1.0,
        ),
        failure_analysis=None,
        goal_satisfied=True,
        confidence_verified=True,
        observations=(),
        capability_type="web_search",
        tool_id="tool_unreliable",
    )

    assert (
        engine
        .update_capability_ratings(
            reflection
        )
    )

    after = next(
        candidate
        for candidate
        in registry.discover_candidates(
            "web_search"
        )
        if candidate.tool_id
        == "tool_unreliable"
    )

    assert (
        after.reliability
        > before.reliability
    )

    assert (
        after.reliability
        < 1.0
    )


def test_execution_failure_is_dampened():

    registry = build_registry()

    engine = LearningEngine(
        capability_registry=registry,
    )

    before = next(
        candidate
        for candidate
        in registry.discover_candidates(
            "web_search"
        )
        if candidate.tool_id
        == "tool_reliable"
    )

    reflection = ReflectionRecord(
        trace_id="trace-failure",
        quality_score=QualityScore(
            overall_score=0.1,
            confidence_score=0.1,
            usefulness_score=0.1,
            efficiency_score=0.1,
            schema_compliance_score=0.1,
        ),
        failure_analysis=(
            FailureAnalysis(
                error_code=(
                    "TOOL_RUNTIME_ERROR"
                ),
                pipeline_stage=(
                    "execution"
                ),
                root_cause=(
                    "runtime failure"
                ),
                recoverable=True,
            )
        ),
        goal_satisfied=False,
        confidence_verified=False,
        observations=(),
        capability_type="web_search",
        tool_id="tool_reliable",
    )

    assert (
        engine
        .update_capability_ratings(
            reflection
        )
    )

    after = next(
        candidate
        for candidate
        in registry.discover_candidates(
            "web_search"
        )
        if candidate.tool_id
        == "tool_reliable"
    )

    assert (
        after.reliability
        < before.reliability
    )

    assert (
        after.reliability
        > 0.5
    )


def test_low_reliability_generates_proposal():

    registry = build_registry()

    engine = LearningEngine(
        capability_registry=registry,
        reliability_threshold=0.60,
    )

    proposal = (
        engine
        .generate_heuristics_proposal()
    )

    assert isinstance(
        proposal,
        HeuristicsProposal,
    )

    assert (
        "tool_unreliable",
        0.40,
    ) in proposal.capability_updates

    assert (
        "tool_unreliable",
        0.40,
    ) in proposal.tool_priority_updates

    assert (
        "prefer:web_search:tool_reliable"
        in proposal.planning_template_updates
    )

    assert proposal.evidence_count == 1


def test_heuristics_generation_is_advisory():

    registry = build_registry()

    engine = LearningEngine(
        capability_registry=registry,
        reliability_threshold=0.60,
    )

    before = tuple(
        registry.discover_candidates(
            "web_search"
        )
    )

    engine.generate_heuristics_proposal()

    after = tuple(
        registry.discover_candidates(
            "web_search"
        )
    )

    assert before == after


def test_learning_engine_has_no_forbidden_imports():

    source = (
        LEARNING_ENGINE_PATH
        .read_text(
            encoding="utf-8"
        )
    )

    tree = ast.parse(
        source
    )

    forbidden_prefixes = (
        "core.execution",
        "core.tools",
        "core.providers",
        "kernel.execution",
        "tools",
        "providers",
    )

    violations = []

    for node in ast.walk(
        tree
    ):

        if isinstance(
            node,
            ast.Import,
        ):
            modules = [
                alias.name
                for alias in node.names
            ]

        elif isinstance(
            node,
            ast.ImportFrom,
        ):
            modules = [
                node.module or ""
            ]

        else:
            continue

        for module in modules:

            if any(
                module == prefix
                or module.startswith(
                    prefix + "."
                )
                for prefix
                in forbidden_prefixes
            ):
                violations.append(
                    (
                        node.lineno,
                        module,
                    )
                )

    assert not violations, (
        "Forbidden LearningEngine "
        f"imports found: {violations}"
    )


def test_canonical_methods_do_not_execute_tools():

    source = (
        LEARNING_ENGINE_PATH
        .read_text(
            encoding="utf-8"
        )
    )

    tree = ast.parse(
        source
    )

    canonical_methods = {
        "ingest_content",
        "consolidate_episodic_memory",
        "update_capability_ratings",
        "generate_heuristics_proposal",
    }

    forbidden_calls = {
        "execute",
        "run_tool",
        "execute_tool",
        "run_plan",
        "execute_plan",
    }

    violations = []

    for node in ast.walk(
        tree
    ):

        if not isinstance(
            node,
            (
                ast.FunctionDef,
                ast.AsyncFunctionDef,
            ),
        ):
            continue

        if (
            node.name
            not in canonical_methods
        ):
            continue

        for child in ast.walk(
            node
        ):

            if not isinstance(
                child,
                ast.Call,
            ):
                continue

            func = child.func

            if isinstance(
                func,
                ast.Name,
            ):
                call_name = func.id

            elif isinstance(
                func,
                ast.Attribute,
            ):
                call_name = func.attr

            else:
                continue

            if (
                call_name
                in forbidden_calls
            ):
                violations.append(
                    (
                        node.name,
                        child.lineno,
                        call_name,
                    )
                )

    assert not violations, (
        "Canonical learning methods "
        "must not execute runtime work: "
        f"{violations}"
    )


# ============================================================
# RUNNER
# ============================================================

def run_tests():

    tests = [
        test_canonical_contracts_are_immutable,
        test_ingestion_delegates_to_canonical_ingestor,
        test_duplicate_ingestion_is_propagated,
        test_consolidation_uses_memoryhub_gateway,
        test_reflection_updates_capability_rating,
        test_execution_failure_is_dampened,
        test_low_reliability_generates_proposal,
        test_heuristics_generation_is_advisory,
        test_learning_engine_has_no_forbidden_imports,
        test_canonical_methods_do_not_execute_tools,
    ]

    failures = []

    for test in tests:

        try:
            test()

            print(
                "PASS:",
                test.__name__,
            )

        except Exception as exc:

            failures.append(
                (
                    test.__name__,
                    exc,
                )
            )

            print(
                "FAIL:",
                test.__name__,
                "->",
                repr(exc),
            )

    print()
    print(
        "Tests:",
        len(tests),
    )

    print(
        "Failures:",
        len(failures),
    )

    assert not failures, failures

    print()
    print(
        "PASS: IMP-009 canonical LearningEngine "
        "contract is stable."
    )


if __name__ == "__main__":
    run_tests()
