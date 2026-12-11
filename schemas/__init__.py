"""
Canonical shared data-schema package for Nexora.

This package is the Tier-0 vocabulary layer for data shapes that are
referenced across subsystem or top-level directory boundaries.

Rules
-----
- Schema modules define data shape only.
- Schema modules must not contain orchestration logic.
- Schema modules must not perform runtime I/O.
- Schema modules must not read environment variables.
- Schema modules must not depend on Nexora subsystems.
- Schema modules must not depend on configuration.
- Behavioral and lifecycle logic remains with the subsystem that owns
  the corresponding concept.

No legacy contracts are migrated into this package merely by creating
the package. Contract migration is performed separately and
incrementally after compatibility boundaries are identified.
"""

__all__: tuple[str, ...] = ()