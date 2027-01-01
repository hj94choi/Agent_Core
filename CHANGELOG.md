# Change History

## Unreleased — no formal release

Entries record integrated source changes and their evidence, not formal releases. The numbered historical headings below identify AOS versions, not an independent Agent Core release version.

### Proposed first source release

For [the first tag](https://github.com/hj94choi/Agent_Core/issues/43), propose a source snapshot of the complete reviewed Git tree. Include the specification, starter, standards, examples, tools, optional components, tests and license notices. Keep the existing support limits of the optional and legacy components. Exclude installers, packages, private settings, credentials and local evidence. A source tag would grant no permission to run a hook or deploy a service.

The [Windows checks](README.md#status-and-licensing) describe a development revision. First-time setup, wider external testing and production dispatch remain unverified. Before tagging, record the approved release number, exact commit and AOS version together. List checks, skips and open limitations for that commit. Recheck changed inputs before carrying forward any result. No release or tag has been approved by this proposal.

### Prevent C# warning regressions

- AOS 0.34.0 requires [compiler warning checks](Engineering_Standards/BUILD.md#c--wpf) in the normal build. [Workspace verification](Reference/CSharp.md#check-c-compiler-warnings) can also inspect one or more plain MSBuild logs without executing project code.

### Review C# source placement

- [Workspace verification](Reference/CSharp.md#review-source-placement-for-c) reports likely C# layout problems and offers an explicit check for changes to source and test paths. The [directory guide](Engineering_Standards/DIRECTORY.md#source-and-test-folders-for-c) covers native layouts and migration checks.

### Keep the desktop verifier aligned with verified source

- AOS 0.33.1 specifies automatic alignment on configured hosts. The [host integration guide](Reference/Desktop.md#automatic-desktop-verifier-refresh) covers startup, scheduled sync and existing installations that update only the mirror. The offline installer and its preview default are unchanged.

### Check desktop control states and checkout identity

- AOS 0.32.0 extends VIS-010. The [desktop interaction check](Reference/Desktop.md#verify-desktop-interactions) recognizes numeric steppers, media controls and conventional Python checkout aliases. It verifies per-build observations alongside the existing pull-down and theme checks.
- The [regression suite](Tools/Tests/test_desktop_interactions.py) exercises invisible but clickable arrows, circular highlights, missing build coverage and conflicting project metadata. Native projects remain responsible for measuring their rendered controls.
- The optional [offline refresh](Tools/sync_desktop.py) installs the desktop verifier from a reviewed local commit and preserves the previous copy.

### Select independent work before dispatch

- [Draft delivery plans](Reference/Parallel_Sessions.md#parallel-sessions) keep short checks together and account for worker overhead before assigning extra queues. Existing owners, required reviews and long-running continuation remain in force.

### Continue delegated goals

- [Delivery planning](Reference/Delivery.md#continue-after-each-result) identifies independent reads before assignment and distinguishes active work, recovery, exhausted limits and verified completion. The optional feedback hook checks for routine handoffs during delegated work while respecting real decisions and stops.

### Check public application releases

- The [public release check](Reference/Release_and_Design.md#verify-a-public-application-release) checks a proposed name and introduction against the project's stated function. It also checks installation steps, direct versioned links and optional local ZIP and SHA-256 files. The release procedure includes a signed-out review of the published pages and downloads.

### Verify rendered interface changes

- Design requests receive the applicable interface and icon guidance. Non-design work keeps the existing reminders. Hosts with independent adapters need to adopt the updated hook or task instructions.
- [Project verification](Reference/Release_and_Design.md#verify-a-rendered-design) now checks shared style values, observed metrics and rendered RGB pixels. Browser evidence includes phone and desktop layouts, keyboard access, hit targets, accessible names and contrast. Invalid, missing or stale evidence blocks a passing design verdict.
- Projects supply their own observations. See the [regression cases](Tools/Tests/test_design.py) for valid variants and detectable failures.

### Choose guidance by task

- The project prompt hook now [selects a reminder](Reference/Feedback.md#choose-guidance-by-task) for the current task. Verified hosts can request a scoped supplement instead of repeating the starter for each task. Plain `instructions` and strict tasks keep the original starter.
- [Regression cases](Tools/Tests/test_task_scope.py) separate a quoted command from a request to execute it. The selector does not change host permissions or completion checks.

### Check desktop window controls automatically

- Plain `verify --repo` and Core Desk diagnosis now check [desktop measurements](Reference/Desktop.md#verify-desktop-controls) for registered and recognized projects. Missing controls, failed hit tests or effects, and missing or stale evidence block a pass. The CLI exits nonzero.
- [Regression cases](Tools/Tests/test_desktop.py) cover both window states, development and packaged builds, documented close-only dialogs and unrelated projects. Host observations come from each project's own tests.

### Evaluate a usable project result

- [FBK-040](Specification/SPECIFICATION.md#fbk-040--classify-root-causes-precisely) now connects delivery evidence to an actual use check and subsequent corrections. The optional [outcome command](Reference/Results.md#assess-a-project-result) reads an existing private record. It makes no model calls and leaves [comparative impact](EVALUATION.md#using-real-project-results) unmeasured.

### Verify totals from original quantities

- 2026-12-27 UTC · [Computation update](https://github.com/hj94choi/Agent_Core/commit/a4438c1f619b7acc3bafa5ed2461631d4971891a). The [optional check](CHATGPT.md#check-totals-against-the-original-quantities) now accepts counts and unit amounts, removals, a flat charge or a same-day schedule. Existing ratio and duration inputs still work. On [120 local drafts](EVALUATION.md#checking-source-quantities) the selective policy went from 64 exact answers to 84 with host checks. The host supplied the inputs for 24 drafts. The starter and installed clients are unchanged.

### Compare the measured effects of the starter

- 2026-12-27 · [Evaluation update](https://github.com/hj94choi/Agent_Core/commit/8f256940f46e20a9030f3eee24018be02f728f27). [Paired counts](EVALUATION.md#where-first-answers-changed) show which tasks improved or regressed with the current starter. The [time and usage comparison](EVALUATION.md#time-and-usage-for-the-same-72-pairs) includes automatic retries. A [four-case example](EVALUATION.md#replay-a-check-without-a-model) lets readers check the optional host calculation locally. Instructions and runtime behavior are unchanged.

### Restore automatic checks in the Windows CLI

- 2026-12-27 · [Windows troubleshooting guide](https://github.com/hj94choi/Agent_Core/commit/dda020d95f1de1b386c34bcfb6b145dfc3529905). The [native procedure](CHATGPT.md#restore-native-checks-on-windows) covers compatible Windows devices where the CLI cannot start the calculator. In a [read-only comparison](EVALUATION.md#native-windows-checks), successful calculations rose from zero to three. All three answers were correct in both runs. This documentation change leaves client settings and the optional caller check unchanged.

### Check structured CLI drafts in the caller

- 2026-12-27 · [Optional client helper](https://github.com/hj94choi/Agent_Core/commit/da047ba18c6d4a087c097ca9eef9a36c5f147a18). A read-only CLI client can now [check supplied data before delivery](CHATGPT.md#check-a-read-only-cli-reply) without launching a calculator in the CLI. In a [small paired comparison](EVALUATION.md#checking-in-the-cli-caller), six checks succeeded and elapsed time fell 26.5%. Existing CLI commands, security settings and starter instructions are unchanged.

### Check computable replies automatically in supported clients

- 2026-12-27 · [Optional chat skill](https://github.com/hj94choi/Agent_Core/commit/9b9c112e15d9a3c753edea559f723f52f03a3b47). Clients can now [select a calculation tool](CHATGPT.md#automatic-checks-in-chat) when the entire answer is computable. The [client comparison](EVALUATION.md#automatic-checks-in-chat) found one corrected byte count and increased tool use. A read-only CLI could not start the check. Existing starter text and executor behavior stay unchanged.

### Check fully computable text answers

- 2026-12-27 · [Executor helper](https://github.com/hj94choi/Agent_Core/commit/5323b3d5b91d7e3472f25e9efbcba80dad5fd8d9). Hosts can now [verify a draft locally](CHATGPT.md#verify-a-computable-answer) using trusted numbers, file bytes or completed process results. A [paired comparison](EVALUATION.md#computable-answers) found gains on three preselected tasks. The helper leaves other drafts unchanged when no check is requested. Existing instructions, CLI calls and host settings stay the same.

### Avoid unnecessary starter text in ordinary chat

- [Chat setup](CHATGPT.md#one-time-setup) now starts with the scope of the request. Self-contained questions can go straight to the task when permitted. Apply ongoing guidance once in the relevant scope. [Paired observations and a local replay](EVALUATION.md#ordinary-chat-on-ten-maintenance-tasks) explain why the full export remains unchanged. No host settings change automatically.

### Clarify raw JSON responses

- The [chat starter](CHATGPT.md#one-time-setup) now asks for raw JSON without code fences when requested. The guide shows how to specify field types after the source. [Local results on ten tasks](EVALUATION.md#local-comparison-on-ten-maintenance-tasks) include failures, retries and token costs. Existing host settings do not change automatically.

### Focus the default instructions and reuse workers

- AOS 0.28.0 covers delegated time windows and worker selection. The starter scopes live lookups to applicable requests. Scheduling details and example-specific calculations move out of the default rules. [Ordinary chat evaluation](EVALUATION.md#check-real-tasks-before-expanding-the-starter) remains open.
- The optional `read_batches` planner carries estimated finish times across different sets of checks. Hosts can send one assignment per worker while verifying each batch separately. Existing capacity selection, reservations and required reviews remain unchanged. See the [session comparison](EVALUATION.md#independent-batches).

### Plan read capacity and reduce dispatch gaps

- AOS 0.27.0 compares staggered queue estimates with matched end-to-end observations. Optional grouped reservations reduce store round trips for ready reads. Each task keeps its own control check and receipt.

### Reduce verification time on the critical path

- AOS 0.26.2 directs the lead to measure the slowest queue and rebalance independent checks before accepting a new plan.
- Core and project verification now share one Git tree listing per source check. They still inspect the checkout and committed bytes again after execution. See [the two-worker measurement](EVALUATION.md#verification-workload).

### Reuse verified assignments within a session run

- AOS 0.26.1 keeps live authority checks separate from stable review assignments. A first receipt read can no longer broaden the initial write grant.
- See [the matched comparison](EVALUATION.md#review-overhead) for scheduling cost, total time and limits on measuring human corrections.

### Verify dependent actions before dispatch

- AOS 0.26.0 distinguishes executable work, valid alternatives and outcomes that need an owner. The optional delivery review assigns distinct checks to one candidate and preserves existing prerequisites.
- Interrupted child monitoring now arranges a background wait without replaying the command or claiming its effect.
- The exported starter uses 1,400 characters. See [the comparison and host limits](EVALUATION.md#parallel-review).

### Keep source markers out of exact data fields

- AOS 0.25.1 checks source support, syntax and literal values separately. An attribution requirement still applies when the requested format leaves no source field.
- AUT-080 weighs missed errors as well as time saved. A session test checks that passing the content review cannot override a failed literal check or unlock publication.
- A live rule index can pass verified revision evidence to a chat without copying rule bodies or falling back to an older local snapshot.
- The ChatGPT starter and portable checklist apply the same distinction. The exported starter fits the 1,500-character limit. Existing host settings require a separate update.
- [Compare the two scores](EVALUATION.md#exact-output) and keep source access separate from a correct guess.

### Choose the worker count from verified elapsed times

- AOS 0.25.0 separates meeting a target from improving on the current control. Hosts can select a worker count from matched batches with a minimum saving and efficiency floor.
- Hosts with measured differences between workers can rebalance independent reads within each round before reserving them.
- Delivery commands avoid loading path handling. A single canonical commitment skips option parsing while retaining the same validation. Read-only planning defers worker-only imports.
- A portable first-use check covers required format sources and approval carryover on other chat hosts. The existing ChatGPT starter text is unchanged.
- A refused backup selection no longer reserves its destination. Scoped project test runs have a configurable child timeout and retain no passing evidence when the runner times out.

### Check parallel efficiency against the matching serial path

- AOS 0.24.0 requires comparable batch sizes and independent confirmation of scaling improvements. Hosts can compare paired timings with `compare_read_scaling` before adopting a change.
- Bare `delivery` and `orchestrate` calls skip option parser setup. Other invocations keep the existing parser and all commands still validate their requests.
- A host can test a shared processor pool inside disposable workers. The optional helper checks placement and restoration through host callbacks. Default process placement is unchanged.

### Reduce repeated command startup work

- Hosts can balance up to four independent rounds in a single read window before pinning owners. Required dependencies and intermediate reviews keep their original barriers.

- AOS 0.23.0 separates variation, worker imbalance and repeated setup. The delivery and orchestration commands share validation functions and avoid importing the source verifier and test runner for each request. Validation, result formats and isolated command execution are preserved.

### Start independent checks during worker dispatch

- AOS 0.22.0 counts a working lead, compares first and repeat rounds and follows approved work through integration. The read planner accepts per-worker start delays. Hosts can compare the same checks at different worker counts using observed durations and a minimum useful saving. Existing calls and receipt formats remain compatible.

### Balance repeated checks across sessions

- AOS 0.21.0 carries existing approvals through progress within the same scope. Hosts can balance independent reads before intake and send each worker one bounded queue. The optional worker filter checks the pinned owner and preserves per-item controls and evidence. Existing callers keep their behavior.

### Start longer independent checks early

- AOS 0.20.0 accounts for assignment and startup time in parallel work. Hosts can supply measured durations to the session planner, Python adapter and CLI. Ordering is stable for ties and unchanged without estimates. Grants, pins and receipt formats stay the same.

### Coordinate parallel worker sessions

- AOS 0.19.0 directs capable hosts to assign independent work to actual sessions. The delivery planner can select assignments with a pinned intake. The Python adapter reserves work before dispatch, refills slots and retains uncertain attempts for reconciliation.
- Add a first-use example, component decisions, contributor and security guidance, and a focused test path. Keep existing ordinary chat instructions and required verification.
- Retain the test process handle across simulated interruption and check its natural exit without changing Runtime recovery behavior.

### Align compact controls across views

- Clarify [compact actions](Engineering_Standards/UI_STANDARD.md#compact-actions-across-desktop-and-web), equal sizing for related buttons and the distinction between a selected row and the target of an action. Add checks for duplicate footer content and keyboard focus after pointer selection.

### Check price comparisons and first runs

- In [AOS 0.18.0](Specification/SPECIFICATION.md), check the difference between two prices by adding it back to the alternative price. Compute the remaining budget separately on each turn.
- Pair each known skipped check with a named first run. Keep the action distinct from repairing and retesting a failure and recovering an unknown outcome. Check both [ordinary chat exports](CHATGPT.md) and compare responses in fresh conversations.

### Recover original outcomes and run skipped checks

- In the [ordinary chat instructions](CHATGPT.md), name each skipped check and call for its first run. Recompute before agreeing with a claim and check the opening answer against the conclusion.
- Keep an acknowledged request pending when its result cannot be read. Restore access or obtain evidence for that exact request before considering a repeat. [Delivery guidance](Reference/Delivery.md#reconcile-delivery) explains how to preserve that distinction during resumption.
- Identify each skipped check and its first run separately from fixes and retests. Check the distinction in the [ordinary chat instructions](CHATGPT.md) and [delivery tests](Tools/Tests/test_delivery.py).

### Keep feedback checks out of formatted answers

- Clarify that the feedback review runs silently. Separate failed checks from skipped checks and preserve the requested output format. Exercise both [ordinary chat exports](CHATGPT.md) for these instructions.

### Verify ordinary chat answers and source identity

- Supply the public repository metadata endpoint alongside the expected ID in [both instruction exports](CHATGPT.md). Review live reads, supplied excerpts and unavailable sources separately.
- Check which calculations apply, keep recommendations consistent with active constraints, and recover the outcome of an accepted request before repeating it. The [paired evaluation](CHATGPT.md#paired-evaluation-for-issue-3) includes both blocked and allowed cases.

### Optional Runtime checks ([PR #1](https://github.com/hj94choi/Agent_Core/pull/1))

- Add optional checkpoint recovery, evidence reuse, reviewed delivery, checkout planning and execution observation. Existing consumers keep their original acceptance requirements.
- Honor the requested project and task when resolving a historical sequence. Require verified resolution before clearing a blocker through the CLI.
- Enable package discovery and cross-platform testing. Check the Windows adapter separately from POSIX execution and preserve live Git override checks.
- Document the [evidence required for each operating effect](Runtime/README.md#source-integration-and-operational-acceptance). Adding the library leaves protected execution and consumer deployment disabled by default.

### Check the first reply

- Honor required sources and formatting before answering ordinary questions. Check scope for reads and writes separately.
- Check every reported problem against its outcome before replying. Exercise both ChatGPT exports and document how to test fresh chats independently.

### Respond to corrections

- Start review when the user reports a problem. Check each reported outcome again before finishing, including any missed review step.
- Add optional project-scoped prompt and stop handlers for local Codex and reuse the existing private observer. Host configuration remains separate.

### Feedback from normal project work

- Use ordinary milestones to identify recurring problems and compare remedies. Add optional local observations and a Korean desktop interface for working files, commit checks, backup and reviewed recovery.
- Keep provisional unit successes unverified after abnormal process exit. Preserve failure attribution for a method named `test_case`.

### Everyday work and project verification

- Clarify ordinary answers, tool evidence, responsive design and delivery costs in the existing AOS rules.
- Check loss across tracked regular files, inspect working files, protect explicitly selected bytes and reuse a reviewed test selection. Batch Git reads while checking execution inputs.
- Add optional helpers for dedicated build stages and validated single-file package reuse. Adoption and end-to-end results stay project-specific.

### Goal coordination and feedback

- Add optional host-driven role review, measured revision and carry-forward of scoped regression checks. Support single-executor review and bind the unit portion of a plan to a fresh scoped audit. No provider, background learning service or new dependency is required.

### Source verification and interaction guidance

- Clarify identity-first repository reads, scoped context retrieval and recovery of partial reads in the ChatGPT entry point. Distinguish source freshness from actual claim verification and reuse a verified recovery link for handoff. No hosted enforcement or measured latency improvement is asserted.
- Extend the existing UI standard with explicit action, focus and panel visibility states and targeted interaction checks. No framework, runtime or project dependency changes; actual application adoption requires its own relevant checks.

### Path and documentation migration

- Normalize Core-owned directory names and the Specification validator/test filenames; update imports, commands, test discovery, workflow and current document links together. Retain historical source references at their exact commits. Document the current execution boundaries and maintenance entry point without introducing a new runtime.
- Preserve default source-loss findings and support explicitly reviewed one-to-one edited moves, bound to exact source commits and checked against original content retention. Report old/new blob IDs; unmatched removals and destructive replacements still fail.
- Check actual tracked path spelling, including case aliases, before full verification; document a non-destructive linked-worktree alternative for case-only Windows checkout transitions. No automatic rename, deletion or Git setting change is implied.
- Make optional hosted CI opt-in: use local evidence first, request Owner approval for necessary hosted checks, and return observed results without waiting on CI. Switch Core's workflow to manual dispatch with exact commit inputs and optional explicitly reviewed move pairs; keep existing verification gates. No hosted run or release is claimed.
- Integrated 2026-12-10 JST via [PR #5](https://github.com/hj94choi/Agent_Core/pull/5), main [`89b7e9c`](https://github.com/hj94choi/Agent_Core/commit/89b7e9c04c7f20ac0bde46b49cd56dabe13c9c76). [Final local verification](https://github.com/hj94choi/Agent_Core/pull/5#issuecomment-7572394270) and [remote readback](https://github.com/hj94choi/Agent_Core/pull/5#issuecomment-7572410279): 60 tests passed, 46 paths checked; hosted Actions NOT_RUN. Existing user Windows checkout and ordinary ChatGPT operation remain unverified. No formal release.

### Targeted stability fixes

- Route incomplete HTTP responses through the existing unavailable-source and explicit fallback path; compare reviewed Python moves as raw Git blob bytes, including non-UTF-8 source.
- Refuse hidden index flags and compare tracked executable inputs against committed blobs before and after verification (allow normal CRLF conversion); continue independent regression suites after a suite failure while preserving a failed overall result.

- Integrated 2026-12-10 JST via [PR #6](https://github.com/hj94choi/Agent_Core/pull/6), main [`8099044`](https://github.com/hj94choi/Agent_Core/commit/8099044062ab2ca3ddb514dd513c76d8ea1ebc5a). See the [integration record](https://github.com/hj94choi/Agent_Core/pull/6#issuecomment-7573038145) for reported local verification and remaining Windows/host limitations.

### Ordinary-conversation guidance and performance verification

- Integrated 2026-12-10 JST via [PR #7](https://github.com/hj94choi/Agent_Core/pull/7), main [`cfb60bf`](https://github.com/hj94choi/Agent_Core/commit/cfb60bfad7e7017f1283253d30f651a30e50a322). Improve `CHATGPT.md` instructions for follow-up constraints, one-off requests, evidence, consistent comparison and correction; add paired ordinary-chat checks. Actual ordinary ChatGPT behavior remains subject to [Issue #3](https://github.com/hj94choi/Agent_Core/issues/3).
- Integrated 2026-12-10 JST via [PR #8](https://github.com/hj94choi/Agent_Core/pull/8), main [`45f0f90`](https://github.com/hj94choi/Agent_Core/commit/45f0f90f8db7353ac44c2df55f5825784d3340cc). Connect representative performance workloads, comparable measurements and existing project verification entry points to the development workflow and project example. No measured application performance gain is implied by the documentation change.
- Both changes preserve the AOS and Python implementation. Source integration does not establish host-settings adoption or operational improvement.

### Previously integrated changes (main; not a formal release)

The paths and workflow described in this section are historical; later entries supersede them.

- 2026-12-10 JST: context preparation and Python checks, [PR #2](https://github.com/hj94choi/Agent_Core/pull/2), [`146ced1`](https://github.com/hj94choi/Agent_Core/commit/146ced1998793c9a83abd6082d2309b2dc7e54f3). The PR records Windows local verification; hosted verification was not run.
- 2026-12-10 JST: naming and compatibility documentation, [PR #4](https://github.com/hj94choi/Agent_Core/pull/4), [`6a66a52`](https://github.com/hj94choi/Agent_Core/commit/6a66a52e6f87865e76fc5feb5bbe8fa7f40bf501). Documentation-only checks; existing code unchanged.

- Add an ordinary ChatGPT entry point with copyable instructions, a live-source fallback, and a first-use check. The optional local exporter pins instructions and the Specification to the same Git commit. Legacy runtime adoption and the Specification's rule version are unchanged.
- Add a read-only Git comparison for removed or heavily reduced Python source and guidance for comparing ChatGPT runs with and without the instructions.
- At the PR #2 revision, run the Python audit, Specification validator and regression suites through one command and a pull request check. The workflow became manual-only in PR #5.
- Add an executable source reader for callers that prepare chat context. It verifies public GitHub commit and blob identity, and labels any explicitly selected local fallback.
- At the PR #2 revision, introduce Git reading, context preparation and verification under the historical paths `agent_harness/` and `tools/core.py`, with historical runtime guidance under `Harness/`. PR #5 migrated these to the current `Agent_Harness/`, `Tools/core.py` and `Legacy_Harness/` paths respectively.
- Clarify the Agent Core component names, the distinction between Agent Harness and Legacy Harness, the historical Specification validator filename, AOS version ownership and configured versus executed verification. At that revision, paths, commands and the AOS rule version were unchanged; the path migration followed in PR #5.

## 0.10.1 — 2026-12-08 JST

- Clarify existing [MEM-010](Specification/SPECIFICATION.md#mem-010--memory-is-not-a-canonical-database): preserve verified recovery checkpoints during substantive work, before interruptible operations, rather than depending on chat termination or a context-limit signal. Reconcile actual effects before resuming; use existing authorized records, not a new management layer.
- Clarify existing [RSK-020](Specification/SPECIFICATION.md#rsk-020--protect-secrets-and-private-data): determine source-management mode and data boundaries separately from sensitivity; retain local-only material locally and require authorization for remote destinations.
- Compatible specification maintenance; 19 rule IDs and retirement history retained. No runtime or license change, automatic checkpoint enforcement or formal release/tag. Structural and baseline validation applies to the specification only; actual interruption recovery and host data-boundary behavior remain unverified.

## 0.10.0 maintenance — 2026-12-08 JST

- Clarify [development guidance](Engineering_Standards/DEVELOPMENT.md) on host eligibility, privilege requirements and verification dependencies. Instead of treating an unavailable environment or console as a general development blocker, inspect the actual command and preserve binding host/token conditions while continuing independently eligible work.
- Preserve protected candidates and applicable evidence; verify affected inputs before integration. Scoped files, worktrees and ACLs are not substitutes for required process privileges or host acceptance.
- Documentation-only maintenance; no AOS version, runtime, mandatory gate or license change. Exact wording and scope reviewed; actual host adoption, security outcomes and delay reduction remain unverified. No formal release/tag.

## 0.10.0 — integrated 2026-12-08 JST

Public main source integration: [`b60b2db`](https://github.com/hj94choi/Agent_Core/commit/b60b2db5e5c2dc03a8271c158afb093164e5b015). Exact reviewed tree `4b989f70e5a2dfc17dcda9e0a8c3baf864cd1c6b`; 83 to 36 source files and 83 to 19 rules. Source identity and remote readback verified; actual project adoption, performance and protected-operation acceptance remain unverified. No formal release/tag is claimed.

- Replace the long operating specification with concise purpose, authority, scope, evidence, execution and completion rules. Keep the canonical path and preserve retired IDs and prior history.
- Remove the old planning, routing, reviewed-delivery and bounded-runtime implementation and its dedicated tests from the active source. They remain available at the exact prior revision; existing protected operations and in-flight consumers retain their original conditions.
- Retain practical development standards as on-demand references and the existing optional specification validator. No replacement orchestration layer, mandatory state file or generic gate is added.
- Existing project checks and authorized Git routes remain the basis for verification. No production adoption, performance improvement or operational acceptance is claimed by this source integration.

See the [complete previously integrated history](https://github.com/hj94choi/Agent_Core/blob/9915fa8a6970957d663f576695972c63306048b4/CHANGELOG.md) and [Specification history](Specification/CHANGELOG.md).
