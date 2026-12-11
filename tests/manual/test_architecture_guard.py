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


from core.observability.architecture_guard import (
    ArchitectureGuard
)


# ---------------------------------------------------------
# MAIN
# ---------------------------------------------------------

if __name__ == "__main__":

    print(
        "STARTING ARCHITECTURE GUARD TEST"
    )

    guard = ArchitectureGuard()

    result = guard.validate()

    print()
    print("SUMMARY")
    print(result["summary"])

    print()
    print("VIOLATIONS")

    if not result["violations"]:

        print("No violations detected")

    else:

        for violation in (
            result["violations"]
        ):

            print()

            print(
                f"SOURCE: "
                f"{violation['source_module']}"
            )

            print(
                f"TARGET: "
                f"{violation['target_module']}"
            )

            print(
                f"LAYER: "
                f"{violation['source_layer']} "
                f"-> "
                f"{violation['target_layer']}"
            )

            print(
                f"RULE: "
                f"{violation['description']}"
            )

    print()
    print("CYCLES")

    if not result["cycles"]:

        print("No cycles detected")

    else:

        for cycle in result["cycles"]:

            print()

            for node in cycle:

                print(
                    f" -> {node}"
                )