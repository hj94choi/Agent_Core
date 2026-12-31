# Parallel Sessions guide

[Quick start](../QUICKSTART.md) · [Command reference](../QUICKSTART.md#command-reference)

## Parallel sessions

Continue a long task even when all optional work stays local. First reserve any independent checks, including required reviews. Before accepting a fresh plan, keep unassigned reads with the lead. By default `parallel_reads` lists already assigned external reads. Empty hints leave the reads in `next`. They never cancel a task.

To compare queues, supply total available slots including the lead, a conservative per-peer cost in milliseconds for dispatch, repeated context and collection, and estimates for each ready lead-owned read. For example, on a draft with three such reads:

```sh
python -B Tools/core.py delivery --sessions 3 --handoff-ms 5000 --duration-ms suite 60000 --duration-ms docs 2000 --duration-ms audit 40000 < draft.json
```

The first `continuation.read_groups` queue stays with the lead. Here it holds the suite, while a peer gets the audit and docs. The estimate is the longest queue plus the cost of each extra worker. Missing timings, ties and insufficient savings favor fewer workers. With a split, `parallel_reads` includes both sides. These are suggestions only. Check the token budget separately, assign each additional queue to a distinct authorized worker and pin the resulting plan before dispatch. Already assigned reads stay with their owners and consume slots. A missing required reviewer holds the protected action. Never pass `--handoff-ms` when resuming an accepted plan.

One lead owns the request. In Codex, check worker availability, active tasks, budget and data boundaries. Reuse authorized idle workers. Start long independent reads early when comparable runs show how long they take. Send each worker a short assignment without waiting for the first result. Keep work with the lead if workers are unavailable or coordination would cost more than the overlap saves.

For example, give one worker a test fix in an isolated copy and another a documentation change. The lead checks the affected cases on the original revision. Collect the first result as soon as it arrives, verify it and assign any newly eligible work. Integrate both results into one candidate before final checks and publication. Workers return source identity, changes, observed results and gaps. Keep one owner for a shared checkout change, account action or send.

### Plan with a native host

With the [delivery input](Delivery.md#reconcile-delivery) above, a host can select tasks for two total worker slots using its previously saved intake commitment.

```sh
python -B Tools/core.py delivery --accepted DIGEST --sessions 2
```

To prioritize reads, add `--duration-ms STEP MS` to the command above once per estimated read. Use exact step IDs and positive integer milliseconds from comparable runs. If `reload` and `inspect` are ready for different workers, `--duration-ms reload 400 --duration-ms inspect 1600` puts `inspect` first. In Python, pass `duration_ms={"reload": 400, "inspect": 1600}` to `session_batch` or `run_sessions`. Keep estimates in the host, separate from the pinned plan and receipts.

The planner excludes busy owners and attempted steps, then takes the first eligible task per free owner. With at least two total slots, it sorts estimated reads longest first among their own positions before filling available slots. Ties preserve the original order. Writes and reads without estimates stay in place. Omitting estimates or using one slot preserves the default order. Estimates grant no permissions and authorize no added cost.

- `sessions` lists assignments for this decision. The original `next` field reflects planning before worker grants. If two writes compete, only an authorized write can take a session slot. Put required ordering in `after`. Use a single scheduling path. The CLI only plans. A host must reserve each step before dispatch, record the actual session identifier and verify the returned evidence. Never execute plan text as commands.
- Supply 0 to 4 total slots, including existing running and uncertain attempts. Use distinct owners for independent sessions. Use the same target ID for all aliases of a shared resource. Multiple reads can share a stable target. Writes require exclusive access. Add `--write-id STEP_ID` for each separately authorized isolated write to consider. This flag grants no permission.
- Check pause, stop, permissions and the pinned revision at dispatch. Reconcile existing work before retrying. Record new observations and plan again as results arrive. Stop scheduling on pause or stop and use the host's controls for live workers. Never count a reservation as a confirmed start.

### Cross-check a fixed candidate

For a consequential decision, identify the author, the fixed input and the effects that must wait. Choose checks with different failure modes. Give separate reviewers the original evidence and withhold conclusions until each returns. A shared account or shared history can compromise independence. Check who actually ran each task. Use the equivalent procedure directly when a host does not run the adapter.

For example, start with lead-owned reads called `content` and `literal` on the same immutable target and a write called `publish`. Add the following object **inside the plan** before pinning it.

```json
{
  "review": {
    "author": "writer",
    "reviewers": ["source-reviewer", "format-reviewer"],
    "checks": ["content", "literal"],
    "effects": ["publish"]
  }
}
```

The CLI and Python adapter assign eligible reviewers in list order and append both prerequisites to each named write. Existing prerequisites remain in force. The review must have at least two independent reads. Supply stable host identities. The planner excludes the author, lead and named effect owners. It compares reviewer and session IDs without regard to case. Use a single target ID for the candidate. Keep preparation writes in an earlier stage. Inspect the proposed assignments before accepting the commitment. A missing reviewer, split target or dependency between reviews invalidates the plan. Correct the input before dispatch.

With two available slots the reads can overlap. With one slot the same reviewers can run in sequence. The host supplies capacity, isolation, trusted results and permissions. Verify the actual reviewer and input for each receipt. A failed or uncertain review holds the listed effects while unrelated eligible work proceeds. A different candidate needs a new pin and fresh evidence. Check the scope of any prior grant separately and reconcile attempted writes before retrying.

Existing plans without `review` retain their explicit owners and dependencies. The adapter cannot infer a missing requirement, enroll a host, identify aliases across accounts or grant a write. See [the measured comparison](../EVALUATION.md#parallel-review).

Each `run_sessions` call validates a private copy of the plan and targets once. Set write grants before calling. Keep inputs and grants stable during callbacks. A change requires reconciliation. Use the control callback for pause or stop. After an interruption, read back the saved reservations and verify the actual effects before resuming. A new call validates the plan again. See [review overhead](../EVALUATION.md#review-overhead).

### Run with a trusted Python host

The [delivery adapter](../Agent_Harness/delivery.py) can drive thread-safe host callbacks. Use a trusted store dedicated to the pinned task. Keep the original commitment separately. This example assumes a host that supplies those callbacks.

```python
from Agent_Harness.delivery import run_sessions

result = run_sessions(
    plan, targets, accepted=original_commitment, capacity=2,
    read=read_receipts, save=compare_and_swap, control=current_control,
    dispatch=run_and_verify, max_calls=remaining_calls,
)
```

The lead reads the complete receipt map with `read()`. Only at initial intake is it empty. `save(old, new)` must atomically compare the complete current map with `old`, replace it with `new` on a match and return True on success. The adapter checks readback and reserves each step as RUNNING before submitting it. `control()` returns `continue`, `pause` or `stop`. The adapter drains submitted callbacks. The host owns live cancellation, authorization, actual process limits and recovery from a lost store.

`dispatch(task)` starts or resumes the authorized worker, checks the original result, then returns a state and nonempty evidence reference. Acceptable states are PASS, BLOCKED, FAIL, UNCERTAIN and UNVERIFIED. Resolve lost or ambiguous attempts before dispatching again. Errors or malformed returns leave an uncertain receipt. A stale or conflicting store stops scheduling. Inspect the original worker records before resolving any outstanding reservations.

The default covers read steps. Pass `writes` as a list of explicitly authorized isolated step IDs only when the host enforces separate targets. Workers never update the lead's receipt map. Each step gets at most one attempt per invocation. Subtract `calls_used` from the host's remaining allowance across invocations and account for interrupted starts. The host must enforce real usage limits independently. This adapter does not install a service, start a model by itself or change the existing team review adapter.

### Repeated independent reads

If dispatch takes a material share of elapsed time, send each available worker a bounded queue. Before pinning a new plan, use comparable measurements in milliseconds. Allow for the observed delay between successive starts.

```python
from Agent_Harness.delivery import read_queues

queues = read_queues({"inspect": 900, "reload": 750, "links": 250},
                     workers=["primary", "second"], start_gap_ms=100)
# primary checks inspect, second checks reload then links
```

When one worker consistently finishes last, compare both worker spans and the time outside them. Before accepting a new plan, expand a slow group into independently runnable IDs. Keep shared setup, ordered tests and dependent steps together. Use the last comparable per-ID times with `read_queues`. Check the exact IDs at assignment and again on return.

```python
from collections import Counter

def check_coverage(required_ids, groups):
    expected = Counter(required_ids)
    actual = Counter(case for group in groups.values() for case in group)
    if not expected or any(n != 1 for n in expected.values()) or actual != expected:
        raise ValueError("Missing, repeated or substituted check")
```

Require successful, current results as well as coverage. If a required independent reviewer would be lost by splitting, preserve the review boundary. This is a host scheduling step. The standard verification command still runs its mandatory suites.

Review the proposed owners and preserve each queue's order in the plan. Omit unused workers. Pin the independent read plan with `commitment`. Never rebalance an accepted plan in place. Keep dependencies, writes and required ordering on the standard path.

Reserve each queue once in the host. Give each worker a separate receipt snapshot and exclusive storage for its own results. Call `run_checks` with `worker` set to the pinned owner, `accepted` set to the pin and the usual trusted callbacks. It checks control between reads and runs only that owner's fresh, unstarted steps. A running or uncertain item holds its owner's queue. The host must stop new starts on pause or changed input, reconcile interrupted reservations and verify individual results before merging by step ID. Check the complete plan with `delivery`. A worker's partial view cannot certify other workers.

### Start work while other sessions join

When the lead can run an independent check without blocking coordination, include it as the first worker. Measure delays from that worker's start. For irregular starts use `start_offsets_ms={"lead": 0, "peer": 250}` in `read_queues` instead of a uniform gap. Do not assign the lead a required independent review of its own work.

With comparable observations at each available count, compare full batches before pinning owners. Here two reads take slightly longer when run together. The first round pays for dispatch and subsequent rounds reuse both workers.

```python
from Agent_Harness.delivery import choose_read_schedule

choice = choose_read_schedule(
    {1: {"inspect": 900, "reload": 750}, 2: {"inspect": 990, "reload": 820}},
    workers=["lead", "peer"], start_offsets_ms={"lead": 0, "peer": 250},
    rounds=3, min_saving_ms=100,
)
# Two workers. First round 1070 ms, then 990 ms twice, for 3050 ms.
```

Supply measured times for the same IDs at each prefix of the available worker list. Each larger group must beat the currently selected group by more than the margin. The planner still considers three workers if two offer too little gain. It skips groups with unused workers in the first round and returns `count`, `estimated_ms`, `first` and `repeat`. Use `repeat` only for already authorized rounds whose workers remain available. Fall back to the established planner when measurements are missing.

Check each proposed queue against scope and budget. Pin distinct round IDs and owners before launch. Start the local queue without delaying dispatch. If the host cannot coordinate concurrently, keep the lead free. Each authorized worker uses `run_checks` with a trusted `save(step_id, row)` callback that returns the persisted row. Reconcile every worker and verify the full round before releasing the next. Queue order follows plan insertion order. Use explicit dependencies for mandatory order. No schedule launches a worker or changes a grant.

### Independent rounds without a shared barrier

When checks across rounds are independent and no intermediate sign-off is required, the host may plan one bounded window before intake. For example, call `read_window({"scan": 8, "links": 5}, workers=["lead", "peer"], rounds=2)` from `Agent_Harness.delivery`. The lead takes the longer queue first and the peer takes it in the second round. The function plans one to four rounds and never dispatches work.

Authorize all reads in advance. Pin each round with a distinct ID, owners and targets. Reserve each worker once, check stop and source validity between reads and verify each receipt before continuing locally. Keep uncertain work on hold. Reconcile all results before any dependent action. Retain the ordinary round barrier for dependencies, changing inputs, writes, required independent reviews or hosts that cannot honor these controls.

### Reuse sessions across different batches

For one to four independent batches with different work, [select capacity](#plan-capacity-for-the-current-workload) first. If workers can remain available without a shared barrier, pass the selected workers and their initial delays to `read_batches`. Supply positive integer milliseconds per read under comparable load. The planner uses the caller's batch order and carries each worker's estimated finish time forward. Omitted workers have no assignment.

```python
from Agent_Harness.read_capacity import read_batches

queues = read_batches(
    {"source": {"scan": 8}, "examples": {"scan": 4, "links": 3}},
    workers=["first", "second"], start_offsets_ms={"first": 0, "second": 5})
assert queues == {"first": {"source": ["scan"], "examples": ["links"]},
                  "second": {"examples": ["scan"]}}
```

The second worker can start the examples at 5 ms while the first finishes the source scan at 8 ms. Batch order sets local priority only. Include both the batch name and the read ID in each unique pinned step. Reserve each owner's queue once and use the [independent round controls](#independent-rounds-without-a-shared-barrier) for every read. Verify exact coverage across all owners before accepting the series. If later work depends on earlier results, keep the barrier.

The planner does not dispatch work or predict whether reuse will win. Compare end-to-end times with [matched controls](../EVALUATION.md#independent-batches). Keep an already efficient single assignment when no separate batch receipts are needed.

### Account for uneven worker speeds

When the same workers repeatedly finish at different speeds on the same reads, compare estimates by worker before binding ownership. For small independent batches, `balance_read_window` starts with `read_window` and tries exchanging two reads within each round. It preserves every round's active workers and queue sizes. Use recent observations under comparable load. Without them, keep the original plan.

```python
from Agent_Harness.read_capacity import balance_read_window

costs = {"scan": 20, "list": 10}
samples = {"local": {"scan": 20, "list": 10}, "peer": {"scan": 12, "list": 8}}
window = balance_read_window(costs, workers=["local", "peer"], rounds=1, worker_ms=samples)
assert window[0]["peer"] == ["scan"]
```

The search compares pairs of reads and can take quadratic time per round. It can miss a better allocation. Include planning in the cost comparison and check measured finish times. Never move a reserved read or a dependent operation.

### Compare equal batches

Use the same read IDs and number of rounds on both versions. Run each serial and parallel pair on the same host. Include verified collection in both times. Alternate the version order and select settings before collecting fresh evidence. Use distinct block IDs with the same keys on both sides. Each value contains the serial and parallel times in positive integer microseconds.

```python
from Agent_Harness.delivery import compare_read_scaling

before = {"first": (12000, 5000), "second": (12300, 5100)}
after = {"first": (11400, 4300), "second": (11700, 4500)}
comparison = compare_read_scaling(before, after, workers=3)
print(comparison["efficiency_delta_pp"], comparison["improved"])
```

The helper checks whether aggregate parallel time fell, serial time held or improved, aggregate efficiency rose and a strict majority of pairs improved in efficiency. The host checks that input cases and verified outcomes match. The decision does not measure statistical confidence, start a worker or authorize a wider scope.

### Select a measured worker count

For repeated independent reads, give `choose_read_capacity` a complete set of elapsed microseconds for each authorized count. Include dispatch and collection. Use a separate set for cold starts. Compare the same cases at every count. Set the minimum saving per block above the usual timing noise.

```python
from Agent_Harness.read_capacity import choose_read_capacity

blocks = {"first": {1: 12000, 2: 6500, 3: 4800},
          "second": {1: 12200, 2: 6600, 3: 4900}}
choice = choose_read_capacity(blocks, capacity=3, minimum_efficiency_pct=90, min_saving_us=200)
assert choice["count"] == 2
```

The third worker is faster in this example but misses the requested efficiency floor. The helper compares each larger count with the current choice. It requires the saving to exceed the margin on average and in more than half of the blocks. Read `details` for the comparison count, wins, total savings and efficiency in basis points. Apply the recommendation before assigning workers and pinning the plan. It cannot start sessions or confer authority.

### Plan capacity for the current workload

Use comparable timings from the same host, work type, startup state and size range. Check the IDs and quality of all outputs first. Include dispatch through receipt in each observed block. For the estimate, supply service time per item at each count, offsets relative to the first worker and common coordination time per round. Keep these components disjoint.

```python
from Agent_Harness.delivery import choose_read_schedule

def plan(size, measurements):
    return choose_read_schedule(
        {n: {key: size for key in "abcdef"} for n in (1, 2, 3)},
        workers=["first", "second", "third"],
        start_offsets_ms={"first": 0, "second": 5, "third": 10},
        handoff_ms=20, observed_us=measurements, minimum_efficiency_pct=90)

assert plan(10, {"a": {1: 80000, 2: 55000, 3: 50000},
                 "b": {1: 81000, 2: 57000, 3: 51000}})["count"] == 1
assert plan(500, {"a": {1: 3020000, 2: 1525000, 3: 1030000},
                  "b": {1: 3010000, 2: 1540000, 3: 1040000}})["count"] == 3
```

These are examples. With observations, the planner tries one exchange per worker pair to shorten uneven queues. It includes delays in the first round and refines repeat queues separately. It compares each count with the last one that passed both gates. A result with `basis="observations_and_estimates"` still predicts a schedule. Recheck changed assignments on new work. The predicted schedule and the measured aggregate must meet the efficiency floor. Both must save more than the margin, with measured wins in a strict majority of blocks. Supply the margin in milliseconds. Without comparable evidence, keep discretionary short work local and collect fresh samples. Omitting `observed_us` gives estimates only. Retain mandatory independent checks regardless of capacity.

Prepare all authorized read assignments together. Give a reused worker a short reference to its exact read IDs and pinned inputs through a trusted host. Confirm that it resolved the current assignment and returned evidence for every ID. On hosts with atomic compare-and-swap and complete readback, `run_sessions(..., reserve_reads=True)` can reserve adjacent eligible reads in one store update. The default remains individual reservation. The adapter checks control before each submission and restores only known unsubmitted slots on pause or stop. After a crash, reconcile every outstanding reservation before reusing it. Writes keep individual reservations. This option does not change how a host transports messages.

### Optional placement inside disposable workers

When simultaneous commands take longer than the same commands run alone, first check queue balance and coordination costs. If the host supports isolated workers, test sharing one eligible logical processor per physical core. Compare this with the unchanged scheduler on the same workload. Retain the default unless fresh paired trials support placement. Recheck after a host or workload change.

The host supplies trusted `current()` and `apply(pool)` callbacks for the current disposable process, plus disjoint lists of eligible logical processor IDs grouped by physical core in preference order. Exclude reserved cores. Use the same ordered topology and initial eligibility on each worker. A worker can run its existing assigned reads inside this scope.

```python
from Agent_Harness.worker_pool import shared_worker_pool

def run_placed(groups, workers, current, apply, run_reserved_reads):
    with shared_worker_pool(groups, workers=workers, current=current, apply=apply):
        return run_reserved_reads()
```

Keep the controller, shared applications and single-worker path unchanged. Verify the effective placement of child workloads on the target platform. Include setup, readback, restoration and result collection in the timings. On a callback error, stop and reconcile the worker and any receipts before considering another attempt. Placement does not authorize a process, change a task owner or waive checks.
