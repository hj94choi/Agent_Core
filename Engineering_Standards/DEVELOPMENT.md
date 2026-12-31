# Development Workflow for Agents and Developers

## Before editing

1. Confirm the request and prohibited scope.
2. Establish the project's latest accepted source, actual environment and known-good behavior. Before dispatching a command, compare the selected entry point and its host/privilege guards with the actual host, token, approved scope and acceptance requirements. Distinguish a protected requirement, host policy, concrete technical or safety prerequisite, and an unsubstantiated executor assumption. Do not dispatch a known-ineligible command or ask for an unavailable console; preserve binding conditions until legitimately changed.
3. Determine which shared standards apply and check project-specific exceptions. For a new program or a change with plausible material impact on runtime, resource use, build time or distribution size, use [the performance scope guidance](PERFORMANCE.md#select-checks-by-change-impact) to choose the affected workloads and checks before editing. Do not turn inaccessible or uncertain information into established facts.
4. Use `git diff --name-only`, recent changes and reproduction steps to identify relevant entry points, modules, UI boundaries, build scripts and tests. Retrieve entire repositories or logs only when necessary.
5. For recurring defects, unfamiliar core functionality or consequential designs, review a small number of relevant upstream implementations, tests and maintenance practices under [UPSTREAM_REUSE.md](UPSTREAM_REUSE.md) when helpful. Stars alone do not justify adoption. Skip additional research or installation when existing tools suffice.

Follow [REPOSITORY_GOVERNANCE.md](REPOSITORY_GOVERNANCE.md) for work intake, prioritization, follow-up and significant design decisions. A small change can be recorded in an existing PR or commit; a separate Issue or ADR is not mandatory.

## Ownership from request to delivery

Keep one delivery lead accountable for the request through acceptance. Choose the responsibilities the work needs. One person can cover a small task. Treat these teams as a way to assign work, with no standing staff, extra approvals or automatic calls. Independent review requires a separate qualified reviewer when specified.

| Division | Team | Roles | Decision or evidence |
| --- | --- | --- | --- |
| Strategy | Value | Business lead, needs analyst | Who benefits, alternatives and reasons to stop |
| Strategy | Resources | Resource lead, skills assessor | Capacity, relevant experience and limits |
| Product | Acceptance design | Product lead, experience designer, measurement specialist | User path, baseline and observable success |
| Product | Planning | Delivery lead, scheduler | Dependencies, first action and fallback for each owner |
| Engineering | Implementation | Technical lead, developer, performance engineer | Simplest viable change, cost and recovery |
| Engineering | Operations | Progress coordinator, recovery specialist | Actual starts, effects and safe restart point |
| Assurance | Validation | Test lead, user journey tester | Counterexamples and results for each condition |
| Assurance | Change audit | Authority reviewer, integration reviewer | Scope, exact candidate and permitted effects |
| Improvement | Intake | Requirements analyst, technical writer | Original intent, assumptions and decisions needed |
| Improvement | Learning | Cause analyst, evaluation lead | Recurrence, intervention and rework on comparable tasks |

1. **Set the target.** The owner sets the intended outcome and constraints. The product lead describes what the user does and what should happen. For each required condition, identify the baseline, threshold, environment, test, evidence and reviewer in the existing task record. Preserve explicit requirements and accepted behavior. Label unsupported thresholds as proposals. Test a plausible false success before the delivery lead confirms the plan within scope.
2. **Challenge consequential choices.** Compare alternatives, including keeping the current behavior, against the same criteria. Independent reviewers form their recommendations before seeing each other's conclusions. Give the strongest objection and what would change the decision. Check disputed facts with the smallest discriminating test. Respect preferences, correct false premises with evidence and revisit the recommendation when evidence changes. A vote cannot waive a failed requirement.
3. **Keep the request active.** Answer side questions and return to unfinished work. Honor a change of direction, pause or cancellation immediately. At each report or result, check remaining conditions against work already running. Start the next eligible action and confirm it started. In [optional orchestration](../Reference/Planning.md#coordinate-a-substantial-change), route internal `NEEDS_INPUT` tasks to their assignees. Respect holds and call limits. When a decision genuinely belongs to the owner, describe the evidence, options, proposed steps, success check and fallback.
4. **Return failures to the right team.** A failed check goes to implementation for diagnosis. A passing test that misses the user's goal goes to validation to reproduce the missed path. Recheck affected conditions on the corrected candidate. Reconcile uncertain effects before retrying. Continue unrelated eligible work. If none remains, identify each unmet condition, dependency and first safe action on resumption.
5. **Close against the original request.** Validation judges each condition, audit confirms permitted scope and the lead checks actual delivery. A `REVIEWED` result alone cannot close the request. Keep missing, failed, blocked and unrun requirements open. For example, a faster refresh that loses keyboard focus still needs repair even when every row appears.

### Work within a delegated time window

When the owner delegates task selection, use the current project, its open work and the stated goal. Confirm the end time and time zone from the request and host clock. Resolve ambiguity before relying on a deadline. Keep the original commitments first. Rank eligible work by user impact, evidence of a problem, risk and remaining time. Prefer a small change with a measurable acceptance check. Reserve time for review, verification, integration and recovery. Reassess after each result. For example, with 20 minutes left and 8 needed to verify and recover, skip a 15-minute edit. A 6-minute fix with the same verification budget fits.

Under existing integration authority, decide when to open a PR and merge using the [change controls](REPOSITORY_GOVERNANCE.md#change-and-release-control). Recheck the exact head, base, mandatory checks and current permission before the effect. Verify the remote result. Leave the candidate recoverable if review, time or authority runs out. Avoid starting operations that could cross a hard stop without a safe stopping point. At a pause or deadline, stop new starts, use supported cancellation, and record any work still running. Never stretch work to fill the window or infer unattended execution from a long chat.

### Assign independent work

When worker settings are delegated, inspect the host's supported models, tools, reasoning levels and applicable cost limits. Choose a capable option using observed accuracy, latency and [token use per verified outcome](PERFORMANCE.md#token-use-per-verified-outcome). Routine readback may need little reasoning. Give ambiguous diagnoses and consequential counterexamples more reasoning and a separate reviewer. Keep a known authorized configuration if no suitable override is available. Respect explicit selections, isolate review inputs and confirm actual model, effort, start and result where observable. Never infer the applied settings from a request or a fast reply.

At intake and whenever a result arrives, look for work that can proceed without the same mutable files, user session, scarce device or external effect. Use [parallel sessions](../Reference/Parallel_Sessions.md#parallel-sessions) when useful and authorized. In Codex, reuse eligible idle workers and use comparable prior execution times to start long independent reads early. Send separate assignments back to back, confirm actual starts and keep the lead available for integration. If workers are unavailable or coordination would erase the gain, keep the eligible work with the lead.

For repeated checks, measure from assignment release to verified results. Record the first start, actual overlap and collection time. Compare the same cases and outcomes with one worker and each useful higher count. Include the first dispatch in batch totals. Report the single-call result and variation separately. Several rounds in one dispatch share startup and are correlated. Keep assignments fixed when isolating dispatch cost. Retain a smaller worker count if extra coordination outweighs the gain.

For [different independent batches](../Reference/Parallel_Sessions.md#reuse-sessions-across-different-batches), count stagger once per activation. Carry each queue's estimated finish into the next batch. Reuse validated assignments only while the inputs match. Preserve live grants, source checks, stop decisions and distinct receipts. Never rebalance a reservation. For an efficiency floor check unrounded totals and confirm on fresh pairs using the [performance standard](PERFORMANCE.md#minimal-comparison-record).

If the lead has a safe independent read and can coordinate concurrently, reserve it before starting the other sessions. Count every session that runs a check, including the lead. Record coordinator-only sessions separately. Keep required independent review with a different reviewer. Compare the wait for the first real check, the time between worker starts, total task time and elapsed time through collection. Keep the workload and verification fixed. Counterbalance order and rotate workers when comparing policies. If assignment and launch both change, attribute the result to the combined policy.

Record speedup as single-worker time divided by elapsed time at the selected count. Divide speedup by the number of workers for parallel efficiency. Compare both within each policy. A faster single-worker baseline can lower the efficiency ratio even when the parallel run is faster. Include estimates of contention only from comparable work. Ignore apparent savings smaller than the observed timing noise.

Carry each approval with its target and boundaries. Before asking, identify the exact decision still missing. A status update or change of worker does not expire an approval. Continue eligible work after reporting. Track required host permission checks separately from requests for a new Owner decision.

For a sustained execution check, record the request, next eligible actions, observed starts, completed checks, blocker handling, verification and delivery against the accepted scope. Confirm continued work across the reported interruption point. Measure duration separately from interventions. Do not count a scripted prompt, a progress update or an automated host decision as a user restart. Reconcile a later corrective message with the prior result once. Keep an open observation provisional.

Give each worker a narrow input, allowed paths, base revision, limits, expected output and check. Only the lead allocates more workers unless that responsibility is explicitly delegated. Share the minimum authorized material. Account for live workers across resumes. Keep shared edits, account actions and publication with a single owner. If a worker cannot start, confirm its state before taking over. On a stop or pause, stop assigning, signal active workers through supported controls and preserve unresolved effects.

When evaluating a speedup, compare the same workload and checks on the same revision and host with a serial run. Time both from release of the work through the last verified result. Record each worker's launch delay and actual start and finish, then check overlap, errors and rework. Include coordination time in the comparison. Report any difference in coverage or conditions.

For comparable work, record how often a report with eligible work remaining led to an observed next start. Include the denominator. No opportunities means unmeasured. Compare completion, elapsed time, idle time with work available, resource use, errors, rework and user interventions. Count a necessary restart message once even when it also corrects a mistake. Separate new requests and mandatory approvals. Label incomplete counts as lower bounds and simulations separately from actual use.

## Editing

- For new or changed UI, [identify the affected roles and their reference styles](UI_STANDARD.md#choosing-a-design-direction). Preserve the project's distinct functionality and layout.
- For requested structural migrations, inspect dependencies among source files, settings, build paths and tests under [MIGRATION.md](MIGRATION.md).
- Narrow the cause and affected area; prefer the smallest effective diff.
- Separate UI, core logic, file I/O and shared modules, but do not restructure without a corresponding request.
- Preserve working behavior, data formats, settings, presets, shortcuts and distribution compatibility.
- For new features, assess frequent user tasks, duplication, defaults and maintenance costs. Compare bug fixes under equivalent reproduction conditions.
- Give external calls deadlines and cancellation paths. Bound retry counts and total duration. If a write outcome is uncertain, inspect the actual result before retrying. Propagate errors and report the failed stage, retained results and next action.
- When changing save or overwrite behavior, verify relevant failures involving paths, permissions, disk space, locks and interruptions. Consider same-volume temporary writes followed by replacement for single files, and identifiable intermediate states with recovery procedures for multiple files. Never publish failed output as a valid result.
- Do not automatically deploy changes to shared modules into affected projects.
- Keep iterative development checks separate from formal build and release. Run does not trigger unrequested builds or repackaging.

## Verification by change impact

| Path | Changes | Default checks | Escalate when |
|---|---|---|---|
| Focused development check | Wording, documentation, limited UI style | Relevant file checks and small affected UI/functional tests | Behavior, settings or permissions change, or impact is unclear |
| Ordinary change verification | Features, state, file handling, Git operations | Changed-function unit tests and relevant regression/contract tests | Public interfaces, shared modules, installation/build or data-loss risk |
| Formal build and release | Executable replacement, automatic update, release candidate | Required full regression, build, startup/GUI smoke and backup/recovery gates | On failure, stop release and preserve the working version |

- For UI changes, [verify the rendered controls and their states](UI_STANDARD.md#verification) in the running application.
- For performance-sensitive changes, include the [applicable comparison evidence](PERFORMANCE.md#minimal-comparison-record) alongside the functional results in the existing PR, task record or handoff.
- Expand verification when impact is uncertain. Use automated test selection only with trustworthy dependency information; escalate to full regression when omissions are possible. Separate ordinary development checks from actual host-, token- or acceptance-specific checks. A missing mandatory check blocks its dependent actions, not independent authorized work. Preserve protected candidates and their evidence; keep independent changes noncolliding, re-evaluate evidence against changed inputs, and run only genuinely outstanding or affected checks before the applicable integration or release.
- Prefer deterministic, isolated small tests without external network/authentication, real Git pushes or unnecessary processes. Verify real integrations separately with bounded tests.
- Avoid indiscriminate repetition of full suites, builds, dependency reinstallation and remote reads. Never skip formal release gates to accelerate development checks.

## GitHub Actions and availability (local first)

- **Default: no hosted Actions.** Use installed local syntax, static, focused unit, regression and build tools proportionate to the change; reuse applicable evidence. Do not initiate an optional hosted check when the same required evidence is available locally. Documentation, routine code and path changes do not by themselves justify hosted CI.
- **Approval before use:** if the current executor cannot perform a genuinely needed check, first establish the capability gap and whether a suitable authorized local alternative exists. Ask the Owner before using GitHub Actions, even if a runner is free. State the exact check, candidate, reason, runner, foreseeable cost/usage and alternatives; unknown cost or usage is not zero. Do not assume approval from repository access, prior approval, a PR or a missing local capability. Check existing automatic push/PR/tag triggers before a write that would cause an optional run; do not knowingly trigger it without approval. Preserve established mandatory gates; do not disable them or bypass them to avoid asking.
- **Return without waiting:** finish independent work and promptly return the observed result, pending check and next safe action when approval is needed or an approved run has not finished. If a run was actually dispatched, include its confirmed ID/link, source identity and observed status. Do not keep a chat turn open awaiting runner allocation, quota recovery or completion; do not poll in a loop, automatically rerun, or promise background completion. Resume on a later request by checking that same run before any new dispatch. Use existing approved task records, not a new CI control layer.
- **CI strategy:** separate inexpensive checks from packaging and real-host testing. Prefer Owner-approved manual dispatch for optional CI. Inspect existing automatic triggers, mandatory status checks and path-filter effects before changing a workflow. Do not make a manual-only or skippable workflow a required PR check without an explicit compatible design.
- **Avoid duplication:** do not rerun full CI at an unchanged SHA without a changed cause or input. Examine duplicated PR/push runs, matrices, packaging, dependency installation, runner time and cache hits. `concurrency.cancel-in-progress` reduces duplication; it does not replace verification.
- **CI failure:** apply [CI classification and required gates](REPOSITORY_GOVERNANCE.md#quality-and-ci-classification). Runner ID zero, zero-step runs, quota/billing/runner allocation errors are diagnostic clues, not proof of test failure or quota exhaustion. Investigate before retrying; use available local or isolated checks.
- **Execution independence:** follow [BUILD.md](BUILD.md) for independent Run, offline build and remote synchronization, preserving the last working executable.
- **Evidence:** use independent verification evidence under the [CI classification](REPOSITORY_GOVERNANCE.md#quality-and-ci-classification). Reducing CI run counts alone does not establish quality improvement.

## Select verification tools by language and existing setup

- Before adopting tools, inspect existing workflows, tests, build commands, package/lockfiles, linters and accepted release procedure. Do not duplicate checks or dependency installations.
- **Python:** consider Ruff where static analysis is absent or insufficient. Reuse pytest where already present; add pytest-qt only for necessary PyQt6 automation. Distinguish GUI thread/event-loop checks from actual Windows startup/display.
- **Python environments:** adopt uv only when compatible with existing environment/lock strategy and beneficial to installation time or reproducibility. Reuse caches matching version, architecture and lockfile; they do not replace verification.
- **C# and .NET:** check [source and test placement](DIRECTORY.md#source-and-test-folders-for-c) when creating or expanding a project. Reuse the project's Roslyn analyzers, test command and NuGet caches.
- **Other languages:** use cargo fmt, clippy and test where relevant for Rust and existing build systems, CTest and static analyzers for C/C++. Do not impose a single tool across languages.
- **GitHub Actions:** apply the [local-first approval and return policy](#github-actions-and-availability-local-first). Separate quick checks from required release regression, build and execution; prevent path filters from omitting critical checks. Verify Windows GUI, installation and icons separately on a real host.
- **Security and scope:** do not introduce remote CI or source uploads for local-only or Git-upload-prohibited projects. Compare installation, test, build and maintenance costs before and after adopting a tool. Keep the existing approach without evidence of improvement; use [PERFORMANCE.md](PERFORMANCE.md).

## Local development assistants

Check the current AOS, this standard and relevant project guidance; select only needed tools. Do not assume tools installed or verified on another host exist here. Optimize search cost, accuracy and verification stability, not the number of tools.

| Tool | Useful for | Conditions |
|---|---|---|
| ripgrep (rg) | File, text and reference searches | Bound paths, extensions and patterns; avoid unnecessary generated files and virtual environments |
| ast-grep | Structural search and replacement | Use when structure is more useful than text; invoke ast-grep rather than sg, and review diff and impact before replacement |
| Serena MCP | Symbol/reference analysis and precise edits | Verify actual MCP connection, target project and language-backend symbol/reference calls; connection alone is not analysis success. Fall back to ordinary search if unavailable |
| Ruff | Python static checks | Reuse existing rules; avoid unrelated formatting or bulk autofixes |
| uv | Python environment and dependency management | Use only when compatible with existing interpreter, environment and lock strategy; no implicit replacement or dependency update |
| GitHub CLI (gh) | Authorized repository, change and CI inspection | Verify authentication and access; separate local checks from remote CI |

- Check only the tools and capabilities needed at task start. Version output is not proof of analysis or verification success. Do not mandate common installations or runtime dependencies.
- Reuse existing tests, builds, CI and caches. Apply this document's verification paths and [BUILD.md](BUILD.md) for release.
- Do not attach development tools automatically to application startup or persistent background execution. Distinguish runtime startup/CPU/memory from developer-check cost; claim measured gains only.
- Prefer free local tools; do not introduce paid services, APIs or usage-billed tools without separate approval. Follow [AI_TOOL_ADOPTION.md](AI_TOOL_ADOPTION.md) for AI tools, installation and cost, and [UPSTREAM_REUSE.md](UPSTREAM_REUSE.md) for external technologies and dependencies. Do not add or expand remote CI without approval and checking free usage availability.
- Keep global Codex settings, MCP credentials, personal absolute paths and local Serena state out of project Git. Commit portable instructions and minimal necessary settings only.
- Link shared guidance from short project documentation or AGENTS.md instead of duplicating it. Keep actual adoption commands and exceptions project-local. These are selection criteria, not blanket environment changes.

## Agent isolation and context management

- Give agents a clear goal and allowed files. Keep AGENTS.md a short entry point linking technology, exceptions and test commands to project documentation rather than duplicating long rules.
- Where practical, edit and verify in a separate Git worktree or an authorized isolated local workspace, then review the diff. Distinguish privilege required by the operation from the actual console and child-process token. No elevation required does not mean elevation is prohibited; an already elevated session is eligible only when the operation is authorized and demonstrably safe there. Scope eligible work to reviewed paths, task-owned files, synthetic data and identified processes; verify relevant ownership, ACLs and effects without altering existing protections. Worktrees, directory boundaries and file ACLs do not lower process privilege or establish process or GUI isolation. Do not substitute them for a required non-elevated token or host-specific acceptance. Check compatibility, permissions and resource cost of supported VM/sandbox/separate sessions before UI automation alongside user activity.
- Overlap independent research, proposals and checks within available authority and capacity. Keep a single writer per target. Prepare counterexamples during implementation and start each check when its inputs are ready. Revalidate provisional findings against the final candidate. Avoid competing builds. Distinguish concurrent tool calls from independent reviewers and verify overlap from actual starts and finishes. Keep the simpler approach when coordination costs exceed the benefit. Do not expand access to unrelated projects, personal files or accounts.
- Retain logs, screenshots and profiles in the working environment where possible. Share concise diffs, check results, timings, log locations and decisions in conversation. Hand off long tasks with exact commits, unresolved work and known-good baseline.

- Before a task that can affect host state, identify only the relevant processes, files, settings and user data that the task may change. Compare their affected state after success, failure or interruption; reconcile outstanding effects on resume. Protect existing user data, working versions and valid caches; follow [DIRECTORY.md](DIRECTORY.md#temporary-work-and-cleanup) for temporary files. Recover unintended changes only within verified authority and without overwriting concurrent user changes. Report remaining or unverified effects and recovery needs in the existing task record when necessary; no full-PC inventory, persistent state registry or monitoring service is required.
- For processes launched by the task (including test applications and child processes), retain sufficient execution identity to verify ownership, such as a process handle or PID with creation time and launch context; a process name or PID alone is not sufficient. On success, failure or cancellation, request normal shutdown of unneeded task-owned processes and verify their exit, including relevant children and released task resources. Use bounded waits; forced termination requires applicable authority and safe ownership verification. Preserve pre-existing user processes and intentionally retained processes. On interruption or unavailable host access, reconcile outstanding processes before relaunching or cleaning dependent files; report unresolved ownership, exit or resource state rather than terminating unrelated processes or claiming cleanup.
- Prefer environment variables, PATH additions and execution settings scoped to the task process or its children. Do not make persistent user/system changes without applicable approval. Before an approved temporary persistent change, preserve only the affected original values (including whether a value was absent), establish a safe recovery route, and restore and verify them when the change is no longer needed. Verify the current value before restoring so concurrent changes are not overwritten; on conflict or unavailable recovery, retain the relevant evidence and report the limitation. Do not expose secrets in snapshots or logs, change protections, or treat restoration as authority for additional changes.

### Continue before context runs out

Check capacity at milestones, before large reads and before changes that need verification or recovery. Compare remaining context with the next step, its likely output, verification and a reserve for recovery and transfer. Prefer a host measurement. Label estimates and use recent growth and compaction signals when precise counts are unavailable. A low balance, a short turn or a timer alone does not establish completion. Reduce unnecessary input first.

When unfinished work may no longer fit, use the existing authorized recovery record under MEM-010. Record the objective, limits, approvals, source revision, completed checks, pending effects, current writer and next safe action. Read it back. Share only the necessary references within the same data boundary. Never copy the full conversation.

If the user and host permit automatic continuation, reuse an active successor for this task or start one with the requested model and reasoning effort explicitly set. Check actual first-turn settings separately from defaults and verify a read-only first action against the checkpoint. A created thread or delivered message alone is insufficient. Freeze writes during transfer, reconcile running operations and record one confirmed writer. Provide a direct link when available and retire the previous writer. Respect pause and stop throughout.

On an uncertain launch, mismatched settings or failed acknowledgement, reconcile the existing attempt before any retry. Do not start another chain from the same checkpoint. If transfer is unavailable, keep the checkpoint, use supported compaction and continue safe work within capacity. Report any unresolved gap without assuming new authority or extra spend.

## Recurring errors: distinguish reading from verified compliance

- Reading a document is not evidence of applying it. Separate current canonical rules, actual adoption, the user's real screen and historical records. Identify relevant files and verification commands for each task.
- Keep project-specific documentation; use short AGENTS.md/README entry points linking to relevant policy and checks. Do not assume a hosted chat automatically receives AGENTS.md. Do not duplicate general AOS rules and technology-specific coordinates, versions or calculations across sources.
- For recurring UI, layout or output defects: reproduce the failure, strengthen the check, compare before/after regression and verify the actual user environment. Do not silently change baseline files to pass or apply historical verification to current work.
- Distinguish static geometry/link checks from real GUI rendering, dynamic widget size, toggles, generation and publication. A visual workflow editor's group rectangles and node coordinates may pass static checks while titles, expanded panels or connection lines still overlap. If real-host verification is unavailable, report UNVERIFIED and do not mark the result approved.
- Identify regression baseline files, commits and state. Mark only user-approved layouts as approved. Preserve earlier failure records without treating them as current execution criteria. Keep installation and CI verification costs proportional to project size.

## Documentation and change history

Follow the [documentation lifecycle](REPOSITORY_GOVERNANCE.md#documentation-lifecycle) for ownership, navigation, canonical links, duplication and historical records.

- README.md describes current purpose, features, run/build entry points and constraints. When history grows, move details to CHANGELOG.md and link it; do not require a separate file unnecessarily.
- Link project-specific verification commands and exceptions to their owning documents. Do not duplicate complete shared rules or old explanations. Prefer current canonical links and applicable scope over stale hardcoded version text.
- Distinguish adopted guidance from proposals/unexecuted plans, and static checks from Windows GUI/release verification. Moving records does not establish functional change or successful verification.
- For documentation-only commits, omit heavy packaging when safe; retain mandatory checks for actual source/build changes and formal release. Check CI path-filter effects on required statuses and PR integration.

## Verification and delivery

- Prefer relevant syntax/static/unit/regression checks for development; perform required full build/runtime gates for formal release.
- Never describe unrun verification as complete.
- Report changed Git files, differences, actual checks, unverified items and separate development/release decisions. Measure recurring delays by stage and address bottlenecks first.
- Verify protection of the last working version and rollback availability.
- When an artifact is requested, deliver the actual file or commit, not merely an explanation.

## Change control

For multi-application migrations, maintain independent branches, verification and adoption decisions per application. Registering shared standards does not authorize automatic changes to existing applications. Shared-standard versions are independent of application versions. Applying a standard to existing projects requires user direction and project-specific verification.
