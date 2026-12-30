# Quick Start

**Here for chat instructions?** [Choose where to save the starter](CHATGPT.md#one-time-setup) and [check the first reply](CHATGPT.md#first-use-check). You can stop there. The rest of this guide covers projects and optional tools.

| What are you doing? | Jump to |
| --- | --- |
| Adding Core to a repository | [Start in an AI host](#start-in-an-ai-host) · [Private context](#optional-private-user-context) |
| Planning a change | [Coordinate work](#coordinate-a-substantial-change) · [Parallel sessions](#parallel-sessions) |
| Reviewing a result or resuming work | [Review a project change](#review-a-project-change) · [Reconcile delivery](#reconcile-delivery) |
| Diagnosing a problem | [Respond to corrections](#respond-to-corrections) · [Local observations](#learn-from-project-work) · [Core Desk](#core-desk) |
| Publishing a downloadable app | [Name, first steps and download verification](#verify-a-public-application-release) |
| Testing Core itself | [Fast checks](#fast-checks) · [Verify Agent Core changes](#verify-agent-core-changes) |
| Working on UI, integrations or builds | [Desktop window controls](Engineering_Standards/UI_STANDARD.md#desktop-window-controls) · [Pull-downs and themes](#verify-desktop-interactions) · [Responsive web](Engineering_Standards/UI_STANDARD.md#responsive-web-design) · [MCP and APIs](Engineering_Standards/AI_TOOL_ADOPTION.md#tools-mcp-and-api-calls) · [Build time](Engineering_Standards/BUILD.md#reduce-clone-update-and-repeat-build-time) |

## Start in an AI host

1. **Choose the scope.** In [Codex](https://developers.openai.com/codex/guides/agents-md/), edit the project's existing `AGENTS.md` for shared guidance. Check for a more specific file or override in the working directory. For other hosts, use the project instructions they actually load.
2. **Adapt the [project example](Specification/Examples/AGENTS.md).** Keep your project's protected files, existing commands and acceptance criteria. Point to the [rules](Specification/SPECIFICATION.md) or a verified copy. Select the [standards](Engineering_Standards/README.md) that apply. Keep personal preferences in your private setup.
3. **Try a read-only task.** Start a fresh session in the project. Provide the goal, exclusions and a result you can check. For example, ask the following question.

> Which command checks this project? Show where it is defined. Do not run it or change any files.

Compare the answer with the actual project documentation or build configuration. Check the source read separately. If the command is missing, expect the assistant to say so. An invented command or a claim that the check passed would fail this trial.

### When work spans sessions

Keep simple tasks local. For substantial work, update the existing authorized task record with scope, revision, effects, open checks and recovery point. Verify persistence. Resume only the same task after reconciling current source and effects. A missing mandatory check blocks its dependent action. Use [parallel sessions](#parallel-sessions) only for authorized independent work.

### When the remembered rules differ

If remembered rules conflict, run `python -B Tools/core.py prepare --live --recheck --ref VERIFIED_SHA` with the full commit from the last verified source. The optional check verifies the GitHub repository ID, owner, name and main commit. It reads validated local Git text only for an exact match (`LOCAL_COMMIT`) and otherwise fetches the pinned file (`GITHUB_MAIN`). Apply only a `READY` result. Compare `previous_commit` and `main_commit` using `revision` (`UNCHANGED`, `CHANGED` or `UNKNOWN`). On `UNVERIFIED` (exit 2), keep any authorized fallback labeled as such. The check returns no stale text and leaves memory unchanged.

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

## Core Desk

Windows users with Git on PATH and Python 3.10+ including Tk can open `Core_Desk.cmd` from the checkout. On other supported Python desktops run `python -I -B Tools/core_desk.py`. No installation or elevation is requested. Use only a trusted, idle Git workspace and trusted private local directories.

1. **프로젝트 열기** (Ctrl+O) selects a project. **진단** (F5) checks HEAD, staging and working files. **커밋 검증** compares HEAD with its first parent for file loss. A missing parent stays unverified. Neither action executes project tests.
2. **선택 백업** copies explicitly selected working files to a new backup in a separate folder. Preserve that folder including its local path list and digest in `backup.json`. Keep the original private backup trusted. The digest cannot authenticate a replacement of both data and manifest.
3. **복구 미리보기** opens that manifest. Confirm the missing paths. **복구 실행** rechecks the preview, refuses conflicts and writes only missing files. Inspect both sides if interrupted. Permissions, staged-only changes and ignored files need separate protection.
4. **기록 연결** in the footer selects an existing approved private directory outside the checkout for the current session. **다음 점검** shows what to check next. **요약 복사** replaces the clipboard with the displayed summary only. Reconnect the same directory for later sessions. **연결 해제** keeps the files.

## Respond to corrections

Apply [FBK-040](Specification/SPECIFICATION.md#15-improvement-fbk) to the first report, including complaints embedded in another request. Reconcile the original outcome and any missed handling before ending the response. A simple question can be answered directly. A chat host that loads only the rules relies on the executor to do this. Updating this repository does not change another host's settings.

### Choose guidance by task

The [project hook](#optional-local-codex-check) selects a reminder on each eligible user message. No mode name is needed. A request to pause, stop or only explain keeps its existing handling. A correction keeps its review record. The selector changes only the guidance sent to the assistant.

| Scope | Typical request | What to focus on |
| --- | --- | --- |
| Light | Translate a sentence or calculate from supplied values | Answer directly and check the requested output. |
| Normal | Edit a file or update a setting | Inspect the affected source and check the change and existing behavior. |
| Thorough | Resume work, investigate a regression or coordinate projects | Reconcile earlier outcomes, omissions and regressions. |
| Strict | Publish a change, delete data, spend money or change permissions | Check authority, target, evidence and recovery before acting. Verify the effect. |

For example, “Translate "git push" into French” asks for words. “Translate "git push" and execute it” also asks for an external effect. The latter gets strict guidance. This never grants permission to push.

**For an executor that already retains verified Core rules**, pass the current request through standard input to select a per-task supplement. Pin the reviewed revision and run from the matching trusted checkout. Avoid putting private task text in command lines or logs.

```sh
python -I -B Tools/core.py instructions --ref REVIEWED_COMMIT --task-stdin < request.txt
```

Use the returned text for this task only. Strict selection keeps the original starter and adds a design reminder for interface tasks. Without the flag, `instructions` still returns that starter. The selector handles common Korean and English cues. Unclear follow-ups get thorough guidance. Long inputs above 48,000 characters select strict guidance and inputs above 192,000 bytes are rejected. For missing context, unsupported language or uncertainty, keep the full rules. A trusted caller can raise the minimum in [the Python interface](Agent_Harness/task_scope.py), for example `instructions(prompt, starter, minimum="strict")` during a deployment.

**All scopes retain the same requirements.** Check applicable sources, safety, approvals, verification and completion independently. Continue authorized work without asking for the same approval again. If the actual operation is more consequential than its wording suggests, apply its full requirements. Neither the hook nor the selector performs the requested operation. Updating a checkout does not replace an independently installed adapter or change a chat client's saved instructions.

Run `python -B -m unittest Tools.Tests.test_task_scope Tools.Tests.test_feedback_hook` to exercise mixed requests, quoted commands, corrections, limits and the unchanged starter. Model timing and user intervention depend on the host. These tests verify routing and boundaries.

### Optional local Codex check

A trusted local project can add an independent check through [Codex hooks](https://developers.openai.com/codex/hooks/). With the trusted Python interpreter and a reviewed, stable Core checkout, generate the two handlers for one authorized Git root and an existing private observation directory outside it.

```sh
python -I -B Tools/core.py feedback-hooks --repo PROJECT --observations PRIVATE_DIR
```

The command prints JSON. It does not write configuration or start a session. Review the absolute paths and Python command for the local shell (POSIX shell or Windows PowerShell). Merge only these entries into the trusted project's `.codex/hooks.json` without duplicating existing handlers. Keep machine paths private. Review trust in the host before use. Only enable where one additional review within the current turn is authorized. Check the installed handler with a disposable Git project before relying on it.

- `UserPromptSubmit` supplies the semantic check on each in-scope message. Explicit stop requests take priority. Common correction cues also open a local `reported / REVIEW` observation before any response. A trusted adapter that already recognizes a report may set the boolean `correction_report` in the input event, independently of these cues. Standard Codex events do not require this field. The hook uses the checkout HEAD, never a claimed fix. It does not post to Git or invoke a model.
- `Stop` looks up that project and turn even if HEAD changed. When a flagged answer appears to lack a cause, action and result or concrete blocker, it asks the host to continue once. An active continuation gets only a warning. This may use host allowance. Wording can suppress a reminder but never changes an observation to PASS. Verify and settle the issue in its existing authorized record.
- The hooks read event JSON from standard input (up to 1 MiB). They do not read transcripts or persist message text, replies, session names or paths. They use the existing bounded project observer below. A repeated event in the same turn counts once. Related hints across revisions do not prove a common cause. Storage or input errors surface as UNVERIFIED. A cue can miss reports or flag examples, so the rule applies independently of the cue list.

#### Check Unicode in a Windows test runner

A private Windows CPython runner that copies selected extensions needs `unicodedata.pyd` to run the feedback checks. The [staging helper](Agent_Harness/feedback_runtime.py) copies only that extension from the running interpreter's `DLLs` folder. It does not configure the host or start a process.

Use a fresh, host-owned directory before granting the isolated runner access. Keep the reviewed SHA-256 for the original build. For a newer release **already supported by the host**, the [Windows release helper](Agent_Harness/feedback_release.py) can supply a new digest automatically on each run.

```python
from Agent_Harness.feedback_release import verified_unicode_digest
from Agent_Harness.feedback_runtime import stage_unicode_extension

# The host has already checked the version floor, ABI and standard library.
expected = verified_unicode_digest(runner, cache_root=trusted_package_cache)
stage_unicode_extension(runner, expected_sha256=expected)
```

- Supply a resolved local Windows installer cache from trusted host configuration. Never take paths, versions or hashes from the project. Keep the original build on its fixed digest and reject downgrades.
- This supports standard Windows x64 CPython releases with one matching cached `lib.msi`. The helper uses [offline Windows signature validation](https://learn.microsoft.com/en-us/windows/win32/api/wintrust/ns-wintrust-wintrust_data), a pinned issuer and root, and the same Python Software Foundation signer for Python, the installer and its reference extension. It reads the exact release's embedded cabinet with [read-only Windows Installer access](https://learn.microsoft.com/en-us/windows/win32/api/msiquery/nf-msiquery-msiopendatabasew) and runs the system `expand.exe` for one file. The reference digest is temporary.
- Missing cache, unfamiliar signing chain, ambiguous release, changed bytes or any other preparation failure must stop the check. Discard the runner and report the result as unverified. Do not save a digest derived from the installed extension or retry with relaxed checks.

Keep isolation flags and access controls unchanged. Confirm an import and normalization assertion in the isolated process. Check that an incorrect assertion fails and a different signed release cannot supply the digest.

### Check unfinished requests

The [item detector](Agent_Harness/feedback_items.py) separates named corrections and simple task lists. The [follow-up check](Agent_Harness/feedback_scope.py) compares the reply with those items individually. For example, a verified fix for A cannot settle a missing B just because both were in one request. A same-session continuation in the same directory can surface unfinished items. Check the original instructions for their names and limits. A separate question does not resume a job.

Report each change with its check. For example, after merging a PR into main, name both and compare the merged tree with the tested tree. A merge announcement alone lacks that check. A concrete blocker explains the current gap while keeping the item open for follow-up. A zero pending count cannot prove completion or invalidate a verified result. A later failure reopens the affected item.

Explicit delegation can trigger a reminder when a reply offers to finish already authorized work later. A request to cancel clears these reminders for that conversation and directory. Required approvals, explicit limits and stop requests still take priority. The check never grants permission or repeats a prior operation.

Only keyed item fingerprints, anonymous conversation and turn identifiers, and reminder flags are kept in a separate local table, bounded to 256 entries. No transcript is read. A lost or expired entry, changed working directory, unfamiliar name or phrasing can miss a connection. A reminder is a cue to check the original request. It cannot certify tests or outputs. Verify the saved artifact with an appropriate project check before claiming success.

## Learn from project work

Use existing results when an ordinary task exposes a failure, repeated manual step or missed target. Record the smallest permitted reference with the observed scope and compare the next relevant outcome. Keep private and local-only material within its authorized boundary. One report cannot establish a common cause.

For one deliverable with a known acceptance check, [assess the project result](#assess-a-project-result). For recurring problems across revisions, use the local observer below.

The optional [local observer](Agent_Harness/feedback.py) runs without a model or network. Without a selected folder, the normal project commands write no observation database. With a folder connected, Desk records subsequent diagnoses, commit checks and recovery outcomes. For an existing scoped unit audit or project verification, the executor can add `--observations PRIVATE_DIR` once to its invocation. A storage problem is reported separately from the original outcome. Read the summary before the next related change without rerunning checks.

```sh
python -B Tools/core.py verify --repo PROJECT --observations PRIVATE_DIR
python -B Tools/core.py feedback --repo PROJECT --observations PRIVATE_DIR
```

Repeat `--repo` on the feedback command only for specifically authorized comparisons in the same data boundary. Cross-project results indicate shared categories to investigate. Only local or native observations with problems contribute. No repository discovery, project upload, policy change or scheduling occurs.

Existing build and update adapters can use the same optional interface at a known milestone. Provide the exact Git commit, a stable existing receipt identity, a workload including relevant environment and configuration, and controlled symptom identifiers. Count additional user actions only when observed. Leave unknown values unset.

```python
from Agent_Harness.feedback import observation, record

event = observation(project, commit, "update", result, proof=receipt_id,
                    origin="native", workload=installed_version_and_host_profile,
                    symptoms=observed_issue_codes, elapsed_ms=measured_ms,
                    interventions=extra_user_actions)
report = record(project, private_directory, event)
```

The local SQLite file keeps up to 256 distinct observations per resolved checkout path. Use separate locations when reusing a path for another project. Keys include host, interpreter, origin, category and workload. Retained data includes commit IDs, categories, outcomes, digests, optional times and intervention counts. Keep the file private. File names, individual test names and logs stay out of the database. At most 128 distinct symptom digests per observation are used. Recurrence needs the same symptom at two different commits in the same group. A later pass leaves previous evidence intact. Timing is the median of measured successful samples only. Unknown effort differs from zero. Summaries guide review, never replace the original evidence or authorize an action.

## Review a project change

Use the existing project test and update paths. These optional examples use a separate Core checkout.

```sh
python -B Tools/core.py verify --repo PROJECT
python -B Tools/core.py protect --repo PROJECT --backup NEW_PRIVATE_DIR --allow-path src/file.cs
python -B Tools/core.py recover --repo PROJECT --backup NEW_PRIVATE_DIR --allow-path src/file.cs --sha256 SAVED_DIGEST
```

Plain project verification checks HEAD, index and working files for deletion, emptying or severe shrinkage, including staged additions. Review moves conservatively. Untracked files lack a baseline. It executes no project tests and leaves completion open. Use [audit](CHATGPT.md#review-python-cleanup) to compare commits.

Before risky work in a trusted, idle checkout, select permitted working files explicitly, repeating `--allow-path`. Include untracked drafts if needed. Keep the separate new directory in the same approved private boundary. Save the returned paths and digest. Recovery checks the original checkout path, selection and digest first, recreates missing bytes and refuses different existing files. For a damaged file compare the independent copy. After interruption inspect both sides before retry. Only file contents are copied. Preserve permissions, staged-only versions, ignored data and configuration separately.

To rerun a reviewed suite from a trusted external scoped receipt, provide the new exact commit and newly reviewed paths. The executor derives the base, selectors, count and all previous IDs. This executes project code, so first review the source, imports and receipt. Changed suites and role reviews use the explicit route below.

```sh
python -B Tools/core.py verify --repo PROJECT --ref CANDIDATE_SHA --allow-path module.py --baseline-receipt PRIOR.json
```

For reviewed Python projects, the existing audit can check committed paths, run the source audit and then execute selected unit tests. Use the exact base and candidate commit IDs, approved paths and required test selection from the task. Repeat each path and test flag as needed.

```text
python -B Tools/core.py audit --repo PROJECT --base-ref BASE_SHA --ref CANDIDATE_SHA --allow-path module.py --unit-test tests.test_module --expected-tests 3
```

Use a clean candidate checkout and an eligible interpreter. The [test runner](Agent_Harness/unittest_runner.py) uses Python isolated mode, a fresh bytecode cache path and the explicit project root. Use trusted, finite tests only. Module imports and discovery can have side effects before the test bodies run. This command provides no sandbox.

For scoped project tests and receipt replay, `--test-timeout SECONDS` limits the direct runner to 1–86400 seconds (default 1800). Startup, source checks and cleanup can extend total elapsed time. A runner timeout returns code 2 and `UNVERIFIED` without partial credit. Inspect possible surviving descendants and side effects before retrying. The setting does not limit the whole Core verification command.

A path outside scope stops the test run. Require a successful exit and the final JSON test receipt for the reviewed base, candidate, paths, selectors and distinct test IDs. The runner checks that the test class and underlying method come from tracked Python files. Generated or external tests whose source cannot be established need the project's own verification route. Each selected test must start, report success and finish. Skips, expected failures, duplicate selections, missing outcomes, source drift and unexpected counts prevent a verified result. The JSON records individual outcomes and distinguishes selection, fixture and test failures. Detailed diagnostics remain on stderr.

If a child reports success and then exits with a nonzero status, the audit returns `UNVERIFIED` at `process_exit`. Individual successes and linked review proofs remain unverified. Check `exit` and its 32-bit representation `exit_hex` alongside the local diagnostics. A nonzero exit without a matching report is recorded at `child` without attributing it to a test. Ordinary test failures retain the observed results of other cases.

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

## Verify a public application release

Follow [repository naming and migration rules](Engineering_Standards/REPOSITORY_GOVERNANCE.md#public-application-names-and-downloads). Choose a concrete function word independently of the proposed name. For example, a build monitor should tell readers it monitors builds. Verify a GitHub ZIP release from the Core checkout with the actual About description, Markdown files and artifacts.

```sh
python -I -B Tools/core.py public-release --repo ../Build_Monitor --notes ../release/notes.md --repository example/Build_Monitor --version v1.2.3 --asset Build_Monitor-v1.2.3-windows-x64.zip --description "A desktop monitor that tracks build results." --purpose monitor --artifacts ../release
```

- Supply one or more `--purpose` words. Check that the README title describes the function, and that the description and opening prose explain it. Use `--reviewed-title "Exact Brand"` only for a reviewed naming exception. Other checks still apply.
- In the first 20 nonblank lines and 2,000 characters of both the README and release notes, introduce the app in English, link the versioned ZIP and its `.sha256` file directly using inline Markdown, and explain how to extract and run it. An intentional language exception uses `--locale-exception readme`, `--locale-exception notes` or `--locale-exception description` for the relevant document. Review the rendered language, meaning and installer steps yourself. The text checks are heuristics.
- Require exit zero, `PASS` and a matching digest for release verification. Omitting `--artifacts` runs a text preview only. The command checks the ZIP directory and digest offline. Run the project's package tests for payload contents and integrity. It cannot confirm a remote ID, tag, permissions or link availability.
- After authorized publication, check the owner, repository ID, visibility, title, tag commit and release assets. Open the rendered pages signed out, follow the links, and repeat the check with the published files. Confirm the extracted names and test the documented installation. For a rename, verify the previous download, upgrade, retained settings and rollback path.

## Verify a rendered design

An interface request can be a quick question or a high-risk release. The project hook and `instructions --task-stdin` link the [UI standard](Engineering_Standards/UI_STANDARD.md) and [icon guide](Engineering_Standards/ICONS.md) without changing the request's authority. Strict requests retain the full starter. A translation, uptime check or code-only change usually needs no visual reminder. Treat text detection as a hint. Carry the actual UI scope into the project checks even when a follow-up omits the product name.

1. **Choose a reference before changing the view.** Identify affected roles, states, supported builds and viewports. Keep real user data and captures local. Use the approved product reference or a reviewed preview for a new design. Compare the same fixture, browser or toolkit, font versions, scale, language and theme. Use a stable region when unrelated dynamic content changes. Review the entire view separately.
2. **Share the design values.** [Design_Tokens.json](Engineering_Standards/Design_Tokens.json) supplies optional starting values. From a trusted Core checkout, import `tokens` and `css_variables` from [design_tokens](Agent_Harness/design_tokens.py). For example, `tokens()["control.radius"]` returns a number for the native style and `css_variables()` defines `--control-radius` in CSS pixels. Both accept the same parsed override. A project can commit a root `Design_Tokens.json` such as `{"version":1,"values":{"font.body":14}}`. Pass this override when generating styles. Verification reads it automatically. Keep product-specific values or approved literal expectations for roles that differ. Never derive expectations from the candidate.
3. **Commit the reference.** Put `Design_Reference.json` in the project root. List every relevant tracked input, including detected entries, shared styles, the rendering test and fixtures. A staged source must agree with the measured working copy. Pin each view's dimensions in device pixels and SHA-256 of the approved 8-bit RGB pixels in row order, left to right, with no header or row padding. Decode the image and composite transparency on the intended background first. The following example uses a placeholder digest. Replace it with the reviewed value.

```json
{
  "version": 1,
  "sources": ["panel.py", "test_panel.py"],
  "views": {
    "settings_dark": {
      "platform": "desktop",
      "size": [400, 240],
      "rgb_sha256": "REVIEWED_RGB_DIGEST",
      "metrics": {
        "save.font_size": "$font.body",
        "save.weight": "$weight.emphasis",
        "save.radius": "$control.radius",
        "save.height": 30,
        "save.foreground": "#FFFFFF"
      }
    }
  }
}
```

4. **Measure the rendered candidate.** In the existing native or browser test, save each current RGB buffer to `_build/Design/VIEW.rgb`. Emit `_build/Design_Observations.json` after the test. Include `version` 1, `inputs` mapping the plan, any project token file and every source path to its current file SHA-256, and `views` keyed exactly like the plan. Each observation contains `size` and measured `metrics` using literal values. For example, a measurement for `save.radius` is `6` when nine device pixels are rendered at 150%. Use logical pixels for dimensions and CSS pixels on the web. Other supported properties are `family`, `line_height`, `width`, `padding`, `gap`, `border`, `inset`, `x`, `y`, `icon_size`, `background` and `border_color`. Use resolved colors in #RRGGBB. Re-render after changes.
5. **Check the project.** Run the following from Core. Use both flags for desktop applications, including source and packaged checks where applicable.

```sh
python -I -B Tools/core.py verify --repo PROJECT --design
python -I -B Tools/core.py verify --repo PROJECT --design --desktop
```

Require exit zero and `design.status` equal to `PASS` for design acceptance. Keep [window controls](#verify-desktop-controls) as an independent check. Plain project verification also checks registered plans, project token files, tracked root or public `index.html` and newly staged or changed recognized desktop entries. Keep the explicit flag in the project's UI test command to cover unfamiliar stacks and missing registrations. A failure or absent check leaves the affected design incomplete. Inspect differences before updating a reference. The checker reads project evidence without opening windows, launching browsers or running project code. This comparison cannot authenticate the capture, assess a new design's quality, or cover undeclared views. The overall completion field stays `NOT_RUN`.

### Browser measurements

For each page use at least one phone width up to 480 CSS pixels and one desktop width of at least 1024, plus widths near relevant breakpoints. Give each its own view ID with `platform` set to `web` and the ordinary size, pixel digest and metrics. Add a `web` field to that reference, for example `{"page":"help","width":375,"targets":{"search":"control","guide":"inline"}}`. Use `inline` only for links within flowing text.

Add the following `web` data to each observation. Include every declared target. This example shows just the search control.

```json
{
  "width": 375, "document_width": 375, "unclipped": true,
  "targets": {
    "search": {
      "name": "Search", "tab_reached": true, "focus_visible": true,
      "hit_center": true, "activated": true, "unclipped": true,
      "width": 80, "height": 32, "foreground": "#222222", "background": "#FFFFFF"
    }
  }
}
```

Use the layout viewport's client width (excluding scrollbars) and document scroll width. A declared target must fit that viewport. Inspect cropped descendants as well. Obtain names from the accessibility tree, press Tab, inspect the focus indicator, hit-test the center and exercise activation on a safe fixture. Measure rendered bounds and composited text colors. The check uses a 24 CSS pixel minimum per dimension for controls and a text contrast floor of 4.5. These conservative checks cover selected interactions. Keep project checks for touch, focus order, loading and error states, zoom, assistive technology and supported devices. See [the tests](Tools/Tests/test_design.py) for complete example records and negative cases.

## Check C# compiler warnings

Use the [native warning settings](Engineering_Standards/BUILD.md#c--wpf) in each project's normal commands. Confirm clean compilation, exit codes and tests for the current source. For MSBuild, keep one fresh plain log per command, including the success line and warning and error counts. Use normal verbosity and disable the terminal logger where supported. From Agent Core, check the logs using paths relative to the Git checkout with forward slashes.

```console
python -I -B Tools/core.py verify --repo PROJECT --csharp-log _build/build.log --csharp-log _build/publish.log
```

Check each `csharp_logs` entry in argument order. Missing logs, diagnostics or an unrecognized summary cause a nonzero exit. The check accepts English and Korean MSBuild summaries in UTF-8 or BOM-marked UTF-16. Identical diagnostic lines count once per log after trimming whitespace and removing the MSBuild node prefix. For other formats and direct compiler calls, use the native result and inspect the diagnostics directly.

Log inspection cannot establish source identity, freshness, command exit status or whether compilation ran. It leaves `tests` at `NOT_RUN`. Use `--csharp` separately or alongside these options to require a source placement review.

## Review source placement for C#

For a new C# project or an added feature, review the [project layout](Engineering_Standards/DIRECTORY.md#source-and-test-folders-for-c) before adding files and before integration. From Agent Core, run this command against a Git checkout with a commit.

```sh
python -I -B Tools/core.py verify --repo PROJECT --csharp
```

Ordinary workspace verification reports an advisory `csharp` result for a tracked or staged `.csproj`. The explicit flag also checks untracked, non-ignored paths and ignored C# files directly at the repository root or beside a detected project file. Layout findings then cause a nonzero exit status. Read `csharp.status` and `csharp.reasons` separately from unrelated workspace checks. Review the file list directly before the first commit or when the tool is unavailable.

The check uses paths to flag flat implementation files and likely misplaced tests. It allows entry points, framework companions and dedicated test projects. It cannot infer every project convention, evaluate MSBuild conditions or prove test discovery. Review any exception against the native project and check actual build inputs and behavior.

## Verify desktop controls

Use the [window control standard](Engineering_Standards/UI_STANDARD.md#desktop-window-controls) when a desktop interface changes. Make the regular project build or test command exercise the real controls, stop on failure and write fresh measurements only after success. Then run the following command from Agent Core against the trusted, idle Git checkout.

```sh
python -B Tools/core.py verify --repo PROJECT --desktop
```

Plain `verify --repo` and Core Desk diagnosis include this check automatically for a root `Desktop_Windows.json` or recognized tracked or staged files. Hints include Window elements in XAML, WPF or WinForms WinExe projects, common Tk or Qt Python entry points and Electron packages with a main entry. Detection examines the first 64 KiB of each candidate and checks Git blobs up to 1 MiB for markers hidden by working edits. Keep `--desktop` in project verification so an unfamiliar stack or a missing inventory cannot silently skip this check.

1. Commit a reviewed `Desktop_Windows.json` at the project root. Name every affected window, all relevant tracked source, test and build inputs, and distinct build files. Use literal root-relative paths with forward slashes. Include every detected input. Omit `packaged` only for a project without a package. The optional metrics below are illustrative, in logical pixels.

```json
{
  "version": 1,
  "sources": ["Main.xaml", "App.cs", "WindowTests.cs"],
  "builds": {"development": "_build/Dev.exe", "packaged": "_build/App.exe"},
  "windows": {
    "main": {"kind": "main", "metrics": {"height": 40, "size": 32, "gap": 4, "right": 12}},
    "about": {"kind": "dialog", "reason": "Fixed information dialog with only a close action"}
  }
}
```

2. Ignore `_build/Desktop_Controls.json` in Git. Invalidate it before building. Write UTF-8 JSON with `version` 1, `inputs` mapping the inventory path and each source path to the SHA-256 of its current bytes, and `builds` keyed as in the inventory. Each build has its file's `sha256` and a `windows` object keyed by window name. Both JSON files must fit within 1 MiB each.
3. For each main window report boolean `effects` for minimize, maximize, restore and close from observed actions. Include `states.normal` with minimize, maximize and close, and `states.maximized` with minimize, restore and close. A documented close-only dialog has only the normal state and close action. Each state reports the title bar's `width`, `height` and `controls` keyed by action. Each control reports a visible `rect` of `[left, top, width, height]` relative to the bar and a boolean `hit` from input testing. Metrics check centered square targets with a one-unit tolerance. See the [executable example](Tools/Tests/test_desktop.py).

Require exit zero and `desktop.status` equal to `PASS`. A `DESKTOP_CONTROLS` finding gives the reason, sets the workspace to `REVIEW` and returns exit 1. Missing evidence stays `UNVERIFIED`. Rebuild and repeat the checks after changes. The verifier reads files locally and does not launch project code. Hashes bind measurements to files but cannot authenticate a producer, discover every window or establish visual acceptance. Review the inventory and native test coverage separately.

### Automatic desktop verifier refresh

For hosts already configured to synchronize Core and its shared verifier, use the existing sync or project entry point. No separate user command is needed. A source fetch alone only changes the mirror. The local host must perform the offline step.

1. After a successful startup or scheduled sync, resolve the full local `refs/agent-core/verified` commit. Use it even when a code-only change leaves the rules version unchanged. Release the database write lock before checking files. Keep prompt notifications free of Git and network calls.
2. Use a locally reviewed copy of [the offline installer](Tools/sync_desktop.py). For an existing mirror, the reviewed Git blob at `709e8ddf09145ddae8570916063d4bb28dc789ec:Tools/sync_desktop.py` has SHA-256 `944e2aac698b781504939a9e3c3f90bf1fa11d7c98b670b497df8e66c64bbb37`. Check the raw bytes against an independently approved pin before use. Keep the installer pin separate from the changing target commit. Never execute arbitrary code from a newly fetched branch.
3. Have the host invoke the reviewed installer with Python 3.12 or later, isolated mode, bytecode disabled and `--commit FULL_VERIFIED_SHA --apply`. It validates an existing copy, stages raw Git files, preserves the previous copy and checks the result. Check the exit status and the exact installed revision. A repeated successful check must leave the files and backup count unchanged.
4. On older installations that only synchronize the mirror, the authorized project agent performs this local step at project entry. A build that consumes a managed copy must check it before use. Preserve independent pinned checks. Leave unmanaged machines on their project-native path. Do not install hooks or change machine trust.
5. Keep the last verified copy on network failure. On a busy lock, mismatched ref, modified installation or incomplete checkout, keep the existing files, report the unresolved check and retry on the next successful sync. Never mark a failed gate as passed.

Test the normal trigger with a stale installation, repeat it unchanged, then exercise a modified copy and offline fallback. Check the mirror, `desktop-current/Revision.json`, installed bytes and the consuming build independently. The explicit commands below remain available for diagnosis.

## Verify desktop interactions

Use the same `verify --repo PROJECT`, `--desktop` or Core Desk diagnosis across projects. No per-project instruction or new switch is needed. Run from the current reviewed Core checkout. For a shared Codex installation with a reviewed copy at `~/.codex/agent-core/desktop-current`, use its `Tools/core.py` with the same arguments. Retain older pinned checks and verify the shared copy against the reviewed revision before use.

On each PC with a preconfigured bare mirror at `~/.codex/agent-core/repository.git`, use Python 3.12 or later from the reviewed checkout. Replace `FULL_REVIEWED_SHA` with the full commit ID already verified on that PC as `refs/agent-core/verified`.

```sh
python -I -B Tools/sync_desktop.py --commit FULL_REVIEWED_SHA
python -I -B Tools/sync_desktop.py --commit FULL_REVIEWED_SHA --apply
```

The first command previews the refresh. The second installs the exact Git files and keeps the previous copy in a unique sibling directory. Run the preview again to confirm `CURRENT`. The helper works offline, leaves hooks unchanged and refuses modified installations or a rollback to older or unrelated history. Resolve discrepancies before retrying.

Once a desktop workspace is identified, Core checks tracked and staged application sources for common Tk and Qt selectors, Qt Designer, XAML, WinForms, QML and Electron controls, numeric steppers, playback buttons and Light/Dark/System options. It checks each detected category separately. A missing inventory, uncovered input or missing measurement blocks acceptance. A caption-only project without these signals keeps its previous checks. Core never runs application code to discover controls.

Discovery is a hint. It reads up to 1 MiB per candidate, including differing Git versions up to that size. It skips conventional test, documentation and dependency paths. Web sources are considered only for Electron or when listed in the desktop inventory. Register custom, generated, split or localized controls explicitly. Review the actual inventory even when detection finds one control. A project still needs native tests to produce observations.

Keep the existing [window inventory and controls report](#verify-desktop-controls) at version 1. Include the interaction tests and relevant sources in that inventory. Commit a separate reviewed `Desktop_Interactions.json` at the project root. Omit an unused section from the plan and each build.

```json
{
  "version": 1,
  "pulldowns": {"appearance": ["system", "light", "dark"]},
  "appearance": {
    "main": {"light": "#FFFFFF", "dark": "#18191B"},
    "settings": {"light": "#F5F5F6", "dark": "#292B2F"}
  }
}
```

List at least two distinct nonempty option IDs in display order for each pull-down. For appearance, pin the expected colors of at least two independent rendered surfaces. Use distinct light and dark `#RRGGBB` values for each surface.

Ignore `_build/Desktop_Interactions.json` in Git. Regenerate it from native tests after the controls report. Write UTF-8 JSON with three fields.

- `version` is 1.
- `inputs` maps `Desktop_Interactions.json` and `_build/Desktop_Controls.json` to the lowercase SHA-256 digest of each file's current bytes.
- `builds` contains every declared build label, such as `development` and `packaged`. Each build object has the same `sha256` as its controls report entry and the observations for each declared section.

**Numeric and playback controls.** Use the [button and numeric input standard](Engineering_Standards/UI_STANDARD.md#button-shapes-and-numeric-inputs). For a player with one stepper and one playback button, add the following sections to the plan. List the other affected controls by distinct ID.

```json
{
  "spinners": {"gain": {"minimum": -1, "maximum": 1, "step": 0.05}},
  "transports": ["play"]
}
```

Each build records `spinners.gain.light` and `spinners.gain.dark`. Observe the glyphs from the rendered field. Check that the targets are separate. Starting at `before`, click up and down, then press Up and Down. At each limit, try to step past it and record the retained value. A typical row follows.

```json
{
  "up_visible": true, "down_visible": true, "separate_targets": true,
  "before": 0.15, "up": 0.20, "down": 0.15, "key_up": 0.20, "key_down": 0.15,
  "at_minimum": -1, "at_maximum": 1
}
```

Each build also records `transports.play.light` and `transports.play.dark`, for example `{"normal":6,"hover":6,"pressed":6,"focus":6}`. Measure the visible contour of each state in logical pixels. Check the keyboard focus outline separately from pointer hover. The compact reference allows one logical pixel of measurement error. A completely transparent idle action can use `null` for `normal` only. At 150% scale convert a measured 9 device pixels to 6 logical pixels. Keep the independently reviewed native screenshots and regressions. An observation validator cannot tell whether a test actually sampled the screen.

**Clone identity.** For desktop Python products with a named Windows build wrapper, test the actual checkout before relying on an executable. Core detects a separator mismatch such as `Demo_Player` and `DemoPlayer` when the wrapper, launcher, package and deployment icon are all tracked. A command-line project with only a naming difference stays outside desktop discovery. Single-file apps keep their native checks. A committed identity section remains required if an input later disappears.

Include all four files and any coexisting version declarations in the window inventory as sources or build paths. Use one `rem Agent-Studio-Source: DemoPlayer.py` declaration in `Build_DemoPlayer.cmd`. Keep the packaged name `DemoPlayer.exe`. Check the repository-named clone even when users also have older product-named folders. Add the following section to the interaction plan.

```json
{
  "identity": {
    "folder": "Demo_Player", "product": "DemoPlayer",
    "version_file": "_project/src/demoplayer/__init__.py",
    "icon": "_project/assets/icons/DemoPlayer.ico"
  }
}
```

Each build records `identity` with the actual `folder`, `product`, displayed `version` without a leading v, lowercase `icon_sha256` of the actual ICO and `icon_visible` from the rendered control. The plan keeps the canonical repository name. A product-named checkout is valid. A linked worktree may use another name when Git confirms the primary checkout uses one of these two names. Regenerate evidence with the observed name in each location.

Verification checks for one unambiguous literal application version in the package, a single compatible launcher, a bounded ICO directory and matching measurements. It checks both names for conflicts in root and `_project/src` launchers and packages under the root, `src`, `_project/src` and `SourceCode`. For a root `pyproject.toml`, use Python 3.11 or newer to compare `[project].version`. Native tests must still decode the image and verify the [project row and fallback behavior](Engineering_Standards/ICONS.md#build-and-verification). Other layouts use their project's native checks.

**Pull-downs.** In each build's `pulldowns` object, record a result for each declared control. For example, `appearance` can contain the following measurements.

```json
{
  "arrow_visible": true, "arrow_open": true, "field_open": true,
  "keyboard_open": true, "popup_unclipped": true,
  "items": ["system", "light", "dark"],
  "before": "system", "chosen": "dark", "selected": "dark", "displayed": "dark",
  "closed": true, "reopened": "dark", "after_escape": "dark", "escape_closed": true
}
```

**Appearance.** In each build's `appearance` array, record seven observations in order from one running instance. Use this shape for each row, sampling the actual settings control, effective theme and rendered colors after the event.

```json
{"event":"select","instance":"run-1","selected":"light","system":"light","effective":"light","surfaces":{"main":"#FFFFFF","settings":"#F5F5F6"}}
```

| Event | Selected mode | System appearance | Expected effective theme |
| --- | --- | --- | --- |
| `select` | light | light | light |
| `system_change` | light | dark | light |
| `select` | dark | dark | dark |
| `system_change` | dark | light | dark |
| `select` | system | light | light |
| `system_change` | system | dark | dark |
| `system_change` | system | light | light |

To require the plan even when discovery has no match, run `python -I -B Tools/core.py verify --repo PROJECT --desktop-interactions`. This implies `--desktop`. For applicable interactions require exit zero and `PASS` for both `desktop.status` and `desktop.interactions`. A legacy result without `desktop.interactions` covers only the window checks. Keep [rendered design checks](#verify-a-rendered-design) for UI changes.

## Assess a project result

**Start at the first output someone can actually use.** For a spreadsheet, reopen the saved workbook, check the requested calculation against source data and confirm an existing formula still works. For a bug fix, reproduce the failure, try the fixed path and exercise an unaffected path. A build alone cannot answer those questions. If deployment, installation or user acceptance was requested, keep it in the original plan until observed.

Keep one private record per task. Use existing checks and include failed attempts. Save the [original delivery commitment](#reconcile-delivery) before work. Record what makes the output usable, which behavior must survive and when follow-up observation ends. A later correction reopens the same case, even after a successful merge.

### Optional local check

Pass the following fields as one UTF-8 JSON object on stdin to `python -I -B Tools/core.py outcome --accepted DIGEST`. Use the intake commitment as `DIGEST`. The command reads the supplied record only. Save the result with that case in the existing authorized project record and verify the saved copy.

| Field | What to provide |
| --- | --- |
| `delivery` | The current full [delivery object](#reconcile-delivery), including receipts and control. |
| `core` | Full Core revision actually used, or `null` if unknown. |
| `origin` | `live` for an observed project task, `retrospective` for reconstructed history or `simulation` for a rehearsal. |
| `window` | `closed` only after observing the agreed interval from the first usable output through the endpoint. Use `open` while watching, or `unknown` for gaps. |
| `events` | Checks and corrective user turns, oldest first. |

Each check has four fields. Use the exact output commit or file digest as `artifact` and a separate SHA-256 digest of the private check record as `proof`. Use lowercase hex. Both `target` and `control` take `PASS`, `FAIL` or `UNVERIFIED`. They describe the requested behavior and the preservation check, respectively. Include an unverified entry when the first attempt lacks evidence. The first check is not necessarily the first model response.

For a live task, include three space-separated tokens in the receipt that verifies the final output. Use `core=HEX artifact=HEX proof=HEX` with the actual identifiers. Keep the evidence reference alongside them. That step must cover all planned writes, either itself or through dependencies including assigned reviews. A preview cannot verify a later export. For several outputs use an existing final review and identify the checked set with a manifest digest. Changing a receipt invalidates dependent bindings. Never backfill old evidence or repeat effects to obtain a score.

Add `{"turn":"T2"}` for a correction or user restart. Use the same anonymous ID for the same turn. Exclude approvals, new requests, intentional pauses and scripted retries. Keep those separately in the project record. A fresh check must follow a correction. Replaying a prior proof cannot close it.

The [worked tests](Tools/Tests/test_outcome.py) show a successful check, reopened work and a verified repair. Exit 0 means `VERIFIED` under the supplied evidence. Exit 1 means inspect the status and fields. Exit 2 means invalid input. The host still checks the referenced evidence and any required approvals. The command cannot authenticate receipts or infer a [Core benefit](EVALUATION.md#using-real-project-results).

### Reuse a project test receipt

Use this shortcut when [scoped project tests](#keep-required-checks-across-revisions) exercise the actual deliverable at a known commit. For example, one test might reopen an exported file and check its contents while another confirms that an existing export still works. Choose the required IDs before testing. Keep the original receipt private.

Save just the final JSON object from `audit` as `current.json`. Use the full reviewed commit in place of `CANDIDATE_SHA`.

```sh
python -I -B Tools/core.py test-evidence --receipt current.json --ref CANDIDATE_SHA --target-test tests.Export.test_reopen --control-test tests.Export.test_existing
```

Repeat either test option for additional IDs. The two sets must be disjoint and present. Every other selected test also counts toward preservation. A failure or error fails its group. Skips and expected failures cannot prove success.

If the audit used a baseline, append `--base-ref BASE_SHA --baseline-receipt prior.json` with the original file. The command checks its digest and compares individual results. Review new regressions first. For a test that failed on both revisions, compare the original traces before trying another fix. A shared test ID alone cannot establish the cause. Each list shows its total and up to five examples. Keep the full receipts for details.

Copy the returned `event` into the task's [ordered observations](#assess-a-project-result). Its artifact is the project commit and its proof is the SHA-256 of the exact receipt bytes. Keep earlier failures and corrections. A repeated read of the same receipt supplies no new evidence.

Exit 0 means both groups passed. Exit 1 carries a failed or unconfirmed event. Exit 2 means the evidence could not be matched or validated. Preserve missing coverage as unverified. This local command reads only the supplied files. The host still verifies their origin, test relevance, any installed output and the [original delivery](#reconcile-delivery).

#### Return checked values directly

When the requested answer consists of the two verdicts and six counts below, append `--answer` to the same `test-evidence` command. The host can send its stdout directly as the final reply without a model call. Keep the default report for evidence links, failure examples or questions that need interpretation.

```json
["PASS","FAIL",10,3,1,1,2,1]
```

The first two values cover the requested behavior and preservation. The remaining values count distinct test IDs in order — total, failed or errored, unconfirmed, regressed, still failing and recovered. A test with several failing subtests counts once. Without a baseline the last three positions are zero by convention. No comparison took place in that case.

Use stdout on exit 0 or 1. Exit 1 carries a valid negative or unconfirmed answer. On exit 2 withhold the answer and inspect stderr. For a longer reply, keep the checked fields intact and put any explanation outside them. A successful test verdict alone cannot establish delivery.

#### Check several saved results together

If the host retained the original receipt digest, pass `--receipt-sha256 HEX` to `test-evidence` for a single result. A different file at the same commit then fails before the command emits an answer. A record that claims errors without any corresponding error outcome also fails, even without the flag.

For several answers, put 1 to 32 requests in a private JSON file. Save the SHA-256 of the exact manifest bytes separately at intake. Obtain each receipt digest from its producing run. Regenerating the digest from a suspect file cannot establish its identity.

```json
[
  {
    "id": "export",
    "ref": "FULL_COMMIT",
    "receipt": "export.json",
    "sha256": "ORIGINAL_RECEIPT_SHA256",
    "target": ["tests.Export.test_reopen"],
    "control": ["tests.Export.test_existing"]
  }
]
```

Replace the placeholders with the reviewed 40-digit Git ID and 64-digit digest in lowercase hexadecimal. Add `base_ref` and `baseline_receipt` together if the audit compared revisions. Use unique short IDs and regular JSON files beside the manifest. Use simple filenames without folders or links.

```sh
python -I -B Tools/core.py test-evidence-batch --manifest jobs.json --sha256 MANIFEST_SHA256
```

Read the mapped [answer](#return-checked-values-directly) by request ID. Exit 0 means all groups passed. Exit 1 means at least one failed or remains unconfirmed. Exit 2 takes priority. An invalid manifest produces no answers. Missing, changed or invalid evidence yields `null` for that request only. Never treat partial results as approval to complete the batch.

The command shares startup within one invocation. It reads each request independently, including repeated files with different test selections. It stores no results, runs no project code and verifies no signatures. The host still checks provenance and decides which files may be read.

#### Reproduce the receipt checks with synthetic data

From the repository root, run the [synthetic receipt tests](Tools/Tests/test_pinned_evidence.py).

```sh
python -B -m unittest Tools.Tests.test_pinned_evidence
```

The tests create temporary files. They check that a changed receipt loses its answer, a malformed request stops the batch before evaluation and a failed test remains visible. Two requests can select different target tests from one receipt without sharing verdicts.

To compare startup locally, prepare a fixed set of synthetic receipts and record their digests at creation. Use the same files, interpreter and test selections for separate `test-evidence --answer --receipt-sha256` calls and one batch. Alternate order, time through JSON decoding, and check each answer and exit status before comparing medians. Measure preparation separately.

This adapts the startup reuse principle of [Bazel workers](https://bazel.build/remote/persistent) and the binding of an artifact to its [subject digest](https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations). It needs no background server or remote service. The host remains responsible for authenticating the expected digests.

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

For independent team review, `drive` and `drive_saved` accept an optional `review_workers` of 1 to 4 (default 1). Only enable concurrency with authorized thread-safe, read-only proposal and challenge callbacks. Each group consumes a callback from the budget. Implementation and verification stay serial. Use `orchestrate(request, explain=True)` to inspect disagreements alongside decisions and submitted evidence. See [delivery tests](Tools/Tests/test_delivery.py) and [parallel review tests](Tools/Tests/test_parallel_review.py).

### Continue after each result

Read `continuation.action` alongside the original outcomes, receipts and current authority. The planner cannot start a worker or grant permission.

| Action | Lead responsibility |
| --- | --- |
| `PIN` / `RESTORE` | Before initial acceptance, inspect the existing owners and [optional read groups](#parallel-sessions). With existing receipts, recover the original commitment. Never replace it to clear pending work. |
| `PLAN_READS` / `RESERVE` | Check independent reads against actual capacity or reserve the explicit session batch. Verify starts. Work locally where appropriate. |
| `OBSERVE` / `RECONCILE` | Collect active results or establish uncertain effects before any retry. Continue independent work first. |
| `CHECK_SCOPE` / `CHECK_CAPACITY` / `CHECK_LIMIT` | Check existing grants, free slots and remaining budget. Keep authorized local work moving. Preserve limits and ask only for a genuinely missing decision. |
| `DIAGNOSE` / `BLOCKED` | Resolve the failed check or specific dependency. Do not rerun unchanged attempts in a loop. |
| `PAUSE` / `STOP` / `FINISH` | Honor the control immediately. Confirm actual evidence for every outcome before reporting success. |

For example, while a package builds, an authorized worker can inspect the upgrade path on the fixed source. The lead can prepare the acceptance cases. Collect both results before testing the package. If the worker becomes unavailable, check for partial effects and continue the eligible checks locally. Keep mandatory independent reviews separate.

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

With the [delivery input](#reconcile-delivery) above, a host can select tasks for two total worker slots using its previously saved intake commitment.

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

Existing plans without `review` retain their explicit owners and dependencies. The adapter cannot infer a missing requirement, enroll a host, identify aliases across accounts or grant a write. See [the measured comparison](EVALUATION.md#parallel-review).

Each `run_sessions` call validates a private copy of the plan and targets once. Set write grants before calling. Keep inputs and grants stable during callbacks. A change requires reconciliation. Use the control callback for pause or stop. After an interruption, read back the saved reservations and verify the actual effects before resuming. A new call validates the plan again. See [review overhead](EVALUATION.md#review-overhead).

### Run with a trusted Python host

The [delivery adapter](Agent_Harness/delivery.py) can drive thread-safe host callbacks. Use a trusted store dedicated to the pinned task. Keep the original commitment separately. This example assumes a host that supplies those callbacks.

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

The planner does not dispatch work or predict whether reuse will win. Compare end-to-end times with [matched controls](EVALUATION.md#independent-batches). Keep an already efficient single assignment when no separate batch receipts are needed.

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

## Fast checks

For repeated invocations, `delivery` and `orchestrate` load the shared input checks without initializing the source verifier. Run `python -B -m unittest Tools.Tests.test_command_startup` from a committed checkout to check command isolation, duplicate fields and the full local context paths. For a separate import diagnostic use `python -B -X importtime Tools/core.py delivery` with a known request on standard input. Keep diagnostics out of timed trials.

For a quick local check of assignment, delivery, parallel review, session ordering and recovery, run from the repository root.

```sh
python -B -m unittest Tools.Tests.test_orchestration Tools.Tests.test_parallel_review Tools.Tests.test_delivery Tools.Tests.test_sessions Tools.Tests.test_session_order Tools.Tests.test_read_queues Tools.Tests.test_session_start Tools.Tests.test_command_startup Tools.Tests.test_read_windows Tools.Tests.test_command_routing Tools.Tests.test_read_scaling Tools.Tests.test_worker_pool Tools.Tests.test_read_capacity Tools.Tests.test_delivery_startup Tools.Tests.test_balance_window
```

This focused run omits the Specification suite, remaining tool tests, tracked input checks and Runtime. Run [full verification](#verify-agent-core-changes) for code changes and [Runtime checks](Runtime/README.md#verify-the-runtime) separately when affected. On Python 3.12 or newer, profile slow tool tests with `python -B -m unittest discover -s Tools/Tests --durations 10`. Investigate if the focused set exceeds one minute or a full tool run exceeds four minutes twice on a comparable host. Compare test names, skips, failures and host load before attributing a slowdown.

## Verify Agent Core changes

Run the verification command locally by default. Hosted CI is optional, not a prerequisite for opening or merging a PR.

```sh
python -B Tools/core.py verify --base-ref BASE_COMMIT
```

Use a clean checkout of the candidate and the reviewed baseline commit. The CLI checks for lost or heavily reduced tracked regular files and actual tracked path spelling, validates the committed ChatGPT instruction block and the Specification, and runs the existing Specification and Core tool tests. Verification refuses assume-unchanged and skip-worktree index flags and checks tracked Python and Specification execution inputs against their committed bytes (normal CRLF checkout conversion is allowed). Independent regression suites both run after a suite failure; any mandatory failure still returns a nonzero exit code. For intentional edited moves, follow the [reviewed-move audit procedure](CHATGPT.md#review-python-cleanup) with exact commit IDs; never suppress unresolved findings.

Use the [local-first Actions policy](Engineering_Standards/DEVELOPMENT.md#github-actions-and-availability-local-first) if a needed check cannot run locally. Ask the Owner before dispatching or knowingly triggering optional CI. The [GitHub workflow](.github/workflows/core-verification.yml) is manual-only: after it is available on the default branch, an approved run selects the reviewed ref and supplies full `base_commit` and `candidate_commit` SHAs (the candidate must match the selected ref at dispatch). If needed, supply only already reviewed move pairs as a JSON array of `[old, new]` pairs through `reviewed_moves`; the default is `[]`. The same Core CLI and audit protections apply. Inputs do not authorize a run or independently establish review. Do not wait for a pending run in the current response; return the actual status and confirmed run link, then reconcile it on a later request. Manual dispatch is not a substitute for an existing required server-side PR check. Other repositories retain their own mandatory gates and must check existing automatic triggers before writes.

## Checkout path transition

Git tree paths are case-sensitive, even when the existing Windows filesystem treats case variants as the same path. Before updating, preserve existing local changes, untracked/ignored data and the current checkout; never use a forced checkout, reset, global `core.ignorecase` change or blanket cleanup to force a rename. Use the reviewed full target commit ID and the repository's normal authorized update route. After a clean update, run this read-only check from the candidate checkout:

```sh
python -B Tools/core.py paths --ref CANDIDATE_COMMIT_SHA
```

The checker requires the selected commit at HEAD and reads actual directory entry names for every tracked path, detecting missing paths, spelling differences, case aliases, symlinks and reparse points. It does not alter files, change Git settings or assert that file contents, ignored files or the full verification suite are correct. The full `verify` command also performs this check after its source audit.

If a case-only transition fails, preserve the existing checkout rather than repeatedly pulling or forcibly renaming directories. Where the exact reviewed commit already exists locally and the destination is an authorized new, unused sibling workspace, a fresh linked worktree is the safe alternative: `git worktree add --detach NEW_UNUSED_PATH CANDIDATE_COMMIT_SHA`. Run the path check inside that worktree and check Git status before using it. Keep the original checkout and local data untouched; do not automatically delete, replace or relocate the original workspace. Verify Windows behavior on an actual Windows host before reporting Windows transition acceptance. Linux fixture checks are not Windows acceptance.

## Optional private user context

Use existing personal instructions for occasional preferences. For repeated work use a private local source or an authorized private repository. Keep facts separate from grants. Exclude credentials, logs and unnecessary personal information.

### Minimal example

An optional private `AGENTS.md` can link the canonical Core source and a private `PROFILE.md`, then list language, allowed actions, reserved decisions and exclusions. Keep relevant environment facts and review dates in the profile. Project facts stay with the project.

### Connect and maintain it

Point the authorized host to those private paths outside public files. Test actual retrieval and read back updates. Report missing authority and continue eligible work. A pointer does not establish permission, automatic synchronization or durable Memory.

For rule maintenance see the [validator](Specification/README.md#maintainer-checks). Keep [historical revisions](Legacy_Harness/README.md) for bound tasks.
