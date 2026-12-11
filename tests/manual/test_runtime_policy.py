import os
import sys


sys.path.insert(
    0,
    os.path.abspath(
        os.path.join(
            os.path.dirname(__file__),
            "..",
            ".."
        )
    )
)


from core.runtime.permission_manager import (

    PermissionManager,

    AgentPermissions,

    READONLY_AGENT,

    BROWSER_AGENT,

    MEMORY_AGENT,

    CODE_AGENT,
)


# =========================================================
# HELPER
# =========================================================

def check(
    label,
    condition,
):

    status = (
        "PASS"
        if condition
        else "FAIL"
    )

    print(
        f"[{status}] {label}"
    )

    if not condition:

        raise AssertionError(
            label
        )


# =========================================================
# TEST
# =========================================================

if __name__ == "__main__":

    print(
        "STARTING PERMISSION MANAGER TEST"
    )

    manager = PermissionManager()

    # -----------------------------------------------------
    # REGISTER DEFAULTS
    # -----------------------------------------------------

    manager.register_permissions(
        READONLY_AGENT
    )

    manager.register_permissions(
        BROWSER_AGENT
    )

    manager.register_permissions(
        MEMORY_AGENT
    )

    manager.register_permissions(
        CODE_AGENT
    )

    agents = manager.list_agents()

    print(
        "REGISTERED AGENTS"
    )

    print(agents)

    check(
        "4 agents registered",
        len(agents) == 4
    )

    # -----------------------------------------------------
    # VALIDATE NETWORK
    # -----------------------------------------------------

    browser_network = (
        manager.validate_capability(
            "browser_agent",
            "allow_network"
        )
    )

    check(
        "Browser agent has network",
        browser_network
    )

    # -----------------------------------------------------
    # VALIDATE READONLY
    # -----------------------------------------------------

    readonly_write = (
        manager.validate_capability(
            "readonly_agent",
            "allow_file_write"
        )
    )

    check(
        "Readonly cannot write",
        readonly_write is False
    )

    # -----------------------------------------------------
    # VALIDATE CODE AGENT
    # -----------------------------------------------------

    code_patch = (
        manager.validate_capability(
            "code_agent",
            "allow_patch_apply"
        )
    )

    check(
        "Code agent can patch",
        code_patch
    )

    # -----------------------------------------------------
    # CUSTOM AGENT
    # -----------------------------------------------------

    custom = AgentPermissions(

        agent_name="research_agent",

        allow_network=True,

        allow_file_read=True,

        allow_file_write=False,
    )

    manager.register_permissions(
        custom
    )

    exists = manager.has_permissions(
        "research_agent"
    )

    check(
        "Custom agent registered",
        exists
    )

    # -----------------------------------------------------
    # REMOVE
    # -----------------------------------------------------

    removed = manager.remove_permissions(
        "research_agent"
    )

    check(
        "Custom agent removed",
        removed
    )

    exists_after = (
        manager.has_permissions(
            "research_agent"
        )
    )

    check(
        "Custom agent no longer exists",
        exists_after is False
    )

    # -----------------------------------------------------
    # SUMMARY
    # -----------------------------------------------------

    summary = manager.summary()

    print(
        "SUMMARY"
    )

    print(summary)

    check(
        "Summary contains readonly",
        "readonly_agent"
        in summary
    )

    print(
        "ALL TESTS PASSED"
    )