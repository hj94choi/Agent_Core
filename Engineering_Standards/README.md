# Engineering Standards

Select references by task. The [canonical rules](../Specification/SPECIFICATION.md) and the project's requirements govern authority and acceptance. Use the project's existing tools and evidence.

## Document map

| If the task involves… | Open | Check |
| --- | --- | --- |
| Changing code or tests | [Development](DEVELOPMENT.md#verification-by-change-impact) | Changed behavior, regression and affected callers |
| Planning work or resuming it | [Ownership](DEVELOPMENT.md#ownership-from-request-to-delivery) | Original outcomes, scope and observed effects |
| Branches and pull requests | [Repository governance](REPOSITORY_GOVERNANCE.md#branch-and-pull-request-hygiene) | Base, head, diff and required checks |
| Publishing a change | [Release controls](REPOSITORY_GOVERNANCE.md#change-and-release-control) | Exact artifact, authority and gates |
| Building or deploying | [Build](BUILD.md) · [Node installation](BUILD.md#installing-node-and-extension-changes) | Existing commands, environment and outputs |
| Adding or moving files | [Directory](DIRECTORY.md) · [Migration](MIGRATION.md) | Paths, consumers, compatibility and recovery |
| Assigning a version | [Versioning](VERSIONING.md) | Current version and change scope |
| Claiming an improvement | [Performance](PERFORMANCE.md#evidence-for-an-improvement) | Matched baseline, workload and limitations |
| Changing an interface | [UI and accessibility](UI_STANDARD.md) · [Icons](ICONS.md) | Affected states, sizes and supported platforms |
| Reusing code | [Shared modules](SHARED_MODULES.md) · [Upstream reuse](UPSTREAM_REUSE.md) | Existing consumers, provenance and compatibility |
| Adding an optional AI tool | [AI tool adoption](AI_TOOL_ADOPTION.md) | Allowed access, data flow and cost |

## Historical contracts

The [Legacy Authority-Aware Runtime Contract (`LEGACY_HARNESS_CONTRACT.md`)](LEGACY_HARNESS_CONTRACT.md) and [Legacy Read-Only Inspection Contract (`LEGACY_INSPECTION_CONTRACT.md`)](LEGACY_INSPECTION_CONTRACT.md) identify historical contracts; their old filenames remain available in pinned revisions. They do not describe the active [Agent Harness package](../Agent_Harness/). Existing integrations keep their pinned approved source and original conditions; these contracts are not required for ordinary tasks.
