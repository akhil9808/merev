from core.runtime.patch_manager import (
    PatchManager
)

print("STARTING PATCH TEST")

manager = PatchManager()

original = """
def hello():
    print("hello")
"""

modified = """
def hello():
    print("hello world")
"""

patch = manager.create_patch(
    original,
    modified,
    "hello_update"
)

print("\nPATCH CREATED")
print(patch)

patch_content = manager.read_patch(
    patch["patch_path"]
)

print("\nPATCH CONTENT")
print(patch_content)

result = manager.apply_full_replacement(
    "tests/manual/patched_output.py",
    modified
)

print("\nAPPLY RESULT")
print(result)

print("\nPATCHES")
print(manager.list_patches())