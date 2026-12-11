import time


class ContextWindow:

    def __init__(self):

        self.window = []

        print(
            "[ContextWindow] Ready"
        )

    # ---------------------------------------------------------
    # ADD CONTEXT
    # ---------------------------------------------------------

    def add(
        self,
        role: str,
        content: str,
    ):

        self.window.append({
            "role": role,
            "content": content,
            "timestamp": time.time(),
        })

        # rolling context limit
        self.window = self.window[-20:]

    # ---------------------------------------------------------
    # GET WINDOW
    # ---------------------------------------------------------

    def get_window(
        self,
        limit: int = 10,
    ) -> list:

        return self.window[-limit:]

    # ---------------------------------------------------------
    # BUILD CONTEXT TEXT
    # ---------------------------------------------------------

    def build_context_text(
        self,
        limit: int = 10,
    ) -> str:

        entries = self.get_window(
            limit=limit
        )

        lines = []

        for item in entries:

            role = item.get(
                "role",
                "unknown"
            )

            content = item.get(
                "content",
                ""
            )

            lines.append(
                f"[{role}] {content}"
            )

        return "\n".join(lines)

    # ---------------------------------------------------------
    # CLEAR
    # ---------------------------------------------------------

    def clear(self):

        self.window = []

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "entries":
                len(self.window)
        }