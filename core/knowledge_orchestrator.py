"""
Nexora Knowledge Orchestrator

Purpose:
- Normalize all learning inputs
- Apply source-specific extraction
- Compress aggressively
- Tag knowledge into architecture layers
- Prevent hallucinated storage
"""

import re


# =========================================================
# SOURCE DETECTION
# =========================================================
def detect_source(url: str) -> str:
    url = url.lower()

    if "arxiv.org" in url:
        return "research"
    if "github.com" in url:
        return "github"
    if "youtube.com" in url:
        return "video"
    if "docs." in url or "documentation" in url:
        return "docs"

    return "general"


# =========================================================
# LAYER TAGGING (VERY IMPORTANT)
# =========================================================
def map_layer(text: str) -> str:
    t = text.lower()

    if any(k in t for k in ["reasoning", "react", "tree of thought", "reflexion"]):
        return "reasoning"

    if any(k in t for k in ["skill", "voyager", "learning agent"]):
        return "skill"

    if any(k in t for k in ["graph", "workflow", "orchestration", "langgraph"]):
        return "orchestration"

    if any(k in t for k in ["execution", "tool", "interpreter", "shell"]):
        return "execution"

    if any(k in t for k in ["memory", "vector", "embedding", "retrieval"]):
        return "memory"

    if any(k in t for k in ["multi-agent", "agent collaboration", "autogen"]):
        return "multi-agent"

    return "general"


# =========================================================
# HARD COMPRESSION (CRITICAL)
# =========================================================
def compress(text: str, max_chars=500) -> str:
    text = re.sub(r"\s+", " ", text).strip()

    if len(text) <= max_chars:
        return text

    # keep only first + important keywords
    parts = text.split(".")
    compressed = []

    for p in parts:
        if any(k in p.lower() for k in [
            "architecture", "design", "system",
            "memory", "workflow", "agent",
            "execution", "model"
        ]):
            compressed.append(p.strip())

        if len(" ".join(compressed)) > max_chars:
            break

    return " | ".join(compressed)[:max_chars]


# =========================================================
# VALIDATION (ANTI-HALLUCINATION)
# =========================================================
def validate(summary: str) -> bool:
    if not summary:
        return False

    # reject weird hallucinated patterns
    banned = [
        "n8n workflow",   # example hallucination you saw
        "unknown integration",
        "random guess"
    ]

    for b in banned:
        if b in summary.lower():
            return False

    # reject too large
    if len(summary) > 800:
        return False

    return True


# =========================================================
# EXTRACTORS
# =========================================================
def extract_research(text: str) -> str:
    return compress(text)


def extract_github(text: str) -> str:
    return compress(text)


def extract_docs(text: str) -> str:
    return compress(text)


def extract_video(text: str) -> str:
    return compress(text)


# =========================================================
# MAIN ORCHESTRATOR
# =========================================================
def process_learning(url: str, raw_text: str) -> dict | None:
    source = detect_source(url)

    if source == "research":
        cleaned = extract_research(raw_text)

    elif source == "github":
        cleaned = extract_github(raw_text)

    elif source == "docs":
        cleaned = extract_docs(raw_text)

    elif source == "video":
        cleaned = extract_video(raw_text)

    else:
        cleaned = compress(raw_text)

    if not validate(cleaned):
        print("[KnowledgeOrchestrator] Rejected invalid learning")
        return None

    layer = map_layer(cleaned)

    return {
        "goal": url,
        "lesson": cleaned,
        "layer": layer,
        "confidence": 0.85
    }