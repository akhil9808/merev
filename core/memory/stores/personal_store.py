"""
Canonical Personal Store

Internal persistence component used by MemoryHub.

Responsibilities
----------------
- Persist personal and professional context.
- Persist user preferences and project context.
- Support automatic extraction of basic personal context.
- Produce compact personal context for memory recall.

This module is internal to the memory subsystem.
External callers should use MemoryHub instead.
"""

import copy
import json
import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


_DEFAULT_PERSONAL = {
    "personal": {},
    "professional": {},
    "preferences": {},
    "projects": {},
    "memories": [],

    "workspace_context": {},
    "project_context": {},
    "file_intelligence": {},
    "browser_context": {},
    "active_sessions": {},

    "_behavioral": {},
    "_multimodal": {},
    "_history": {},
    "_state": {},
}

_NOISE_EXACT = frozenset({
    "hi", "hello", "hey", "hiya", "yo", "sup", "good morning", "good afternoon",
    "good evening", "how are you", "thanks", "thank you", "thx", "ok", "okay",
    "cool", "great", "nice", "got it", "sure", "yes", "no", "bye", "goodbye",
    "test", "ping", "help",
})

_QUESTION_STARTERS = (
    "what ", "why ", "how ", "when ", "where ", "who ", "which ", "whose ",
    "can you", "could you", "would you", "will you", "do you", "did you",
    "are you", "is there", "list ", "show ", "tell me", "explain ",
    "summarize ", "summarise ", "research ", "investigate ", "find ",
    "open ", "close ", "create task", "add task", "delete ", "forget ",
    "check ", "audit ", "run ", "plan ",
)

_SECRET_PATTERN = re.compile(
    r"(?:\b(?:password|passcode|passwd|secret|api[_\s-]?key|access[_\s-]?token|auth[_\s-]?token|bearer|private[_\s-]?key|ssn|social security|credit card|cvv)\b|sk-[a-z0-9]{12,}|ghp_[a-z0-9]{12,}|AIza[0-9A-Za-z\-_]{20,})",
    re.IGNORECASE,
)

_PROJECT_SCOPE_PATTERN = re.compile(
    r"\b(?:for this project|in this project|on this project|for this repo|in this repo|for the current project)\b",
    re.IGNORECASE,
)

_CORRECTION_PATTERN = re.compile(
    r"\b(?:actually|correction|update|instead|no longer|switched to|moved to|changed to|not anymore)\b",
    re.IGNORECASE,
)

_KNOWN_LANGUAGES = (
    "python", "javascript", "typescript", "rust", "go", "golang", "java",
    "c++", "c#", "ruby", "php", "kotlin", "swift", "sql",
)

_KNOWN_FRAMEWORKS = (
    "pytest", "unittest", "jest", "vitest", "playwright", "cypress",
    "fastapi", "django", "flask", "nextjs", "next.js", "react", "vue",
)

_INTERNAL_PREF_NOISE = frozenset({
    "runtime_test_token", "sovereign_token", "offline_key",
})

_AUTO_EXTRACT_PATTERNS = [
    ("personal", "name", r"\bmy name is ([^,.;!?]+?)(?:\s+and\b|[,.]|$)"),
    ("personal", "location", r"\b(?:i live in|i am based in|i'm based in) ([^,.;!?]+?)(?:\s+and\b|[,.]|$)"),
    ("professional", "goal", r"\bmy (?:long[- ]term )?goal is ([^,.;!?]+?)(?:[,.]|$)"),
    ("professional", "job", r"\bi work as (?:an? )?([^,.;!?]+?)(?:[,.]|$)"),
    ("preferences", "likes", r"\bi like ([^,.;!?]+?)(?:[,.]|$)"),
]


def _ensure_dir(path: str) -> None:
    folder = os.path.dirname(path)

    if folder:
        os.makedirs(
            folder,
            exist_ok=True,
        )


