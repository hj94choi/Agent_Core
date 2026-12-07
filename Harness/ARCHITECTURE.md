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
    H -->|Optional cooperating development host| DP[Development preflight]
    DP -->|Accepted metadata and independent authority| W[Host-owned authorized development]
    DP -->|Blocked| B
    W --> DR[Host observations and candidate review]
    DR -->|Supplied evidence accepted| V
    DR -->|Rejected| BI[Block integration]
    H -->|Independent bounded run grant| R[Runtime: read, select, coordinate, run]
    R --> J[Local journal and exact evidence]
    J --> Q{Independent terminal settlement and recovery grant}
    Q -->|Current grant and settled| L[Recorded release]
    Q -->|Missing or uncertain| K[Retain claim]
    J --> V
    V --> F[Feedback and recurrence]
    V -->|Optional reviewed response| A[Response delivery and bounded omission repair]
    O -->|Current continuation| A
    A -->|Feedback receipt| F
    A -->|Accepted body and choices| U[Cooperating host display]
    F -->|Proposal, not dispatch| O
```

| Logical role | Existing implementation |
| --- | --- |
| Policy | `Specification/`, `Engineering_Standards/`, `harness/policy.py` |
| Routing | `harness/routing.py`, `harness/tool_routing.py`; capability-based proposals, not backend invocation |
| Context | `harness/context.py`, `portable_runtime/context_plan.py`, `portable_runtime/git_context.py` |
| Planning and state | `harness/orchestration.py`, `harness/ownership.py`, `harness/workflow.py` |
| Development contract | `harness/workflow.py`: `prepare_development`, `DevelopmentPlan`, `review_development`; host-supplied metadata and independently observed evidence |
| Verification | `harness/validation.py`, `harness/outcome.py`, `portable_runtime/runtime_evidence.py` |
| Runtime | `portable_runtime/host_entry.py`, `portable_runtime/regression.py`, `portable_runtime/coordination.py` |
| Environment | `portable_runtime/environment_discovery.py`, `portable_runtime/environment_inventory.py`, `portable_runtime/environment_plan.py` |
| Reviewed command delivery | `harness/recurrence.py`: optional `--deliver-reviewed` with a separately obtained `--review-sha256`; exact bytes and supplied checks, no execution |
| Reviewed response delivery | `harness/recurrence.py`: `prepare_reviewed_response` / `--deliver-response`; checked artifact, optional independently pinned execution observation and bounded choice repair, host-rendered controls or terminal fallback |
| Feedback and reporting | `harness/ownership.py`, `harness/recurrence.py`, `harness/response_prefix.py`, `harness/feedback.py`, `harness/trace.py` |
| Adapters | Caller-owned grants, exact committed Git sources, bounded GET, supplied native compatibility/eligibility observations; no required external service |

Paths in this table are relative to Harness unless they name a top-level component. Explicit `PreTask` and `OnContextGap` hooks are synchronous planning only. No automatic interception or remote write is implied. The lexical path predicate admits the exact lowercase terminal filenames `.gitignore` and `.gitattributes` within otherwise admissible relative paths; the same scope, data-exclusion and independent authority requirements remain. Lexical admissibility is not physical path validation or a write grant. Feedback intake and selected task proposals bind exact snapshots and current observations, never confer dispatch authority. A trusted in-process selected run adds local ownership eligibility and stable repository identity checks to the existing regression path; it cannot establish a distributed reservation. An ordinary bounded local run remains independent of this planning route.

The reviewed-command delivery path is optional. A trusted controller obtains the approved digest independently of the draft, supplies the exact reviewed envelope, and enforces its result before any downstream use. The library rejects unpinned or altered envelopes; it does not authenticate the review, execute the command, intercept hosted chat, or grant authority. The optional response path reuses the independent byte pin, current continuation and recurrence checks. For a controlled execution report, a separately pinned current host observation binds the exact task/source/attempt and ordered stage statuses to the delivered body. The host must retain and enforce the actual observation; legacy envelopes remain compatible without this additional binding. It permits only a deterministic omission repair and emits feedback before the cooperating host displays the accepted response; the host retains feedback and owns rendering and submission. No automatic hosted-chat interception or generic semantic validation is provided. Planning, delivery and runtime execution are separate contracts, not mandatory consecutive steps for every task.

The optional development contract binds approved constraint values and the full mandatory/affected/remaining inventory to a host-retained plan identity. The cooperating host must enforce preflight before edit dispatch and candidate review before its independently authorized integration route. Its evidence and observations must come from the actual candidate, not the proposed plan. The library cannot grant edit authority, intercept other effect paths or authenticate supplied observations. A stale plan receipt is not reusable after its inventory changes.

The optional `remaining_inputs` argument is part of the existing development preflight, not a new component. Host-reviewed complete file inputs can conservatively promote remaining checks when the planned scope overlaps or input completeness is unknown; the existing mandatory and elevated-risk selections and candidate review remain unchanged. This does not construct a dependency graph or prove prior evidence reusable.

Read-only environment discovery and inventory are not installation, restoration or permission to execute. An independent host grant and actual environment verification are required. Terminal receipts, verified exact log evidence and independent settlement are separate from planning. Uncertain execution remains held; never infer that a child stopped because a controller exited, or automatically replay it. Shared task state requires an independently protected authority and verified atomic state transport; the included local journal is not that transport.

The local coordination journal and OS lock cover cooperating controllers within the documented host boundary. A read-only or disjoint-scope proposal is not proof of an independently enforced write reservation. No general concurrent-write or cross-host execution claim follows from a scoped fixture.

The optional distribution-root `verify.py` is a local trusted-fixture verification entry point, outside the policy and runtime dispatch pipeline. It reuses the existing specification validator and unittest suites, compares independent committed-source declarations with observed IDs, and records local evidence; it grants no host authority and is not an integration or execution mediator.

See [library usage](README.md) and [bounded Runtime](portable_runtime/README.md) for entry points and verification instructions. Maintain this view and the root overview with the same candidate under the [documentation lifecycle](../Engineering_Standards/REPOSITORY_GOVERNANCE.md#documentation-lifecycle). The architecture describes included contracts and code, not verified production operation, automatic chat rollover, background scheduling, actual cross-host execution or host-independent containment.
