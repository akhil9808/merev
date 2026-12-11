"""
Nexora / MEREV — Multi-Step Autonomous Research Tool.
Canonical capability required: network.

Conducts multi-step research, cross-checks sources, detects discrepancies,
synthesizes source-linked reports, and retains learned knowledge.
"""

# Canonical capability required by this provider.
required_capability = "network"

import json
from core.agentic.unified_service import UnifiedAgenticService

_service = UnifiedAgenticService.get_instance()


def run(input_data: str) -> str:
    if not input_data or not input_data.strip():
        return "[ERROR] No research topic provided."

    raw = input_data.strip()
    topic = raw
    store_knowledge = True

    if raw.startswith("{") and raw.endswith("}"):
        try:
            payload = json.loads(raw)
            topic = payload.get("topic") or payload.get("query", "")
            store_knowledge = payload.get("store_knowledge", True)
        except Exception:
            pass

    ctx = _service.create_context(objective=f"Research on: {topic}")
    result = _service.research_and_learn(topic, store_to_memory=store_knowledge, context=ctx)
    report = result["research_report"]

    return report.get("report_markdown", f"Research completed for '{topic}'.")
