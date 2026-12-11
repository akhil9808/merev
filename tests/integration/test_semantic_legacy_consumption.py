from pathlib import Path

from core.learning.semantic_extractor import SemanticKnowledgeExtractor


def test_legacy_extraction_is_consumed_by_prompt():
    captured = []

    def fake_llm(prompt: str) -> str:
        captured.append(prompt)
        return (
            "CLAIM: The source confirms the governed learning pipeline.\n"
            "SUBJECT: Learning pipeline"
        )

    extractor = SemanticKnowledgeExtractor(llm_callable=fake_llm)

    source = (
        "SOURCE-SENTINEL-WAVE3C: governed learning pipeline uses "
        "source-grounded evidence."
    )

    legacy = (
        "LEGACY-SENTINEL-WAVE3C: previous extraction identified the "
        "governed learning pipeline."
    )

    candidates = extractor.extract(
        source_type="github",
        source_locator="github://probe/repo",
        source_url="https://github.com/probe/repo",
        title="Wave 3C",
        content=source,
        metadata={
            "legacy_extracted_lesson": legacy,
            "legacy_learning_engine": True,
        },
    )

    assert len(captured) == 1
    prompt = captured[0]

    assert source in prompt
    assert legacy in prompt
    assert "LEGACY EXTRACTION — VERIFY AGAINST SOURCE:" in prompt
    assert "It is NOT evidence." in prompt

    assert candidates

    evidence = candidates[0].evidence[0]

    # The source remains the authoritative evidence boundary.
    assert evidence.supporting_content == source
    assert evidence.source_type == "github"
    assert evidence.source_locator == "github://probe/repo"


def test_missing_legacy_extraction_keeps_normal_path():
    captured = []

    def fake_llm(prompt: str) -> str:
        captured.append(prompt)
        return (
            "CLAIM: The source contains the stated mechanism.\n"
            "SUBJECT: Source"
        )

    extractor = SemanticKnowledgeExtractor(llm_callable=fake_llm)

    source = "SOURCE-ONLY-SENTINEL-WAVE3C"

    candidates = extractor.extract(
        source_type="web",
        source_locator="https://example.com/page",
        source_url="https://example.com/page",
        title="Example",
        content=source,
        metadata={},
    )

    assert len(captured) == 1
    assert source in captured[0]
    assert "(none supplied)" in captured[0]
    assert candidates
    assert candidates[0].evidence[0].supporting_content == source