# Agent Core Maintenance Entry Point

Read the [Specification](Specification/SPECIFICATION.md) at the designated revision. [Find rules by task](Specification/README.md#find-a-rule). Apply nested `AGENTS.md` files and the [relevant standards](Engineering_Standards/README.md#document-map). Write [shared material in English](Engineering_Standards/REPOSITORY_GOVERNANCE.md#project-language).

## During work

| When | Action |
| --- | --- |
| Before the first reply | Check each required source and personal format ([USR-010](Specification/SPECIFICATION.md#usr-010--private-user-context-source)). |
| Each message before planning and finishing | Investigate reported errors, omissions and missed reviews immediately. Respect stops and explanation-only requests ([FBK-040](Specification/SPECIFICATION.md#fbk-040--classify-root-causes-precisely)). |
| [Multi-stage intake](Engineering_Standards/DEVELOPMENT.md#ownership-from-request-to-delivery) | Pin the original outcomes and targets. [Reconcile](Reference/Delivery.md#reconcile-delivery) after progress or handoff and before closing. Supplemental checks cannot replace original outcomes. |
| [Delegated goals](Specification/SPECIFICATION.md#aut-080--coordinate-work-against-the-product-goal) | Continue through verification. Batch short checks, weigh [parallel work](Reference/Parallel_Sessions.md#parallel-sessions) against overhead, keep one writer per resource and collect [independent reviews](Reference/Parallel_Sessions.md#cross-check-a-fixed-candidate). |
| Before sending | Match sources, actual format, evidence and pending checks to each requested outcome ([FIN-030](Specification/SPECIFICATION.md#fin-030--verify-outputs-and-distinguish-delivery-states)). |

## Verification and approval

- Check the [component map](README.md#components) and [implementation boundaries](README.md#implementation-boundaries). Keep paths and references aligned. Preserve pinned contracts and protected candidates.
- For code or executable path changes, run `python -B Tools/core.py verify --base-ref BASE_COMMIT` at the root with the [reviewed base commit](Reference/Verification.md#verify-agent-core-changes). For docs alone, review the exact diff and affected references. Reuse applicable evidence.
- Runtime changes require [separate checks](Runtime/README.md#verify-the-runtime). Report actual results. Preserve approval scope and required gates through integration.
- [Ask before optional hosted Actions](Engineering_Standards/DEVELOPMENT.md#github-actions-and-availability-local-first). Return pending results without waiting for CI.
- Follow [publication requirements](PUBLICATION.md). No access expansion, automated chat enforcement, release or additional cost is implied.

For setup, see [ChatGPT](CHATGPT.md) or the [portable checklist](README.md#portable-checklist). For [improvement claims](Engineering_Standards/PERFORMANCE.md#evidence-for-an-improvement), link evidence and limitations from the project entry point.
