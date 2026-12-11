"""
Nexora AI OS Ã¢â‚¬â€ DecisionEngine (L1)

Purpose:
Routes user requests to correct execution layer.

Routing order:
1. Simple chat
2. Personal memory updates
3. System commands
4. Diagnostics
5. Tool creation/use
6. Learning mode
7. Memory recall
8. Complex thinking
9. Default chat

Fixes:
Ã¢Å“â€¦ typo tolerant learning detection
Ã¢Å“â€¦ multi-url detection
Ã¢Å“â€¦ prevents massive link dumps from entering TaskEngine
Ã¢Å“â€¦ keeps tool creation routing stable
"""

import re
import logging
from dataclasses import dataclass, field
from typing import Any, Dict


# -----------------------------------
# Canonical decision outcomes
# -----------------------------------
OUTCOME_PROCEED = "Proceed"
OUTCOME_CLARIFY = "Clarify"
OUTCOME_CONFIRM = "Confirm"
OUTCOME_REFUSE = "Refuse"
OUTCOME_SPLIT = "Split"
OUTCOME_ELEVATE = "Elevate"
OUTCOME_REMIND = "Remind"
OUTCOME_BACKGROUND = "Background"
OUTCOME_AUTONOMOUS_WORKFLOW = "Autonomous Workflow"

CANONICAL_OUTCOMES = frozenset({
    OUTCOME_PROCEED,
    OUTCOME_CLARIFY,
    OUTCOME_CONFIRM,
    OUTCOME_REFUSE,
    OUTCOME_SPLIT,
    OUTCOME_ELEVATE,
    OUTCOME_REMIND,
    OUTCOME_BACKGROUND,
    OUTCOME_AUTONOMOUS_WORKFLOW,
})


@dataclass(frozen=True)
class DecisionPayload:
    """Canonical result returned by DecisionEngine request evaluation."""

    outcome: str
    target: str
    intent: str
    confidence: float
    user_goal: str
    constraints: Dict[str, Any] = field(default_factory=dict)
    trace: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if self.outcome not in CANONICAL_OUTCOMES:
            raise ValueError(
                f"Invalid decision outcome: {self.outcome}"
            )

logger = logging.getLogger(__name__)


# -----------------------------------
# Greeting patterns
# -----------------------------------
_GREETINGS = {
    "hi", "hello", "hey", "howdy", "yo",
    "sup", "greetings",
    "good morning",
    "good afternoon",
    "good evening",
    "good night",
    "thanks",
    "thank you",
    "bye",
    "goodbye",
    "see you",
    "ok",
    "okay",
    "yes",
    "no",
    "sure",
    "alright",
    "cool",
    "great",
    "nice"
}


# -----------------------------------
# Math detection
# -----------------------------------
_MATH_RE = re.compile(
    r'^[\d\s\.\+\-\*\/\(\)]+$'
)


# -----------------------------------
# Weather detection
# -----------------------------------
_WEATHER_SIMPLE_RE = re.compile(
    r'^(weather\s+\w+|\w+\s+weather|weather\s+in\s+\w+)$',
    re.IGNORECASE
)


