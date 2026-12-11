"""
Canonical Service Registration

This module is the composition root for kernel services.

It owns construction of shared kernel dependencies and
registration of kernel-level services into ServiceContainer.

CognitiveKernel consumes the completed container and does not
construct application services itself.
"""

from automation.evolution_governance import EvolutionGovernance

from core.provider_runtime_registry import (
    build_default_provider_runtime_registry,
)
from core.runtime.runtime_kernel import (
    RuntimeKernel
)

from core.runtime.runtime_brain import (
    RuntimeBrain
)

from core.reflection.reflection_engine import (
    ReflectionEngine
)

from core.self_improvement.evolution_engine import (
    EvolutionEngine
)

from core.self_improvement.improvement_proposal_store import (
    ImprovementProposalStore
)
from core.self_improvement.self_improvement_verification_registry import (
    SelfImprovementVerificationRegistry
)

from core.self_improvement.self_improvement_verification_executor import (
    SelfImprovementVerificationExecutor
)

from core.self_improvement.learning_upgrade_bridge import (
    LearningUpgradeBridge
)
from core.self_improvement.proposal_execution_service import (
    ProposalExecutionService
)
from core.self_improvement.post_promotion_outcome_service import (
    PostPromotionOutcomeService
)

from core.self_improvement.validation_command_provider import (
    ValidationCommandProvider
)

from core.self_improvement.learning_improvement_coordinator import (
    LearningImprovementCoordinator
)

from core.self_improvement.private_acceptance_evaluator import (
    PrivateAcceptanceEvaluator
)

from core.self_improvement.self_modification_controller import (
    SelfModificationController
)

from core.self_improvement.self_modification_mutation_authority import (
    SelfModificationMutationAuthority
)

from core.self_improvement.self_modification_promotion import (
    SelfModificationPromotionGate
)

from core.self_improvement.self_upgrade_orchestrator import (
    SelfUpgradeOrchestrator
)

from core.execution.tool_executor import ToolExecutor
from core.execution.action_journal import ActionJournal
from core.execution.confirmation_policy import ConfirmationPolicy
from core.execution.compensation_coordinator import CompensationCoordinator
from core.execution.post_compensation_verifier import PostCompensationVerifier
from core.execution.execution_engine import (
    ExecutionEngine
)

from core.kernel.execution.execution_runtime import (
    ExecutionRuntime
)

from core.checkpoint_manager import (
    CheckpointManager
)


from core.task_engine import (
    TaskEngine
)

from core.planning.planning_engine import (
    PlanningEngine
)

from core.agent_loop import (
    AgentLoop
)
from core.runtime.permission_manager import (
    AgentPermissions,
    PermissionManager,
)

from core.knowledge_engine import (
    KnowledgeEngine
)

from core.memory_hub import (
    MemoryHub
)

from core.memory.memory_indexer import (
    MemoryIndexer,
)

from core.memory.memory_query_engine import (
    MemoryQueryEngine,
)

from core.cognition.memory_orchestrator import (
    MemoryOrchestrator,
)


from core.kernel.events.event_bus import (
    EventBus
)

from core.events.transaction_log_subscriber import (
    TransactionLogSubscriber,
)

from core.observability.metrics import (
    create_execution_metrics_registry,
)

from core.events.experience_subscriber import (
    ExperienceEventSubscriber,
)

from core.episodic.episodic_engine import (
    EpisodicEngine,
)

from tools.tool_registry import (
    ToolRegistry
)

from tools.system_tool import run as system_tool_run
from core.session.session_memory import (
    SessionMemory
)

from core.session.session_manager import (
    SessionManager
)

from tools.repository_intelligence.repository_service import (
    RepositoryService,
)


from core.capabilities.registry import (
    CapabilityRegistry,
    CapabilitySchema,
)

from core.capabilities.runtime_profile import (
    RuntimeCapabilityProfile,
)
from core.cognition.cognitive_pipeline import (
    CognitivePipeline,
)

from core.learning.knowledge_ingestor import KnowledgeIngestor
from core.learning.learning_approval_service import LearningApprovalService

from core.runtime.worker_manager import (
    WorkerManager,
)

from core.agents.basic_workers import (
    research_worker,
    summary_worker,
    analysis_worker,
)

