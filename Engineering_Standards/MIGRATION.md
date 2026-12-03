# Safe Project Migration

This guide defines a migration method, not a command to modify existing applications.

## Scope and baseline

Identify the exact target repository, accepted source revision, current build and run entry points, tracked files, working artifact, settings and compatibility requirements. Inspect actual implementation and data locations rather than relying on a historical inventory.

Use [DIRECTORY.md](DIRECTORY.md) and [UI_STANDARD.md](UI_STANDARD.md) for relevant target structure and UI principles. Preserve project-native technology choices, data, shortcuts, update paths and normal behavior. Shared guidance does not authorize a framework replacement.

## Migration plan

| Stage | Required action |
| --- | --- |
| Baseline | Record source, configuration and working artifact identities |
| Comparison | Identify current layout, UI, tests, dependencies and performance |
| Mapping | Map existing files and responsibilities to proposed paths; document exceptions |
| Implementation | Make isolated, minimal changes in separate reviewed branches |
| Verification | Check imports, assets, commands, regression, builds, runtime, settings and affected performance |
| Adoption | Integrate and deploy only with applicable authorization and verified gates |

Do not treat a directory name as evidence that its contents are disposable. A legacy runtime directory may also contain tracked source or an updater; preserve it until consumers and compatibility have been reconciled. Do not unify code solely because files have similar names or appearances. See [SHARED_MODULES.md](SHARED_MODULES.md) for shared dependency boundaries.

## Multi-project changes

Independent review may be coordinated, but each application needs its own change scope, known-good baseline, verification and adoption result. Do not publish multiple unverified changes together. Preserve existing releases when a migration fails. Real-host checks not performed remain UNVERIFIED.

Use [DEVELOPMENT.md](DEVELOPMENT.md) and [BUILD.md](BUILD.md) for appropriate regression and release gates. Keep application-specific exceptions and migration history in that application's private or authorized records rather than the reusable standard.
