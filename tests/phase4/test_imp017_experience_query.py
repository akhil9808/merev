from core.episodic.experience_query import ExperienceQuery


def make_experiences():
    return [
        {
            "experience_id": "e1",
            "title": "Research memory architecture",
            "description": "Completed repository audit",
            "concepts": ["memory", "retrieval"],
            "capability": "research",
            "tool_id": "browser_agent",
            "outcome": "completed",
            "experience_status": "completed",
            "reflection": {
                "trace_id": "r1",
            },
        },
        {
            "experience_id": "e2",
            "title": "Research failed provider",
            "description": "Provider timeout",
            "concepts": ["provider", "research"],
            "capability": "research",
            "tool_id": "browser_agent",
            "outcome": "failed",
            "experience_status": "failed",
            "reflection": {
                "trace_id": "r2",
            },
        },
        {
            "experience_id": "e3",
            "title": "Plan calculator task",
            "description": "Simple successful calculation",
            "concepts": ["calculator"],
            "capability": "tool_execute",
            "tool_id": "calculator",
            "outcome": "completed",
            "experience_status": "completed",
            "reflection": None,
        },
    ]


def test_successful_experiences():
    query = ExperienceQuery(
        make_experiences()
    )

    assert [
        item["experience_id"]
        for item in query.successful()
    ] == ["e1", "e3"]


def test_failed_experiences():
    query = ExperienceQuery(
        make_experiences()
    )

    assert [
        item["experience_id"]
        for item in query.failed()
    ] == ["e2"]


def test_reflected_experiences():
    query = ExperienceQuery(
        make_experiences()
    )

    assert [
        item["experience_id"]
        for item in query.reflected()
    ] == ["e1", "e2"]


def test_capability_query():
    query = ExperienceQuery(
        make_experiences()
    )

    assert [
        item["experience_id"]
        for item in query.by_capability(
            "research"
        )
    ] == ["e1", "e2"]


def test_tool_query():
    query = ExperienceQuery(
        make_experiences()
    )

    assert [
        item["experience_id"]
        for item in query.by_tool(
            "calculator"
        )
    ] == ["e3"]


def test_text_search():
    query = ExperienceQuery(
        make_experiences()
    )

    assert [
        item["experience_id"]
        for item in query.search(
            "memory"
        )
    ] == ["e1"]


def test_empty_search_is_safe():
    query = ExperienceQuery(
        make_experiences()
    )

    assert query.search("") == []


def test_summary():
    query = ExperienceQuery(
        make_experiences()
    )

    assert query.summary() == {
        "total": 3,
        "successful": 2,
        "failed": 1,
        "reflected": 2,
    }