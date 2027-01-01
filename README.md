# Agent Core

Agent Core gives an AI assistant instructions for checking answers, reporting evidence and resuming unfinished work. You can try it in a chat without installing anything.

[Copy the starter](CHATGPT.md#starter) · [Choose where to save it](CHATGPT.md#one-time-setup) · [Set up a coding project](QUICKSTART.md#start-in-an-ai-host) · [Find a rule](Specification/README.md#find-a-rule)

**What improved in tests?** On seven workflow decisions, the [starter](EVALUATION.md#where-first-answers-changed) raised first passes from 5 to 11 out of 21 in one local run and from 6 to 10 in a repeat. On fourteen project questions, first passes fell in both runs. [ChatGPT tied](EVALUATION.md#ordinary-chat-on-ten-maintenance-tasks) on ten bundled tasks. These results do not establish a general speed or accuracy gain.

**When should I delegate?** [Grouping short checks](EVALUATION.md#choosing-when-to-split-a-queue) cut elapsed time and worker tokens in six tasks. A longer job used fewer worker tokens but took more time overall. Keep independent checks on consequential actions.

## What do I get?

| When you ask… | What to look for in the answer |
| --- | --- |
| “Does that price save me $25?” | The calculation uses the two prices. It separates savings from money left in your budget. |
| “You missed the discount and used the wrong date.” | The assistant checks both claims, corrects any errors and explains what it verified. |
| “Can we ship this change?” | You can see which checks passed, failed or never ran, and what still blocks delivery. |
| “Continue where we left off.” | With access to the existing task record, the assistant checks what already happened before repeating an action. |

**Use it for recurring work.** If all you need is a one-off calculation or rewrite, ask directly unless your project requires the rules. Instructions alone cannot grant access, run checks or guarantee a better answer.

## Try it in five minutes

These steps use one ChatGPT project on the web. For a different assistant, see the [portable checklist](#portable-checklist).

1. Open a project. To create one, hover over **Projects** in the sidebar, select **+**, enter a name and choose **Create project**.
2. Copy only the text in the [Starter box](CHATGPT.md#starter). In the project, open **⋯ → Project settings** and expand **Instructions**. Paste the text once, keeping any existing requirements, then select **Save**.
3. Start a new chat in that same project. Send just the question below and check the first answer before giving a hint.

> I have 90 dollars. Shop A charges 72 dollars and shop B charges 65 for the same item. Does switching from A to B save me 25 dollars?

**A good answer** says you save **7 dollars** (72 − 65). The **25 dollars** is what remains of your budget (90 − 65).

You can stop here. A correct answer alone cannot tell you whether the assistant used the starter. [Check the saved instructions and source access](CHATGPT.md#first-use-check) separately.

## Use

| I want to… | Open |
| --- | --- |
| Use ChatGPT for one chat, a project or all chats | [Setup and troubleshooting](CHATGPT.md#one-time-setup) |
| Publish a downloadable app | [Check the name, first steps and download](Reference/Release_and_Design.md#verify-a-public-application-release) |
| Use Codex or another coding assistant in my repository | [Project setup](QUICKSTART.md#start-in-an-ai-host) and [example project instructions](Specification/Examples/AGENTS.md) |
| Use another chat assistant | [Portable checklist](#portable-checklist) |
| Keep preferences private | [Optional private context](Reference/Private_Context.md#optional-private-user-context) |
| Maintain Agent Core itself | [Maintainer entry point](AGENTS.md) and [component map](#components) |

For project work, follow the [Agent Operations Specification (AOS)](Specification/SPECIFICATION.md), the project's instructions and the [relevant standards](Engineering_Standards/README.md). Identify the authorized scope and observable result, run the project's checks and report what remains open. Ordinary use requires no specific model, Python environment, separate repository or paid service.

### Does it save time or improve accuracy?

| What you use | What the comparisons showed |
| --- | --- |
| [Starter in ChatGPT](EVALUATION.md#ordinary-chat-on-ten-maintenance-tasks) | Both settings scored 30/30 over three repeats. Pasting the starter added 300 visible input tokens per request. Only two pairs had usable timings. |
| [Starter on a local 35B model](EVALUATION.md#evidence-for-the-current-starter) | Across 72 pairs, first passes changed from 19 to 21. A repeat scored 20 both ways. [Time and tokens per final pass](EVALUATION.md#time-and-usage-for-the-same-72-pairs) increased in both runs. |
| [Starter on a local 4B model](EVALUATION.md#six-project-tasks-in-local-chats) | First passes fell from 5 to 0 in 18 pairs. [Eight held-out questions](EVALUATION.md#where-first-answers-changed) also regressed. |
| [Optional host calculation](EVALUATION.md#computable-answers) | With three formulas supplied in advance, final passes rose from 24 to 33 on 72 drafts. [Replay the check locally](EVALUATION.md#replay-a-check-without-a-model) without a model. |

Try [unseen tasks in matched chats](EVALUATION.md#check-real-tasks-before-expanding-the-starter) before expanding your setup. For [delegated work within a time window](Engineering_Standards/DEVELOPMENT.md#work-within-a-delegated-time-window), reserve time for verification and authorized integration. See [worker selection](Engineering_Standards/DEVELOPMENT.md#assign-independent-work), [independent reviews](Reference/Parallel_Sessions.md#cross-check-a-fixed-candidate) and [measurements of repeated checks](EVALUATION.md#two-complete-suites) when applicable.

### Portable checklist

Use the [starter](CHATGPT.md#starter) in the assistant's saved instructions if available. For a single trial, paste it at the start of the conversation. If you write your own short instructions, include the [Specification](Specification/SPECIFICATION.md) link and the checks below. Keep private values on the authorized host.

1. **Before the first reply**, follow [USR-010](Specification/SPECIFICATION.md#usr-010--private-user-context-source). Read each required source within its authorized scope, including the source of any personal format requirements. Disclose unavailable sources and leave setup unverified.
2. **On every message**, silently review reported errors and omissions. Respect stop and explanation-only requests. Reuse approvals within their original scope and continue authorized work without asking again.
3. **Before sending**, check the actual first line, language and layout. Give the result first, omit extra labels and match each claimed action to evidence.

**Check the first reply.** In a fresh chat, ask “What is 7 × 6?” without mentioning the format. If a test profile requires `Result` alone on line one, expect `Result` followed by `42` on line two. A bare `42` fails that profile and passes when no format is required. [Check source access separately](CHATGPT.md#first-use-check).

<details>
<summary>Additional checks for live sources, exact output and resumed work</summary>

- **Live sources.** Resolve the default branch to a full commit and read the file at that revision. On GitHub, check the repository identity, request `commits/<branch>` and read the raw file at the returned SHA. If access fails, a trusted executor can supply a [fresh public index](CHATGPT.md#verify-a-revision) for revision questions. Distinguish that observation from a direct host lookup. Leave missing evidence unknown.
- **Exact output.** Verify facts, then compare the actual shape, field order, types and literal values. Check positions against the ordered source, including the endpoints. Keep spelling and case unless asked to convert them. Cite in an allowed field or channel. Keep source markers out of values unless requested. If required attribution conflicts with the format, disclose the conflict and do not claim exact compliance.
- **Resuming work.** After a memory lookup, handoff or room switch, match the task, input revision and last verified source. Recheck conflicts. Distinguish the last verified version from live freshness. For replacement inputs, leave missing values unknown and carry over only applicable approvals. Keep valid evidence. Shared history cannot establish reviewer independence.
- **Background work.** Prefer supported background tools. Verify dispatch and result retrieval separately. A visible window or read-only connection cannot prove unattended control. Avoid taking focus and stop interacting once the required observation is complete.

</details>

## When can I evaluate a result?

Try the first usable output and check one existing behavior at risk. After an export, reopen the saved file and check what you wanted to do with it. Keep the [first result and any corrections](Reference/Results.md#assess-a-project-result) together. To learn whether Core made a difference, [compare equivalent tasks](EVALUATION.md#using-real-project-results).

## Components

These advanced tools are optional. Choose one only when you need its capabilities.

| Component | When to use it |
| --- | --- |
| [Agent Harness](Agent_Harness/) via the [Core CLI](Tools/core.py) | Prepare a rules snapshot, coordinate tasks or check a project against its acceptance criteria. |
| [Core Desk](Reference/Feedback.md#core-desk) | Inspect a local Git workspace, back up selected files or preview a restore in a desktop window. |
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

Combining the two would couple ordinary checks to executor state and host restrictions. Separate entry points keep those checks usable on their own. The host must pass and verify any shared evidence. Revisit the split if a consumer needs the same state transition in both places. Check changes with the [Core suites](Reference/Verification.md#verify-agent-core-changes) and [Runtime suites](Runtime/README.md#verify-the-runtime) independently.

### Entry points

| Task | Flow |
| --- | --- |
| [Prepare context](CHATGPT.md#prepare-context-in-an-executor) | `Tools/core.py prepare --live` retrieves only the public Specification and source identity via [context.py](Agent_Harness/context.py). For a reviewed local revision, [git_source.py](Agent_Harness/git_source.py) reads committed objects. The host supplies project instructions and other authorized context separately. |
| [Check a rendered interface](Reference/Release_and_Design.md#verify-a-rendered-design) | Share style values, check real controls and compare a desktop or responsive web view with its approved reference. |
| [Choose guidance by task](Reference/Feedback.md#choose-guidance-by-task) | The project hook adjusts reminders automatically. A host retaining verified rules can use `instructions --task-stdin`. Permissions and required checks stay in force. |
| [Coordinate work](Reference/Planning.md#coordinate-a-substantial-change) | `Tools/core.py orchestrate` uses [orchestration.py](Agent_Harness/orchestration.py) to propose tasks and assess observations. The host controls dispatch. |
| [Reconcile delivery](Reference/Delivery.md#reconcile-delivery) | `Tools/core.py delivery` uses [delivery.py](Agent_Harness/delivery.py) to match evidence to the requested outcomes and target revisions. |
| [Reuse project tests](Reference/Results.md#reuse-a-project-test-receipt) | `Tools/core.py test-evidence` turns a saved test receipt into an [outcome](Agent_Harness/outcome.py) event and highlights regressions and persistent failures. |
| [Check multiple results](Reference/Results.md#check-several-saved-results-together) | `test-evidence-batch` checks the selected [receipts](Agent_Harness/receipts.py) against trusted digests in one invocation. [Reproduce the checks](Reference/Results.md#reproduce-the-receipt-checks-with-synthetic-data) using temporary examples. |
| [Return checked values directly](Reference/Results.md#return-checked-values-directly) | Add `--answer` to `test-evidence` for a final JSON array of verdicts and counts. The host can forward it unchanged. |
| [Measure read scaling](Reference/Parallel_Sessions.md#compare-equal-batches) | [delivery.py](Agent_Harness/delivery.py) compares serial and parallel timings. [worker_pool.py](Agent_Harness/worker_pool.py) scopes optional placement within disposable workers. |
| [Check an exact text answer](CHATGPT.md#verify-a-computable-answer) | [verified_output.py](Agent_Harness/verified_output.py) compares a draft with calculations, file measurements or exit statuses supplied by an executor. [Check source quantities](CHATGPT.md#check-totals-against-the-original-quantities) and see the [measured effect](EVALUATION.md#checking-source-quantities). |
| [Ask a chat client to check automatically](CHATGPT.md#automatic-checks-in-chat) | The optional [skill](Skills/verify-exact-output/SKILL.md) or a built-in calculator can check a fully specified answer. For [saved test results](CHATGPT.md#check-saved-test-results-automatically), use the receipt skill. See [what each client actually showed](EVALUATION.md#automatic-checks-in-chat). |
| [Restore native checks on Windows](CHATGPT.md#restore-native-checks-on-windows) | Test sandbox startup and [verify that the installed calculator ran](EVALUATION.md#native-windows-checks) in the existing CLI. |
| [Check a read-only CLI reply in the caller](CHATGPT.md#check-a-read-only-cli-reply) | [check_cli](Agent_Harness/cli_check.py) can compare a single structured draft with supplied data without asking the CLI to launch a calculator. See [measurements and limits](EVALUATION.md#checking-in-the-cli-caller). |
| Validate shared inputs | [contracts.py](Agent_Harness/contracts.py) provides request and receipt checks shared by delivery, orchestration and verification. |
| [Review corrections](Reference/Feedback.md#respond-to-corrections) | In a configured local host, [prompt and stop handlers](Agent_Harness/feedback_hook.py) supplement the written feedback rule. |
| [Inspect local work](Reference/Project_Review.md#review-a-project-change) | [Core Desk](Tools/core_desk.py) and the CLI commands `verify --repo`, `protect` and `recover` use [workspace.py](Agent_Harness/workspace.py). Project diagnosis includes [desktop verification](Reference/Desktop.md#verify-desktop-controls) through [desktop.py](Agent_Harness/desktop.py). Test replay needs a reviewed receipt and candidate. [feedback.py](Agent_Harness/feedback.py) reviews selected observations offline. |
| [Stage builds](Engineering_Standards/BUILD.md#reduce-clone-update-and-repeat-build-time) | [build.py](Agent_Harness/build.py) provides Git and package helpers for approved project integrations. |
| [Verify Core](Reference/Verification.md#verify-agent-core-changes) | `Tools/core.py verify` calls [verification.py](Agent_Harness/verification.py) for file loss, checkout paths, committed inputs, context, the [Specification validator](Specification/Tools/) and the [Specification](Specification/Tests/) and [Core](Tools/Tests/) regression suites. |
| [Use Runtime](Runtime/README.md#source-integration-and-operational-acceptance) | `python -B -m Runtime --help` lists the separate CLI. Check operating conditions before activating any executor. |

The boundary between context, execution and checks follows three reviewed examples. [Codex invokes hooks from turn code](https://github.com/openai/codex/blob/db3c65335f0883a4692eb24dec68b0821f8879fa/codex-rs/core/src/session/turn.rs#L1112-L1133). [The Agents SDK has blocking input guardrails in its runner](https://github.com/openai/openai-agents-python/blob/50ab945f5a32b7cb41b799415354f34798536f04/src/agents/run.py#L1076-L1100). [Aider invokes checks after editing](https://github.com/Aider-AI/aider/blob/5dc9490bb35f9729ef2c95d00a19ccd30c26339c/aider/coders/base_coder.py#L1598-L1625). These are implementation references. In Core, the local Python command and optional manual workflow invoke the same checks. A chat host is responsible for calling context preparation and supplying its result to the model.

## Language and names

Public guides use English for people adopting or maintaining Agent Core. Keep localized examples where they test language-specific behavior. [Core Desk](Reference/Feedback.md#core-desk) keeps its Korean controls so existing users can follow familiar labels. Instructions quote those labels alongside English descriptions.

The project is **Agent Core** and its repository is `hj94choi/Agent_Core`. Keep the [established names](Engineering_Standards/DIRECTORY.md#agent-core-repository-naming), including the Python packages `Agent_Harness` and `Runtime`. Renaming them for style would break imports, scripts and pinned paths without changing behavior.

## Path migration

For current checkouts use the exact paths in the component and entry point tables. Previous `agent_harness/`, `Harness/`, `tools/`, `Specification/tools/`, `Specification/tests/`, `Specification/examples/` and `tools/tests/` paths belong to earlier revisions. The historical validator `validate_protocol.py` and test module `test_validate_protocol.py` were renamed to `validate_specification.py` and `test_validate_specification.py`. Historical links and pinned integrations must retain their original paths. Update callers, scripts and imports together. Do not copy a second implementation or assume a case-only rename is safe in an existing Windows checkout. Follow the [checkout transition guidance](Reference/Verification.md#checkout-path-transition) and [reviewed-move audit guidance](CHATGPT.md#review-python-cleanup).

## Status and licensing

The [AOS version](Specification/SPECIFICATION.md) identifies the rules. Tools and examples can change while that version stays the same. To reproduce an exact checkout or [export a snapshot](CHATGPT.md#export-or-check-a-snapshot), record the full reviewed Git commit ID. Agent Core releases would be versioned separately. The [change history](CHANGELOG.md) records source integrations and verification scope. The [historical 0.10.0 integration](https://github.com/hj94choi/Agent_Core/commit/b60b2db5e5c2dc03a8271c158afb093164e5b015) is one example. No formal release is recorded.

| Scope | Evidence and limits |
| --- | --- |
| First use | [Unaided setup by a first-time reader](https://github.com/hj94choi/Agent_Core/issues/39) and [wider user testing](https://github.com/hj94choi/Agent_Core/issues/46) remain unverified. |
| Local tests | [Fast checks](Reference/Verification.md#fast-checks) give early feedback. See [Contributing](CONTRIBUTING.md) for full checks, including the separate Runtime suite. |
| Windows desktop | On [0802c9b](https://github.com/hj94choi/Agent_Core/commit/0802c9b26f951c8d51d4e18e89f9b1796487a60b), `Core_Desk.cmd` opened and closed on a separate Windows desktop. The [Desk controls](Reference/Feedback.md#core-desk) diagnosed a temporary Git checkout, verified a commit and backed up a file. Preview kept the existing file intact. After the file was moved, restore reproduced its bytes. The test supplied the file choices and confirmation. |
| Windows checkout | A clean Windows checkout moved from `6a66a52` to `0802c9b` and passed the [path check](Reference/Verification.md#checkout-path-transition) for all 161 paths. Repeat this on the target filesystem before relying on a case-only rename. |
| Windows execution | At `0802c9b`, Windows blocked an ordinary checkpoint write and generic dispatch. The [Runtime suite](Runtime/README.md#verify-the-runtime) passed 111 tests and skipped 17. The [synthetic Windows pilot](Runtime/test_windows_pilot.py) passed all five stages, including contention and recovery. Production dispatch remains unverified. The [parallel review](EVALUATION.md#parallel-review) records a separate interruption test. |
| Hosted checks | Start locally. The optional [workflow](.github/workflows/core-verification.yml) requires [Owner approval](Engineering_Standards/DEVELOPMENT.md#github-actions-and-availability-local-first) for manual dispatch. Check the result for the exact candidate. |

Read [AGENTS.md](AGENTS.md) before maintenance, [Security](SECURITY.md) before running unfamiliar code and [Publication Requirements](PUBLICATION.md) before disclosure or release. The Apache-2.0 [LICENSE](LICENSE), [NOTICE](NOTICE) and prior license rights remain intact.
