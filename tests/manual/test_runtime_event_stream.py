from core.runtime.runtime_event_stream import (
    RuntimeEventStream
)

print(
    "STARTING EVENT STREAM TEST"
)

stream = RuntimeEventStream()

stream.emit(
    "runtime_started",
    {
        "runtime_id": "rt_001"
    }
)

stream.emit(
    "runtime_completed",
    {
        "runtime_id": "rt_001"
    }
)

print()
print("ALL EVENTS")
print(
    stream.get_events()
)

print()
print("FILTERED")
print(
    stream.filter_events(
        "runtime_completed"
    )
)

print()
print("SUMMARY")
print(
    stream.summary()
)