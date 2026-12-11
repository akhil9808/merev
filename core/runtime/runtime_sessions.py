import time
import uuid


class RuntimeSessionManager:

    def __init__(self):

        self._sessions = {}

        print(
            "[RuntimeSessionManager] Ready"
        )

    # ---------------------------------------------------------
    # CREATE SESSION
    # ---------------------------------------------------------

    def create_session(
        self,
        session_name,
        metadata=None,
    ):

        session_id = (
            f"session_"
            f"{uuid.uuid4().hex[:8]}"
        )

        session = {
            "session_id": session_id,
            "session_name": session_name,
            "created_at": time.time(),
            "metadata": metadata or {},
            "runtimes": [],
        }

        self._sessions[
            session_id
        ] = session

        return session

    # ---------------------------------------------------------
    # ADD RUNTIME
    # ---------------------------------------------------------

    def add_runtime(
        self,
        session_id,
        runtime_id,
    ):

        session = self._sessions.get(
            session_id
        )

        if not session:

            return False

        if runtime_id not in (
            session["runtimes"]
        ):

            session["runtimes"].append(
                runtime_id
            )

        return True

    # ---------------------------------------------------------
    # GET SESSION
    # ---------------------------------------------------------

    def get_session(
        self,
        session_id,
    ):

        return self._sessions.get(
            session_id
        )

    # ---------------------------------------------------------
    # LIST SESSIONS
    # ---------------------------------------------------------

    def list_sessions(self):

        return sorted(
            self._sessions.keys()
        )

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self):

        return {
            "sessions": len(
                self._sessions
            )
        }