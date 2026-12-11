from core.llm_wrapper import safe_llm_call
import os
import re
import json


class CapabilityEngine:

    PROTECTED_FILES = [
        "core/agent_loop.py",
        "core/upgrade_engine.py",
        "core/continuous_loop.py",
        "core/task_engine.py",
        "tools/tool_registry.py"
    ]

    # ======================
    # EXTRACT CAPABILITIES
    # ======================
    def extract_capabilities(self, analysis_text: str) -> list:

        prompt = f"""
You are improving a real Python AI system (Nexora).

Analyze this codebase summary:

{analysis_text}

IMPORTANT:

ONLY generate actionable improvements.

Each item MUST:
- Target a specific file that exists in the project
- Describe a real code change
- Be small and safe
- Be implementable directly

RETURN JSON ONLY:

[
  {{
    "capability": "Add logging to agent loop",
    "file": "agent_loop.py",
    "reason": "Improve debugging visibility"
  }},
  {{
    "capability": "Add error handling in task engine",
    "file": "task_engine.py",
    "reason": "Prevent crashes"
  }}
]

RULES:
- DO NOT give generic ideas
- DO NOT say "improve system"
- DO NOT give architecture suggestions
- MUST include exact filename
- MUST be a code-level change
- ONLY return valid JSON array
"""

        raw = safe_llm_call(prompt)
        return self._clean_json(raw)

    # ======================
    # CONVERT TO FEATURES
    # Strict matching only. No fuzzy scoring.
    # Blocks .patch.py targets outright.
    # ======================
    def convert_to_features(self, capabilities: list, file_names: list, project_root: str = "") -> list:

        # Build normalized lookup: basename (lowercase) → full normalized path
        # Exclude .patch.py files from the map entirely
        norm_map = {}
        for f in file_names:
            normalized = self._normalize_path(f, project_root)
            basename = os.path.basename(normalized).lower()
            if basename.endswith(".patch.py"):
                continue
            norm_map[basename] = normalized

        safe = []

        for item in capabilities:

            feature_name = item.get("capability", "").strip()
            raw_file = item.get("file", "").strip()

            if not raw_file:
                print(f"[SKIP] '{feature_name}' — no file specified")
                continue

            # Block .patch.py targets
            if raw_file.endswith(".patch.py"):
                print(f"[BLOCKED] '{feature_name}' — cannot target .patch.py file: {raw_file}")
                continue

            # Normalize to basename
            requested_basename = os.path.basename(raw_file).lower()
            if not requested_basename.endswith(".py"):
                requested_basename += ".py"

            # Block if resolved basename is a patch file
            if requested_basename.endswith(".patch.py"):
                print(f"[BLOCKED] '{feature_name}' — resolved to patch file: {requested_basename}")
                continue

            # === STRICT MATCH ONLY ===
            # 1. Exact basename match
            matched_path = norm_map.get(requested_basename)

            # 2. Strict contains match — must be unambiguous
            if not matched_path:
                candidates = [
                    full_path for key, full_path in norm_map.items()
                    if requested_basename in key or key in requested_basename
                ]
                if len(candidates) == 1:
                    matched_path = candidates[0]
                    print(f"[MATCH] '{raw_file}' → '{matched_path}' (contains match)")
                elif len(candidates) > 1:
                    print(f"[SKIP] '{feature_name}' — ambiguous match for '{raw_file}'")
                    continue
                else:
                    print(f"[SKIP] '{feature_name}' — no match for '{raw_file}'")
                    continue

            # === PROTECTION CHECK ===
            rel_path = self._to_relative(matched_path, project_root)

            if rel_path in self.PROTECTED_FILES:
                print(f"[BLOCKED] Protected file: {rel_path}")
                continue

            if not os.path.isfile(matched_path):
                print(f"[SKIP] File does not exist on disk: {matched_path}")
                continue

            safe.append({
                "feature": feature_name,
                "file": matched_path,
                "reason": item.get("reason", "")
            })

        print(f"\n[OK] {len(safe)} / {len(capabilities)} features passed validation\n")
        return safe

    # ======================
    # PATH HELPERS
    # ======================
    def _normalize_path(self, path: str, project_root: str = "") -> str:
        path = path.replace("\\", "/")
        if project_root and not os.path.isabs(path):
            path = os.path.join(project_root, path)
        return os.path.normpath(path)

    def _to_relative(self, full_path: str, project_root: str) -> str:
        if project_root:
            try:
                rel = os.path.relpath(full_path, project_root)
                return rel.replace("\\", "/")
            except ValueError:
                pass
        return os.path.basename(full_path)

    # ======================
    # CLEAN JSON
    # ======================
    def _clean_json(self, text: str) -> list:
        try:
            match = re.search(r"\[.*\]", text, re.DOTALL)
            if match:
                text = match.group(0)

            text = re.sub(r"```(?:json|python|py)?", "", text).strip()
            text = text.replace("```", "").strip()

            return json.loads(text)

        except Exception as e:
            print(f"[WARN] JSON parse failed: {e}")
            print(text[:300])
            return []
