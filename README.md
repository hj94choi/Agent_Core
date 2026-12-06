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

A prior distribution candidate had recorded evidence for 276 checks (41 specification, 129 library and 106 runtime). The preceding integrated source had a 417-test evidence inventory (41 specification, 204 library and 172 runtime); it combined matching reused evidence and scoped runs, not one newly executed full suite. This revision adds two library and three runtime test methods, for an expected inventory of 422 (41, 206 and 175). An expected inventory is not a PASS result. Verify the exact adopted revision and environment using the [quick start](QUICKSTART.md); retain applicable evidence and distinguish newly executed checks from reused evidence.

A separate earlier supervised Windows pilot verified authenticated reading, bounded test execution and recorded-terminal recovery for a trusted fixture. These results do not establish general production readiness or compatibility with every host. Public source availability is not a formal tagged release; see [publication requirements](PUBLICATION.md).
