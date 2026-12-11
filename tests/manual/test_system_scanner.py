from core.system.system_scanner import (
    SystemScanner
)

from core.system.scan_policy import (
    ScanPolicy
)

from core.system.scan_checkpoint import (
    ScanCheckpoint
)


print(
    "STARTING SYSTEM SCANNER TEST"
)

checkpoint = ScanCheckpoint()

checkpoint.clear()

policy = ScanPolicy(
    allowed_roots=[
        r"tests/datasets/test_pipeline"
    ]
)

scanner = SystemScanner(
    policy=policy,
    checkpoint=checkpoint,
)

# ---------------------------------------------------------
# FIRST SCAN
# ---------------------------------------------------------

print()
print("=" * 50)
print("FIRST SCAN")

result = scanner.scan_all()

print()
print("SCAN RESULT")
print(result)

print()
print("CHECKPOINT AFTER FIRST SCAN")
print(checkpoint.summary())

# ---------------------------------------------------------
# SECOND SCAN
# ---------------------------------------------------------

print()
print("=" * 50)
print("SECOND SCAN")

result2 = scanner.scan_all()

print()
print("SCAN RESULT")
print(result2)

print()
print("CHECKPOINT AFTER SECOND SCAN")
print(checkpoint.summary())