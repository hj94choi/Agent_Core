# Delivery guide

[Quick start](../QUICKSTART.md) · [Command reference](../QUICKSTART.md#command-reference)

## Reconcile delivery

For a delegated goal, keep the lead responsible through verification. Check for a matching host goal and use supported background work. Register a formal goal only when the host permits it and the required instruction exists. A checklist alone does not start a persistent session. If the host cannot resume automatically, preserve the next safe action in the existing project record.

Use the original request to establish the accepted plan in the existing project record. Include every required user path, preservation check and delivery step. One lead reconciles changes in scope. The host supplies the plan, current target revisions and verified observations. A response, proposed change or review verdict alone cannot establish a pass.

Pass one JSON object on stdin to `python -B Tools/core.py delivery` (UTF-8, up to 1 MiB). Start with empty receipts only at initial intake. The planner treats an absent receipt as work that has not started. Example for an isolated checkout

```json
{
  "plan": {
    "goal": "Keep the current selection when reloading the list", "owner": "lead",
    "steps": {
      "reload": {
        "target": "viewer", "kind": "read", "owner": "tester", "after": [],
        "action": "Reload the filtered list with row B selected",
        "accept": "Row B stays selected and the filter remains active",
        "retry": "Compare selected row IDs before and after the refresh"
      }
    }
  },
  "targets": {"viewer": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},
  "control": "continue", "receipts": {}
}
```

- For each item in `next`, check authority and the current candidate before acting. Put prerequisite IDs in `after`. Declare all mutations as `write`. Use one target name per shared resource. Pause or stop with `control` set to `pause` or `stop`. The caller handles running processes and explicit resumption.
- Keep the latest verified receipt by step ID, with `binding` from that task, `state` and a nonempty `evidence` reference or concrete reason. Use PASS, FAIL, BLOCKED, RUNNING, UNCERTAIN, NOT_RUN or UNVERIFIED. The binding detects mismatches. It cannot authenticate a caller or prove a real observation. Keep unresolved attempts across plan changes. Settle their actual effects before replacing receipts.
- At intake, compare the empty-receipt plan with the request and save its `commitment` separately in the host's existing trusted record. Keep it across reports and handoffs. Never derive the expected value from a candidate report. Pass that original value to `python -B Tools/core.py delivery --accepted DIGEST` on subsequent reads. It covers the full plan and target map. Reconcile drift and outstanding effects before explicitly accepting any replacement.
- Exit 0 requires the saved commitment and all matching PASS receipts. Exit 1 includes UNBOUND for formerly successful calls without a pin, unfinished, paused or stopped. Exit 2 includes a mismatched plan or target. The Python planner retains its plan-local status for compatibility. Only `deliverable` with the separately supplied `accepted` value qualifies for host closure. A digest cannot establish that the intake was complete or an observation true.
- On resumption, recover the original plan, target and attempt records before scheduling work. For an acknowledged operation whose outcome is unknown, retain its original binding with `UNCERTAIN` and the acknowledgement as evidence. Restore access or obtain the matching result. If the binding itself is missing, hold that operation outside the planner until the original record can be reconstructed. Never submit an empty map to make lost results eligible again.
- Use `NOT_RUN` for a check known to have been skipped. Execute its original action when eligible. Diagnose a failed check and retest it after correction. Watch running work and continue independent tasks. Treat delivery to another revision as a separate target where appropriate.
- The Python adapter `run_checks` calls a trusted read-only observer returning a state and reference, then requires the exact saved receipt back. It checks control again after each report. One invocation attempts each ready read at most once. The caller owns retries, locking and any writes. Never execute strings from the request.

### Separate tasks in one session

Use the existing project record first. If a host cannot select a second task after a completed one, the executor can track a distinct user request without installing a new adapter. Preserve the completed plan, its commitment and its evidence. In the same private project record, link a separate plan with empty receipts to that result. Check authority again. Use the [delivery command](#reconcile-delivery) from an already trusted copy when available. Save the new commitment at intake and verify the new results with its own `--accepted` value. A completed preview counts for none of the implementation steps.

This checks the plans separately. It does not change the host's active selection or enable automatic reminders. Never invent a turn ID or move a reminder to a different task. If automatic host behavior is required, verify it separately and report any missing host capability. A source update alone cannot establish that behavior.

A host can use [Intakes](../Agent_Harness/delivery_scope.py) with a private store and a trusted session ID. Call `submit(turn)` for each new host turn before registering its empty plan with `record(request, initial=True)`. Serialize registration and reconciliation in the host. Each turn has one active commitment at a time. An unbound turn interrupts automatic carryover. A direct continuation can use `submit(turn, resume=True)`. To return to an older task, recover its original commitment, inspect `status(pin=...)` and select it with `resume(pin)` on an unrestricted, unbound turn. Selection grants no authority. Check the original limits before acting.

Some hosts deliver a new user instruction during the same turn. For example, the user may first request a preview, then ask for implementation after seeing it. If the preview is already verified complete, check the new request against the user's instructions and applicable permissions. Preserve the original pin. For a distinct new plan with empty receipts, call `key = tasks.follow_up_key(request)` and then `tasks.record(request, initial=True, follow_up=key)`. The key checks the session, turn, completed result and proposed plan. It cannot authorize an action. A suggestion, quoted request or question alone does not start work.

The new task starts with no credit from earlier receipts. Stop checks now follow it. The completed predecessor remains available by pin. Normal intake still rejects a different plan on a bound turn. Reconcile unfinished work under its original commitment and retain any additions in the project record. Never mark work complete just to change the selection. Respect pauses, stops and restricted turns.

Pass the exact turn to `on_stop`. A delayed event cannot borrow a different task's result. Paused and stopped plans stay quiet. A blocked plan keeps its own reminder. Settle running or uncertain effects before registering new work. Existing single-plan records remain readable. The store holds digests, status and counts. Keep plans, evidence and permissions separately. See [scope tests](../Tools/Tests/test_delivery_scope.py).

For independent team review, `drive` and `drive_saved` accept an optional `review_workers` of 1 to 4 (default 1). Only enable concurrency with authorized thread-safe, read-only proposal and challenge callbacks. Each group consumes a callback from the budget. Implementation and verification stay serial. Use `orchestrate(request, explain=True)` to inspect disagreements alongside decisions and submitted evidence. See [delivery tests](../Tools/Tests/test_delivery.py) and [parallel review tests](../Tools/Tests/test_parallel_review.py).

### Continue after each result

Read `continuation.action` alongside the original outcomes, receipts and current authority. The planner cannot start a worker or grant permission.

| Action | Lead responsibility |
| --- | --- |
| `PIN` / `RESTORE` | Before initial acceptance, inspect the existing owners and [optional read groups](Parallel_Sessions.md#parallel-sessions). With existing receipts, recover the original commitment. Never replace it to clear pending work. |
| `PLAN_READS` / `RESERVE` | Check independent reads against actual capacity or reserve the explicit session batch. Verify starts. Work locally where appropriate. |
| `OBSERVE` / `RECONCILE` | Collect active results or establish uncertain effects before any retry. Continue independent work first. |
| `CHECK_SCOPE` / `CHECK_CAPACITY` / `CHECK_LIMIT` | Check existing grants, free slots and remaining budget. Keep authorized local work moving. Preserve limits and ask only for a genuinely missing decision. |
| `DIAGNOSE` / `BLOCKED` | Resolve the failed check or specific dependency. Do not rerun unchanged attempts in a loop. |
| `PAUSE` / `STOP` / `FINISH` | Honor the control immediately. Confirm actual evidence for every outcome before reporting success. |

For example, while a package builds, an authorized worker can inspect the upgrade path on the fixed source. The lead can prepare the acceptance cases. Collect both results before testing the package. If the worker becomes unavailable, check for partial effects and continue the eligible checks locally. Keep mandatory independent reviews separate.
