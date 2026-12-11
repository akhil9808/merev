"""
MEREV Knowledge Acquisition Bridge.

Connects research outcomes directly to MEREV's MemoryHub and KnowledgeStore.
Ensures factual provenance, deduplication, confidence scoring, and retrieval.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import time
from typing import Any, Dict, List, Optional
from core.knowledge_engine import KnowledgeEngine
from core.memory_hub import MemoryHub
from .context import AgenticContext, ActionRiskLevel


class KnowledgeAcquisitionBridge:
    """
    Manages knowledge learning, deduplication, and retention from research and web actions.
    """

    def __init__(self, memory_hub: Optional[MemoryHub] = None) -> None:
        self.hub = memory_hub or MemoryHub()
        self.engine = KnowledgeEngine(hub=self.hub)

    def store_research_knowledge(
        self,
        topic: str,
        facts: List[Dict[str, Any]],
        sources: List[Dict[str, Any]],
        confidence: float = 0.85,
        context: Optional[AgenticContext] = None,
    ) -> Dict[str, Any]:
        """
        Stores structured research insights into the canonical KnowledgeStore.
        Applies deduplication and quality gates to prevent memory pollution.
        """
        if not facts:
            return {"stored": False, "reason": "No factual claims provided to store."}

        # Check existing entries for deduplication
        existing = self.engine.recall_records(topic, min_confidence=0.5, limit=20)
        existing_lessons = [e.get("lesson", "").lower() for e in existing]

        from core.research.research_types import contains_prompt_injection_directive

        stored_count = 0
        skipped_count = 0
        skipped_injection = 0
        new_records = []

        now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()

        for f in facts:
            fact_text = f.get("fact", "").strip()
            if not fact_text or len(fact_text) < 25:
                continue

            if contains_prompt_injection_directive(fact_text):
                skipped_injection += 1
                continue

            # Deduplication: check if exact or highly similar lesson already stored
            if any(fact_text.lower() in el or el in fact_text.lower() for el in existing_lessons):
                skipped_count += 1
                continue

            source_url = f.get("source_url", "")
            source_title = f.get("source_title", "")
            domain = f.get("domain", "")
            fingerprint = hashlib.sha256(fact_text.lower().encode("utf-8")).hexdigest()[:16]

            candidate = {
                "goal": f"Research on {topic}",
                "lesson": fact_text,
                "claim": fact_text,
                "topic": topic,
                "confidence_score": round(float(confidence) * 100.0, 2) if confidence <= 1.0 else float(confidence),
                "source": {
                    "url": source_url,
                    "title": source_title,
                    "domain": domain,
                },
                "source_locators": [source_url] if source_url else [],
                "evidence_ids": [f"web:{fingerprint}"],
                "content_fingerprint": fingerprint,
                "source_trust": "untrusted_external",
                "learned_at": now_iso,
                "status": "pending_review",
                "type": "factual_research",
            }

            try:
                # Route untrusted external web research through governed pending_review staging
                # instead of promoting directly into approved KnowledgeStore.
                self.hub.stage_learning(candidate)
                stored_count += 1
                new_records.append(candidate)
                existing_lessons.append(fact_text.lower())
            except Exception as exc:
                print(f"[KnowledgeBridge] Failed to stage knowledge candidate: {exc}")

        res = {
            "stored": stored_count > 0,
            "staged_count": stored_count,
            "stored_count": stored_count,
            "skipped_duplicates": skipped_count,
            "skipped_injections": skipped_injection,
            "total_facts_evaluated": len(facts),
            "records": new_records,
        }

        if context:
            context.record_step(
                step_name="KnowledgeAcquisition",
                action="store_research_knowledge",
                params={"topic": topic, "facts_count": len(facts)},
                observation=res,
                success=True,
            )

        return res

    def retrieve_knowledge(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """Retrieves learned knowledge matching the query with confidence filtering."""
        records = self.engine.recall_records(query, min_confidence=0.5, limit=limit)
        return records

    def get_summary(self) -> str:
        """Returns summary of current knowledge state."""
        return self.engine.summarize()
