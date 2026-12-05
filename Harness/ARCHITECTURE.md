# Agent Core — implementation architecture

The Core is a lightweight modular monolith: operating policy, engineering contracts and standard-library Python primitives with an optional bounded Runtime. These are logical roles of the current layout, not separate services, repositories or new package boundaries. Consumers can use rules alone or integrate only the components they need.

```mermaid
flowchart TD
    T[Task and independently authorized scope] --> C[Exact context and applicable policy]
    S[Specification and Engineering Standards] --> C
    C --> P[Policy and capability-aware routing]
    C --> E[Read-only environment discovery and inventory]
    E --> O[Planning, ownership and continuation]
    P --> O
    O -->|Optional reviewed artifact| D[Exact reviewed command delivery]
    O --> H{Trusted host: authority and scope}
    D -->|Pinned digest and supplied checks| H
    H -->|Denied or uncertain| B[Block dispatch]
    H -->|Rules or library only| V[Verification and outcome]
    H -->|Independent bounded run grant| R[Runtime: read, select, coordinate, run]
    R --> J[Local journal and exact evidence]
    J --> Q{Independent terminal settlement and recovery grant}
    Q -->|Current grant and settled| L[Recorded release]
    Q -->|Missing or uncertain| K[Retain claim]
    J --> V
    V --> F[Feedback and recurrence]
    F -->|Proposal, not dispatch| O
```

| Logical role | Existing implementation |
| --- | --- |
| Policy | `Specification/`, `Engineering_Standards/`, `harness/policy.py` |
| Context | `harness/context.py`, `portable_runtime/context_plan.py`, `git_context.py` |
| Planning and state | `harness/orchestration.py`, `ownership.py`, `workflow.py` |
| Verification | `harness/validation.py`, `outcome.py`, `portable_runtime/runtime_evidence.py` |
| Runtime | `portable_runtime/host_entry.py`, `regression.py`, `coordination.py` |
| Environment | `portable_runtime/environment_discovery.py`, `environment_inventory.py`, `environment_plan.py` |
| Reviewed command delivery | `harness/recurrence.py`: optional `--deliver-reviewed` with a separately obtained `--review-sha256`; exact bytes and supplied checks, no execution |
| Feedback and reporting | `harness/ownership.py`, `recurrence.py`, `response_prefix.py`, `feedback.py`, `trace.py` |
| Adapters | Caller-owned grants, exact committed Git sources, bounded GET, supplied native compatibility/eligibility observations; no required external service |

Paths in this table are relative to Harness unless they name a top-level component. Explicit `PreTask` and `OnContextGap` hooks are synchronous planning only. No automatic interception or remote write is implied. Feedback intake and selected task proposals bind exact snapshots and current observations, never confer dispatch authority. A trusted in-process selected run adds local ownership eligibility and stable repository identity checks to the existing regression path; it cannot establish a distributed reservation. An ordinary bounded local run remains independent of this planning route.

The reviewed-command delivery path is optional. A trusted controller obtains the approved digest independently of the draft, supplies the exact reviewed envelope, and enforces its result before any downstream use. The library rejects unpinned or altered envelopes; it does not authenticate the review, execute the command, intercept hosted chat, or grant authority. Planning, delivery and runtime execution are separate contracts, not mandatory consecutive steps for every task.

Read-only environment discovery and inventory are not installation, restoration or permission to execute. An independent host grant and actual environment verification are required. Terminal receipts, verified exact log evidence and independent settlement are separate from planning. Uncertain execution remains held; never infer that a child stopped because a controller exited, or automatically replay it. Shared task state requires an independently protected authority and verified atomic state transport; the included local journal is not that transport.

The local coordination journal and OS lock cover cooperating controllers within the documented host boundary. A read-only or disjoint-scope proposal is not proof of an independently enforced write reservation. No general concurrent-write or cross-host execution claim follows from a scoped fixture.

See [library usage](README.md) and [bounded Runtime](portable_runtime/README.md) for entry points and verification instructions. Maintain this view and the root overview with the same candidate under the [documentation lifecycle](../Engineering_Standards/REPOSITORY_GOVERNANCE.md#documentation-lifecycle). The architecture describes included contracts and code, not verified production operation, automatic chat rollover, background scheduling, actual cross-host execution or host-independent containment.
