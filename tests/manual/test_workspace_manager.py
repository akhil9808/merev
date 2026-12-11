from core.runtime.workspace_manager import (
    WorkspaceManager
)

print("STARTING WORKSPACE TEST")

manager = WorkspaceManager()

workspace = manager.create_task_workspace(
    "semantic_search"
)

print("\nWORKSPACE CREATED")
print(workspace)

print("\nACTIVE WORKSPACES")
print(manager.list_active_workspaces())

task_id = workspace["task_id"]

print("\nMARK COMPLETED")
print(manager.mark_completed(task_id))

print("\nDELETE WORKSPACE")
print(manager.delete_workspace(task_id))

print("\nFINAL ACTIVE")
print(manager.list_active_workspaces())