from core.decision_engine import (
    DecisionEngine,
)

from core.kernel.runtime_dispatcher import (
    RuntimeDispatcher,
)

from core.scheduler.canonical_scheduler import (
    CanonicalScheduler,
)

from core.scheduler.canonical_scheduler_store import (
    CanonicalSchedulerStore,
)

from core.kernel.kernel_interface import (
    KernelInterface,
)


from core.kernel.events.execution_memory_subscriber import ExecutionMemorySubscriber
from core.self_improvement.trusted_verification_definitions import TRUSTED_VERIFICATION_DEFINITIONS

def register_services(
    container,
):
    """
    Construct and register canonical kernel services.

    Shared dependencies are created once here and injected into
    every service that requires them.
    """

    # ---------------------------------------------------------

    # ---------------------------------------------------------

    # RuntimeKernel is constructed after the canonical EventBus
    # so the same EventBus instance can be injected into it.

    # ---------------------------------------------------------
    # CANONICAL SHARED MEMORY
    #
    # MemoryHub is the single memory ownership boundary.
    # KnowledgeEngine is a compatibility shim over MemoryHub.
    # EventBus receives the same canonical MemoryHub instance.
    # ---------------------------------------------------------

    memory_hub = (
        MemoryHub()
    )

    knowledge_engine = (
        KnowledgeEngine(
            hub=memory_hub
        )
    )

    event_bus = (
        EventBus(
            memory_hub=memory_hub
        )
    )

    # ---------------------------------------------------------
    # CANONICAL EVENT TRANSACTION LOG
    #
    # The EventBus owns transaction-log persistence.
    # This subscriber provides the canonical successful-delivery
    # path required by that persistence contract.
    # ---------------------------------------------------------

    transaction_log_subscriber = (
        TransactionLogSubscriber()
    )

    event_bus.subscribe(
        "*",
        transaction_log_subscriber,
    )

    episodic_engine = (
        EpisodicEngine()
    )

    experience_subscriber = (
        ExperienceEventSubscriber(
            event_bus=event_bus,
            episodic_engine=episodic_engine,
            memory_hub=memory_hub,
        )
    )

    if not experience_subscriber.register():
        raise RuntimeError(
            "Failed to register ExperienceEventSubscriber"
        )


        # ---------------------------------------------------------
    # CANONICAL EXECUTION -> MEMORY FEEDBACK
    #
    # Terminal task outcomes are written into the same canonical
    # MemoryHub used by the live AgentLoop.
    # ---------------------------------------------------------
    execution_memory_subscriber = (
        ExecutionMemorySubscriber(
            event_bus=event_bus,
            memory_hub=memory_hub,
        )
    )

    if not execution_memory_subscriber.register():
        raise RuntimeError(
            "Failed to register ExecutionMemorySubscriber"
        )

