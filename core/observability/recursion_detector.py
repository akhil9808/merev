import threading


class RecursionDetector:

    def __init__(
        self,
        max_depth: int = 8,
    ):

        self.max_depth = max_depth

        self._local = threading.local()

    # ---------------------------------------------------------
    # ENTER
    # ---------------------------------------------------------

    def enter(
        self,
        name: str,
    ):

        if not hasattr(
            self._local,
            "stack"
        ):

            self._local.stack = []

        stack = self._local.stack

        stack.append(name)

        if len(stack) > self.max_depth:

            raise RuntimeError(
                "[RecursionDetector] "
                f"Max depth exceeded: "
                f"{' -> '.join(stack)}"
            )

        if stack.count(name) > 1:

            raise RuntimeError(
                "[RecursionDetector] "
                f"Recursive loop detected: "
                f"{' -> '.join(stack)}"
            )

    # ---------------------------------------------------------
    # EXIT
    # ---------------------------------------------------------

    def exit(self):

        if hasattr(
            self._local,
            "stack"
        ):

            if self._local.stack:

                self._local.stack.pop()

    # ---------------------------------------------------------
    # STACK
    # ---------------------------------------------------------

    def stack(self):

        if hasattr(
            self._local,
            "stack"
        ):

            return list(
                self._local.stack
            )

        return []