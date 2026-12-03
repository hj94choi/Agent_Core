# Harness Library

A limited Python standard-library implementation of policy, planning and verification primitives. It is intended for integration by a trusted host, not for unattended execution as a standalone agent.

## Included components

| Area | Modules | Function |
| --- | --- | --- |
| Policy | `policy` | Lexical target/path checks and request-bound metadata decisions; mutation disabled |
| Context | `context` | Select applicable AOS rules from supplied, digest-matched text |
| Planning | `orchestration`, `ownership` | Dependencies, continuation and ownership proposals; no scheduler or atomic publisher |
| Verification | `validation`, `outcome` | Match evidence requirements, scope, source and result metadata |
| Workflow | `workflow` | Simulated state transitions and explicit local checkpoint handling |
| Reporting | `response_prefix`, `recurrence`, `trace`, `feedback` | Check supplied response identity, classify observed recurrence and record bounded metadata |
| Routing | `routing`, `tool_routing` | Select from caller-observed eligible options; no tool or model invocation |

The [shared Harness contract](../Engineering_Standards/AGENT_HARNESS.md) describes additional target-runtime responsibilities. It is a design contract, not a list of implemented features.

## Example: select independent work

From the Harness directory with Python 3.10+:

```python
from harness.orchestration import Work, Disposition, continue_work
from harness.policy import Scope

first = Work(Scope("review", "Example_App", "a" * 40, ("README.md",)))
second = Work(Scope("check", "Example_App", "a" * 40, ("src/app.py",)), ("review",))
tasks = (first, second)

print(continue_work(tasks).task_id)
# review

observations = (Disposition(first.scope, "VERIFIED", "fixture:review"),)
print(continue_work(tasks, observations).task_id)
# check
```

The example uses synthetic SHA and evidence values. The VERIFIED disposition is a supplied observation, not an executed or authenticated verification. The direct `orchestration` API also accepts caller-observed `capabilities` and explicitly reconciled `untouched` task IDs; missing records are not retry permission. The ownership planner and claim proposal accept the same optional `stop`, `capabilities` and `untouched` inputs. Existing unscoped callers remain compatible. Before publishing a proposal, the trusted caller must re-observe the current stop condition, capabilities, untouched work, authority and ledger identity; these APIs neither authenticate observations nor dispatch work.

## Verify locally

```sh
python -B -m unittest discover -s tests -v
```

Git is required for the local ownership fixture. No private project, remote authentication or AI service is needed for the intended library scope. The prior distribution candidate has recorded evidence for 129 library checks, reused for matching inputs. The optional host runtime has separate verification evidence; neither result establishes verification of changed inputs. Recheck the applicable tests for the revision and environment you adopt.

## Optional bounded runtime

The [runtime guide](portable_runtime/README.md) covers exact committed-document reads, GitHub branch observations, bounded Python unittest execution and recorded-terminal recovery.

```mermaid
flowchart TD
    G[Trusted host: independent run grant]
    P[Verify source, policy and exact test plan]
    D{Accepted?}
    X[Blocked: no dispatch]
    T[Bounded test execution and retained claim]
    O[Independent terminal settlement observation]
    C{Current recovery grant and settlement valid?}
    K[Retain claim and receipts]
    A[Archive recorded claim]
    G --> P --> D
    D -->|No| X
    D -->|Yes| T
    T --> O --> C
    C -->|No or uncertain| K
    C -->|Yes| A
```

This is the bounded run and recorded recovery path, not an automatic retry or settlement service. The host must independently protect grants, provide terminal settlement evidence and enforce authorization. Synthetic tests do not authenticate a real host.

## Not included

Fixed private project regression controllers, remote document fetching, batch dispatch, local model invocation, Git mutations, automatic effect settlement, distributed coordination and automatic chat interception are excluded. The bounded runtime serializes cooperating executions on a single host and checks GitHub branch metadata, but is not a general execution engine or authenticated grant issuer.

The sample policy's excluded names are synthetic. Generic lexical checks do not establish filesystem safety or the correct private exclusions for a real deployment. A host must independently enforce actual authorization, data restrictions, process ownership, side-effect reconciliation and release gates. Never enable mutation based only on supplied metadata or a planning result.
