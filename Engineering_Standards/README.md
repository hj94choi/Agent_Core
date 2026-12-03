# Engineering Standards

Practical guidance for AI-assisted software development, with additional coverage of Windows desktop applications. Apply only the standards relevant to the project; preserve its accepted release contract and existing behavior.

## Document map

| Topic | Guide |
| --- | --- |
| Development workflow and risk-based tests | [DEVELOPMENT.md](DEVELOPMENT.md) |
| Authority-aware execution and lifecycle | [AGENT_HARNESS.md](AGENT_HARNESS.md) |
| Git, reviews and release control | [REPOSITORY_GOVERNANCE.md](REPOSITORY_GOVERNANCE.md) |
| Build and deployment | [BUILD.md](BUILD.md) |
| Directory layout and project boundaries | [DIRECTORY.md](DIRECTORY.md) |
| Versioning | [VERSIONING.md](VERSIONING.md) |
| Performance | [PERFORMANCE.md](PERFORMANCE.md) |
| UI and accessibility | [UI_STANDARD.md](UI_STANDARD.md) |
| Application icons | [ICONS.md](ICONS.md) |
| Shared modules | [SHARED_MODULES.md](SHARED_MODULES.md) |
| Safe migration | [MIGRATION.md](MIGRATION.md) |
| Read-only inspection | [INSPECTION_CONTRACT.md](INSPECTION_CONTRACT.md) |
| Optional AI tools | [AI_TOOL_ADOPTION.md](AI_TOOL_ADOPTION.md) |
| Upstream reuse | [UPSTREAM_REUSE.md](UPSTREAM_REUSE.md) |

## Adoption

Read the [Agent Operations Specification](../Specification/SPECIFICATION.md) for authority and evidence requirements. Use the [agent entry point](AGENTS.md) to select the relevant guide. Keep personal settings, operational exceptions and project-specific build commands in their own authorized sources.

Prefer narrow, reviewable changes, local-first verification, independent application startup and preservation of the last known working version. Shared standards do not authorize bulk migration or changes to another repository. A design example or static test is not evidence of actual deployment.
