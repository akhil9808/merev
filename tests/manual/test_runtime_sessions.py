from core.runtime.runtime_sessions import (
    RuntimeSessionManager
)

print(
    "STARTING SESSION TEST"
)

manager = RuntimeSessionManager()

session = manager.create_session(
    "research_pipeline"
)

print()
print("SESSION")
print(session)

manager.add_runtime(
    session["session_id"],
    "runtime_001",
)

manager.add_runtime(
    session["session_id"],
    "runtime_002",
)

print()
print("UPDATED SESSION")
print(
    manager.get_session(
        session["session_id"]
    )
)

print()
print("SUMMARY")
print(
    manager.summary()
)