class DecisionEngine:

    _OUTCOME_ROUTING = {
        OUTCOME_PROCEED: "task_engine",
        OUTCOME_CLARIFY: "conversation",
        OUTCOME_CONFIRM: "conversation",
        OUTCOME_REFUSE: "conversation",
        OUTCOME_SPLIT: "task_engine",
        OUTCOME_ELEVATE: "goal_manager",
        OUTCOME_REMIND: "scheduler",
        OUTCOME_BACKGROUND: "scheduler",
        OUTCOME_AUTONOMOUS_WORKFLOW: "events",
    }

    # Request-level routing overrides for legacy intent classes that
    # already have a canonical runtime target.
    #
    # This is deliberately bounded. Callers cannot provide arbitrary
    # runtime target names; only these known intent classes may override
    # the generic outcome routing.
    _REQUEST_INTENT_ROUTING = {
        "chat": "conversation",
        "test": "conversation",
        "think": "task_engine",
        "research": "task_engine",
        "memory": "memory",
        "learning": "learning",
        "tool": "tool",
        "system": "system",
    "governance": "governance",
    }

    def get_request_routing(
        self,
        intent: str,
        outcome: str,
    ) -> str:
        """
        Return the canonical runtime target for one evaluated request.

        Intent-specific routing is used only for bounded runtime targets
        that are already supported by the canonical dispatcher. All other
        intents fall back to the established outcome routing contract.
        """

        if intent in self._REQUEST_INTENT_ROUTING:
            return self._REQUEST_INTENT_ROUTING[intent]

        return self.get_outcome_routing(outcome)

    def get_outcome_routing(self, outcome: str) -> str:
        """Return the canonical downstream target for an outcome."""

        if outcome not in CANONICAL_OUTCOMES:
            raise ValueError(
                f"Invalid decision outcome: {outcome}"
            )

        return self._OUTCOME_ROUTING[outcome]

    def _classify_main_routing_rules(
        self,
        user_input: str,
    ):
        """Preserve legacy main.py hard-routing behavior."""

        lower_user = user_input.lower()
        # --------------------------------------------------------
        # Explicit filesystem READ operations
        #
        # Reads are executable capability requests and must
        # never fall through to ordinary conversation routing.
        # --------------------------------------------------------
        if re.match(
            r"^(read|cat)\s+(?:file\s+)?[^\r\n]+$",
            lower_user,
        ):
            return "tool"


        # Conversational-only memory constraints override global memory routing
        conversational_memory_constraints = (
            "in our conversation",
            "in this conversation",
            "keep it in our conversation",
            "keep this in our conversation",
            "do not save a permanent note",
            "do not save a note",
            "don't save a note",
            "do not create a task",
            "don't create a task",
            "only for this session",
            "only in this chat",
            "just keep it in our conversation",
            "just in this conversation",
        )
        if any(c in lower_user for c in conversational_memory_constraints):
            return "chat"

        # Canonical memory operations.
        memory_write_patterns = (
            "remember that ",
            "remember this",
            "remember my ",
            "please remember ",
            "save that ",
            "save this",
            "store that ",
            "store this",
            "keep in mind that ",
        )

        memory_recall_patterns = (
            "what do you remember",
            "do you remember",
            "what have you remembered",
            "what you remember",
            "what have you stored",
        )

        if any(
            pattern in lower_user
            for pattern in memory_write_patterns
        ):
            return "memory"

        if any(
            pattern in lower_user
            for pattern in memory_recall_patterns
        ):
            return "memory"

        # Explicit learning intent takes precedence over the
        # generic URL -> chat compatibility rule.
        learning_patterns = [
            "learn from",
            "learning from",
            "learn about",
            "learn this",
            "learn the following",
            "learn these",
            "teach yourself",
            "teach yourself from",
            "study this",
            "study these",
            "study the following",
            "study these links",
            "analyze this",
            "analyze these",
            "analyze the following",
            "analyze these links",
            "research these links",
            "learn these links",
            "learan from",
            "lern from",
            "learn frm",
        ]

        if any(
            pattern in lower_user
            for pattern in learning_patterns
        ):
            return "learning"

        # Learning links
        if re.search(r'https?://', user_input):
            learning_domains = [
                "github.com",
                "youtube.com",
                "youtu.be",
                "arxiv.org",
                "docs.",
                "readthedocs",
                "documentation",
            ]

            if any(
                domain in lower_user
                for domain in learning_domains
            ):
                return "learning"

            return "chat"

        # ------------------------------------------------------------
        # Explicit filesystem actions
        #
        # These are capability requests, not conversational intent.
        # Route them into the canonical ToolExecutor path.
        # ------------------------------------------------------------
        explicit_file_actions = (
            "create file",
            "create a file",
            "write file",
            "write a file",
            "read file",
            "read a file",
            "delete file",
            "delete a file",
            "copy file",
            "copy a file",
            "move file",
            "move a file",
        )

        if any(
            phrase in lower_user
            for phrase in explicit_file_actions
        ):
            return "tool"

        # Explicit file organization requests (AIFiles capability)
        organization_action = re.search(
            r"\b(organize|organise|organizing|organising|organization|organisation|sort|sorting|classify|classifying|categorize|categorizing|categorise|categorising|file away)\b",
            lower_user,
        )
        file_reference = re.search(
            r"\b(file|folder|directory|image|photo|document|download|aifiles)\b|[A-Za-z]:\\[^\r\n]+|/(?:[^\s\r\n]+/)+",
            lower_user,
        )
        if organization_action and file_reference:
            return "tool"

        explicit_file_read = re.match(
            r"^(read|cat)\\s+.+\\.(txt|md|json|csv|log|py|yaml|yml|xml|ini|cfg|conf)$",
            lower_user,
        )

        if explicit_file_read:
            return "tool"

        # Desktop commands -> ALWAYS chat
        if any(
            value in lower_user
            for value in [
                "open downloads",
                "open downloads folder",
                "open desktop",
                "open desktop folder",
                "open vscode",
                "open code",
                "create file",
                "create test.py",
                "create python file",
                "open terminal",
                "open cmd",
            ]
        ):
            return "chat"

        # Research/search requests are executable workflows.
        # The bounded "research" intent maps to task_engine.
        if lower_user.startswith((
            "search",
            "find",
            "research",
            "compare",
            "latest",
        )):
            return "research"

        # Explicit planning requests use the existing
        # think -> task_engine contract.
        planning_patterns = (
            "plan this",
            "plan how",
            "make a plan",
            "create a plan",
            "build a plan",
            "plan for",
            "break this down",
            "break this into steps",
            "figure out how to",
            "design an approach",
            "work out a solution",
        )

        if any(
            pattern in lower_user
            for pattern in planning_patterns
        ):
            return "think"

        # Canonical complex-thinking requests.
        #
        # This promotes the existing legacy "think" contract into
        # the canonical routing layer without broadening ordinary
        # conversational questions into TaskEngine.
        thinking_patterns = (
            "implement",
            "develop",
            "how to",
            "what can be done",
            "using what you learned",
            "how can i design",
            "how can i build",
            "how can i implement",
            "how should i design",
            "how should i build",
            "how should i implement",
        )

        if any(
            pattern in lower_user
            for pattern in thinking_patterns
        ):
            return "think"

        # Tool creation / explicit tool usage
        if (
            "create tool" in lower_user
            or "use tool" in lower_user
        ):
            return "tool"

        # Canonical proposal-governance requests.
        # These requests are limited to proposal review lifecycle
        # operations; they never execute an approved proposal.
        _governance_query = user_input.strip().lower()
        _governance_markers = (
            "approve proposal",
            "approve improvement proposal",
            "reject proposal",
            "reject improvement proposal",
            "review proposal",
            "review improvement proposal",
            "show proposal",
            "proposal status",
            "pending proposals",
            "list pending proposals",
            "pending learning",
            "list pending learning",
            "pending candidates",
            "list pending candidates",
            "approve learning",
            "approve candidate",
            "reject learning",
            "reject candidate",
        )

        # Explicit governed execution of an already-approved proposal.
        # Keep this bounded to proposal execution so ordinary "execute"
        # requests do not become governance requests.
        if re.match(
            r"^(?:please\s+)?execute\s+(?:proposal|improvement proposal)\s+[A-Za-z0-9_.:-]+$",
            _governance_query,
            re.IGNORECASE,
        ):
            return "governance"
        if any(
            marker in _governance_query
            for marker in _governance_markers
        ):
            return "governance"

        # Browser-style commands -> ALWAYS chat
        if re.search(
            r'^(open|click|visit|go to|extract)\b',
            lower_user,
        ):
            return "chat"

        # Windows file paths -> ALWAYS chat
        if re.search(
            r'[A-Za-z]:\\[^\s"\']+\.\w+',
            user_input,
        ):
            return "chat"

        return None


    def _classify_outcome(
        self,
        user_input: str,
        intent: str,
        context=None,
    ) -> str:
        """Select exactly one canonical outcome using deterministic rules."""

        normalized = user_input.strip().lower()
        context = context or {}

        # Explicit refusal signal supplied by an upstream policy layer.
        if context.get("refuse") is True:
            return OUTCOME_REFUSE

        # Explicit confirmation requirement supplied by an upstream layer.
        if context.get("requires_confirmation") is True:
            return OUTCOME_CONFIRM

        # Explicit clarification requirement supplied by an upstream layer.
        if context.get("requires_clarification") is True:
            return OUTCOME_CLARIFY

        # Explicit workflow elevation supplied by an upstream layer.
        if context.get("elevate") is True:
            return OUTCOME_ELEVATE

        # Explicit split requirement supplied by an upstream layer.
        if context.get("split") is True:
            return OUTCOME_SPLIT

        # Reminder requests.
        reminder_patterns = (
            "remind me",
            "set a reminder",
            "reminder for",
        )

        if any(
            pattern in normalized
            for pattern in reminder_patterns
        ):
            return OUTCOME_REMIND

        # Background execution requests.
        background_patterns = (
            "run in background",
            "in the background",
            "background task",
        )

        if any(
            pattern in normalized
            for pattern in background_patterns
        ):
            return OUTCOME_BACKGROUND

        # Autonomous / continuous workflow requests.
        autonomous_patterns = (
            "autonomously",
            "autonomous workflow",
            "keep monitoring",
            "monitor continuously",
        )

        if any(
            pattern in normalized
            for pattern in autonomous_patterns
        ):
            return OUTCOME_AUTONOMOUS_WORKFLOW

        # Ambiguous empty requests require clarification.
        if not normalized:
            return OUTCOME_CLARIFY

        # Preserve existing Nexora behavior as the deterministic fallback.
        return OUTCOME_PROCEED

    def evaluate_request(
        self,
        user_input: str,
        context=None,
    ) -> DecisionPayload:
        """Evaluate a request and return the canonical decision contract."""

        intent = self._classify_main_routing_rules(
            user_input
        )

        if intent is None:
            intent = self.classify_intent(
                user_input
            )

        outcome = self._classify_outcome(
            user_input,
            intent,
            context,
        )

        target = self.get_request_routing(
            intent=intent,
            outcome=outcome,
        )

        return DecisionPayload(
            outcome=outcome,
            target=target,
            intent=intent,
            confidence=1.0,
            user_goal=user_input,
            constraints={},
            trace={
                "source": "legacy_intent_classifier",
                "context_provided": context is not None,
            },
        )

    # =====================================
    # SIMPLE INPUT CHECK
    # =====================================
    def _is_simple(self, text: str) -> bool:
        t = text.strip().lower()

        if len(t) < 3:
            return True

        if t in _GREETINGS:
            return True

        first_word = t.split()[0] if t.split() else ""

        if first_word in {
            "hi",
            "hello",
            "hey",
            "thanks",
            "bye",
            "ok",
            "okay"
        }:
            return True

        if _MATH_RE.match(t):
            return True

        if _WEATHER_SIMPLE_RE.match(t):
            return True

        if not any(
            c.isalpha() or c.isdigit()
            for c in t
        ):
            return True

        return False

    # =====================================
    # CLASSIFY INTENT
    # =====================================
    def classify_intent(self, text: str) -> str:
        t = text.lower().strip()

        # -----------------------------------
        # SIMPLE CHAT
        # -----------------------------------
        if self._is_simple(t):
            return "chat"

        # -----------------------------------
        # -----------------------------------
        # CONVERSATIONAL-ONLY MEMORY CONSTRAINTS
        # (Explicit user constraints overriding global memory writes)
        # -----------------------------------
        conversational_memory_constraints = (
            "in our conversation",
            "in this conversation",
            "keep it in our conversation",
            "keep this in our conversation",
            "do not save a permanent note",
            "do not save a note",
            "don't save a note",
            "do not create a task",
            "don't create a task",
            "only for this session",
            "only in this chat",
            "just keep it in our conversation",
            "just in this conversation",
        )
        if any(c in t for c in conversational_memory_constraints):
            return "chat"

        # -----------------------------------
        # EXPLICIT MEMORY COMMANDS
        # -----------------------------------
        memory_write_patterns = (
            "remember that ",
            "remember this",
            "remember my ",
            "please remember ",
            "save that ",
            "save this",
            "store that ",
            "store this",
            "keep in mind that ",
        )

        memory_recall_patterns = (
            "what do you remember",
            "do you remember",
            "what have you remembered",
        )

        if any(
            pattern in t
            for pattern in memory_write_patterns
        ):
            return "memory"

        if any(
            pattern in t
            for pattern in memory_recall_patterns
        ):
            return "memory"


        # PERSONAL MEMORY
        # -----------------------------------
        memory_patterns = [
            r"^my name is",
            r"^my goal is",
            r"^i like",
            r"^i prefer",
            r"^i work as",
            r"^i am"
        ]

        for pattern in memory_patterns:
            if re.search(pattern, t):
                return "chat"

        # -----------------------------------
        # SYSTEM COMMANDS
        # -----------------------------------
        if t.startswith(("ps ", "cmd ", "open ")):
            return "system"

        # -----------------------------------
        # TESTING
        # -----------------------------------
        if any(k in t for k in [
            "run tests",
            "run regression",
            "diagnostic",
            "check system",
            "test system"
        ]):
            return "test"

        # -----------------------------------
        # TOOL CREATION
        # -----------------------------------
        tool_creation_patterns = [
            "create tool",
            "build tool",
            "generate tool",
            "make tool",
            "create a tool",
            "build a tool",
            "generate a tool",
            "make a tool"
        ]

        if any(
            pattern in t
            for pattern in tool_creation_patterns
        ):
            return "tool"

        # Explicit tool usage
        if "use tool" in t:
            return "tool"

        # -----------------------------------
        # LEARNING MODE (FIXED)
        # -----------------------------------
        learning_patterns = [
            "learn from",
            "learning from",
            "learn about",
            "study these links",
            "analyze these links",
            "research these links",
            "learn these links",
            "learan from",   # typo support
            "lern from",
            "learn frm"
        ]

        if any(
            pattern in t
            for pattern in learning_patterns
        ):
            return "learning"

        # Detect bulk URL dumps automatically
        urls = re.findall(
            r'https?://[^\s,\)\]]+',
            t
        )

        if len(urls) >= 2:
            return "learning"

        # -----------------------------------
        # MEMORY RECALL
        # -----------------------------------
        if "what you learned" in t:
            return "memory"

        # -----------------------------------
        # THINK MODE
        # -----------------------------------
        if any(k in t for k in [
            "build",
            "create",
            "implement",
            "develop",
            "how to",
            "what can be done",
            "using what you learned"
        ]):
            return "think"

        # -----------------------------------
        # DEFAULT
        # -----------------------------------
        return "chat"

    # =====================================
    # BACKWARD COMPATIBILITY
    # =====================================
    def decide(
        self,
        user_input,
        agent_loop,
        task_engine,
        tool_registry,
        upgrader=None
    ):
        return self.classify_intent(user_input)
