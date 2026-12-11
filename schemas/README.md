# Nexora Canonical Schemas

`schemas/` is Nexora's canonical Tier-0 shared data-vocabulary layer.

## Purpose

A schema belongs here when its data shape must be referenced across two
or more subsystem or top-level directory boundaries without forcing
consumers to depend on the subsystem that owns the concept's behavior.

Examples of future shared schemas may include:

- task data shapes
- goal and project data shapes
- capability metadata shapes
- event signal shapes
- shared memory record shapes

## Boundary

Schema modules define structure only.

They may contain narrowly scoped structural declarations such as:

- dataclasses used purely as data shapes
- enums representing shared structural vocabulary
- TypedDict declarations
- protocol-independent field definitions
- basic structural well-formedness checks where required

They must not contain:

- orchestration
- provider selection
- capability selection
- runtime execution
- persistence
- network access
- filesystem access
- environment-variable reads
- configuration loading
- subsystem lifecycle behavior

## Dependency Rule

`schemas/` is Tier 0.

Production modules inside this package must not import from Nexora
subsystems or from `config/`.

The schema layer must remain usable as shared vocabulary without
initializing the Nexora runtime.

## Migration Policy

Existing contracts are not automatically canonical merely because they
already exist elsewhere in the repository.

Each future migration into `schemas/` must:

1. identify a genuinely cross-boundary data shape;
2. separate structural shape from behavioral ownership;
3. preserve existing public contracts where compatibility is required;
4. add acceptance tests before consumers are migrated;
5. migrate consumers incrementally.

The initial IMP-013 schema-foundation step intentionally creates no
Task, Goal, Capability, Event, or Memory schema. Those migrations are
separate implementation units.