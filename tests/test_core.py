def test_learning(agent, tools):
    result = agent.run("learn from https://github.com/karpathy/minGPT", tools, None)

    assert "Learned" in result


def test_memory(agent, tools):
    result = agent.run("what you learned", tools, None)

    assert "architecture" in result.lower()
    assert "concept" in result.lower()


def test_think(agent, tools):
    result = agent.run("what can be built using your knowledge", tools, None)

    forbidden = ["i am an ai", "i cannot", "as qwen"]

    for f in forbidden:
        assert f not in result.lower()

    # 🔥 STRICT CHECK
    assert "build" in result.lower()
    assert "architecture" in result.lower()
    assert len(result) > 100


def test_tool(agent, tools):
    result = agent.run("use tool weather delhi", tools, None)

    assert "delhi" in result.lower()
    assert len(result) > 5