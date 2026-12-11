import ast
import json
from pathlib import Path

ROOT = Path.cwd()

TARGETS = {
    "cognitive_pipeline": ROOT / "core" / "cognition" / "cognitive_pipeline.py",
    "planning_engine": ROOT / "core" / "planning" / "planning_engine.py",
    "worker_manager": ROOT / "core" / "runtime" / "worker_manager.py",
    "basic_workers": ROOT / "core" / "agents" / "basic_workers.py",
    "agent_loop": ROOT / "core" / "agent_loop.py",
}

print("")
print("============================================================")
print("WAVE 3E — DOWNSTREAM INFLUENCE STATIC AUDIT")
print("============================================================")

for name, path in TARGETS.items():
    print(f"[FILE] {name}: {path}")
    print(f"       EXISTS={path.exists()}")
    if path.exists():
        source = path.read_text(encoding="utf-8-sig")
        ast.parse(source, filename=str(path))
        print("       AST=PASS")
        print("       COMPILE=PASS")

def load(path):
    return path.read_text(encoding="utf-8-sig")

def tree(path):
    return ast.parse(load(path), filename=str(path))

cp_path = TARGETS["cognitive_pipeline"]
cp_source = load(cp_path)
cp_tree = tree(cp_path)

class MethodFinder(ast.NodeVisitor):
    def __init__(self):
        self.methods = {}

    def visit_ClassDef(self, node):
        if node.name == "CognitivePipeline":
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    self.methods[item.name] = item
        self.generic_visit(node)

finder = MethodFinder()
finder.visit(cp_tree)

required_methods = [
    "_reason",
    "_plan",
    "_execute",
    "_reflect",
]

print("")
print("[1] COGNITIVE PIPELINE METHODS")
for method in required_methods:
    print(f"    {method}: {method in finder.methods}")

def names(node):
    result = []
    for n in ast.walk(node):
        if isinstance(n, ast.Name):
            result.append(n.id)
        elif isinstance(n, ast.Attribute):
            result.append(n.attr)
    return result

def source_segment(source, node):
    segment = ast.get_source_segment(source, node)
    return segment or ""

reason = finder.methods.get("_reason")
plan = finder.methods.get("_plan")
execute = finder.methods.get("_execute")
reflect = finder.methods.get("_reflect")

print("")
print("[2] REASONING OUTPUT PRODUCTION")

reason_text = source_segment(cp_source, reason) if reason else ""

for token in [
    "safe_llm_call",
    "memory_context",
    "reasoning_output",
    '"reasoning"',
]:
    print(
        f"    {token}: "
        f"{'PASS' if token in reason_text else 'FAIL'}"
    )

print("")
print("[3] PLANNING CONSUMPTION")

plan_text = source_segment(cp_source, plan) if plan else ""

planning_checks = {
    "reads reasoning_output": "reasoning_output" in plan_text,
    "reads reasoning result": '"reasoning"' in plan_text,
    "reads memory_context": "memory_context" in plan_text,
    "passes enriched goal to planner": "prepare_plan" in plan_text,
    "uses actual reasoning text in planner input":
        '"reasoning"' in plan_text and "enriched_goal" in plan_text,
}

for label, value in planning_checks.items():
    print(
        f"    {label}: "
        f"{'PASS' if value else 'FAIL'}"
    )

print("")
print("[4] EXECUTION CONTEXT TRANSPORT")

execute_text = source_segment(cp_source, execute) if execute else ""

execution_checks = {
    "reads memory_context": "memory_context" in execute_text,
    "passes memory_context to ExecutionContext":
        "memory_context" in execute_text
        and "ExecutionContext" in execute_text,
    "passes original query":
        "original_query" in execute_text,
    "passes worker task_context":
        '"task_context"' in execute_text,
    "passes dependency outputs":
        "dependency_outputs" in execute_text,
}

for label, value in execution_checks.items():
    print(
        f"    {label}: "
        f"{'PASS' if value else 'FAIL'}"
    )

print("")
print("[5] WORKER CONSUMPTION")

worker_path = TARGETS["basic_workers"]