class PersonalStore:
    """
    Internal persistent store for personal context.

    This class is owned by MemoryHub and is not part of
    Nexora's public memory API.
    """

    def __init__(self, path: str):
        self.path = path

        _ensure_dir(path)

    def _load(self):
        try:
            with open(
                self.path,
                "r",
                encoding="utf-8",
            ) as file:
                return json.load(file)

        except Exception:
            return copy.deepcopy(_DEFAULT_PERSONAL)

    def _save(self, data):
        try:
            with open(
                self.path,
                "w",
                encoding="utf-8",
            ) as file:
                json.dump(
                    data,
                    file,
                    indent=4,
                )

        except Exception as exc:
            print(
                f"[MemoryHub] Personal save failed: {exc}"
            )

    def get(
        self,
        category,
        key=None,
    ):
        data = self._load()

        if key is None:
            return data.get(
                category,
                {},
            )

        return data.get(
            category,
            {},
        ).get(key)

    def set(
        self,
        category,
        key,
        value,
    ):
        data = self._load()

        if category not in data:
            data[category] = {}

        data[category][key] = value

        self._save(data)

    @staticmethod
    def _normalize_text(text: str) -> str:
        return re.sub(r"\W+", " ", (text or "").lower()).strip()

    @staticmethod
    def _is_noise_or_question(text: str) -> bool:
        clean = (text or "").strip()
        if not clean or len(clean) < 6:
            return True
        lower = clean.lower().rstrip("!. ")
        if lower in _NOISE_EXACT:
            return True
        if clean.endswith("?"):
            return True
        if any(lower.startswith(q) for q in _QUESTION_STARTERS):
            return True
        return False

    @staticmethod
    def _contains_sensitive_secret(text: str) -> bool:
        return bool(_SECRET_PATTERN.search(text or ""))

    def _record_memory_entry(
        self,
        data: Dict[str, Any],
        content: str,
        category: str,
        scope: str = "global",
        confidence: str = "confirmed",
        supersede_previous: bool = False,
        slot_key: Optional[str] = None,
    ) -> str:
        """Adds or updates a concise memory entry with duplicate & scope checks.
        Returns: 'saved', 'updated', or 'duplicate'.
        """
        memories: List[Dict[str, Any]] = data.setdefault("memories", [])
        norm_new = self._normalize_text(content)
        if not norm_new:
            return "duplicate"
        new_tokens = set(norm_new.split())

        for item in memories:
            if item.get("status", "active") != "active":
                continue
            if item.get("scope", "global") != scope:
                continue
            norm_old = self._normalize_text(item.get("content", ""))
            if norm_old == norm_new:
                return "duplicate"
            old_tokens = set(norm_old.split())
            if old_tokens and new_tokens:
                jaccard = len(old_tokens & new_tokens) / len(old_tokens | new_tokens)
                if jaccard >= 0.85:
                    return "duplicate"

        updated = False
        if supersede_previous:
            for item in memories:
                if item.get("status", "active") != "active":
                    continue
                if item.get("scope", "global") != scope:
                    continue
                if slot_key and item.get("slot_key") == slot_key:
                    item["status"] = "superseded"
                    item["superseded_at"] = datetime.now(timezone.utc).isoformat()
                    updated = True
                elif not slot_key and item.get("category") == category:
                    item["status"] = "superseded"
                    item["superseded_at"] = datetime.now(timezone.utc).isoformat()
                    updated = True

        memories.append({
            "content": content.strip(),
            "category": category,
            "scope": scope,
            "slot_key": slot_key,
            "confidence": confidence,
            "status": "active",
            "updated_at": datetime.now(timezone.utc).isoformat(),
        })
        # Bound memory list to most recent 100 entries
        if len(memories) > 100:
            data["memories"] = memories[-100:]
        return "updated" if updated else "saved"

    def capture_natural(self, text: str, project_scope: Optional[str] = None) -> Dict[str, Any]:
        """Selectively extracts durable facts/preferences/projects/decisions without LLM calls."""
        result: Dict[str, Any] = {"saved": [], "updated": [], "skipped_duplicates": [], "rejected_reason": None}
        raw = (text or "").strip()
        if not raw:
            result["rejected_reason"] = "empty"
            return result
        if self._contains_sensitive_secret(raw):
            result["rejected_reason"] = "sensitive_secret"
            return result
        if self._is_noise_or_question(raw):
            result["rejected_reason"] = "noise_or_question"
            return result

        data = self._load()
        changed = False
        is_correction = bool(_CORRECTION_PATTERN.search(raw))
        is_project_scoped = bool(_PROJECT_SCOPE_PATTERN.search(raw))
        active_proj = project_scope or (data.get("projects") or {}).get("current_project") or "current_project"
        scope_label = f"project:{active_proj}" if is_project_scoped else "global"

        def _set_kv(cat: str, k: str, v: str, desc: str) -> None:
            nonlocal changed
            clean_v = v.strip().rstrip(".")
            if not clean_v:
                return
            if is_project_scoped:
                pctx = data.setdefault("project_context", {}).setdefault(active_proj, {})
                old_v = pctx.get(k)
                if old_v and self._normalize_text(str(old_v)) == self._normalize_text(clean_v):
                    result["skipped_duplicates"].append(desc)
                    return
                pctx[k] = clean_v
                status = self._record_memory_entry(
                    data, f"[{active_proj}] {desc}", cat,
                    scope=scope_label, supersede_previous=bool(old_v or is_correction), slot_key=k,
                )
            else:
                bucket = data.setdefault(cat, {})
                old_v = bucket.get(k)
                if old_v and self._normalize_text(str(old_v)) == self._normalize_text(clean_v):
                    result["skipped_duplicates"].append(desc)
                    return
                bucket[k] = clean_v
                status = self._record_memory_entry(
                    data, desc, cat,
                    scope="global", supersede_previous=bool(old_v or is_correction), slot_key=k,
                )
            if status == "duplicate":
                result["skipped_duplicates"].append(desc)
            elif status == "updated":
                result["updated"].append(desc)
                changed = True
            else:
                result["saved"].append(desc)
                changed = True

        # Split multi-clause sentences carefully
        clauses = re.split(r"(?<=[.!])\s+|\s*;\s*|\s+\band\b(?=\s+(?:i|my|we|actually)\b)", raw, flags=re.IGNORECASE)
        for clause in clauses:
            c = clause.strip()
            if not c or self._is_noise_or_question(c):
                continue

            # 1. Core profile patterns
            for category, key, pattern in _AUTO_EXTRACT_PATTERNS:
                m = re.search(pattern, c, re.IGNORECASE)
                if m:
                    val = m.group(1).strip()
                    if key == "likes" and any(w in val.lower() for w in ("to know", "to ask", "to check")):
                        continue
                    _set_kv(category, key, val, f"{key.replace('_', ' ').title()}: {val}")

            # 2. Ongoing projects
            proj_m = re.search(
                r"\b(?:my current project is|my project is|i(?:'m| am) working on|we(?:'re| are) building|i(?:'m| am) building)\s+([^,.;!?]+?)(?:\s+(?:using|with|in)\b|[,.]|$)",
                c, re.IGNORECASE,
            )
            if proj_m:
                proj_val = proj_m.group(1).strip()
                if proj_val and len(proj_val) >= 2:
                    _set_kv("projects", "current_project", proj_val, f"Current project: {proj_val}")

            # 3. Language preference
            lang_m = re.search(
                r"\b(?:i prefer|i mainly code in|i mostly use|my preferred language is|i switched to)\s+(?:using\s+)?(" + "|".join(re.escape(l) for l in _KNOWN_LANGUAGES) + r")\b",
                c, re.IGNORECASE,
            )
            if lang_m:
                lang_val = lang_m.group(1).strip()
                _set_kv("preferences", "preferred_language", lang_val, f"Preferred language: {lang_val}")

            # 4. Testing / tool framework preference
            fw_m = re.search(
                r"\b(?:i prefer|i use|we use|i switched to)\s+(" + "|".join(re.escape(f) for f in _KNOWN_FRAMEWORKS) + r")\b(?:\s+for\s+([^,.;!?]+))?",
                c, re.IGNORECASE,
            )
            if fw_m:
                fw_val = fw_m.group(1).strip()
                purpose = (fw_m.group(2) or "").strip()
                desc = f"Uses {fw_val}" + (f" for {purpose}" if purpose else "")
                _set_kv("preferences", "testing_framework" if "test" in purpose.lower() or fw_val.lower() in ("pytest", "unittest", "jest", "vitest") else "preferred_tools", fw_val, desc)

            # 4b. Curated "my preferred <slot> is <val>" (e.g., editor, ide, browser, shell, database, tool)
            slot_pref_m = re.search(
                r"\bmy\s+preferred\s+(editor|ide|browser|shell|terminal|database|framework|tool|theme|model|os)\s+is\s+([^,.;!?]+?)(?:\s+(?:for this project|in this project|on this project)\b|[,.]|$)",
                c, re.IGNORECASE,
            )
            if slot_pref_m and not lang_m:
                slot_name = slot_pref_m.group(1).strip().lower()
                sval = re.sub(r"\s+now$", "", slot_pref_m.group(2).strip(), flags=re.IGNORECASE).strip()
                if sval and len(sval) >= 2:
                    _set_kv("preferences", f"preferred_{slot_name}", sval, f"Preferred {slot_name}: {sval}")

            # 5. General preference ("I prefer <X>" when not already captured as language/framework)
            if not lang_m and not fw_m and not slot_pref_m:
                pref_m = re.search(
                    r"\b(?:i prefer|my preference is)\s+([^,.;!?]+?)(?:\s+(?:for this project|in this project|on this project)\b|[,.]|$)",
                    c, re.IGNORECASE,
                )
                if pref_m:
                    pval = pref_m.group(1).strip()
                    if pval and len(pval) >= 3 and not any(w in pval.lower() for w in ("to ask", "to see", "not to")):
                        _set_kv("preferences", "likes", pval, f"Preference: {pval}")

            # 6. Decisions & technical environment details
            dec_m = re.search(r"\b(?:i decided to|we decided to|decision:)\s+([^,.;!?]+)", c, re.IGNORECASE)
            if dec_m:
                dval = dec_m.group(1).strip()
                status = self._record_memory_entry(
                    data, f"Decision: {dval}", "decisions",
                    scope=scope_label, supersede_previous=is_correction,
                )
                if status == "saved":
                    result["saved"].append(f"Decision: {dval}")
                    changed = True
                elif status == "updated":
                    result["updated"].append(f"Decision: {dval}")
                    changed = True
                else:
                    result["skipped_duplicates"].append(f"Decision: {dval}")

            env_m = re.search(r"\b(?:i work on|my os is|i use)\s+(windows(?:\s+\d+)?|linux|ubuntu|macos|mac os)\b", c, re.IGNORECASE)
            if env_m:
                eval_ = env_m.group(1).strip()
                _set_kv("preferences", "environment", eval_, f"Environment: {eval_}")

            # 7. Location update ("I moved to <Place>" / "Actually, I switched to <Place>")
            loc_upd_m = re.search(
                r"\b(?:[Ii] moved to|[Ii] relocated to|[Ii] switched to)\s+([A-Z][a-zA-Z\s]{1,30}?)(?:[,.]|$)",
                c,
            )
            if loc_upd_m and not lang_m and not fw_m:
                loc_val = loc_upd_m.group(1).strip()
                if "moved to" in c.lower() or "relocated to" in c.lower() or (data.get("personal") or {}).get("location"):
                    _set_kv("personal", "location", loc_val, f"Location: {loc_val}")

        if changed:
            self._save(data)
        return result

    def auto_extract(self, text):
        self.capture_natural(text)

    def forget(self, target: str) -> Dict[str, Any]:
        """Removes or marks deleted personal memories matching target."""
        norm_target = self._normalize_text(target)
        if not norm_target:
            return {"removed": []}
        target_tokens = set(norm_target.split()) - {"my", "the", "that", "a", "an", "about", "preference", "memory", "memories", "for"}
        if not target_tokens:
            return {"removed": []}

        data = self._load()
        removed: List[str] = []

        for cat in ("personal", "professional", "preferences", "projects"):
            bucket = data.get(cat, {})
            if not isinstance(bucket, dict):
                continue
            for k in list(bucket.keys()):
                if k in _INTERNAL_PREF_NOISE:
                    continue
                kv_tokens = set(self._normalize_text(f"{k} {bucket[k]}").split())
                if target_tokens & kv_tokens:
                    removed.append(f"{cat}.{k}={bucket[k]}")
                    del bucket[k]

        pctx = data.get("project_context", {})
        if isinstance(pctx, dict):
            for proj_name, pbucket in list(pctx.items()):
                if not isinstance(pbucket, dict):
                    continue
                for k in list(pbucket.keys()):
                    kv_tokens = set(self._normalize_text(f"{proj_name} {k} {pbucket[k]}").split())
                    if target_tokens & kv_tokens:
                        removed.append(f"project:{proj_name}.{k}={pbucket[k]}")
                        del pbucket[k]

        memories = data.get("memories", [])
        if isinstance(memories, list):
            kept = []
            for item in memories:
                mtokens = set(self._normalize_text(item.get("content", "")).split())
                if item.get("status", "active") == "active" and (target_tokens & mtokens):
                    removed.append(item.get("content", ""))
                else:
                    kept.append(item)
            data["memories"] = kept

        if removed:
            self._save(data)
        return {"removed": removed}

    def get_relevant_context(self, query: str, limit: int = 5) -> str:
        """Returns compact, relevance-bounded personal memories for a query without dumping unrelated noise."""
        data = self._load()
        q_tokens = set(self._normalize_text(query).split()) - {
            "what", "is", "my", "do", "i", "the", "a", "an", "for", "in", "on", "to", "of", "which", "use", "prefer", "should", "we",
        }
        broad_profile = any(
            p in (query or "").lower()
            for p in ("about me", "who am i", "my profile", "my preferences", "what do you know")
        )

        candidates: List[tuple[int, str]] = []
        personal = data.get("personal", {})
        professional = data.get("professional", {})
        preferences = data.get("preferences", {})
        projects = data.get("projects", {})
        pctx = data.get("project_context", {})
        memories = data.get("memories", [])

        def _add(label: str, val: Any, base_score: int = 0) -> None:
            if not val:
                return
            txt = f"{label}: {val}"
            tokens = set(self._normalize_text(txt).split())
            overlap = len(q_tokens & tokens) if q_tokens else 0
            score = overlap * 3 + base_score
            if broad_profile or overlap > 0 or base_score > 0:
                candidates.append((score, txt))

        _add("User", personal.get("name"), base_score=1 if broad_profile else 0)
        _add("Location", personal.get("location"))
        _add("Role", professional.get("job"))
        _add("Goal", professional.get("goal"))
        _add("Current Project", projects.get("current_project"), base_score=1 if "project" in (query or "").lower() else 0)

        for k, v in preferences.items():
            if k in _INTERNAL_PREF_NOISE or k.startswith(("beta_", "user_pref_runtime")):
                continue
            _add(k.replace("_", " ").title(), v)

        if isinstance(pctx, dict):
            for proj_name, pbucket in pctx.items():
                if isinstance(pbucket, dict):
                    for k, v in pbucket.items():
                        _add(f"[{proj_name}] {k.replace('_', ' ').title()}", v)

        if isinstance(memories, list):
            for item in memories:
                if item.get("status", "active") != "active":
                    continue
                content = item.get("content", "")
                tokens = set(self._normalize_text(content).split())
                overlap = len(q_tokens & tokens) if q_tokens else 0
                if broad_profile or overlap > 0:
                    candidates.append((overlap * 3 + 1, content))

        # Deduplicate while preserving highest score
        best: Dict[str, int] = {}
        for sc, txt in candidates:
            if sc > best.get(txt, -1):
                best[txt] = sc
        ranked = sorted(best.items(), key=lambda x: x[1], reverse=True)[:limit]
        out = ". ".join(txt for txt, _ in ranked if txt)
        return out[:600]

    def get_dossier_items(
        self,
        query: str,
        include_history: bool = False,
        project_scope: Optional[str] = None,
        limit: int = 8,
    ) -> List[Dict[str, Any]]:
        """
        Returns structured, relevance-ranked personal/project/decision items for dossier assembly.
        Preserves scope separation, active vs superseded distinction, and excludes unrelated projects.
        """
        data = self._load()
        q_lower = (query or "").lower()
        q_tokens = set(self._normalize_text(query).split()) - {
            "what", "is", "my", "do", "i", "the", "a", "an", "for", "in", "on", "to",
            "of", "which", "use", "prefer", "should", "we", "about", "tell", "me", "and",
            "are", "how", "can", "you", "with", "from", "our", "earlier", "previous",
        }
        broad_profile = any(
            p in q_lower
            for p in ("about me", "who am i", "my profile", "my preferences", "what do you know about me")
        )
        broad_project = "project" in q_lower or bool(project_scope)

        # Detect which project (if any) the query targets to enforce project boundaries
        pctx = data.get("project_context", {})
        current_proj = (data.get("projects") or {}).get("current_project")
        target_project: Optional[str] = project_scope
        if not target_project and isinstance(pctx, dict):
            for proj_name in pctx.keys():
                p_norm = self._normalize_text(proj_name)
                if p_norm and (p_norm in self._normalize_text(query) or (set(p_norm.split()) & q_tokens)):
                    target_project = proj_name
                    break
        if not target_project and broad_project and current_proj:
            target_project = current_proj

        items: List[Dict[str, Any]] = []
        seen_norm: set[str] = set()

        def _push(
            content: str,
            category: str,
            scope: str = "global",
            status: str = "active",
            confidence: str = "confirmed",
            updated_at: str = "",
            base_score: float = 0.0,
            slot_key: Optional[str] = None,
        ) -> None:
            if not content:
                return
            norm = self._normalize_text(content)
            if not norm or norm in seen_norm:
                return
            tokens = set(norm.split())
            overlap = len(q_tokens & tokens) if q_tokens else 0
            score = overlap * 2.0 + base_score
            if score <= 0.0:
                return
            seen_norm.add(norm)
            items.append({
                "content": content,
                "category": category,
                "scope": scope,
                "status": status,
                "confidence": confidence,
                "updated_at": updated_at,
                "slot_key": slot_key,
                "score": round(score, 3),
            })

        personal = data.get("personal", {})
        professional = data.get("professional", {})
        preferences = data.get("preferences", {})

        _push(f"User: {personal['name']}" if personal.get("name") else "", "personal_fact", base_score=1.0 if broad_profile else 0.0)
        _push(f"Location: {personal['location']}" if personal.get("location") else "", "personal_fact", base_score=0.5 if broad_profile else 0.0)
        _push(f"Role: {professional['job']}" if professional.get("job") else "", "personal_fact", base_score=0.5 if broad_profile else 0.0)
        _push(f"Goal: {professional['goal']}" if professional.get("goal") else "", "goal", base_score=0.8 if broad_profile else 0.0)
        if current_proj and (not target_project or self._normalize_text(current_proj) == self._normalize_text(target_project)):
            _push(f"Current Project: {current_proj}", "project", base_score=1.5 if broad_project else 0.0)

        for k, v in preferences.items():
            if k in _INTERNAL_PREF_NOISE or k.startswith(("beta_", "user_pref_runtime")):
                continue
            _push(f"{k.replace('_', ' ').title()}: {v}", "preference", scope="global", base_score=0.6 if broad_profile else 0.0, slot_key=k)

        # Scope-isolated project_context: only include the targeted project
        if isinstance(pctx, dict) and target_project:
            for proj_name, pbucket in pctx.items():
                if self._normalize_text(proj_name) != self._normalize_text(target_project):
                    continue
                if isinstance(pbucket, dict):
                    for k, v in pbucket.items():
                        _push(
                            f"[{proj_name}] {k.replace('_', ' ').title()}: {v}",
                            "project_context",
                            scope=f"project:{proj_name}",
                            base_score=1.8 if broad_project else 0.5,
                            slot_key=k,
                        )

        memories = data.get("memories", [])
        if isinstance(memories, list):
            for m in memories:
                status = m.get("status", "active")
                if status == "superseded" and not include_history:
                    continue
                scope = m.get("scope", "global")
                if scope.startswith("project:"):
                    proj_part = scope.split(":", 1)[1]
                    if not target_project or self._normalize_text(proj_part) != self._normalize_text(target_project):
                        continue
                cat = m.get("category", "fact")
                mapped_cat = (
                    "historical" if status == "superseded"
                    else "decision" if cat == "decisions"
                    else "preference" if cat == "preferences"
                    else "project" if cat == "projects"
                    else "goal" if cat == "professional"
                    else "personal_fact"
                )
                content = m.get("content", "")
                b_sc = 1.0 if (broad_profile or (scope.startswith("project:") and broad_project)) else 0.0
                if mapped_cat == "decision" and ("decision" in q_lower or broad_project):
                    b_sc = max(b_sc, 1.2)
                if status == "superseded" and include_history:
                    b_sc = max(b_sc, 0.8)
                _push(
                    content,
                    mapped_cat,
                    scope=scope,
                    status=status,
                    confidence=m.get("confidence", "confirmed"),
                    updated_at=m.get("updated_at", ""),
                    base_score=b_sc,
                    slot_key=m.get("slot_key"),
                )

        items.sort(key=lambda x: x["score"], reverse=True)
        return items[:limit]

    def as_context_string(self):
        data = self._load()

        parts = []
        personal = data.get("personal", {})
        professional = data.get("professional", {})
        preferences = data.get("preferences", {})
        projects = data.get("projects", {})
        pctx = data.get("project_context", {})

        if personal.get("name"):
            parts.append(f"User: {personal['name']}")
        if personal.get("location"):
            parts.append(f"Location: {personal['location']}")
        if professional.get("job"):
            parts.append(f"Role: {professional['job']}")
        if professional.get("goal"):
            parts.append(f"Goal: {professional['goal']}")
        if projects.get("current_project"):
            parts.append(f"Current Project: {projects['current_project']}")
        if preferences.get("preferred_language"):
            parts.append(f"Preferred language: {preferences['preferred_language']}")
        if preferences.get("testing_framework"):
            parts.append(f"Testing framework: {preferences['testing_framework']}")
        if preferences.get("likes"):
            parts.append(f"Interests: {preferences['likes']}")
        if preferences.get("response_style"):
            parts.append(f"Response style: {preferences['response_style']}")
        if preferences.get("environment"):
            parts.append(f"Environment: {preferences['environment']}")

        if isinstance(pctx, dict):
            for proj_name, pbucket in pctx.items():
                if isinstance(pbucket, dict) and pbucket:
                    items = ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in pbucket.items())
                    parts.append(f"Project [{proj_name}]: {items}")

        memories = data.get("memories", [])
        if isinstance(memories, list):
            seen_norm = {self._normalize_text(p) for p in parts}
            for item in memories[-8:]:
                if item.get("status", "active") != "active":
                    continue
                content = item.get("content", "")
                if content and self._normalize_text(content) not in seen_norm:
                    parts.append(content)
                    seen_norm.add(self._normalize_text(content))

        return ". ".join(parts)
