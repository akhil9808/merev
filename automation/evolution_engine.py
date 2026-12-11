"""
Autonomous Evolution Engine for Nexora AI OS
Enables self-improvement through automatic monitoring, analysis, proposal generation, 
and user-approved code updates with full safety mechanisms.

CORE PRINCIPLES:
1. NEVER auto-apply changes without explicit user approval
2. ALWAYS test in sandbox before proposing changes
3. ALWAYS create version snapshots for rollback capability
4. ALWAYS enforce daily change limit (max 3 changes/day)
5. ALWAYS log all evolution activities for transparency
6. NEVER modify protected files without explicit permission
"""

import threading
import time
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Any, Tuple
from pathlib import Path
import json
from dataclasses import dataclass, asdict

from utils.logger import logger

from automation.evolution_governance import (
    EvolutionGovernance,
    ValidationReceipt,
)
from automation.promotion_controller import (
    GovernedPromotionController,
    PromotionDenied,
)


@dataclass
class Proposal:
    """Represents an improvement proposal"""
    id: str
    title: str
    description: str
    code_change: str
    target_file: str
    weak_area: str
    improvement_score: float  # Expected % improvement
    confidence: float  # 0-100, based on analysis
    test_results: Dict[str, Any]
    auto_generated: bool
    timestamp: str
    status: str  # pending, approved, applied, rejected, rolled_back
    
    def to_dict(self) -> Dict:
        """Convert to dictionary for JSON serialization"""
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict) -> "Proposal":
        """Create from dictionary"""
        return cls(**data)