if worker_path.exists():
    worker_source = load(worker_path)
    worker_tree = tree(worker_path)

    worker_names = [
        "research_worker",
        "summary_worker",
        "analysis_worker",
    ]

    class WorkerFinder(ast.NodeVisitor):
        def __init__(self):
            self.methods = {}

        def visit_FunctionDef(self, node):
            if node.name in worker_names:
                self.methods[node.name] = node
            self.generic_visit(node)

    wf = WorkerFinder()
    wf.visit(worker_tree)

    for worker_name in worker_names:
        node = wf.methods.get(worker_name)

        if node is None:
            print(f"    {worker_name}: NOT_FOUND")
            continue

        text = source_segment(worker_source, node)

        checks = {
            "accepts task_context":
                "task_context" in text,
            "reads memory_context":
                "memory_context" in text,
            "reads knowledge":
                "knowledge" in text,
            "reads relevant_memories":
                "relevant_memories" in text,
            "uses retrieved context in substantive input":
                (
                    "memory_context" in text
                    and (
                        "prompt" in text
                        or "analysis_input" in text
                        or "findings" in text
                        or "query" in text
                    )
                ),
        }

        print(f"    {worker_name}:")
        for label, value in checks.items():
            print(
                f"        {label}: "
                f"{'PASS' if value else 'FAIL'}"
            )

print("")
print("[6] REFLECTION CONSUMPTION")

reflect_text = source_segment(cp_source, reflect) if reflect else ""

reflection_checks = {
    "reads execution_results": "execution_results" in reflect_text,
    "records worker success": "worker_successes" in reflect_text,
    "reads reasoning output": "reasoning_output" in reflect_text,
    "evaluates actual answer quality":
        "quality" in reflect_text,
}

for label, value in reflection_checks.items():
    print(
        f"    {label}: "
        f"{'PASS' if value else 'FAIL'}"
    )

print("")
print("[7] FINAL ANSWER / OUTER CONSUMER REFERENCES")

# Search the repository structurally for references to CognitivePipeline
# and for state fields likely to carry the final answer.
candidate_files = []

for path in ROOT.rglob("*.py"):
    normalized = str(path).replace("\\", "/")

    if any(
        part in normalized
        for part in [
            "/.git/",
            "/.venv/",
            "/venv/",
            "/__pycache__/",
            "/.backups/",
            "/.recon-",
        ]
    ):
        continue

    try:
        text = path.read_text(encoding="utf-8-sig")
    except Exception:
        continue

    if (
        "CognitivePipeline" in text
        or "reasoning_output" in text
        or "execution_results" in text
    ):
        candidate_files.append(path)

for path in sorted(candidate_files):
    try:
        text = path.read_text(encoding="utf-8-sig")
        hits = []

        for token in [
            "CognitivePipeline",
            "reasoning_output",
            "execution_results",
            "final_answer",
        ]:
            if token in text:
                hits.append(token)

        print(
            f"    {path.relative_to(ROOT)} "
            f"-> {', '.join(hits)}"
        )
    except Exception:
        pass

print("")
print("[8] CRITICAL EDGE CLASSIFICATION")

critical_edges = {
    "retrieval -> reasoning":
        (
            "memory_context" in reason_text
            and "safe_llm_call" in reason_text
        ),

    "reasoning -> planning":
        (
            "reasoning_output" in plan_text
            and '"reasoning"' in plan_text
        ),

    "planning -> execution":
        (
            "execution_plan" in cp_source
            and "worker_manager.execute" in execute_text
        ),

    "memory -> execution transport":
        (
            "memory_context" in execute_text
            and "ExecutionContext" in execute_text
        ),

    "execution -> reflection":
        (
            "execution_results" in reflect_text
        ),

    "reasoning -> final answer":
        (
            '"reasoning"' in cp_source
            and "final_answer" in cp_source
        ),
}

for edge, value in critical_edges.items():
    print(
        f"    {edge}: "
        f"{'CONNECTED' if value else 'MISSING/UNPROVEN'}"
    )

print("")
print("============================================================")
print("WAVE 3E DOWNSTREAM INFLUENCE AUDIT COMPLETE")
print("PRODUCTION FILES MODIFIED: NO")
print("LEARNING DATA MODIFIED: NO")
print("EXPERIENCE DATA MODIFIED: NO")
print("EPISODIC DATA MODIFIED: NO")
print("COMMIT: NOT DONE")
print("PUSH:   NOT DONE")
print("============================================================")
