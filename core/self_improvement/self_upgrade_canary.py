"""
Nexora self-upgrade canary.

This module intentionally has no runtime authority,
filesystem access, network access, or execution privileges.
"""


def canary_status() -> str:
    return "baseline"