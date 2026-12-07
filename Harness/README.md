# Harness Library

A limited Python standard-library implementation of policy, planning and verification primitives. It is intended for integration by a trusted host, not for unattended execution as a standalone agent.

See [implementation architecture](ARCHITECTURE.md) for the logical roles, actual modules and execution boundaries.

## Included components

| Area | Modules | Function |
| --- | --- | --- |
| Policy | `policy` | Lexical target/path checks and request-bound metadata decisions; mutation disabled |
| Context | `context` | Select applicable AOS rules from supplied, digest-matched text |
| Planning | `orchestration`, `ownership` | Dependencies, continuation, fresh host eligibility, ownership proposals and scoped feedback/checkpoints; no scheduler or atomic publisher |
| Verification | `validation`, `outcome` | Match evidence requirements, scope, source and result metadata; evidence retention classifications (not deletion authority) |
| Workflow | `workflow` | State transitions, local checkpoints, and host-supplied development preflight and candidate review |
| Reporting | `response_prefix`, `recurrence`, `trace`, `feedback` | Check response identity, reviewed command/response delivery and bounded omission correction; classify observed recurrence |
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

The read-only portable planner accepts explicit current host/token observations. `require_selected_scope` checks an exact selected task against a fresh snapshot before trusted execution; it is not a grant. Use the bounded Runtime for eligible local execution and recovery. The feedback reader takes an independently authorized GET callback; it returns a plan, not execution authority.

For an exact reviewed single command artifact, `python -B -m harness.recurrence --deliver-reviewed --review-sha256 <digest>` emits the command only when the exact UTF-8 stdin envelope matches a digest obtained independently by the trusted controller and every required supplied observation matches its contract and artifact. The controller must obtain the current approved review digest separately from the draft producer; computing it from an unreviewed draft is not independent review. Unpinned delivery and duplicate JSON fields are rejected. The default diagnostic mode still emits findings without delivering commands. This interface does not execute the command, authenticate authority or freshness, or enforce hosted-chat output.

### Reviewed response delivery (optional)

A cooperating controller can use `harness.recurrence.prepare_reviewed_response(raw, review_sha256)` or `python -B -m harness.recurrence --deliver-response --review-sha256 <digest>` before exposing a response. The independent review pins the exact UTF-8 JSON bytes. The envelope has `contract`, `draft`, `required` and `evidence` fields. The contract carries `source_ref`, `task_id`, `source_sha`, the current continuation `reason` and `next_task_id` from the existing planner, `user_action` (`NONE`, `USER_TURN`, `OWNER_DECISION` or `HANDOFF`) and exact `choices` (plain-text `label`/`instruction` pairs). The draft carries `body` and optionally `choices`. The controller must determine the real need for a user action from current state and surface capability, not from the draft or an old approval. Existing recurrence checks remain the verification inputs; a claim of `ALL_VERIFIED` also requires the completion check.

For a controlled execution report, the host first retains its actual, sanitized observation of the planned stages. Add `execution` to the reviewed contract (`attempt_id` and ordered `required` stage IDs), and `execution_report` to evidence (`task_id`, `source_sha`, `attempt_id`, optional `prefix` as a string or null, and ordered `rows` with `id`, `status`, `detail` and `evidence_ref`). Use the canonical ASCII JSON SHA-256 of that observation (sorted keys, compact separators) from the host independently of the draft as `observation_sha256` in the library call or `--observation-sha256 <digest>` after the review pin in the response CLI. Every required stage must appear exactly once in order. The body must be the optional exact prefix followed by `id: STATUS | detail` lines, joined with LF, without additional prose or a trailing newline. The controller must select the stages and bind the actual attempt, source and evidence; do not derive the independent pin or observed statuses from the draft. Missing, changed or mismatched observations and false completion states block delivery. Truthful FAIL, NOT_RUN and other non-PASS rows can be delivered as incomplete work; ALL_VERIFIED requires every observed stage to be PASS and the existing completion check. Reuse the existing continuation and feedback handling. Legacy response envelopes remain compatible, but do not acquire this execution-report binding; a trusted host must choose and enforce the controlled path for its execution reports. This is not a new writer, host authentication, or general free-prose/hosted-chat interception.

