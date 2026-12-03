# Agent entry point — Engineering Standards

- Read the current [Agent Operations Specification](../Specification/SPECIFICATION.md) for authority and scope. Use the [document map](README.md#document-map) for the relevant engineering standard.
- Confirm the current default-branch SHA and related work before editing. This repository defines shared guidance, not application implementation or private user context.
- Apply the relevant local-first checks in [DEVELOPMENT.md](DEVELOPMENT.md), the canonical verification states in [REPOSITORY_GOVERNANCE.md](REPOSITORY_GOVERNANCE.md#quality-and-ci-classification), and the [inspection contract](INSPECTION_CONTRACT.md) when implementing read-only governance checks.
- Preserve historical records, project-specific exceptions and existing valid behavior. Do not automatically migrate applications, modify other repositories, install tools, run CI or publish anything.
- Report actual changed paths and verification evidence; a standard or an agent entry point does not establish automatic enforcement.
