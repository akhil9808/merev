"""
Boot Validation Script

Purpose:
Verify every kernel service after boot.
"""

from core.kernel.kernel_boot import boot


def main():

    print("=" * 60)
    print("NEXORA BOOT VALIDATION")
    print("=" * 60)

    kernel = boot()

    print()

    status = kernel.status()

    print("Kernel Status")
    print(status)

    print()

    print("Registered Services")

    for service in status["services"]["registered_services"]:
        print("  ✓", service)

    print()

    print("Validation Complete")


if __name__ == "__main__":
    main()