The entry point checks the actual first line when a prefix check is required, blocks a terminal response while independently eligible work remains, rejects unexpected or changed choices and unproven required checks, and repairs only an omitted choice list from the reviewed contract. The repair calls the existing feedback planner and rechecks the choice list; it never retries work or modifies policy. The CLI emits the plain-text response and copyable choices only on PASS; on a diagnosed failure or correction it emits a sanitized feedback receipt on stderr before the response. The library returns the same approved body/choices and feedback for a trusted interactive host. Preserve the receipt in the existing evidence route before display; deduplicate repeated observations by their evidence identity. A corrected draft is not proof of delivery, durable feedback retention or task completion.

The host must render only accepted content, bind actual controls to the exact returned instructions, and submit a choice only after user selection. If it cannot provide clickable controls, use the terminal fallback. Neither entry point authenticates the independent review, decides semantic correctness of arbitrary prose, observes the final UI, intercepts an external chat, or grants authority. Direct draft rendering bypasses this boundary and is not protected.

## Cooperating project development host

Use `harness.workflow.prepare_development` before the host dispatches an authorized edit. Supply an independently established metadata scope and request, host and attempt IDs, approved and proposed opaque constraint values, standard revisions, and disjoint mandatory, affected and remaining check inventories. A routine task selects mandatory plus affected checks; an elevated task selects all checks. Treat uncertain impact conservatively. A blocked Gate must not dispatch an edit.

For opt-in impact selection, pass `remaining_inputs` as a dictionary mapping each remaining `(check_id, subject)` to a tuple of its complete host-reviewed file inputs, including indirect and non-code inputs. A missing, empty or inadmissible input tuple, or any case-insensitive overlap with the planned request paths, promotes that check to affected. Unexpected mapping keys block preflight. `None` preserves the original selection behavior; an empty dictionary promotes all remaining checks. Mandatory and already affected checks stay selected, and elevated tasks still select all checks. Include changed import resolution, shared fixtures, discovery and configuration inputs in the host's impact review; when completeness is uncertain, leave the input unknown or broaden the required checks. This aid does not discover dependencies, establish evidence applicability or waive acceptance tests.

The host retains the returned `DevelopmentPlan` independently of the draft producer and binds the complete check inventory to its identity. After autonomous work, independently observe the candidate commit, actual changed paths, technical constraints and required check results. Call `review_development` with the retained plan, exact host/attempt/base/candidate identities, observations and report containing `development_plan_sha256` equal to the retained plan identity. A changed inventory requires a new plan and applicable evidence; do not relabel an old receipt. Reject missing or failed required checks, stale evidence or a mismatched candidate.

The host owns authorization, source observation, evidence authenticity, actual dispatch and final Git integration. Recheck mutable authority and candidate identity at sensitive effects; a review PASS is supplied-evidence acceptance, not permission to write or merge. Keep project-specific source, constraints, logs and credentials in authorized private locations. These library calls neither invoke models nor intercept an external chat, and provide no sandbox or independent proof of production enforcement.

An eligible manually controlled host may prepare an isolated candidate without automatic interception; the same actual authorization, tool permissions, path protections and independently retained preflight still apply. Report missing automatic interception separately, not as an edit denial on its own. Missing required post-edit evidence or independent review blocks integration; retain an eligible candidate. A same-executor manual call does not establish independent review or automatic enforcement.

## Verify locally

```sh
python -B -m unittest discover -s tests -v
```

For the complete distribution, the [optional root verification command](../QUICKSTART.md) runs these fixtures with independent test-ID checks and local evidence. The new verifier tests in this library suite require the distribution-root `verify.py` and the existing Specification validator; use the full Core checkout to run them. Git is required for the local ownership fixture. No private project, remote authentication or AI service is needed for the intended library scope. The prior distribution candidate has recorded evidence for 129 library checks, reused for matching inputs. The optional host runtime has separate verification evidence; neither result establishes verification of changed inputs. Recheck the applicable tests for the revision and environment you adopt.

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

The sample policy's excluded names are synthetic. The lexical predicate admits exact lowercase `.gitignore` and `.gitattributes` as terminal filenames under otherwise admissible paths, not arbitrary hidden directories or Git metadata. Conservative name-token, ASCII and relative-path restrictions still apply, including some ordinary source filenames such as `config.py` and `state.py`. The name or extension of a tracked file is not proof that it contains non-sensitive source. A host must not bypass a rejected request by renaming or rewriting its path identity. Generic lexical checks do not establish filesystem safety or the correct private exclusions for a real deployment. A host must independently enforce actual authorization, data restrictions, process ownership, side-effect reconciliation and release gates. Never enable mutation based only on supplied metadata or a planning result.
