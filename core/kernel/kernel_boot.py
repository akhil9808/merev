"""
Legacy compatibility entry.

This module forwards all startup requests to the
canonical bootstrap.
"""

from core.kernel.bootstrap import boot


if __name__ == "__main__":

    kernel = boot()

    print()

    print(
        kernel.status()
    )