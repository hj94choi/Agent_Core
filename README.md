# Agent Core

Lightweight operating rules and optional engineering guidance for human-directed AI work.

## Use

1. Read the [canonical Specification](Specification/SPECIFICATION.md) and the actual project instructions.
2. Establish the authorized objective, change scope and acceptance criteria. Use the current executor's available tools; read only the [relevant standards](Engineering_Standards/README.md).
3. Perform the work with the project's own checks and existing Git route. Reuse applicable evidence; report what ran and what remains. Resume from existing Git/PR/task state rather than creating mandatory tracking files.

No particular model, execution method, Python runtime, controller, paid service or extra project file is required for ordinary use. Written rules are not automatic enforcement. See [quick start](QUICKSTART.md) for adoption, including [optional private user context](QUICKSTART.md#optional-private-user-context). You can start with a single request; no separate user-context repository is required.

For ordinary ChatGPT, see the [one-time setup and offline snapshot](CHATGPT.md). The optional tool exports an exact Git revision and [checks for Python source loss](CHATGPT.md#review-python-cleanup) between reviewed commits.

Changes to Agent Core run [Python verification](QUICKSTART.md#verify-agent-core-changes) on pull requests into `main`. The same command can run locally.

## Components

- [Specification](Specification/README.md): current concise rules; existing optional maintainer validator.
- [Engineering Standards](Engineering_Standards/README.md): practical task-specific references, not required reading for every task.
- [Legacy Harness](Harness/README.md): the previous protected-runtime and review APIs remain available at the exact historical revision, not a prerequisite for ordinary work. Active consumers of those APIs must keep their approved revision and original gates until a verified migration; the redesign grants no migration or operational approval.

## Status and licensing

Version 0.10.0 was integrated into public main on 2026-12-08 JST ([source commit](https://github.com/hj94choi/Agent_Core/commit/b60b2db5e5c2dc03a8271c158afb093164e5b015)). This is source integration, not a formal release or operational acceptance. Core is in maintenance mode: use it in actual project work and correct demonstrated defects; no speculative framework expansion. [Change history](CHANGELOG.md) records the integrated changes and verification scope. Existing source history, Apache-2.0 [LICENSE](LICENSE), [NOTICE](NOTICE) and prior license rights remain intact. See [publication requirements](PUBLICATION.md) before disclosure or release.
