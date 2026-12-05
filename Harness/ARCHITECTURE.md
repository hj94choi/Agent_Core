# Agent Core — implementation architecture

The Core is a lightweight modular monolith: operating policy, engineering contracts and standard-library Python primitives with an optional bounded Runtime. These are logical roles of the current layout, not separate services, repositories or new package boundaries. Consumers can use rules alone or integrate only the components they need.

```mermaid
flowchart TD
    T[Task and independently authorized scope] --> C[Context: exact relevant sources]
    S[Specification and Engineering Standards] --> C
    C --> P[Policy and routing: supplied observations]
    P --> O[Planning and ownership]
    O --> H{Trusted host checks authority and scope}
    H -->|Rules or library only| V[Verification and outcome]
    H -->|Optional bounded run| R[Runtime: read, select, coordinate, run]
    R --> J[Local journal and exact evidence]
    J --> Q{Independent recovery observation}
    Q -->|Current grant and settled| L[Recorded release]
    Q -->|Missing or uncertain| K[Retain claim]
    J --> V
    V --> F[Feedback and recurrence]
    F --> O
```

| Logical role | Existing implementation |
| --- | --- |
| Policy | `Specification/`, `Engineering_Standards/`, `harness/policy.py` |
| Context | `harness/context.py`, `portable_runtime/context_plan.py`, `git_context.py` |
| Planning and state | `harness/orchestration.py`, `ownership.py`, `workflow.py` |
| Verification | `harness/validation.py`, `outcome.py`, `portable_runtime/runtime_evidence.py` |
| Runtime | `portable_runtime/host_entry.py`, `regression.py`, `coordination.py` |
| Environment | `portable_runtime/environment_discovery.py`, `environment_inventory.py`, `environment_plan.py` |
| Feedback and reporting | `harness/ownership.py`, `recurrence.py`, `response_prefix.py`, `feedback.py`, `trace.py` |
| Adapters | Caller-owned grants, exact committed Git sources, bounded GET, supplied native compatibility/eligibility observations; no required external service |

Paths in this table are relative to Harness unless they name a top-level component. Explicit `PreTask` and `OnContextGap` hooks are synchronous planning only. No automatic interception or remote write is implied. Feedback intake and selected task proposals bind exact snapshots and current observations, never confer dispatch authority. A trusted in-process selected run adds local ownership eligibility and stable repository identity checks to the existing regression path; it cannot establish a distributed reservation. An ordinary bounded local run remains independent of this planning route.

Read-only environment discovery and inventory are not installation, restoration or permission to execute. An independent host grant and actual environment verification are required. Terminal receipts, verified exact log evidence and independent settlement are separate from planning. Uncertain execution remains held; never infer that a child stopped because a controller exited, or automatically replay it. Shared task state requires an independently protected authority and verified atomic state transport; the included local journal is not that transport.

See [library usage](README.md) and [bounded Runtime](portable_runtime/README.md) for entry points and verification instructions. The architecture describes included contracts and code, not verified production operation, automatic chat rollover, background scheduling, actual cross-host execution or host-independent containment.