class EvolutionEngine:
    """
    Background evolution engine for autonomous self-improvement
    
    Features:
    - Monitors interaction count and triggers improvement analysis
    - Generates improvement proposals automatically
    - Validates proposals in sandbox
    - Requires explicit user approval before applying changes
    - Maintains version history for rollback
    - Enforces safety limits (daily change cap, protected files)
    """
    
    def __init__(self):
        """Initialize evolution engine"""
        self.enabled = False
        self.background_thread = None
        self.should_stop = threading.Event()
        
        # Interaction tracking
        self.interaction_count = 0
        self.last_check_count = 0
        self.trigger_interval = 50  # Check every N interactions
        
        # Proposal management
        self.pending_proposals: Dict[str, Proposal] = {}
        self.proposal_history: List[Proposal] = []
        self.next_proposal_id = 1
        
        # Change tracking
        self.daily_changes: List[str] = []  # List of change timestamps
        self.max_daily_changes = 3
        
        # Version control reference (will be set by orchestrator)
        self.version_control = None
        self.performance_analyzer = None
        self.proposal_generator = None
        self.sandbox_tester = None
        self.self_modifier = None

        # IMP-017 governed evolution authority.
        self.governance = EvolutionGovernance()
        self.promotion_controller = None

        
        # Protected files (never modify without explicit permission)
        self.protected_files = {
            "main.py",
            "core/orchestrator.py",
            "automation/evolution_engine.py",
            "core/config.py",
            "requirements.txt",
            "setup.py",
            ".gitignore",
            ".env",
        }
        
        # Notification callback (set by orchestrator)
        self.notify_user = None
        
        logger.info("🤖 Evolution Engine initialized (autonomous mode disabled)")
    
    def set_dependencies(self, 
                        version_control=None,
                        performance_analyzer=None,
                        proposal_generator=None,
                        sandbox_tester=None,
                        self_modifier=None,
                        notify_callback=None) -> None:
        """
        Set required dependencies
        
        Args:
            version_control: Version control system for snapshots
            performance_analyzer: Analyzer for performance metrics
            proposal_generator: Generator for improvement proposals
            sandbox_tester: Sandbox for testing proposals
            self_modifier: Module for applying changes
            notify_callback: Callback for user notifications
        """
        self.version_control = version_control
        self.performance_analyzer = performance_analyzer
        self.proposal_generator = proposal_generator
        self.sandbox_tester = sandbox_tester
        self.self_modifier = self_modifier

        if self.self_modifier is not None:
            self.promotion_controller = GovernedPromotionController(
                governance=self.governance,
                self_modifier=self.self_modifier,
            )

        self.notify_user = notify_callback
        logger.debug("🔗 Evolution Engine dependencies configured")
    
    def start_autonomous_loop(self) -> bool:
        """
        Start background autonomous improvement loop
        
        Returns:
            True if started successfully, False otherwise
        """
        if self.enabled:
            logger.warning("⚠ Evolution engine already running")
            return False
        
        if not self._check_dependencies():
            logger.error("❌ Cannot start evolution: missing dependencies")
            return False
        
        self.enabled = True
        self.should_stop.clear()
        self.background_thread = threading.Thread(
            target=self._autonomous_loop,
            daemon=True,
            name="EvolutionEngine"
        )
        self.background_thread.start()
        logger.success("🚀 Autonomous evolution mode ACTIVATED")
        return True
    
    def stop_autonomous_loop(self) -> bool:
        """
        Stop background autonomous loop gracefully
        
        Returns:
            True if stopped successfully, False otherwise
        """
        if not self.enabled:
            logger.warning("⚠ Evolution engine not running")
            return False
        
        self.enabled = False
        self.should_stop.set()
        
        if self.background_thread:
            self.background_thread.join(timeout=5)
        
        logger.info("⏸️ Autonomous evolution mode PAUSED")
        return True
    
    def increment_interaction_count(self) -> None:
        """Increment interaction counter (called by orchestrator after each interaction)"""
        self.interaction_count += 1
    
    def should_check(self) -> bool:
        """Check if we should check for improvement trigger"""
        return (self.enabled and 
                self.interaction_count - self.last_check_count >= self.trigger_interval)
    
    def check_improvement_trigger(self) -> None:
        """
        Check if improvement trigger threshold has been reached
        Called from orchestrator during main loop
        """
        if not self.enabled:
            return
        
        if self.interaction_count - self.last_check_count < self.trigger_interval:
            return
        
        self.last_check_count = self.interaction_count
        
        # Queue analysis asynchronously to not block main loop
        if self.background_thread and self.background_thread.is_alive():
            # Background thread will pick this up
            logger.debug(f"📊 Queuing automatic analysis at {self.interaction_count} interactions")
    
    def _autonomous_loop(self) -> None:
        """
        Main background loop for autonomous evolution
        Runs in separate thread, monitoring for improvement opportunities
        """
        logger.debug("🔄 Evolution engine background loop started")
        
        while not self.should_stop.is_set():
            try:
                # Check if we should analyze performance
                if self.should_check():
                    self._run_analysis_cycle()
                
                # Prune old daily change records
                self._prune_old_changes()
                
                # Sleep briefly to avoid busy-waiting
                time.sleep(1)
                
            except Exception as e:
                logger.error(f"❌ Evolution loop error: {str(e)[:100]}")
                time.sleep(5)  # Back off on error
    
    def _run_analysis_cycle(self) -> None:
        """Run full analysis → proposal → test cycle"""
        try:
            logger.debug("🔄 Starting autonomous analysis cycle...")
            
            # Step 1: Analyze performance
            weak_areas = self._analyze_performance()
            
            if not weak_areas:
                logger.debug("✓ No weak areas detected, continuing monitoring")
                return
            
            logger.info(f"📊 Found {len(weak_areas)} weak areas to improve")
            
            # Step 2: Generate proposals for weak areas
            proposals = self._generate_proposals(weak_areas)
            
            if not proposals:
                logger.debug("No viable proposals generated")
                return
            
            # Step 3: Test proposals in sandbox
            tested_proposals = self._validate_proposals(proposals)
            
            if not tested_proposals:
                logger.debug("No proposals passed sandbox validation")
                return
            
            # Step 4: Present to user (NO AUTO-APPLICATION)
            self._present_proposals_to_user(tested_proposals)
            
        except Exception as e:
            logger.error(f"❌ Analysis cycle failed: {str(e)[:150]}")
    
    def _analyze_performance(self) -> List[Dict[str, Any]]:
        """
        Analyze performance to find weak areas
        
        Returns:
            List of weak areas with <70% success rate
        """
        if not self.performance_analyzer:
            return []
        
        try:
            # Get performance metrics
            metrics = self.performance_analyzer.get_performance_metrics()
            
            weak_areas = []
            
            for category, data in metrics.items():
                if isinstance(data, dict) and 'success_rate' in data:
                    success_rate = data['success_rate']
                    
                    # Flag areas with <70% success rate
                    if success_rate < 70:
                        weak_areas.append({
                            'category': category,
                            'success_rate': success_rate,
                            'improvement_potential': 100 - success_rate,
                            'attempts': data.get('attempts', 0),
                            'failures': data.get('failures', 0),
                        })
            
            return sorted(weak_areas, 
                         key=lambda x: x['improvement_potential'], 
                         reverse=True)
        
        except Exception as e:
            logger.error(f"Performance analysis failed: {str(e)[:100]}")
            return []
    
    def _generate_proposals(self, weak_areas: List[Dict]) -> List[Proposal]:
        """
        Generate improvement proposals for weak areas
        
        Args:
            weak_areas: List of analyzed weak areas
            
        Returns:
            List of generated proposals
        """
        if not self.proposal_generator:
            return []
        
        try:
            proposals = []
            
            for weak_area in weak_areas[:3]:  # Limit to top 3 weak areas
                try:
                    # Generate proposal for this weak area
                    # CONTRACT FIX: generate_proposal expects (title, description, category, weak_area, priority)
                    target_rate = min(100, weak_area['success_rate'] + 20)
                    proposal_data = self.proposal_generator.generate_proposal(
                        title=f"Improve {weak_area['category']}",
                        description=f"Improve {weak_area['category']} from {weak_area['success_rate']:.0f}% to {target_rate:.0f}% success rate",
                        category="performance",
                        weak_area=weak_area['category'],
                        priority="high" if weak_area['success_rate'] < 50 else "medium"
                    )
                    
                    if proposal_data:
                        # Create proposal object
                        proposal = Proposal(
                            id=f"auto_{self.next_proposal_id}",
                            title=proposal_data.get('title', f"Improve {weak_area['category']}"),
                            description=proposal_data.get('description', ''),
                            code_change=proposal_data.get('code_change', ''),
                            target_file=proposal_data.get('target_file', ''),
                            weak_area=weak_area['category'],
                            improvement_score=proposal_data.get('improvement_score', 
                                                               weak_area['improvement_potential']),
                            confidence=proposal_data.get('confidence', 75.0),
                            test_results={},
                            auto_generated=True,
                            timestamp=datetime.now().isoformat(),
                            status='pending'
                        )
                        
                        proposals.append(proposal)
                        self.next_proposal_id += 1
                        
                except Exception as e:
                    logger.debug(f"Failed to generate proposal for {weak_area['category']}: {str(e)[:80]}")
                    continue
            
            # Single summary line instead of per-proposal spam
            logger.info(f"✓ Generated {len(proposals)} evolution proposals")
            return proposals
        
        except Exception as e:
            logger.error(f"Proposal generation failed: {str(e)[:100]}")
            return []
    
    def _validate_proposals(self, proposals: List[Proposal]) -> List[Proposal]:
        """
        Test proposals in sandbox and bind successful candidates to
        IMP-017 governance.

        Approval is deliberately NOT recorded here. A proposal remains
        AWAITING_APPROVAL until the explicit apply action occurs.
        """
        if not self.sandbox_tester:
            return []

        validated = []

        for proposal in proposals:
            try:
                if self._is_protected_file(proposal.target_file):
                    logger.warning(
                        f"Skipping protected file: {proposal.target_file}"
                    )
                    proposal.test_results = {
                        "error": "File is protected"
                    }
                    continue

                test_result = self.sandbox_tester.test_code_change(
                    file_path=proposal.target_file,
                    code_change=proposal.code_change,
                    timeout=10,
                )

                proposal.test_results = test_result

                if not test_result.get("passed", False):
                    logger.debug(
                        f"Proposal {proposal.id} failed sandbox: "
                        f"{test_result.get('error', 'unknown')}"
                    )
                    continue

                if self.version_control is None:
                    logger.error(
                        f"Governance blocked {proposal.id}: "
                        "version control unavailable"
                    )
                    continue

                try:
                    base_revision = self.version_control.get_version_number()
                except Exception:
                    base_revision = None

                if not base_revision:
                    logger.error(
                        f"Governance blocked {proposal.id}: "
                        "known-good base revision unavailable"
                    )
                    continue

                experiment = self.governance.create_experiment(
                    experiment_id=proposal.id,
                    target_file=proposal.target_file,
                    base_revision=base_revision,
                    candidate_content=proposal.code_change,
                    rationale=proposal.description,
                )

                self.governance.begin_sandbox(proposal.id)

                evidence = dict(test_result)

                self.governance.record_validation(
                    ValidationReceipt(
                        experiment_id=proposal.id,
                        candidate_hash=experiment.manifest.candidate_hash,
                        passed=True,
                        evidence_hash=self.governance.hash_evidence(
                            evidence
                        ),
                        completed_at=datetime.now().isoformat(),
                        checks=evidence,
                    )
                )

                proposal.status = "pending"
                validated.append(proposal)

                logger.debug(
                    f"Proposal {proposal.id} passed sandbox "
                    "and entered IMP-017 governance"
                )

            except Exception as e:
                logger.debug(
                    f"Sandbox/governance error for {proposal.id}: "
                    f"{str(e)[:100]}"
                )
                proposal.test_results = {
                    "error": str(e)[:100]
                }

        return validated

    def _present_proposals_to_user(self, proposals: List[Proposal]) -> None:
        """
        Present proposals to user for approval
        
        IMPORTANT: This DOES NOT apply changes automatically
        User must explicitly approve via /apply-improvements command
        
        Args:
            proposals: List of validated proposals to present
        """
        if not proposals:
            return
        
        # Store proposals for user review
        for proposal in proposals:
            self.pending_proposals[proposal.id] = proposal
            self.proposal_history.append(proposal)
        
        # Notify user
        try:
            if self.notify_user:
                message = self._format_notification(proposals)
                self.notify_user(message, notification_type="evolution_available")
            else:
                # Fallback: log notification
                logger.info(f"📧 {len(proposals)} improvement proposal(s) available for review")
                logger.info("   Use: /review-improvements or /apply-improvements <id>")
        
        except Exception as e:
            logger.error(f"Failed to notify user: {str(e)[:80]}")
    
    def _format_notification(self, proposals: List[Proposal]) -> str:
        """Format user notification with proposal details"""
        lines = [
            "",
            "🔧 AUTONOMOUS IMPROVEMENT AVAILABLE",
            f"Nexora found {len(proposals)} safe improvement(s):",
            ""
        ]
        
        for prop in proposals:
            lines.append(f"• {prop.title} ({prop.weak_area})")
            lines.append(f"  Confidence: {prop.confidence:.0f}% | Impact: +{prop.improvement_score:.0f}%")
            lines.append(f"  Test status: ✓ Passed sandbox validation")
            lines.append("")
        
        lines.extend([
            "Review and apply?",
            "  /review-improvements - See detailed proposals",
            f"  /apply-improvements 1 - Apply proposal (use ID 1, 2, etc.)",
            "  /evolution-status - View all proposals & history",
            ""
        ])
        
        return "\n".join(lines)
    
    def present_pending_proposals(self) -> str:
        """
        Display all pending proposals for user review
        
        Returns:
            Formatted proposal list
        """
        if not self.pending_proposals:
            return "ℹ No pending improvement proposals at this time."
        
        lines = [
            "📋 PENDING IMPROVEMENT PROPOSALS",
            f"({len(self.pending_proposals)} total)",
            ""
        ]
        
        for prop_id, proposal in self.pending_proposals.items():
            lines.extend([
                f"ID: {prop_id}",
                f"Title: {proposal.title}",
                f"Weak Area: {proposal.weak_area}",
                f"Description: {proposal.description[:100]}...",
                f"Confidence: {proposal.confidence:.0f}%",
                f"Expected Impact: +{proposal.improvement_score:.0f}% improvement",
                f"Target File: {proposal.target_file}",
                f"Test Status: {'✓ PASSED' if proposal.test_results.get('passed') else '✗ FAILED'}",
                ""
            ])
            
            # Show code preview
            if proposal.code_change:
                lines.append("Code Change Preview:")
                code_lines = proposal.code_change.split('\n')[:5]
                for line in code_lines:
                    lines.append(f"  {line}")
                remaining_lines = len(proposal.code_change.split('\n')) - 5
                if remaining_lines > 0:
                    lines.append(f"  ... ({remaining_lines} more lines)")
                lines.append("")
        
        lines.append("Command: /apply-improvements <id> (comma-separated for multiple)")
        
        return "\n".join(lines)
    
    def apply_approved_proposals(
        self,
        proposal_ids: List[str],
        approver: str,
    ) -> Tuple[bool, str]:
        """
        Apply explicitly selected proposals through IMP-017 governance.

        A proposal can only reach the promotion controller after:
        1. sandbox validation,
        2. governance experiment creation,
        3. ValidationReceipt,
        4. explicit user approval,
        5. exact pre-promotion snapshot.
        """
        if not proposal_ids:
            return False, "No proposals specified"

        if not self._check_daily_limit(len(proposal_ids)):
            return (
                False,
                f"Daily change limit ({self.max_daily_changes}) exceeded",
            )

        if self.promotion_controller is None:
            return False, "Governed promotion controller not available"

        if not approver or not approver.strip():
            return False, "Explicit approval principal is required"

        proposals_to_apply = []
        errors = []

        for prop_id in proposal_ids:
            if prop_id not in self.pending_proposals:
                errors.append(f"Proposal {prop_id} not found")
                continue

            proposal = self.pending_proposals[prop_id]

            if proposal.status != "pending":
                errors.append(
                    f"Proposal {prop_id} is {proposal.status}, "
                    "not pending"
                )
                continue

            proposals_to_apply.append(proposal)

        if errors:
            return False, "? " + ", ".join(errors)

        if not proposals_to_apply:
            return False, "No valid proposals to apply"

        applied = []
        failed = []
        snapshots = []

        for proposal in proposals_to_apply:
            try:
                success, snapshot_id = (
                    self.promotion_controller.approve_and_promote(
                        experiment_id=proposal.id,
                        target_file=proposal.target_file,
                        candidate_content=proposal.code_change,
                        description=proposal.title,
                        approver=approver,
                    )
                )

                if success:
                    proposal.status = "applied"
                    applied.append(proposal.id)
                    snapshots.append(snapshot_id)
                    self.daily_changes.append(
                        datetime.now().isoformat()
                    )

                else:
                    failed.append(proposal.id)

            except PromotionDenied as e:
                logger.error(
                    f"Governed promotion blocked for {proposal.id}: "
                    f"{str(e)[:140]}"
                )
                failed.append(proposal.id)

            except Exception as e:
                logger.error(
                    f"Governed promotion error for {proposal.id}: "
                    f"{str(e)[:100]}"
                )
                failed.append(proposal.id)

        for prop_id in applied:
            del self.pending_proposals[prop_id]

        message = f"Applied {len(applied)} proposal"
        if len(applied) != 1:
            message += "s"

        if failed:
            message += f"\nFailed: {', '.join(failed)}"

        if snapshots:
            message += (
                "\nGoverned snapshots: "
                + ", ".join(snapshots)
            )

        if failed and not applied:
            return False, message

        return True, message

    def _apply_single_proposal(
        self,
        proposal: Proposal,
        approver: str,
    ) -> bool:
        """
        Compatibility wrapper for callers that use the single-proposal
        application method directly.

        The direct SelfModifier authority has intentionally been removed.
        All promotion must pass through GovernedPromotionController.
        """
        if self.promotion_controller is None:
            logger.error(
                "Governed promotion controller not available"
            )
            return False

        try:
            success, _snapshot_id = (
                self.promotion_controller.approve_and_promote(
                    experiment_id=proposal.id,
                    target_file=proposal.target_file,
                    candidate_content=proposal.code_change,
                    description=proposal.title,
                    approver=approver,
                )
            )
            return success

        except PromotionDenied as e:
            logger.error(
                f"Governed promotion blocked for {proposal.id}: "
                f"{str(e)[:140]}"
            )
            return False

        except Exception as e:
            logger.error(
                f"Governed promotion error for {proposal.id}: "
                f"{str(e)[:100]}"
            )
            return False

    def get_evolution_status(self) -> str:
        """
        Get comprehensive evolution status with metrics
        
        Returns:
            Formatted status report
        """
        lines = [
            "🤖 AUTONOMOUS EVOLUTION STATUS",
            ""
        ]
        
        # Status
        status_text = "🟢 ACTIVE" if self.enabled else "🔴 INACTIVE"
        lines.append(f"Mode: {status_text}")
        lines.append(f"Interactions: {self.interaction_count}")
        lines.append(f"Next check at: {self.last_check_count + self.trigger_interval}")
        lines.append("")
        
        # Proposals
        lines.append(f"📋 Proposals:")
        lines.append(f"  Pending: {len(self.pending_proposals)}")
        lines.append(f"  History: {len(self.proposal_history)}")
        lines.append(f"  Applied: {sum(1 for p in self.proposal_history if p.status == 'applied')}")
        lines.append("")
        
        # Changes today
        changes_today = sum(1 for change in self.daily_changes 
                          if self._is_today(change))
        lines.append(f"📊 Today's Changes:")
        lines.append(f"  Made: {changes_today}/{self.max_daily_changes}")
        lines.append("")
        
        # Recent proposals
        if self.proposal_history:
            lines.append("📜 Recent Proposals:")
            for prop in self.proposal_history[-3:]:
                status_icon = "✓" if prop.status == 'applied' else ("⏳" if prop.status == 'pending' else "✗")
                lines.append(f"  {status_icon} {prop.title} ({prop.status}) - {prop.confidence:.0f}% confidence")
            lines.append("")
        
        # Commands
        lines.extend([
            "Commands:",
            "  /review-improvements - See pending proposals",
            "  /apply-improvements <ids> - Apply proposals",
            "  /enable-evolution / /disable-evolution - Toggle mode",
            "  /evolution-config - View/edit settings",
        ])
        
        return "\n".join(lines)
    
    def rollback_last_change(self) -> Tuple[bool, str]:
        """
        Legacy rollback entry point.

        IMP-017 requires every evolution rollback to be tied to the
        governed experiment and its exact promotion snapshot. The legacy
        VersionControl rollback operation is therefore intentionally not
        callable through EvolutionEngine.

        Use the governed promotion controller with an experiment ID.
        """
        return (
            False,
            "Ungoverned rollback denied: use the IMP-017 governed "
            "promotion controller with an experiment ID",
        )

    def rollback_to_version(self, version_id: str) -> Tuple[bool, str]:
        """
        Legacy arbitrary-version rollback entry point.

        IMP-017 does not permit EvolutionEngine to restore an arbitrary
        VersionControl snapshot directly. Governed rollback must identify
        the experiment and restore that experiment's exact promotion
        snapshot through GovernedPromotionController.rollback().
        """
        if not version_id or not str(version_id).strip():
            return False, "Rollback version ID is required"

        return (
            False,
            "Ungoverned version restoration denied: use the IMP-017 "
            "governed rollback path with an experiment ID",
        )
    
    def get_version_history(self) -> str:
        """
        Get version history with rollback options
        
        Returns:
            Formatted version history
        """
        if not self.version_control:
            return "Version control not available"
        
        try:
            history = self.version_control.get_version_history()
            
            if not history:
                return "No version history available"
            
            lines = [
                "📦 VERSION HISTORY",
                ""
            ]
            
            # CONTRACT FIX: Version objects have attributes, not dict keys
            for version in history[:10]:  # Show last 10
                # Handle both Version objects and dicts (backwards compatibility)
                if hasattr(version, 'version_id'):
                    vid = version.version_id
                    desc = version.description if hasattr(version, 'description') else 'N/A'
                    created = version.created_at.isoformat() if hasattr(version, 'created_at') else 'N/A'
                else:
                    vid = version.get('id', version.get('version_id', 'unknown'))
                    desc = version.get('description', 'N/A')
                    created = version.get('created', version.get('created_at', 'N/A'))
                
                lines.append(f"ID: {vid}")
                lines.append(f"Description: {desc}")
                lines.append(f"Created: {created}")
                lines.append("")
            
            lines.append("Rollback: /rollback-version <id>")
            
            return "\n".join(lines)
        
        except Exception as e:
            return f"Error retrieving history: {str(e)[:100]}"
    
    # ==================== PRIVATE HELPER METHODS ====================
    
    def _check_dependencies(self) -> bool:
        """Verify all required dependencies are available"""
        if not self.performance_analyzer:
            logger.error("Performance analyzer not configured")
            return False
        if not self.proposal_generator:
            logger.error("Proposal generator not configured")
            return False
        if not self.sandbox_tester:
            logger.error("Sandbox tester not configured")
            return False
        if not self.self_modifier:
            logger.error("Self-modifier not configured")
            return False
        if not self.version_control:
            logger.error("Version control not configured")
            return False
        return True
    
    def _is_protected_file(self, file_path: str) -> bool:
        """Check if file is protected from modification"""
        return file_path in self.protected_files
    
    def _check_daily_limit(self, num_changes: int) -> bool:
        """Check if daily change limit would be exceeded"""
        changes_today = sum(1 for change in self.daily_changes 
                          if self._is_today(change))
        return changes_today + num_changes <= self.max_daily_changes
    
    def _is_today(self, timestamp_str: str) -> bool:
        """Check if timestamp is from today"""
        try:
            timestamp = datetime.fromisoformat(timestamp_str)
            return timestamp.date() == datetime.now().date()
        except:
            return False
    
    def _create_version_snapshot(self, description: str) -> str:
        """
        Create version snapshot before applying changes
        
        Args:
            description: Description of snapshot
            
        Returns:
            Version ID
        """
        if not self.version_control:
            logger.warning("Version control not available for snapshot")
            return "unknown"
        
        try:
            version_id = self.version_control.create_snapshot(description)
            logger.debug(f"Created version snapshot: {version_id}")
            return version_id
        except Exception as e:
            logger.error(f"Failed to create snapshot: {str(e)[:80]}")
            return "failed"
    
    def _prune_old_changes(self) -> None:
        """Remove change records older than 24 hours"""
        cutoff = datetime.now() - timedelta(hours=24)
        
        self.daily_changes = [
            change for change in self.daily_changes
            if datetime.fromisoformat(change) > cutoff
        ]
    
    def is_running(self) -> bool:
        """Check if evolution engine is currently running"""
        return self.enabled and self.background_thread and self.background_thread.is_alive()


# Global instance
evolution_engine = None


def initialize_evolution_engine() -> EvolutionEngine:
    """Initialize and return global evolution engine instance"""
    global evolution_engine
    evolution_engine = EvolutionEngine()
    return evolution_engine


def get_evolution_engine() -> Optional[EvolutionEngine]:
    """Get global evolution engine instance"""
    return evolution_engine