# ---------------------------------------------------------
    # CANONICAL OBSERVABILITY
    # ---------------------------------------------------------

    metrics_registry = create_execution_metrics_registry()

    # ---------------------------------------------------------
    # CANONICAL RUNTIME
    # ---------------------------------------------------------

    runtime_kernel = (
        RuntimeKernel(
            event_bus=event_bus
        )
    )

    runtime_kernel.boot()

    # ---------------------------------------------------------
    # CORE SERVICES
    # ---------------------------------------------------------

    memory_indexer = (
        MemoryIndexer()
    )

    memory_query_engine = (
        MemoryQueryEngine(
            indexer=memory_indexer
        )
    )

    memory_orchestrator = (
        MemoryOrchestrator(
            query_engine=memory_query_engine,
            memory_hub=memory_hub)
    )

    runtime = (
        RuntimeBrain(
            query_engine=memory_query_engine
        )
    )

    session_memory = (
        SessionMemory()
    )

    reflection = (
        ReflectionEngine(
            session_memory=session_memory
        )
    )

    evolution = (
        EvolutionEngine()
    )

    r45h_evolution_governance = (
        EvolutionGovernance()
    )

    # ---------------------------------------------------------
    # CANONICAL SELF-UPGRADE GRAPH
    #
    # Construction only.
    # No proposal execution occurs during bootstrap.
    # The private acceptance evaluator fails closed until
    # a trusted provider is explicitly configured.
    # ---------------------------------------------------------

    self_improvement_verification_registry = (
SelfImprovementVerificationRegistry(
    TRUSTED_VERIFICATION_DEFINITIONS
)
    )

    improvement_proposal_store = (
        ImprovementProposalStore(
            verification_registry=(
                self_improvement_verification_registry
            )
        )
    )

    learning_improvement_coordinator = (
        LearningImprovementCoordinator(
            evolution_engine=evolution,
            memory_hub=memory_hub,
            improvement_proposal_store=improvement_proposal_store,
        )
    )

    learning_approval_service = LearningApprovalService(
        memory_hub=memory_hub,
        learning_improvement_coordinator=learning_improvement_coordinator,
    )

    post_promotion_outcome_service = PostPromotionOutcomeService(
        memory_hub=memory_hub,
    )

    private_acceptance_evaluator = (
        PrivateAcceptanceEvaluator()
    )

    self_modification_mutation_authority = (
        SelfModificationMutationAuthority()
    )

    self_improvement_verification_executor = (
        SelfImprovementVerificationExecutor(
            self_improvement_verification_registry
        )
    )

    self_modification_promotion_gate = (
        SelfModificationPromotionGate(
            self_modification_mutation_authority,
            private_acceptance_evaluator,
            self_improvement_verification_executor,
            r45h_evolution_governance,
        )
    )

    self_modification_controller = (
        SelfModificationController(
            verification_registry=(
                self_improvement_verification_registry
            )
        )
    )

    self_upgrade_orchestrator = (
        SelfUpgradeOrchestrator(
            self_modification_controller,
            self_modification_promotion_gate,
            self_improvement_verification_executor,
            post_promotion_outcome_service,
        )
    )

    validation_command_provider = (
        ValidationCommandProvider()
    )

    learning_upgrade_bridge = (
        LearningUpgradeBridge(
            improvement_proposal_store,
            self_upgrade_orchestrator,
            validation_command_provider,
        )
    )

    proposal_execution_service = ProposalExecutionService(
        proposal_store=improvement_proposal_store,
        learning_upgrade_bridge=learning_upgrade_bridge,
    )

    execution_runtime = (
        ExecutionRuntime()
    )

    checkpoint_manager = (
        CheckpointManager()
    )

    # ---------------------------------------------------------
    # MARK-021 GOVERNED EXECUTION SERVICES
    #
    # One shared ActionJournal and ConfirmationPolicy are owned
    # by the composition root and injected into the canonical
    # ToolExecutor and CompensationCoordinator.
    # ---------------------------------------------------------
    action_journal = (
        ActionJournal()
    )

    confirmation_policy = (
        ConfirmationPolicy()
    )


    execution_engine = (
        ExecutionEngine()
    )

    # ---------------------------------------------------------
    # CANONICAL PLANNING ENGINE
    #
    # One shared planner is owned by the composition root.
    # TaskEngine and CognitivePipeline receive this same instance.
    # ---------------------------------------------------------

    planning_engine = (
        PlanningEngine()
    )

    task_engine = (
        TaskEngine(
            checkpoint_manager=checkpoint_manager,
            planning_engine=planning_engine,
            event_bus=event_bus,
            metrics_registry=metrics_registry,
        )
    )

    repository = (
        RepositoryService()
    )

    # ---------------------------------------------------------

    # ---------------------------------------------------------
    # PROVIDER RUNTIME BINDING
    #
    # ProviderRuntimeRegistry is the canonical concrete-provider
    # binding boundary. ProviderDiscovery remains selection-only.
    # ---------------------------------------------------------

    # ---------------------------------------------------------
    # CAPABILITY REGISTRY
    #
    # Canonical catalog for cognitive capability resolution.
    # The registry does not execute tools.
    # Provider runtime shares this exact canonical instance.
    # ---------------------------------------------------------

    capability_registry = CapabilityRegistry()

    # ---------------------------------------------------------
    # PROVIDER RUNTIME BINDING
    #
    # ProviderRuntimeRegistry is the canonical concrete-provider
    # binding boundary. ProviderDiscovery remains selection-only.
    # ---------------------------------------------------------

    provider_runtime_registry = (
        build_default_provider_runtime_registry(
            capability_registry=capability_registry,
        )
    )

    capability_registry.register_capability(
        CapabilitySchema(
            capability_type="research",
            input_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string"}
                },
                "required": ["query"],
                "additionalProperties": False,
            },
            output_schema={
                "type": "object",
            },
        )
    )

    capability_registry.register_capability(
        CapabilitySchema(
            capability_type="analysis",
            input_schema={
                "type": "object",
                "properties": {
                    "content": {"type": "string"}
                },
                "required": ["content"],
                "additionalProperties": False,
            },
            output_schema={
                "type": "object",
            },
        )
    )

    capability_registry.register_capability(
        CapabilitySchema(
            capability_type="summary",
            input_schema={
                "type": "object",
                "properties": {
                    "content": {"type": "string"}
                },
                "required": ["content"],
                "additionalProperties": False,
            },
            output_schema={
                "type": "object",
            },
        )
    )
