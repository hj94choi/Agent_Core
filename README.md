# Agent Core

**Operating rules, engineering guidance and verification primitives for AI-assisted development.**

Agent Core separates three concerns that are often mixed together: what an agent is authorized to do, how engineering work should be performed, and how reported results should be checked.

## Components

| Component | Purpose | Current scope |
| --- | --- | --- |
| [Specification](Specification/README.md) | Agent Operations Specification (AOS): authority, context, execution and evidence | Versioned normative document and validator |
| [Engineering Standards](Engineering_Standards/README.md) | Practical development, verification, Git, build, performance and UI guidance | Selectively adoptable reference standards |
| [Harness](Harness/README.md) | Python policy, planning and evidence components | Policy library and bounded host integration candidate |

## Get started

1. Read the [quick start](QUICKSTART.md).
2. Select the specification and relevant engineering guidance for your project.
3. Define the allowed task, sources, paths and acceptance criteria before acting.
4. Use the Harness library or the optional [bounded runtime](Harness/portable_runtime/README.md) when its documented host requirements fit the task.

No account belonging to the maintainer, paid API, specific model or private project is required for the documentation or the synthetic runtime fixtures.

## Development and acknowledgments

Agent Core is a human-directed, AI-assisted engineering project. The maintainer defines its objectives, operating principles, requirements and acceptance criteria, and reviews and directs changes. AI tools, including ChatGPT, Codex and Ollama, assist with research, design, implementation, documentation and verification.

This acknowledgment recognizes development assistance, not legal co-authorship, ownership of every generated element, or endorsement by an AI provider. Agent Core is independently maintained and is not affiliated with or endorsed by any AI service provider.

## Boundaries

The specification is an instruction contract, not automatic enforcement. Library checks evaluate supplied evidence. The optional runtime adds exact committed-document reads, GitHub branch observations, bounded Python regression execution and recorded-terminal recovery under independent host grants. It does not establish host authority, sandboxing, automatic settlement or AI-host integration. Do not run untrusted code.

## License and release status

Original Agent Core code and documentation are licensed under the [MIT License](LICENSE). Any applicable third-party terms remain in effect.

A prior distribution candidate has recorded evidence for 276 checks: 41 specification checks, 129 library checks (reused for matching inputs), and 106 runtime fixture checks completed on Linux. These are evidence for the tested inputs, not verification of this distribution. Changes to executable inputs require new applicable regression evidence. A separate supervised Windows pilot verified authenticated reading, bounded test execution and recorded-terminal recovery for a trusted fixture. These results do not establish general production readiness or compatibility with every host. A staged copy is not a public release; see [publication requirements](PUBLICATION.md).
