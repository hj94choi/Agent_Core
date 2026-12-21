# Agent Core

Lightweight operating rules for human-directed AI work, with ordinary-conversation guidance and optional engineering standards.

## Use

Honor any required startup sources and response format from the first reply. For ordinary questions, use the lightweight [ChatGPT Guidance](CHATGPT.md): answer directly, preserve relevant constraints, verify consequential facts when needed and update conclusions after corrections. Core-specific and project-governed work follows the steps below.

1. Read the [canonical Agent Operations Specification (AOS)](Specification/SPECIFICATION.md) and the actual project instructions.
2. Establish the authorized objective, change scope and acceptance criteria. Use the current executor's available tools; read only the [relevant standards](Engineering_Standards/README.md).
3. Perform the work with the project's own checks and existing Git route. Reuse applicable evidence; report what ran and what remains. Resume from existing Git/PR/task state rather than creating mandatory tracking files.

No particular model, execution method, Python runtime, controller, paid service or extra project file is required for ordinary use. Written rules are not automatic enforcement. See [Quick Start](QUICKSTART.md) for adoption, including [optional private user context](QUICKSTART.md#optional-private-user-context). You can start with a single request; no separate user-context repository is required.

**Start in ChatGPT — no Core installation required.** Copy the [ready-to-paste instructions](CHATGPT.md#one-time-setup) into Settings → Personalization → Custom Instructions and try the [first-use check](CHATGPT.md#first-use-check) in a new chat. See [what this changes in practice](CHATGPT.md#what-this-setup-can-change) and the optional [private user context](QUICKSTART.md#optional-private-user-context). The optional tool exports an exact Git revision and [checks for file loss](CHATGPT.md#review-python-cleanup) between reviewed commits.

For callers that can run Python before a model request, [prepare the rules and source record](CHATGPT.md#prepare-context-in-an-executor).

Use the [Python verification command](QUICKSTART.md#verify-agent-core-changes) locally by default. The optional hosted workflow is manual-only and requires Owner approval under the [Actions policy](Engineering_Standards/DEVELOPMENT.md#github-actions-and-availability-local-first). A configured workflow does not establish that hosted Actions are enabled or that a check ran.

## Components

| Component | Repository path | Role |
| --- | --- | --- |
| Agent Operations Specification (AOS) | [Specification/](Specification/README.md) | Canonical rules and rule version; optional maintainer validator. |
| Engineering Standards | [Engineering_Standards/](Engineering_Standards/README.md) | Task-specific engineering references. |
| Agent Harness | [`Agent_Harness/`](Agent_Harness/) | Active Python package for Git reads, context preparation, goal coordination and verification. |
| Core CLI | [`Tools/core.py`](Tools/core.py) | Command-line entry point for the Agent Harness. |
| ChatGPT Guidance | [`CHATGPT.md`](CHATGPT.md) | Ordinary-conversation instructions, host setup, source-access guidance and paired behavior checks. |
| Optional Runtime | [`Runtime/`](Runtime/README.md) | Explicit cooperating-executor utilities for checkpoint recovery, planning and reviewed delivery; not required for ordinary work. |
| Legacy Harness | [`Legacy_Harness/`](Legacy_Harness/README.md) | Historical compatibility documentation, not the active Python package. |
| Specification Validator and Tests | [Specification/Tools/](Specification/Tools/) · [Specification/Tests/](Specification/Tests/) | Rule integrity and baseline checks. |
| Core Regression Tests | [Tools/Tests/](Tools/Tests/) | CLI, source audit and context preparation checks. |
| Hosted Verification Configuration | [.github/workflows/](.github/workflows/) | Owner-approved manual hosted invocation of the Core CLI, not evidence of execution. |
| Maintenance Entry Point | [AGENTS.md](AGENTS.md) · [QUICKSTART.md](QUICKSTART.md) | Repository-wide AI guidance and commands. |
| Change and Publication Records | [CHANGELOG.md](CHANGELOG.md) · [PUBLICATION.md](PUBLICATION.md) | Integrated history and publication boundaries. |

The project display name is **Agent Core**; its GitHub repository is `hj94choi/Agent_Core`. Core-owned directories use Pascal_Snake_Case, Markdown filenames use UPPER_SNAKE_CASE and Python modules use snake_case; platform-defined paths and Python special filenames keep their native spelling. See [Core naming convention](Engineering_Standards/DIRECTORY.md#agent-core-repository-naming). Use Agent Harness for the active package and Legacy Harness for the historical contract. Runtime denotes execution and recovery functionality, not the active context/verification package. The optional Runtime is a separate implementation from Agent Harness; it does not intercept chats or migrate historical consumers.

## Implementation boundaries

| Entry / flow | Actual dependency or responsibility |
| --- | --- |
| Ordinary ChatGPT | [CHATGPT.md](CHATGPT.md) → check required sources and format, then answer using relevant facts and conversation constraints. For Core-governed work, the host retrieves the AOS and relevant project/engineering guidance as needed. No automatic Python invocation is implied. |
| Python context preparation | `Tools/core.py prepare --live` → `Agent_Harness/context.py` → public GitHub main Specification, or explicitly authorized local commit via `git_source.py`. |
| [Goal coordination](QUICKSTART.md#coordinate-a-substantial-change) | `Tools/core.py orchestrate` → [orchestration.py](Agent_Harness/orchestration.py) returns the next tasks and evaluates submitted observations. The host controls dispatch and effects. The scoped audit can bind decisions to current unit tests. |
| [Delivery and recovery](QUICKSTART.md#reconcile-delivery) | `Tools/core.py delivery` → [delivery.py](Agent_Harness/delivery.py) reconciles requested outcomes and candidate-specific evidence, separating executable work from unresolved effects. |
| Python verification | `Tools/core.py verify` → `Agent_Harness/verification.py` → committed regular-file loss audit → physical checkout path and committed execution-input checks → context check → Specification validator → Specification and Core regression tests. |
| [Correction intake](QUICKSTART.md#respond-to-corrections) | FBK-040 applies to ordinary chat. In a configured local host, [prompt and stop handlers](Agent_Harness/feedback_hook.py) add a separate review check. |
| [Core Desk](QUICKSTART.md#core-desk) | [Desktop controls](Tools/core_desk.py) call the local checks and recovery functions. [Project feedback](Agent_Harness/feedback.py) reviews selected observations offline. |
| [Working files](QUICKSTART.md#review-a-project-change) | `verify --repo`, `protect` and `recover` use [workspace.py](Agent_Harness/workspace.py). Test replay requires an explicit reviewed receipt and candidate. |
| [Build staging](Engineering_Standards/BUILD.md#reduce-clone-update-and-repeat-build-time) | [build.py](Agent_Harness/build.py) provides opt-in Git and package helpers for approved project integrations. |
| Hosted verification | `.github/workflows/core-verification.yml` invokes the same CLI only on an approved manual dispatch for an exact candidate. No automatic push/PR run or waiting for CI is required by this workflow. |
| Optional Runtime | Eligible cooperating executors can invoke `python -B -m Runtime --help`. Run the separate [Runtime checks](Runtime/README.md#verify-the-runtime) and review [which operating conditions apply](Runtime/README.md#source-integration-and-operational-acceptance). |
| Legacy Harness | Historical pinned consumers retain their contracts. Neither the optional Runtime nor the legacy documents establish migration or protected-operation acceptance. |

The `prepare` command returns only the public Specification with source identity. It does not load Engineering Standards, project instructions, private user context, task checkpoints, or conversation history. The caller must acquire relevant authorized material separately and decide whether to invoke the model. No automatic chat interception, recovery execution or settings synchronization is provided.

- [Git source](Agent_Harness/git_source.py) reads exact committed objects.
- [Context](Agent_Harness/context.py) prepares a Specification payload with source identity for a caller.
- [Verification](Agent_Harness/verification.py) runs the source audit, physical checkout path and committed execution-input checks, context check, Specification validator and regression tests used by the [CLI](Tools/core.py) and [optional hosted check](.github/workflows/core-verification.yml).

The boundary between context, execution and checks follows three reviewed examples. [Codex invokes hooks from turn code](https://github.com/openai/codex/blob/db3c65335f0883a4692eb24dec68b0821f8879fa/codex-rs/core/src/session/turn.rs#L1112-L1133). [The Agents SDK has blocking input guardrails in its runner](https://github.com/openai/openai-agents-python/blob/50ab945f5a32b7cb41b799415354f34798536f04/src/agents/run.py#L1076-L1100). [Aider invokes checks after editing](https://github.com/Aider-AI/aider/blob/5dc9490bb35f9729ef2c95d00a19ccd30c26339c/aider/coders/base_coder.py#L1598-L1625). These are implementation references. In Core, the local Python command and optional manual workflow invoke the same checks. A chat host is responsible for calling context preparation and supplying its result to the model.

## Path migration

For current checkouts use the exact paths in the component table. Previous `agent_harness/`, `Harness/`, `tools/`, `Specification/tools/`, `Specification/tests/`, `Specification/examples/` and `tools/tests/` paths belong to earlier revisions. The historical validator `validate_protocol.py` and test module `test_validate_protocol.py` were renamed to `validate_specification.py` and `test_validate_specification.py`. The current component is the Specification validator, not a separate protocol. Historical links and pinned integrations must retain their original paths. Update callers, scripts and imports together; do not copy a second implementation or assume a case-only rename is safe in an existing Windows checkout. Follow the [checkout transition guidance](QUICKSTART.md#checkout-path-transition) and [reviewed-move audit guidance](CHATGPT.md#review-python-cleanup).

## Status and licensing

The current AOS rule version is defined only in [SPECIFICATION.md](Specification/SPECIFICATION.md). Implementation changes and release status are tracked in [CHANGELOG.md](CHANGELOG.md); do not infer an independent Core release version from the AOS version.

The historical 0.10.0 integration entered public main on 2026-12-08 JST ([source commit](https://github.com/hj94choi/Agent_Core/commit/b60b2db5e5c2dc03a8271c158afb093164e5b015)). This is source integration, not a formal release or operational acceptance. Core is in maintenance mode: use it in actual project work and correct demonstrated defects; no speculative framework expansion. [Change History](CHANGELOG.md) records the integrated changes and verification scope. Existing source history, Apache-2.0 [LICENSE](LICENSE), [NOTICE](NOTICE) and prior license rights remain intact. See [Publication Requirements](PUBLICATION.md) before disclosure or release.
