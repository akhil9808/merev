from __future__ import annotations

import re


_SEQUENCE_SEPARATOR_RE = re.compile(
    r"\s+(?:then|after\s+that|next|finally)\s+",
    re.IGNORECASE,
)

_FILE_CREATE_RE = re.compile(
    r"(?is)"
    r"\b(?:create|make)\s+"
    r"(?:a\s+)?file\s+"
    r"(?:named\s+|called\s+)?"
    r"(?P<path>[^\s,]+?)\s+"
    r"(?:with|containing)\s+"
    r"(?:exact(?:ly)?\s+)?"
    r"(?:this\s+)?content\s*:\s*"
    r"(?P<content>.*?)"
    r"(?="
    r"\s+(?:then|after\s+that|next|finally)\b"
    r"|"
    r"$"
    r")"
)

_FILE_WRITE_RE = re.compile(
    r"(?is)"
    r"\b(?:write|put)\s+"
    r"(?P<content>.*?)\s+"
    r"\b(?:into|to)\s+"
    r"(?:the\s+)?file\s+"
    r"(?P<path>[^\s,]+)"
)

_FILE_READ_RE = re.compile(
    r"(?is)"
    r"\b(?:read|open|load)\s+"
    r"(?:the\s+)?file(?:\s+named|\s+called)?\s+"
    r"(?P<path>[^\s,]+)"
)

_READ_THE_FILE_RE = re.compile(
    r"(?is)\b(?:read|open|load)\s+the\s+file\b"
)

_SUMMARY_RE = re.compile(
    r"(?is)\b(?:summari[sz]e)\b"
)

_PATH_RE = re.compile(
    r"(?is)\b(?:tell|give)\s+me\s+"
    r"(?:the\s+)?(?:full\s+)?path\b"
)


