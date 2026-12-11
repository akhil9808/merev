from pathlib import Path
import ast


ROOT = Path(__file__).resolve().parents[2]
ENGINE = ROOT / "core" / "learning_engine.py"


def read_source():
    return ENGINE.read_text(encoding="utf-8")


def test_no_direct_pending_learning_append():
    tree = ast.parse(read_source())

    writes = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue

        fn = node.func

        if (
            isinstance(fn, ast.Attribute)
            and fn.attr == "append"
            and isinstance(fn.value, ast.Attribute)
            and fn.value.attr == "pending_learning"
        ):
            writes.append(node.lineno)

    assert writes == []


def test_store_learning_has_source_content():
    tree = ast.parse(read_source())

    methods = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef)
        and node.name == "_store_learning"
    ]

    assert len(methods) == 1

    args = [
        arg.arg
        for arg in methods[0].args.args
    ]

    assert args[1:5] == [
        "source",
        "lesson",
        "source_content",
        "source_type",
    ]


def test_store_learning_uses_canonical_pipeline():
    source = read_source()

    body = source[
        source.index("def _store_learning("):
    ]

    assert "LearningPipeline" in body
    assert "extract_knowledge_candidates" in body
    assert "evaluate_knowledge_candidates" in body
    assert "stage_knowledge_candidates" in body


def test_legacy_source_content_handoffs():
    source = read_source()

    assert (
        '_store_learning('
        'repo_name, output, combined_content, source_type="github")'
        in source
    )

    assert (
        '_store_learning('
        'self._normalize_source_url(url), output, transcript_text, source_type="youtube")'
        in source
    )

    expected_arxiv_call = """_store_learning(f'arxiv:{paper_id}', output, content, source_type="arxiv")"""
    assert expected_arxiv_call in source

    assert (
        '_store_learning('
        'normalized_url, output, cleaned_content, source_type="web")'
        in source
    )





def test_store_learning_has_no_promotion_authority():
    source = read_source()

    body = source[
        source.index("def _store_learning("):
    ]

    assert ".promote(" not in body
    assert ".approve(" not in body
    assert "promote_learning" not in body
    assert "approve_learning" not in body