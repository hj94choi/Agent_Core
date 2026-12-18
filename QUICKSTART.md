# Quick Start

For Core-governed work, use the verified current [Agent Operations Specification (AOS)](Specification/SPECIFICATION.md), either through authorized Git reads or an exact supplied copy. Ordinary questions follow the lightweight [ChatGPT Guidance](CHATGPT.md) without an unnecessary Core lookup. Configure a short project pointer only if useful; the host may not load it automatically. A [project example](Specification/Examples/AGENTS.md) is optional.

Define the goal, allowed scope, exclusions and acceptance criteria in the request or existing task record. Read the relevant sources and [engineering guidance](Engineering_Standards/README.md), do the authorized work and use the existing project checks. Reuse matching evidence. Do not turn missing optional Core tooling into a blocker. When an actual mandatory capability or check is unavailable, preserve the result and isolate only the dependent action.

Keep resume information in the existing PR, issue, commit or handoff when needed: goal/scope, current candidate, observed effects/checks, remaining work and recovery point. Resume or update an existing record only when the current request matches its task scope and the candidate identity has been verified against the actual source. For unrelated work, use its own existing authorized task record; preserve unresolved work and its evidence. Do not create a separate state file by default. User intervention is reserved for real decisions or a necessary unavailable capability.

## Start in an AI host

For ordinary ChatGPT, use the [copyable instructions and source-access guide](CHATGPT.md). They distinguish a live read, an attached snapshot, and an unavailable source.

1. In your existing chat, project instructions or agent entry point, identify the canonical Core source (for example, the repository URL and `Specification/SPECIFICATION.md` path). Use a host-supported, authorized read mechanism or provide a verified exact copy. A URL alone does not grant access.
2. Give the AI one concrete task with its allowed scope, exclusions and acceptance criteria. The [optional project example](Specification/Examples/AGENTS.md) shows how to link existing project guidance and checks rather than copying the rules.
3. Ask it to report the source/version it actually read and any unavailable source or capability. Confirm that the first task follows your scope and uses your project's checks. For subsequent chats, reuse the short pointer and check that it is loaded; do not assume automatic cross-chat enforcement.

For a first chat or a host that does not load project instructions automatically, adapt this short message:

```text
Use the current Agent Operations Specification (AOS) at <canonical URL or verified copy>.
Read only the relevant engineering standards and project guidance.
My task: <goal>. Allowed scope: <scope>. Exclusions: <limits>.
Acceptance: <existing checks or expected result>.
Report the source used, actual results and remaining limitations.
```

## Coordinate a substantial change