class GoalDecomposer:

    def _decompose_explicit_file_workflow(
        self,
        goal: str,
    ) -> list[str] | None:
        """
        Deterministically decompose an explicit filesystem workflow.

        This handles user-authored sequencing such as:

            Create file X with exact content: Y.
            Then read the file, summarize its content, and tell me the path.

        The method only activates when all relevant workflow markers
        are present. Unknown/general goals continue through the existing
        decomposition logic.
        """
        import re

        if not isinstance(goal, str):
            return None

        source = " ".join(
            goal.strip().split()
        )

        lower = source.lower()

        has_file = bool(
            re.search(
                r"\bfile\b",
                lower,
            )
        )

        has_create = bool(
            re.search(
                r"\b(create|make)\b",
                lower,
            )
        )

        has_read = bool(
            re.search(
                r"\bread\b",
                lower,
            )
        )

        has_summary = bool(
            re.search(
                r"\b(summarize|summarise|summary)\b",
                lower,
            )
        )

        has_path = bool(
            re.search(
                r"\b(full\s+path|file\s+path|path)\b",
                lower,
            )
        )

        if not (
            has_file
            and has_create
            and has_read
            and has_summary
            and has_path
        ):
            return None

        # Extract the filename once. The same filename is propagated
        # deterministically into later clauses.
        filename_match = re.search(
            r"\bfile\s+(?:named|called)\s+([A-Za-z0-9._-]+)",
            source,
            flags=re.IGNORECASE,
        )

        if filename_match is None:
            filename_match = re.search(
                r"\bfile\s+([A-Za-z0-9._-]+\.[A-Za-z0-9_-]+)",
                source,
                flags=re.IGNORECASE,
            )

        if filename_match is None:
            return None

        filename = filename_match.group(1).strip()

        # Exact content must remain byte/content authoritative.
        exact_match = re.search(
            r"\bexact\s+content\s*:\s*(.*?)"
            r"(?=\.\s*(?:Then|Read|Summar|And\s+tell|Tell|$))",
            source,
            flags=re.IGNORECASE,
        )

        if exact_match is None:
            exact_match = re.search(
                r"\bexact(?:ly)?\s+this\s+content\s*:\s*(.*?)"
                r"(?=\.\s*(?:Then|Read|Summar|And\s+tell|Tell|$))",
                source,
                flags=re.IGNORECASE,
            )

        content = None

        if exact_match is not None:
            content = exact_match.group(1)

        if content is not None:
            first_step = (
                f"Create file named {filename} "
                f"with exact content: {content}."
            )
        else:
            first_step = (
                f"Create file named {filename}"
            )

        steps = [first_step]

        # Locate the explicit tail after the first create clause.
        tail_match = re.search(
            r"\.\s*(?:Then\s+)?(.+)$",
            source,
            flags=re.IGNORECASE,
        )

        if tail_match is None:
            return steps

        tail = tail_match.group(1).strip()

        # Explicit read clause.
        if has_read:
            steps.append(
                f"Read file {filename}"
            )

        # Explicit summary clause.
        if has_summary:
            steps.append(
                f"Summarize file content from {filename}"
            )

        # Explicit path-report clause.
        if has_path:
            steps.append(
                f"Report full path of {filename}"
            )

        # Require genuine multi-step decomposition. If only the first
        # action was discovered, this helper should not hijack normal
        # planning.
        if len(steps) < 2:
            return None

        return steps

    def __init__(self):
        self.templates = {
            "ai os": [
                "Improve memory systems",
                "Expand cognition architecture",
                "Improve planning systems",
                "Enhance autonomous learning",
                "Strengthen reasoning engine",
            ],
            "memory": [
                "Improve retrieval ranking",
                "Expand episodic memory",
                "Improve memory reflection",
            ],
            "agent": [
                "Improve task execution",
                "Enhance planning",
                "Expand autonomous reasoning",
            ],
        }

        print("[GoalDecomposer] Ready")

    def decompose(self, goal: str) -> list:
        """
        # FIX-09 explicit filesystem workflow hook
        explicit_steps = self._decompose_explicit_file_workflow(
            goal
        )
        if explicit_steps is not None:
            return explicit_steps

        Canonical goal-preserving decomposition.

        Never invents unrelated work for an unknown goal.
        """

        if not isinstance(goal, str):
            raise TypeError("goal must be a string")

        normalized_goal = goal.strip()

        if not normalized_goal:
            raise ValueError("goal must not be empty")

        file_tasks = self._decompose_file_workflow(
            normalized_goal
        )

        if file_tasks:
            return file_tasks

        sequence_tasks = self._split_explicit_sequence(
            normalized_goal
        )

        if len(sequence_tasks) > 1:
            return sequence_tasks

        # The critical invariant:
        # An unsupported/unknown goal remains the goal itself.
        return [normalized_goal]

    def _decompose_file_workflow(
        self,
        goal: str,
    ) -> list:

        create_match = _FILE_CREATE_RE.search(goal)
        write_match = _FILE_WRITE_RE.search(goal)

        path = None
        content = None
        tasks = []

        if create_match:
            path = create_match.group("path").strip()
            content = create_match.group("content")

            tasks.append(
                f"Create file {path} with exact content: {content}"
            )

        elif write_match:
            path = write_match.group("path").strip()
            content = write_match.group("content")

            tasks.append(
                f"Write exact content to file {path}: {content}"
            )

        if not path:
            return []

        read_match = _FILE_READ_RE.search(goal)

        if read_match:
            read_path = read_match.group("path").strip()
            tasks.append(
                f"Read file {read_path}"
            )

        elif _READ_THE_FILE_RE.search(goal):
            tasks.append(
                f"Read file {path}"
            )

        if _SUMMARY_RE.search(goal):
            tasks.append(
                f"Summarize file content from {path}"
            )

        if _PATH_RE.search(goal):
            tasks.append(
                f"Report full path of {path}"
            )

        return self._deduplicate(tasks)

    def _split_explicit_sequence(
        self,
        goal: str,
    ) -> list:

        pieces = _SEQUENCE_SEPARATOR_RE.split(goal)

        cleaned = []

        for piece in pieces:
            value = piece.strip(" \t\r\n,;")

            value = re.sub(
                r"^(?:and|also)\s+",
                "",
                value,
                flags=re.IGNORECASE,
            ).strip()

            if value:
                cleaned.append(value)

        return self._deduplicate(cleaned)

    @staticmethod
    def _deduplicate(tasks: list) -> list:
        result = []

        for task in tasks:
            if task not in result:
                result.append(task)

        return result

    def summary(self) -> dict:
        return {
            "templates": len(self.templates),
            "goal_preserving_fallback": True,
            "explicit_sequence_decomposition": True,
            "filesystem_workflow_decomposition": True,
        }
