# Agent Core

Lightweight operating rules and optional engineering guidance for human-directed AI work.

## Use

1. Read the [canonical Specification](Specification/SPECIFICATION.md) and the actual project instructions.
2. Establish the authorized objective, change scope and acceptance criteria. Use the current executor's available tools; read only the [relevant standards](Engineering_Standards/README.md).
3. Perform the work with the project's own checks and existing Git route. Reuse applicable evidence; report what ran and what remains. Resume from existing Git/PR/task state rather than creating mandatory tracking files.

No particular model, execution method, Python runtime, controller, paid service or extra project file is required for ordinary use. Written rules are not automatic enforcement. See [quick start](QUICKSTART.md) for adoption, including [optional private user context](QUICKSTART.md#optional-private-user-context). You can start with a single request; no separate user-context repository is required.

For ordinary ChatGPT, see the [one-time setup and offline snapshot](CHATGPT.md). The optional tool exports an exact Git revision and [checks for Python source loss](CHATGPT.md#review-python-cleanup) between reviewed commits.

For callers that can run Python before a model request, [prepare the rules and source record](CHATGPT.md#prepare-context-in-an-executor).

The [Python verification command](QUICKSTART.md#verify-agent-core-changes) can run locally and is configured for pull requests into `main`. A configured workflow does not establish that hosted Actions are enabled or that a check ran.

## Components

| Component | Repository path | Role |
| --- | --- | --- |
| Agent Operations Specification (AOS) | [Specification/](Specification/README.md) | Canonical rules and rule version; optional maintainer validator. |
| Engineering Standards | [Engineering_Standards/](Engineering_Standards/README.md) | Task-specific engineering references. |
| Agent Harness | [`agent_harness/`](agent_harness/) | Active Python package for Git reads, context preparation and verification. |
| Core CLI | [`tools/core.py`](tools/core.py) | Command-line entry point for the Agent Harness. |
| ChatGPT Integration | [`CHATGPT.md`](CHATGPT.md) | Ordinary chat setup and executor integration guidance. |
| Legacy Harness | [`Harness/`](Harness/README.md) | Historical compatibility documentation, not the active Python package. |

The project display name is **Agent Core**; its GitHub repository is `hj94choi/Agent_Core`. Python package and module names use lowercase `snake_case`; existing documentation paths retain their exact spelling. Use Agent Harness for the active package and Legacy Harness for the historical contract. Runtime refers to execution and recovery functionality, not the active context/verification package; a separate Runtime proposal is not part of the current main implementation. Preserve historical names, pinned references and existing command paths where compatibility matters.

## Implementation boundaries

- [Git source](agent_harness/git_source.py) reads exact committed objects.
- [Context](agent_harness/context.py) prepares a rules payload with source identity for a caller.
- [Verification](agent_harness/verification.py) runs the source audit, specification validator and regression tests used by the [CLI](tools/core.py) and [PR check](.github/workflows/core-verification.yml).

The boundary between context, execution and checks follows three reviewed examples. [Codex invokes hooks from turn code](https://github.com/openai/codex/blob/db3c65335f0883a4692eb24dec68b0821f8879fa/codex-rs/core/src/session/turn.rs#L1112-L1133). [The Agents SDK has blocking input guardrails in its runner](https://github.com/openai/openai-agents-python/blob/50ab945f5a32b7cb41b799415354f34798536f04/src/agents/run.py#L1076-L1100). [Aider invokes checks after editing](https://github.com/Aider-AI/aider/blob/5dc9490bb35f9729ef2c95d00a19ccd30c26339c/aider/coders/base_coder.py#L1598-L1625). These are implementation references. In Core, the Python command and PR workflow invoke checks. A chat host is responsible for calling context preparation and supplying its result to the model.

## Status and licensing

The current AOS rule version is defined only in [SPECIFICATION.md](Specification/SPECIFICATION.md). Implementation changes and release status are tracked in [CHANGELOG.md](CHANGELOG.md); do not infer an independent Core release version from the AOS version.

The historical 0.10.0 integration entered public main on 2026-12-08 JST ([source commit](https://github.com/hj94choi/Agent_Core/commit/b60b2db5e5c2dc03a8271c158afb093164e5b015)). This is source integration, not a formal release or operational acceptance. Core is in maintenance mode: use it in actual project work and correct demonstrated defects; no speculative framework expansion. [Change history](CHANGELOG.md) records the integrated changes and verification scope. Existing source history, Apache-2.0 [LICENSE](LICENSE), [NOTICE](NOTICE) and prior license rights remain intact. See [publication requirements](PUBLICATION.md) before disclosure or release.
