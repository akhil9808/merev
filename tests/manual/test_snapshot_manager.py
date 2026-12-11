import os

from core.runtime.snapshot_manager import (
    SnapshotManager
)

print("STARTING SNAPSHOT TEST")

manager = SnapshotManager()

test_file = (
    "tests/manual/snapshot_test.txt"
)

with open(
    test_file,
    "w",
    encoding="utf-8"
) as f:

    f.write("ORIGINAL DATA")

snapshot = manager.create_snapshot(
    test_file,
    "snapshot_test"
)

print("\nSNAPSHOT CREATED")
print(snapshot)

with open(
    test_file,
    "w",
    encoding="utf-8"
) as f:

    f.write("MODIFIED DATA")

print("\nFILE MODIFIED")

restored = manager.restore_snapshot(
    snapshot["snapshot_path"],
    "tests/manual/restored_snapshot"
)

print("\nRESTORE RESULT")
print(restored)

print("\nSNAPSHOTS")
print(manager.list_snapshots())