# ---------------------------------------------------------
    # CAPABILITY BINDINGS
    #
    # Bind canonical worker capabilities to the registry.
    # The registry stores declarative bindings only.
    # ---------------------------------------------------------

    capability_registry.register_tool(
    tool_id="research_worker",
    capability_type="research",
    provider_id="worker_manager",
    health_status="healthy",
    reliability=1.0,
    cost_coefficient=1.0,
    )

    capability_registry.register_tool(
    tool_id="analysis_worker",
    capability_type="analysis",
    provider_id="worker_manager",
    health_status="healthy",
    reliability=1.0,
    cost_coefficient=1.0,
    )

    capability_registry.register_tool(
    tool_id="summary_worker",
    capability_type="summary",
    provider_id="worker_manager",
    health_status="healthy",
    reliability=1.0,
    cost_coefficient=1.0,
    )

    # ---------------------------------------------------------
    # CANONICAL TOOL REGISTRY
    #
    # ToolRegistry is an application-wide execution gateway.
    # It must be created once at the composition root.
    # ---------------------------------------------------------

    tool_registry = ToolRegistry()

    def _governed_tool_creation_handler(spec: dict) -> dict:
        metadata = spec.get("metadata", {})

        return tool_registry.create_tool(
            metadata.get("tool_name", ""),
            metadata.get("description", ""),
        )

    execution_engine.set_tool_creation_handler(
        _governed_tool_creation_handler
    )


    # Canonical external-knowledge ingestion gateway.
    knowledge_ingestor = KnowledgeIngestor(
        memory_hub=memory_hub,
        learning_improvement_coordinator=learning_improvement_coordinator,
    )
    # ---------------------------------------------------------
    # CANONICAL WORKER MANAGER
    #
    # WorkerManager is the application-wide worker execution
    # gateway. The composition root owns the canonical instance.
    # ---------------------------------------------------------

    worker_manager = WorkerManager(
        runtime_kernel
    )

    worker_manager.register(
        "research_worker",
        research_worker,
    )

    worker_manager.register(
        "summary_worker",
        summary_worker,
    )

    worker_manager.register(
        "analysis_worker",
        analysis_worker,
    )

    # ---------------------------------------------------------
    # COGNITIVE PIPELINE
    #
    # IMPORTANT:
    # The pipeline receives canonical shared dependencies.
    # It must not create another ToolRegistry.
    # ---------------------------------------------------------

    cognitive = (
        CognitivePipeline(
            kernel=runtime_kernel,
            worker_manager=worker_manager,
            capability_registry=capability_registry,
            memory_orchestrator=memory_orchestrator,
            planning_engine=planning_engine,
        )
    )

    # ---------------------------------------------------------

    # ---------------------------------------------------------
    # CANONICAL PERMISSION AUTHORITY
    #
    # PermissionManager is a shared authorization service.
    # The composition root owns the canonical instance.
    # ---------------------------------------------------------

    permission_manager = (
        PermissionManager()
    )

    permission_manager.register_permissions(
        AgentPermissions(
        agent_name="agent_loop",
        allow_tool_execute=True,
        allow_network=True,
        allow_file_read=True,
        allow_file_write=True,
        allow_aifiles_cli=True,
        allow_runtime_control=True,
    )
    )

    # ---------------------------------------------------------
    # CANONICAL TOOL EXECUTOR
    #
    # ToolExecutor is the governed tool execution boundary.
    # The composition root owns one shared instance used by
    # AgentLoop and RuntimeDispatcher.
    # ---------------------------------------------------------

    tool_executor = (
        ToolExecutor(
            tool_registry,
            permission_manager=permission_manager,
            action_journal=action_journal,
            confirmation_policy=confirmation_policy,
        )
    )

    # ---------------------------------------------------------
    # MARK-021 COMPENSATION COORDINATION
    #
    # CompensationCoordinator never executes tools directly.
    # It delegates through the canonical governed ToolExecutor.
    # ---------------------------------------------------------
    compensation_coordinator = (
        CompensationCoordinator(
            tool_executor,
            action_journal=action_journal,
        )
    )

    post_compensation_verifier = (
        PostCompensationVerifier()
    )

    # ---------------------------------------------------------
    # CANONICAL AGENT LOOP
    #
    # AgentLoop receives all shared kernel dependencies.
    # It must not construct duplicate memory, execution,
    # reflection, checkpoint, or event services.
    # ---------------------------------------------------------

    agent_loop = AgentLoop(
        knowledge_engine=knowledge_engine,
        memory_hub=memory_hub,
        checkpoint_manager=checkpoint_manager,
        event_bus=event_bus,
        cognitive_pipeline=cognitive,
        reflection_engine=reflection,
        permission_manager=permission_manager,
        execution_runtime=execution_runtime,
    )

    # Bind the composition-root ToolExecutor to the canonical AgentLoop.
    # This preserves one shared executor instance.
    agent_loop.tool_executor = tool_executor

    # ---------------------------------------------------------
    # MARK-021-A RUNTIME SELF-KNOWLEDGE
    #
    # Read-only observation of the canonical capability registry,
    # tool registry, and permission authority.
    # ---------------------------------------------------------

    capability_profile = RuntimeCapabilityProfile(
        capability_registry=capability_registry,
        tool_registry=tool_registry,
        permission_manager=permission_manager,
        runtime_context=runtime,
    )

    # One shared profile instance.
    runtime.capability_profile = capability_profile
    agent_loop.capability_profile = capability_profile


    # SESSION
    # ---------------------------------------------------------

    session = (
        SessionManager(
            brain=runtime,
            session_memory=session_memory,
        )
    )

    # ---------------------------------------------------------
    # CANONICAL API DISPATCH GRAPH
    #
    # These components are application-facing adapters over
    # the already-created canonical runtime services.
    # They must not construct duplicate runtime components.
    # ---------------------------------------------------------

    decision_engine = DecisionEngine()

    runtime_dispatcher = RuntimeDispatcher(
        task_engine=task_engine,
        agent_loop=agent_loop,
        tool_registry=tool_registry,
        tool_executor=agent_loop.tool_executor,
        knowledge_ingestor=knowledge_ingestor,
        system_runner=system_tool_run,
        execution_engine=execution_engine,
        knowledge_engine=knowledge_engine,
        memory_hub=memory_hub,
        execution_runtime=execution_runtime,
        improvement_proposal_store=improvement_proposal_store,
        learning_upgrade_bridge=learning_upgrade_bridge,
        proposal_execution_service=proposal_execution_service,
        learning_approval_service=learning_approval_service,
        post_promotion_outcome_service=post_promotion_outcome_service,
    )

    kernel_interface = KernelInterface(
        decision_engine=decision_engine,
        dispatcher=runtime_dispatcher.dispatch,
    )

    kernel_interface.set_scheduled_dispatcher(
        runtime_dispatcher.dispatch_task,
    )

    # ---------------------------------------------------------
    # CANONICAL SCHEDULER
    #
    # The scheduler owns persistent scheduling semantics only.
    # It does not create execution infrastructure or a worker loop.
    # ---------------------------------------------------------

    scheduler_store = CanonicalSchedulerStore()

    scheduler = CanonicalScheduler(
        store=scheduler_store,
        checkpoint_manager=checkpoint_manager,
        execution_gateway=kernel_interface.execute_scheduled_task,
    )

    runtime_kernel.configure_scheduler_polling(
        scheduler.execute_due,
    )

    # ---------------------------------------------------------
    # REGISTER CANONICAL SERVICES
    # ---------------------------------------------------------
    container.register("metrics_registry", metrics_registry)


    container.register(
        "runtime_kernel",
        runtime_kernel,
    )

    container.register(
        "memory_hub",
        memory_hub,
    )

    container.register(
        "memory_indexer",
        memory_indexer,
    )

    container.register(
        "memory_query_engine",
        memory_query_engine,
    )

    container.register(
        "memory_orchestrator",
        memory_orchestrator,
    )

    container.register(
        "knowledge_engine",
        knowledge_engine,
    )

    container.register(
        "worker_manager",
        worker_manager,
    )

    container.register(
        "agent_loop",
        agent_loop,
    )

    container.register(
        "permission_manager",
        permission_manager,
    )

    container.register(
        "action_journal",
        action_journal,
    )

    container.register(
        "confirmation_policy",
        confirmation_policy,
    )

    container.register(
        "tool_executor",
        tool_executor,
    )

    container.register(
        "compensation_coordinator",
        compensation_coordinator,
    )

    container.register(
        "post_compensation_verifier",
        post_compensation_verifier,
    )

    container.register(
        "event_bus",
        event_bus,
    )
    container.register(
        "execution_memory_subscriber",
        execution_memory_subscriber,
    )

    container.register(
        "runtime_brain",
        runtime,
    )

    container.register(
        "reflection_engine",
        reflection,
    )

    container.register(
        "evolution_engine",
        evolution,
    )

    container.register(
        "self_improvement_verification_registry",
        self_improvement_verification_registry,
    )

    container.register(
        "improvement_proposal_store",
        improvement_proposal_store,
    )

    container.register(
        "learning_improvement_coordinator",
        learning_improvement_coordinator,
    )
    container.register(
        "learning_approval_service",
        learning_approval_service,
    )

    container.register(
        "post_promotion_outcome_service",
        post_promotion_outcome_service,
    )

    container.register(
        "private_acceptance_evaluator",
        private_acceptance_evaluator,
    )

    container.register(
        "self_modification_mutation_authority",
        self_modification_mutation_authority,
    )

    container.register(
        "self_modification_promotion_gate",
        self_modification_promotion_gate,
    )

    container.register(
        "self_modification_controller",
        self_modification_controller,
    )

    container.register(
        "self_upgrade_orchestrator",
        self_upgrade_orchestrator,
    )

    container.register(
        "learning_upgrade_bridge",
        learning_upgrade_bridge,
    )

    container.register(
        "proposal_execution_service",
        proposal_execution_service,
    )

    container.register(
        "execution_engine",
        execution_engine,
    )


    container.register(
        "execution_runtime",
        execution_runtime,
    )

    container.register(
        "checkpoint_manager",
        checkpoint_manager,
    )

    container.register(
        "planning_engine",
        planning_engine,
    )

    container.register(
        "task_engine",
        task_engine,
    )
    container.register(
        "repository_service",
        repository,
    )

    container.register(
        "capability_registry",
        capability_registry,
    )

    container.register(
        "runtime_capability_profile",
        capability_profile,
    )

    container.register(
        "provider_runtime_registry",
        provider_runtime_registry,
    )

    container.register(
        "tool_registry",
        tool_registry,
    )

    container.register(
        "knowledge_ingestor",
        knowledge_ingestor,
    )

    container.register(
        "cognitive_pipeline",
        cognitive,
    )
    container.register(
        "decision_engine",
        decision_engine,
    )

    container.register(
        "runtime_dispatcher",
        runtime_dispatcher,
    )

    container.register(
        "kernel_interface",
        kernel_interface,
    )

    container.register(
        "scheduler_store",
        scheduler_store,
    )

    container.register(
        "scheduler",
        scheduler,
    )

    container.register(
        "session_manager",
        session,
    )

    container.register(
        "episodic_engine",
        episodic_engine,
    )

    container.register(
        "experience_subscriber",
        experience_subscriber,
    )

    try:
        from core.blackboard.workspace import get_shared_workspace

        container.register(
            "shared_workspace",
            get_shared_workspace(),
        )
    except Exception:
        pass

    return container
