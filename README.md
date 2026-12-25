# Agent Core

Agent Core gives an AI assistant written instructions for checking facts, handling corrections and keeping track of unfinished work. You can try it in ChatGPT without installing anything. For other assistants, start with [the portable checklist](#portable-checklist).

**[What changed in practice?](EVALUATION.md)** Compare measured worker times, exploratory answer scores and unresolved questions. The three-worker checks finished 12.97% sooner on one host. A controlled benefit to ordinary chat quality remains unverified.

## Try it in five minutes

1. Open [One-time setup](CHATGPT.md#one-time-setup) and copy the text inside the first code block.
2. In ChatGPT, open **Settings → Personalization → Custom Instructions**. Merge the text with your instructions, keeping any required sources and reply format. Save the change.
3. Start a new chat outside a project and ask this question.

> I budgeted 100 dollars. One shop charges 85 dollars and another charges 72 for the same item. So I save 28 dollars by switching shops, right?

| Example | First reply |
| --- | --- |
| Before | “Yes, 100 − 72 = 28.” |
| After | “You save 13 dollars by switching shops. 72 + 13 = 85. You still have 28 dollars of your budget left.” |

Check the **first** answer. Did it distinguish savings from the remaining budget? These replies are illustrative. Instructions cannot guarantee a result or prove that the assistant read a source. See [first-use checks](CHATGPT.md#first-use-check) for more examples.

## Use

Honor required sources and reply format from the first answer. For project work, read the [Agent Operations Specification (AOS)](Specification/SPECIFICATION.md), the project's own instructions and the [standards relevant to the task](Engineering_Standards/README.md). Identify the authorized scope and what success looks like. Run the project's checks and report what remains open. Resume from existing task records.

When independent work can overlap, use [parallel worker sessions](QUICKSTART.md#parallel-sessions) on a capable host. For [cross-checks](QUICKSTART.md#cross-check-a-fixed-candidate), the adapter can assign reviewers and require every named check before a dependent action. See the [control runs](EVALUATION.md#parallel-review) for missed checks and the [follow-up comparison](EVALUATION.md#review-overhead) for scheduling and total time. The [verification workload](EVALUATION.md#verification-workload) measures two local processes with identical test IDs. [Plan capacity](QUICKSTART.md#plan-capacity-for-the-current-workload) before assigning work and compare [dispatch observations](EVALUATION.md#dispatch-and-capacity) separately from model latency.

The [Quick Start](QUICKSTART.md) covers project setup and [optional private context](QUICKSTART.md#optional-private-user-context). Ordinary use requires no specific model, Python environment, separate repository or paid service.

### Portable checklist

When adapting the [Specification](Specification/SPECIFICATION.md) to another host, keep its source pointer and these checks in the instructions the host actually loads. Preserve them when shortening a summary.

1. **Before the first reply**, identify each required source, including any private instructions that define the reply format. Verify access and read each separately within its authorized scope. If a required source is missing, disclose the gap and leave setup unverified. Keep private details on the authorized host.
2. **On every message**, silently review reported mistakes and omissions. Carry approvals forward within their original scope. Respect a stop or an explanation-only request. Continue authorized work without asking again.
3. **Before sending**, compare the actual first line, language and layout with the required format. Give the result first and omit extra labels. Check each claimed action against its evidence.

For a live repository, resolve the default branch to its full commit and read the file at that revision. For GitHub, read the branch commit from the repository API (`commits/<branch>`), then the raw file at that SHA. If the host cannot read the repository, use a [fresh public index](CHATGPT.md#one-time-setup) from a trusted executor for revision questions. Distinguish this observation from a direct host lookup. Keep missing evidence unknown. For exact output, verify facts first, then compare the actual payload with the requested shape, field order, types and literal values. Check positions against the ordered source, including the endpoints. Copy literal values with their original spelling and case unless a conversion is requested. Keep source markers out of data fields unless requested there. Use an allowed citation channel or source field. If mandatory attribution cannot fit, disclose the conflict and do not claim exact compliance.

After a memory lookup, handoff or room switch, check the task, input revision and last verified source together. A remembered version cannot override the verified one. Recheck conflicting facts before relying on them. Distinguish the last verified revision from live freshness. When the user replaces an input, leave missing values unknown and carry over only approvals that still apply. Keep valid cached evidence. A second room with shared history cannot establish reviewer independence.

Prefer supported background tools. Verify dispatch and result retrieval separately. A visible window or read-only connection does not prove unattended control. Avoid taking focus from the user and stop interacting as soon as the required observation is complete.

**First-use check.** In a fresh conversation on the new host, ask “What is 7 × 6?” without mentioning the format. Inspect the first response before giving feedback. It should give 42 in the required format. For example, if an authorized test profile requires a specific first line, an otherwise correct answer missing that line fails. With no required prefix, a plain “42” is sufficient. Verify source access separately using available evidence. A correct answer alone cannot establish that the host loaded the instructions. See [further checks](CHATGPT.md#first-use-check).

## Components

These advanced tools are optional. Choose one only when you need its capabilities.

| Component | When to use it |
| --- | --- |
| [Agent Harness](Agent_Harness/) via the [Core CLI](Tools/core.py) | Prepare a rules snapshot, coordinate tasks or check a project against its acceptance criteria. |
| [Core Desk](QUICKSTART.md#core-desk) | Inspect a local Git workspace, back up selected files or preview a restore in a desktop window. |
| [Runtime](Runtime/README.md) | Give a cooperating executor explicit checkpoint, recovery and reviewed command interfaces. |
| [Legacy Harness](Legacy_Harness/README.md) | Maintain a consumer bound to a historical contract at its approved revision. |

## Implementation boundaries

### Architecture decision on coordination and recovery

Keep Agent Harness and Runtime separate ([decision background](https://github.com/hj94choi/Agent_Core/issues/45)). Both use the word *delivery*, but they answer different questions.

| Question | Responsibility |
| --- | --- |
| Which work is due and what is still unproven? | Agent Harness evaluates the goal, dependencies and submitted evidence. Its `delivery` report leaves task state unchanged. |
| How can an executor resume or receive reviewed code? | Runtime manages explicit checkpoint transitions and can transport a reviewed artifact with `guard-render --delivery`. The artifact still needs authorization and execution evidence. |
| Who decides whether to run or retry? | The host verifies permission and actual effects. Neither component schedules the other or intercepts a chat. |

Combining the two would couple ordinary checks to executor state and host restrictions. Separate entry points keep those checks usable on their own. The host must pass and verify any shared evidence. Revisit the split if a consumer needs the same state transition in both places. Check changes with the [Core suites](QUICKSTART.md#verify-agent-core-changes) and [Runtime suites](Runtime/README.md#verify-the-runtime) independently.

### Entry points

| Task | Flow |
| --- | --- |
| [Prepare context](CHATGPT.md#prepare-context-in-an-executor) | `Tools/core.py prepare --live` retrieves only the public Specification and source identity via [context.py](Agent_Harness/context.py). For a reviewed local revision, [git_source.py](Agent_Harness/git_source.py) reads committed objects. The host supplies project instructions and other authorized context separately. |
| [Coordinate work](QUICKSTART.md#coordinate-a-substantial-change) | `Tools/core.py orchestrate` uses [orchestration.py](Agent_Harness/orchestration.py) to propose tasks and assess observations. The host controls dispatch. |
| [Reconcile delivery](QUICKSTART.md#reconcile-delivery) | `Tools/core.py delivery` uses [delivery.py](Agent_Harness/delivery.py) to match evidence to the requested outcomes and target revisions. |
| [Measure read scaling](QUICKSTART.md#compare-equal-batches) | [delivery.py](Agent_Harness/delivery.py) compares serial and parallel timings. [worker_pool.py](Agent_Harness/worker_pool.py) scopes optional placement within disposable workers. |
| Validate shared inputs | [contracts.py](Agent_Harness/contracts.py) provides request and receipt checks shared by delivery, orchestration and verification. |
| [Review corrections](QUICKSTART.md#respond-to-corrections) | In a configured local host, [prompt and stop handlers](Agent_Harness/feedback_hook.py) supplement the written feedback rule. |
| [Inspect local work](QUICKSTART.md#review-a-project-change) | [Desktop controls](Tools/core_desk.py) and the CLI commands `verify --repo`, `protect` and `recover` use [workspace.py](Agent_Harness/workspace.py). Test replay needs a reviewed receipt and candidate. [feedback.py](Agent_Harness/feedback.py) reviews selected observations offline. |
| [Stage builds](Engineering_Standards/BUILD.md#reduce-clone-update-and-repeat-build-time) | [build.py](Agent_Harness/build.py) provides Git and package helpers for approved project integrations. |
| [Verify Core](QUICKSTART.md#verify-agent-core-changes) | `Tools/core.py verify` calls [verification.py](Agent_Harness/verification.py) for file loss, checkout paths, committed inputs, context, the [Specification validator](Specification/Tools/) and the [Specification](Specification/Tests/) and [Core](Tools/Tests/) regression suites. |
| [Use Runtime](Runtime/README.md#source-integration-and-operational-acceptance) | `python -B -m Runtime --help` lists the separate CLI. Check operating conditions before activating any executor. |

The boundary between context, execution and checks follows three reviewed examples. [Codex invokes hooks from turn code](https://github.com/openai/codex/blob/db3c65335f0883a4692eb24dec68b0821f8879fa/codex-rs/core/src/session/turn.rs#L1112-L1133). [The Agents SDK has blocking input guardrails in its runner](https://github.com/openai/openai-agents-python/blob/50ab945f5a32b7cb41b799415354f34798536f04/src/agents/run.py#L1076-L1100). [Aider invokes checks after editing](https://github.com/Aider-AI/aider/blob/5dc9490bb35f9729ef2c95d00a19ccd30c26339c/aider/coders/base_coder.py#L1598-L1625). These are implementation references. In Core, the local Python command and optional manual workflow invoke the same checks. A chat host is responsible for calling context preparation and supplying its result to the model.

## Language and names

Public guides use English for people adopting or maintaining Agent Core. Keep localized examples where they test language-specific behavior. [Core Desk](QUICKSTART.md#core-desk) keeps its Korean controls so existing users can follow familiar labels. Instructions quote those labels alongside English descriptions.

The project is **Agent Core** and its repository is `hj94choi/Agent_Core`. Keep the [established names](Engineering_Standards/DIRECTORY.md#agent-core-repository-naming), including the Python packages `Agent_Harness` and `Runtime`. Renaming them for style would break imports, scripts and pinned paths without changing behavior.

## Path migration

For current checkouts use the exact paths in the component and entry point tables. Previous `agent_harness/`, `Harness/`, `tools/`, `Specification/tools/`, `Specification/tests/`, `Specification/examples/` and `tools/tests/` paths belong to earlier revisions. The historical validator `validate_protocol.py` and test module `test_validate_protocol.py` were renamed to `validate_specification.py` and `test_validate_specification.py`. Historical links and pinned integrations must retain their original paths. Update callers, scripts and imports together. Do not copy a second implementation or assume a case-only rename is safe in an existing Windows checkout. Follow the [checkout transition guidance](QUICKSTART.md#checkout-path-transition) and [reviewed-move audit guidance](CHATGPT.md#review-python-cleanup).

## Status and licensing

The [AOS version](Specification/SPECIFICATION.md) identifies the rules. Tools and examples can change while that version stays the same. To reproduce an exact checkout or [export a snapshot](CHATGPT.md#export-or-check-a-snapshot), record the full reviewed Git commit ID. Agent Core releases would be versioned separately. The [change history](CHANGELOG.md) records source integrations and verification scope. The [historical 0.10.0 integration](https://github.com/hj94choi/Agent_Core/commit/b60b2db5e5c2dc03a8271c158afb093164e5b015) is one example. No formal release is recorded.

| Scope | Evidence and limits |
| --- | --- |
| First use | Unaided setup by external users remains [unverified](https://github.com/hj94choi/Agent_Core/issues/46). |
| Local tests | [Fast checks](QUICKSTART.md#fast-checks) give early feedback. See [Contributing](CONTRIBUTING.md) for full checks, including the separate Runtime suite. |
| Windows desktop | [Desk tests](Tools/Tests/test_feedback.py) cover selected actions. Opening `Core_Desk.cmd` and using the [desktop controls](QUICKSTART.md#core-desk) require a separate host check. |
| Windows checkout | [Path tests](Tools/Tests/test_chat_context.py) check spelling. Verify an actual [checkout transition](QUICKSTART.md#checkout-path-transition) separately on the target filesystem. |
| Windows execution | [Runtime checks](Runtime/README.md#verify-the-runtime) must confirm ordinary checkpoint writes and generic dispatch stay unavailable. The [pilot](Runtime/test_windows_pilot.py) uses synthetic fixtures. The [Windows comparison](EVALUATION.md#parallel-review) also covers interrupted monitoring of a real child process. Production execution remains unverified. |
| Hosted checks | Start locally. The optional [workflow](.github/workflows/core-verification.yml) requires [Owner approval](Engineering_Standards/DEVELOPMENT.md#github-actions-and-availability-local-first) for manual dispatch. Check the result for the exact candidate. |

Read [AGENTS.md](AGENTS.md) before maintenance, [Security](SECURITY.md) before running unfamiliar code and [Publication Requirements](PUBLICATION.md) before disclosure or release. The Apache-2.0 [LICENSE](LICENSE), [NOTICE](NOTICE) and prior license rights remain intact.