The [execution rules](Specification/SPECIFICATION.md#8-execution-aut) apply even in a chat with no tools. Start with the user's goal, accepted behavior, exclusions and how to observe success. For a faster list view, for example, keep keyboard focus, keep a removed progress bar absent, and measure refresh time together with memory. Defer a speculative cache until repeated work is measured. Verify the changed product. A layout calculation alone cannot prove the rendered view or focus transfer.

An authorized host can call [orchestrate](Agent_Harness/orchestration.py) or pass one UTF-8 JSON request up to 1 MiB on stdin to `python -B Tools/core.py orchestrate`. The executor maintains the request in the existing task context. Here is a minimal start for a measured change.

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

For Python, key a `unit` check by its exact unittest ID. Review the returned `unit_plan.json` string and preserve its exact ASCII bytes without a trailing newline outside the checkout. Independently check and pin the digest. Use the [scoped audit](#reconcile-a-cross-role-review-optional) with the full required inventory and return its fresh JSON receipt as `audit`. The projection groups unit cases by role. Non-unit evidence stays separate.

The Python adapter `drive(request, dispatch)` calls a host-supplied `dispatch(stage, tasks)` returning a dictionary of answers by ID. It adds replies to the request and stops on a partial batch. The host controls permissions, execution, persistence and verification. Treat proposals as data. Never run commands from replies. See the [worked loop](Tools/Tests/test_orchestration.py) and [Git audit test](Tools/Tests/test_project_unittest.py).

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

## Review a project change

Keep one current task record in the project or its approved private store. Link the public rules and any required private instructions by reference. Before resuming, compare the recorded project, baseline and outstanding checks with the current source and task. Treat a completed step from an older revision as history. Reuse matching evidence and keep open checks visible.

For reviewed Python projects, the existing audit can check committed paths, run the source audit and then execute selected unit tests. Use the exact base and candidate commit IDs, approved paths and required test selection from the task. Repeat each path and test flag as needed.

```text
python -B Tools/core.py audit --repo PROJECT --base-ref BASE_SHA --ref CANDIDATE_SHA --allow-path module.py --unit-test tests.test_module --expected-tests 3
```

Use a clean candidate checkout and an eligible interpreter. The [test runner](Agent_Harness/unittest_runner.py) uses Python isolated mode, a fresh bytecode cache path and the explicit project root. Use trusted, finite tests only. Module imports and discovery can have side effects before the test bodies run. This command provides no sandbox.

A path outside scope stops the test run. Require a successful exit and the final JSON test receipt for the reviewed base, candidate, paths, selectors and distinct test IDs. The runner checks that the test class and underlying method come from tracked Python files. Generated or external tests whose source cannot be established need the project's own verification route. Each selected test must start, report success and finish. Skips, expected failures, duplicate selections, missing outcomes, source drift and unexpected counts prevent a verified result. The JSON records individual outcomes and distinguishes selection, fixture and test failures. Detailed diagnostics remain on stderr.

### Keep required checks across revisions

Select critical test IDs from the reviewed task or project requirements before running the candidate. A count alone can miss a replaced test. Add `--require-test tests.test_module.Layout.test_restore` for each required ID. Include those tests in the selectors. Missing IDs or a count mismatch stop the run before any test body executes.

For a comparison, save the final JSON object from a previous scoped run outside the checkout. Supply it as `--baseline-receipt FILE` when its candidate commit is the new `--base-ref`. Use a reviewed, complete receipt from the same project and comparable environment, in UTF-8 up to 1 MiB. Receipts without per-test outcomes cannot establish this comparison. Each previous ID becomes required alongside the explicit IDs. Run any added tests by adjusting the selectors and expected count.

The new receipt identifies the previous file by SHA-256 and reports added, regressed, recovered, still failing and unconfirmed tests. Review changes to the assertions as well. A name match cannot establish equivalent behavior. The comparison cannot authenticate historical files or substitute for current execution. Preserve other acceptance checks, including native UI and build verification. The receipt leaves completion at `NOT_RUN`.

### Reconcile a cross-role review (optional)

For a reviewed Python change, record what is needed now (`function`), foreseeable needs (`future`), costs (`performance`) and usability (`design`). Have a different role challenge each finding. Resolve conflicts, implement accepted changes and select mandatory test IDs independently. Keep this record outside the checkout. Add these options to the scoped audit above:

```text
--require-test tests.test_module.Layout.test_restore --role-review REVIEW.json --role-review-sha256 REVIEW_SHA256
```

Pin the lowercase SHA-256 of the reviewed bytes in the task record, **not** from an unchecked replacement at run time. Use one UTF-8 JSON object up to 1 MiB with exactly these fields: `goal` (nonblank), `base` and `commit` (exact audit SHAs), `changed_paths` (actual nonempty sorted changed file list, not the allowlist) and `findings` (array). Example finding:

```json
{"id":"restore","role":"function","reviewed_by":"design","decision":"accepted","mandatory":true,"conflict_open":false,"rationale":"Preserve layout when reopening","proof":["tests.test_module.Layout.test_restore"]}
```

All four roles must contribute and review. Each finding needs a unique ID (1–64 ASCII letters, digits, dots, underscores or hyphens), a rationale and no open conflict. At least one finding and every mandatory finding must be `accepted`. Assign each accepted finding one or more distinct explicit `--require-test` IDs; do not reuse an ID across findings. Optional `deferred` and `rejected` findings use `proof: []`. See the [complete fixture](Tools/Tests/test_project_unittest.py) (`role_plan`).

An invalid review stops before project imports. The final scoped test receipt adds `role_review` with the pin, finding IDs, decisions and current case outcomes in input order. Require exit zero and `CONSISTENT`; a failing or incomplete suite cannot satisfy the review. A prior receipt adds obligations only. The pin detects substitution, not authorship, independent agents or relevance of assertions. Provenance stays `UNVERIFIED` and completion stays `NOT_RUN`. This offline check does not dispatch agents, enforce chat behavior, establish performance gains or native acceptance, or authorize integration, publication or deployment. Keep quantitative benchmarks and real-host checks separate.

## Verify Agent Core changes

Run the verification command locally by default. Hosted CI is optional, not a prerequisite for opening or merging a PR.

```sh
python -B Tools/core.py verify --base-ref BASE_COMMIT
```

Use a clean checkout of the candidate and the reviewed baseline commit. Python checks for lost or heavily reduced source and actual tracked path spelling, validates the committed ChatGPT instruction block and the Specification, and runs the existing Specification and Core tool tests. Verification refuses assume-unchanged and skip-worktree index flags and checks tracked Python and Specification execution inputs against their committed bytes (normal CRLF checkout conversion is allowed). Independent regression suites both run after a suite failure; any mandatory failure still returns a nonzero exit code. For intentional edited moves, follow the [reviewed-move audit procedure](CHATGPT.md#review-python-cleanup) with exact commit IDs; never suppress unresolved findings.

Use the [local-first Actions policy](Engineering_Standards/DEVELOPMENT.md#github-actions-and-availability-local-first) if a needed check cannot run locally. Ask the Owner before dispatching or knowingly triggering optional CI. The [GitHub workflow](.github/workflows/core-verification.yml) is manual-only: after it is available on the default branch, an approved run selects the reviewed ref and supplies full `base_commit` and `candidate_commit` SHAs (the candidate must match the selected ref at dispatch). If needed, supply only already reviewed move pairs as a JSON array of `[old, new]` pairs through `reviewed_moves`; the default is `[]`. The same Core CLI and audit protections apply. Inputs do not authorize a run or independently establish review. Do not wait for a pending run in the current response; return the actual status and confirmed run link, then reconcile it on a later request. Manual dispatch is not a substitute for an existing required server-side PR check. Other repositories retain their own mandatory gates and must check existing automatic triggers before writes.

## Checkout path transition

Git tree paths are case-sensitive, even when the existing Windows filesystem treats case variants as the same path. Before updating, preserve existing local changes, untracked/ignored data and the current checkout; never use a forced checkout, reset, global `core.ignorecase` change or blanket cleanup to force a rename. Use the reviewed full target commit ID and the repository's normal authorized update route. After a clean update, run this read-only check from the candidate checkout:

```sh
python -B Tools/core.py paths --ref CANDIDATE_COMMIT_SHA
```

The checker requires the selected commit at HEAD and reads actual directory entry names for every tracked path, detecting missing paths, spelling differences, case aliases, symlinks and reparse points. It does not alter files, change Git settings or assert that file contents, ignored files or the full verification suite are correct. The full `verify` command also performs this check after its source audit.

If a case-only transition fails, preserve the existing checkout rather than repeatedly pulling or forcibly renaming directories. Where the exact reviewed commit already exists locally and the destination is an authorized new, unused sibling workspace, a fresh linked worktree is the safe alternative: `git worktree add --detach NEW_UNUSED_PATH CANDIDATE_COMMIT_SHA`. Run the path check inside that worktree and check Git status before using it. Keep the original checkout and local data untouched; do not automatically delete, replace or relocate the original workspace. Verify Windows behavior on an actual Windows host before reporting Windows transition acceptance. Linux fixture checks are not Windows acceptance.

## Optional private user context

For simple use, keep preferences and boundaries in the request or existing personal instructions. If the same context is needed across projects, create a private local folder or, if you want authorized remote access, your own private repository named `User_Context` (the name and layout are optional). Do not clone or publish another person's context. Start with only the information you need.

### Minimal example

The following fictional templates are deliberately empty of personal data and grants. Replace placeholders privately; omit irrelevant fields. Keep facts and preferences separate from operating instructions.

**User_Context/AGENTS.md** — user-specific instructions and authority boundaries:

```markdown
# User instructions
- Core source: <canonical URL or verified exact copy>
- User profile: PROFILE.md
- Response and work preferences: <your preferences>
- Allowed routine actions: <explicit scope; none implied>
- Ask before: <decisions or effects you reserve>
- Exclusions: <data, hosts or actions outside scope>
```

**User_Context/PROFILE.md** — relevant facts, environment and preferences:

```markdown
# User profile
- Preferred language: <your choice>
- Relevant working environment: <verified facts, if needed>
- Workflow preferences: <your preferences>
- Last reviewed: <date>
```

Use these as examples, not mandatory files. Do not put passwords, tokens, sensitive logs or unnecessary personal information in the context, even in a private repository. Keep secrets in an appropriate secret store. Instructions and repository access do not themselves confer permission to execute actions.

### Connect and maintain it

- In the AI host's supported personal instructions, project instructions or private agent entry point, add a short pointer to your own private source, alongside the Core pointer. For example: "For my tasks, read the relevant authorized User_Context/AGENTS.md and PROFILE.md at <private source or verified local copy>. Use the current Core rules and applicable project guidance. If access is unavailable, report that limitation; do not invent preferences or grants." Keep private pointers and contents out of public project files. Authorize only the necessary access through the host; never paste credentials into a prompt.
- Check that the host can actually retrieve the intended files in a fresh conversation. If it cannot, supply only the relevant, permitted excerpts or a verified copy. Missing optional context need not block independent work, but missing authority blocks the affected action. Different hosts may have different access.
- Update the private source when your confirmed preferences, facts or grants change. Review the exact change and verify persistence before relying on it. Keep existing project requirements in their owning project; do not duplicate Core rules or treat memory, stale copies or generated summaries as a second authority. Refresh relevant context at task start or when it changes. No automatic creation, synchronization, memory update or permission grant is implied.

For Core rule maintenance only, see the [optional validator](Specification/README.md#maintainer-checks). Previous Harness users should keep their [exact historical revision](Legacy_Harness/README.md) for in-flight work. No installation or migration is implied.
