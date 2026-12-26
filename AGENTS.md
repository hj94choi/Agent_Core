# Agent Core Maintenance Entry Point

Read the [Specification](Specification/SPECIFICATION.md) and applicable [Engineering Standards](Engineering_Standards/README.md). Nested `AGENTS.md` files supplement the Specification. Write [shared material in English](Engineering_Standards/REPOSITORY_GOVERNANCE.md#project-language).

## During work

- Check required personal sources before the first reply (USR-010). Check sources and format before sending (FIN-030).
- Apply FBK-040 to each user message before planning and finishing. Investigate reported mistakes, omissions and missed reviews without another request.
- For [multi-stage work](Engineering_Standards/DEVELOPMENT.md#ownership-from-request-to-delivery), pin the original outcomes and targets at intake. [Reconcile them](QUICKSTART.md#reconcile-delivery) after progress or handoff and before closing. Supplemental checks cannot replace original outcomes.
- For authorized collaboration, keep one writer per resource and one integrator. Consult [parallel sessions](QUICKSTART.md#parallel-sessions) when work benefits from overlap, or [cross-checks](QUICKSTART.md#cross-check-a-fixed-candidate) when independent review is required.

## Verification and approval

- Check the [component map](README.md#components) and [implementation boundaries](README.md#implementation-boundaries). Keep paths and references aligned. Preserve pinned contracts and protected candidates.
- For code or executable path changes, run `python -B Tools/core.py verify --base-ref BASE_COMMIT` from the repository root with the [reviewed base commit](QUICKSTART.md#verify-agent-core-changes). For documentation alone, review the exact diff and affected references. Reuse applicable evidence.
- Runtime changes require [separate checks](Runtime/README.md#verify-the-runtime). Report actual results. Preserve approval scope and required gates through integration.
- [Ask before optional hosted Actions](Engineering_Standards/DEVELOPMENT.md#github-actions-and-availability-local-first). Return pending results without waiting for CI.
- Follow [publication requirements](PUBLICATION.md). No access expansion, automated chat enforcement, release or additional cost is implied.

For setup, see [ChatGPT](CHATGPT.md) or the [portable checklist](README.md#portable-checklist). For [improvement claims](Engineering_Standards/PERFORMANCE.md#evidence-for-an-improvement), link evidence and limitations from the project entry point.
