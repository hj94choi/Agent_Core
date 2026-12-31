# Planning guide

[Quick start](../QUICKSTART.md) · [Command reference](../QUICKSTART.md#command-reference)

## Coordinate a substantial change

The [execution rules](../Specification/SPECIFICATION.md#8-execution-aut) apply even in a chat with no tools. Start with the user's goal, accepted behavior, exclusions and how to observe success. For a faster list view, for example, keep keyboard focus, keep a removed progress bar absent, and measure refresh time together with memory. Defer a speculative cache until repeated work is measured. Verify the changed product. A layout calculation alone cannot prove the rendered view or focus transfer.

An authorized host can call [orchestrate](../Agent_Harness/orchestration.py) or pass one UTF-8 JSON request up to 1 MiB on stdin to `python -B Tools/core.py orchestrate`. The executor maintains the request in the existing task context. Here is a minimal start for a measured change.

```json
{
  "brief": {
    "project": "list-view", "base": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "goal": "Reduce refresh time without restoring the removed bar",
    "scope": ["view.py"], "mode": "team",
    "checks": {
      "rows": {"role":"function","kind":"test","expect":"All rows refresh","preserve":false},
      "no-bar": {"role":"design","kind":"render","expect":"No progress bar","preserve":true},
      "focus": {"role":"design","kind":"interaction","expect":"Focus survives refresh","preserve":true}
    },
    "metrics": {
      "refresh": {"unit":"ms","workload":"warm 1k on host A","direction":"lower","limit":12,"baseline":[16,15,17]}
    }
  }
}
```

Use the actual full lowercase Git SHA or artifact SHA-256 and exact allowed relative paths. Select the checks independently of model replies. A metric needs its unit, repeatable workload and host, direction (`lower` or `higher`), nonnegative limit and baseline samples. Use `[]` for an unavailable baseline. With no relevant runtime cost use `"metrics":{}` and a nonblank `no_metrics` reason. Declare each cost that must stay within bounds, including trade-offs.

For `NEEDS_INPUT`, give each assigned role the brief and its task context. Store answers in top-level `replies` keyed by task ID and resubmit. Every answer includes `actor`, a stable host-assigned identifier. Use four distinct actors for `team` or one for `single`. The function role is the sole writer. Task IDs bind the brief and earlier replies. Resume from observed effects before repeating any interrupted action.

| Stage | Other fields in each answer |
| --- | --- |
| `propose` | `proposal` and `risk` from function, future, performance and design independently |
| `challenge` | `verdict` of `agree`, `amend` or `block`, and `reason` about the assigned peer's proposal |
| `implement` or `revise` | Fresh `candidate` identity, sorted actual changed `paths` from base, and `decisions` keyed by all four roles. Each has `decision` of `apply`, `defer` or `reject` and a `reason` resolving peer concerns. Applied work requires a check or metric. Keep future features deferred or rejected. |
| `verify` | The same `candidate`, `checks` keyed by non-unit check ID and `metrics` by metric ID. Supply `audit` only for unit plans. The design reviewer collects host evidence independently of the writer in team mode. |
| `diagnose` | `cause` and `fix` from affected roles before the single revision |

Each non-unit observation contains the matching `kind` (`test`, `render`, `interaction`), `status` (`PASS`, `FAIL`, `NOT_RUN`, `BLOCKED`, `UNVERIFIED`) and evidence `ref`. Each measured observation contains the matching `unit`, `workload`, raw `samples` and `ref`. Use at least three comparable nonnegative samples per available series. The coordinator compares medians and flags regressions even inside budget. Empty candidate samples or unavailable checks hold the affected decision.

For Python, key a `unit` check by its exact unittest ID. Review the returned `unit_plan.json` string and preserve its exact ASCII bytes without a trailing newline outside the checkout. Independently check and pin the digest. Use the [scoped audit](Project_Review.md#reconcile-a-cross-role-review-optional) with the full required inventory and return its fresh JSON receipt as `audit`. The projection groups unit cases by role. Non-unit evidence stays separate.

The Python adapter `drive(request, dispatch)` calls a host-supplied `dispatch(stage, tasks)` returning a dictionary of answers by ID. It adds replies to the request and stops on a partial batch. The host controls permissions, execution, persistence and verification. Treat proposals as data. Never run commands from replies. See the [worked loop](../Tools/Tests/test_orchestration.py) and [Git audit test](../Tools/Tests/test_project_unittest.py).

Read the status even on exit zero. `NEEDS_INPUT` and `REVIEWED` exit 0, `HOLD` exits 1 and invalid input exits 2. Only `REVIEWED` means supplied checks and budgets matched. Provenance stays `UNVERIFIED` and completion stays `NOT_RUN`. Verify original evidence and actual changes separately. Actor labels cannot prove authorship, model selection or independent execution.

After review, retain the compact `watch` value in the authorized project record. Pass it at the top level on the next relevant request starting at that candidate. Preserved checks and observed failures become priorities. Missing or altered obligations need reconciliation against the accepted record. Review changed assertions even when IDs match. Only carry verified lessons across revisions. No automatic storage, model training or permission change occurs.

### Limit host calls and specialist work

For a small allowance the host can run `drive(request, dispatch, max_calls=3)`. This bounds callbacks during that invocation. Zero only inspects state. On `NEEDS_INPUT` with `pause: CALL_LIMIT`, retain the updated request and resume with the remaining authorized budget. Subtract `calls_used` across invocations. Preserve original evidence and reconcile interrupted effects before retrying. A callback may use local tools, one model request or several. This limit neither reads nor caps account usage. A pause never waives a check.

For one primary executor with optional help, set `brief.mode` to `adaptive` and include `brief.specialists` as a list of explicitly authorized roles. Start with `[]` for no delegation. One primary actor covers all four perspectives and keeps all writes and verification. A clean change takes four full callbacks when the host answers each batch completely. Existing single and team requests keep their behavior.

With the optional history below, only a current failure of the same repeatedly repaired check can route a diagnosis to a specialist. Historical advice alone, a within-budget slowdown or unavailable evidence cannot do this. At most one authorized role gets a read-only consultation, selected in priority order. Its actor must differ from the primary. Send only that task's scoped evidence through the approved route. The host must verify permissions and data boundaries before dispatch. The primary handles other diagnoses. The adapter separates batches by `worker` (`primary` or `specialist`). CLI hosts must do the same. For a new mode start a comparable series while retaining required checks. No model is called by the coordinator itself.

For a whole-task budget across restarts, use the optional Python adapter with a trusted store bound to one task. Pass the original input without replies. Create once with `start_calls`. Omit that argument to resume using the same input. A missing record on resume or a second initialization is rejected.

```python
from Agent_Harness.orchestration import drive_saved
result = drive_saved(initial, dispatch, read=store.read, save=store.compare_and_swap, start_calls=4)
# On a later invocation, after checking the task, permissions and current effects
result = drive_saved(initial, dispatch, read=store.read, save=store.compare_and_swap)
```

The host supplies durable, access-controlled storage in the approved data boundary. The record includes replies. Use a single writer. `read()` returns the exact current record or `None` only for confirmed absence. `save(old, new)` must atomically compare the prior record (including absence), persist the replacement and return `True` only on success. A blind overwrite is unsafe. The adapter checks readback before dispatch and charges each attempted callback in advance. `calls_used` and `calls_left` refer to the task. Exhaustion stops new calls and leaves required verification pending.

After an uncertain effect, `HOLD` with `pause: RECONCILE` returns pending IDs and a ticket. Verify actual effects and authority independently. Once resolved pass `resolution={"ticket": ticket, "answers": observed_answers}` on resume. Supply verified replies keyed by the pending IDs. Omit a pending answer only after confirming no effect and that a retry is safe. Unresolved cases stay on hold. The ticket binds the record, provides no authentication and never refunds a call. The adapter does not create storage, manage account limits or guarantee exactly-once external effects.

### Learn which checks to run first

This optional pilot uses the last three comparable reviews to prioritize work. It adds no model calls or verification exemptions. Start with the same request and this additional top-level field.

```json
{"learning":{"series":"warm-list-refresh","watch_sha256":null}}
```

Choose a stable series for the same task family and environment. Only after checking the actual evidence and accepting a `REVIEWED` candidate, retain its `watch` and `watch_sha256` in the authorized task record. On the next request use that candidate as the base, return the watch unchanged, and put the **previously trusted** digest in `learning.watch_sha256`. The digest covers the watch encoded as Python `json.dumps(watch, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")`. It detects replacement against a trusted pin. It cannot authenticate supplied observations or prove a review happened. A held attempt produces no new learning pin.

The host checks `guidance.check_first` before scheduling verification. Two or more first-attempt misses corrected in the reviewed window put a check first. Repeated final metric regressions within budget follow. Counts break ties within each group, then IDs. `consult` names the role responsible for the first item. Use that perspective in the current executor unless separate help is warranted and authorized. The same hints appear in proposal and verification tasks. Keep every required check. `recurred` lists highlighted signals observed again, allowing comparison with the next result. A quiet window removes the extra priority while preserving existing obligations.

The tool checks project, exact source continuity, series, mode, paths and check and metric definitions. Baseline samples can be refreshed. Reconcile changed work or a different integration commit before starting a new series. Keep outstanding checks and approved exclusions. To stop the pilot, retain the original record and pass only the ordinary watch fields (`project`, `base`, `contracts`) without the top-level learning field. The tool never writes a learning store or modifies policy.
