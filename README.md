# Agent Core

**Operating rules, engineering guidance and verification primitives for AI-assisted development.**

Agent Core separates three concerns that are often mixed together: what an agent is authorized to do, how engineering work should be performed, and how reported results should be checked.

## Components

### Architecture

```mermaid
flowchart TD
    T[Task and independently authorized scope] --> C[Context and source resolution]
    S[Specification: operating rules] --> C
    E[Engineering Standards: engineering contracts] --> C
    C --> P[Harness: planning, ownership and reviewed delivery]
    P -->|Proposals and checks| H[Trusted host or operator]
    H -->|Independent run grant| R[Optional bounded runtime: run and recovery]
    H -->|Other authorized work| V[Observed outcome and evidence]
    R --> V
    V --> F[Harness: evidence, outcome and recurrence review]
    F -->|Next-step proposal| P
```

This is the current logical component and information-flow view, not a deployment diagram or an automatically executed pipeline. Consumers may adopt the rules alone, use the library, or integrate the optional bounded runtime. Authority, dispatch and independent settlement remain with the trusted host or operator. The [implementation architecture](Harness/ARCHITECTURE.md) expands the planning, optional development preflight and candidate review, reviewed command and response delivery, local coordination and recovery boundaries; the [runtime guide](Harness/portable_runtime/README.md) defines actual entry points.

| Component | Role |
| --- | --- |
| [Specification](Specification/README.md) | Versioned operating rules and validator |
| [Engineering Standards](Engineering_Standards/README.md) | Select relevant development, Git, build, performance and UI guidance |
| [Harness](Harness/README.md) | Python policy, planning and evidence primitives; optional bounded host integration |

See the [change history](CHANGELOG.md) for material changes, compatibility notes and verification scope.

## Get started

1. Read the [quick start](QUICKSTART.md).
2. Select the specification and relevant engineering guidance for your project.
3. Define the allowed task, sources, paths and acceptance criteria before acting.
4. Use the [Harness library](Harness/README.md) for cooperating host development preflight and candidate review, or the optional [bounded runtime](Harness/portable_runtime/README.md) when its documented host requirements fit the task.

No account belonging to the maintainer, paid API, specific model or private project is required for the documentation or the synthetic runtime fixtures.

## Development and acknowledgments

Agent Core is a human-directed, AI-assisted engineering project. The maintainer defines its objectives, operating principles, requirements and acceptance criteria, and reviews and directs changes. AI tools, including ChatGPT, Codex and Ollama, assist with research, design, implementation, documentation and verification.

This acknowledgment recognizes development assistance, not legal co-authorship, ownership of every generated element, or endorsement by an AI provider. Agent Core is independently maintained and is not affiliated with or endorsed by any AI service provider.

## Boundaries

The specification is an instruction contract, not automatic enforcement. Library checks evaluate supplied evidence. The optional runtime adds exact committed-document reads, GitHub branch observations, bounded Python regression execution and recorded-terminal recovery under independent host grants. It does not establish host authority, sandboxing, automatic settlement or AI-host integration. Do not run untrusted code.

## License and release status

Original Agent Core code and documentation in this distribution are licensed under the [Apache License, Version 2.0](LICENSE). See [NOTICE](NOTICE) for copyright attribution. Applicable third-party terms and previously granted licenses remain in effect.

A prior distribution candidate had evidence for 276 checks; subsequent revisions had mixed evidence inventories of 417, 422 and 434 tests, including twelve library methods for the optional distribution-root `verify.py` command. The controlled execution-report delivery change adds seven library test methods. The conservative check-selection change adds five library test methods. The expected complete inventory is 446 tests (41 specification, 230 library and 175 runtime). Expected counts and retained mixed evidence are not a freshly executed full suite. Use the [quick start](QUICKSTART.md) to verify a trusted exact Git commit, compare independently derived test IDs with actual discovery and execution, and retain local evidence. For routine scoped changes reuse applicable exact evidence; distinguish it from new runs.

A separate earlier supervised Windows pilot verified authenticated reading, bounded test execution and recorded-terminal recovery for a trusted fixture. These results do not establish general production readiness or compatibility with every host. Public source availability is not a formal tagged release; see [publication requirements](PUBLICATION.md).
