"""
Nexora Self Evolution System
============================
Safe autonomous improvement layer for Nexora AI OS.
"""

from core.self_evolution.sandbox_manager import SandboxManager
from core.self_evolution.patch_engine import PatchEngine
from core.self_evolution.validation_runner import ValidationRunner
from core.self_evolution.benchmark_engine import BenchmarkEngine
from core.self_evolution.security_validator import SecurityValidator
from core.self_evolution.git_checkpoint import GitCheckpoint
from core.self_evolution.approval_workflow import ApprovalWorkflow

__all__ = [
    "SandboxManager",
    "PatchEngine",
    "ValidationRunner",
    "BenchmarkEngine",
    "SecurityValidator",
    "GitCheckpoint",
    "ApprovalWorkflow",
]