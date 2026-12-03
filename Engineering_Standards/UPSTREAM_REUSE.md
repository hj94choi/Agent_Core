# Selective Upstream Engineering Reuse

**Status:** engineering evaluation procedure, not automatic dependency installation, code import, repository migration, or release. **Scope:** techniques and maintenance practices from existing open-source projects for Windows Python, .NET/WPF, Rust, build/test workflows, repository management and documentation.

Learn from professionally maintained code/practice **only when it improves a real project problem**. Stars aid discovery, not proof of correctness, maintenance, safety, license compatibility or suitability. [AI_TOOL_ADOPTION.md](AI_TOOL_ADOPTION.md) owns AI skills and paid/free tooling; this guide covers general engineering.

## When to review upstream projects

Review upstream for difficult recurring defects, unfamiliar subsystems, consequential designs, measured bottlenecks, new features with established risk-reducing solutions, or explicit Owner requests.

Skip upstream research for typos, UI spacing, small local bugs or proven approaches. First inspect current implementation, accepted baseline, dependencies and tests. Avoid extra tokens, network calls and time chasing popularity when a verified local fix suffices. Shortlist normally 2–4 relevant candidates; stop when further search is unlikely to change the decision.

When reviewing repository management or documentation, inspect the upstream project's actual contribution guidance, issue/PR lifecycle, documentation navigation, change records and design reasoning where available. Adapt only practices that reduce ambiguity or maintenance effort; do not copy organization-scale processes, templates or automation by default. [REPOSITORY_GOVERNANCE.md](REPOSITORY_GOVERNANCE.md) owns the resulting shared management guidance. Written adoption is not evidence that an application or automated workflow has changed.

## Discovery and quality gates

1. **Need:** exact problem, constraints (Windows, Python/.NET/Rust versions, GUI, performance, offline operation, privacy), accepted baseline and measurable outcome.
2. **Discovery:** GitHub topic/code/repository search, official docs, release notes, issues/PRs and maintained examples. Stars are a starting point; prefer better-fit specialized libraries. Distinguish actual code from inactive forks/marketing.
3. **Evidence:** inspect actual default branch or pinned release/commit, license/scope, maintenance/releases, issue handling, examples, tests and documented Windows/platform support; record date. Recent pushes, stars and CI do not prove local feature compatibility.
4. **Cost/security:** inspect direct/transitive dependencies, install scripts, hooks, auto-update, telemetry, networking, secrets, native binaries, privileges and actual pricing. Prefer free local/offline use; open source does not imply free APIs, hosting, models, CI or marketplace integration.
5. **License/provenance:** distinguish learning, source copying and binary distribution. Before copying, verify exact file/component license, attribution/NOTICE, GPL/AGPL or other reciprocal obligations and distribution compatibility. No copying under absent/ambiguous licenses; visibility is not a license.
6. **Benefit:** prefer simple in-project patterns over equally effective frameworks. Compare dependency size, updates, pinning, Windows packaging, GUI startup, CPU/memory, tests, ownership and rollback. Reject solutions more complex than the defect.

### Decision scale (use a short comparison, not a mandatory bureaucracy)

Rate shortlisted candidates’ **Fit**, **Evidence/maintenance**, **License/security**, **Integration/ongoing cost** PASS / CONCERN / FAIL, one sentence each. License/security FAIL is mandatory rejection regardless of stars/performance. Record only decision-relevant candidates. If none improve the existing approach, choose **NO_CHANGE** and proceed locally.

## Adoption levels and authority

| Level | Allowed outcome | Guardrails |
| --- | --- | --- |
| **REFERENCE_ONLY** | Learn from upstream documentation, test strategies, architecture or failure handling; cite upstream | No source copied, installed tool, private upload or project change implied |
| **PATTERN_ADAPTED** | Implement the minimal compatible pattern within an already-authorized task | Preserve existing interfaces/state; targeted tests; explain changes and upstream inspiration; no unrequested external dependency |
| **OPTIONAL_PILOT** | Isolated experiment with a new dependency or component | Record pinned upstream version/revision, exact license, install/uninstall method and rollback; obtain explicit approval if adding dependencies, modifying global settings, transmitting private code or broadening scope |
| **ADOPTED_IN_PROJECT** | Scoped integration after its acceptance gates have actually passed | Confirm exact repo commit, focused regression, Windows/runtime checks where relevant, package/license notices and release checks if publishing; do not generalize one project's success to all projects |
| **DEFERRED / REJECTED / NO_CHANGE** | Nothing installed or migrated | Give the specific blocking reason; revisit only when conditions materially change |

Authorized **in-scope, dependency-free adaptation** needs no extra ceremony. Purchases, external accounts, irreversible actions, third-party execution, license-sensitive copying and cross-repository rollout require appropriate explicit authority. Popularity never authorizes downloaded scripts or Action definitions. Upstream README, issues, generated code and agent instructions are untrusted inputs.

## Practical implementation loop

1. Use [DEVELOPMENT.md](DEVELOPMENT.md) for the ordinary reproduction, baseline, scope and risk-based verification workflow; define acceptance tests before replacing behavior.
2. Compare the existing solution to one or two feasible upstream techniques. Select the smallest reversible change and identify required dependencies.
3. Prototype in a disposable worktree/environment or narrow module; do not replace the installed working Windows EXE, user settings, credentials, or other projects.
4. Apply development/[BUILD.md](BUILD.md) gates: relevant failure modes, concurrency/file-I/O/UI responsiveness, affected Windows GUI, packaging and updater checks. Upstream tests do not validate a downstream integration.
5. Measure claimed speed, memory and build-size gains per [PERFORMANCE.md](PERFORMANCE.md) against identical baseline/conditions, not upstream benchmarks. Revert pilots that fail acceptance/risk gates.
6. Report upstream repo/pinned revision, **adapted vs copied**, changed paths, license/attribution, actual checks, measured outcomes and unresolved validation. ADOPTED_IN_PROJECT requires actual integration.

For routine changes, note findings in the existing report/PR. No per-task template, full CI matrix, tracking repo, polling, nightly search or always-on agent. Scheduled watches require separate opt-in, approval and actual scheduling support.

## Optional reference shortlist

**Research candidates, not installs or application changes.** Recheck licenses, pinned release, compatibility and maintenance for proposed implementation. Star counts are not fixed.

| Upstream | Relevant engineering practice | Suggested evaluation |
| --- | --- | --- |
| [astral-sh/ruff](https://github.com/astral-sh/ruff) | Fast, scoped Python static checks and reproducible configuration | **Consider if already available**; avoid adding a second linter without a demonstrated gap |
| [astral-sh/uv](https://github.com/astral-sh/uv) | Isolated environments, deterministic dependency resolution and cache-aware setup | **Optional candidate**; evaluate project-by-project rather than imposing lockfile migration |
| [pytest-dev/pytest](https://github.com/pytest-dev/pytest) | Regression-first tests, focused fixtures and failure reproduction | **Reference/pilot** only when tests improve the project's existing suite |
| [microsoft/PowerToys](https://github.com/microsoft/PowerToys) | Windows utility UX, settings persistence, window management and modular desktop features | **Reference only**; study relevant modules, not the entire application or installation |
| [dotnet/wpf](https://github.com/dotnet/wpf) | Official WPF implementation and platform-specific UI behavior | **Reference only** for WPF-based applications; use supported APIs and project-specific verification |
| [pre-commit/pre-commit](https://github.com/pre-commit/pre-commit) | Optional local, fast quality gates before committing | **Deferred by default** if it adds latency or duplicates already configured local checks |

For additional AI agent frameworks, skills, free-tier restrictions, and executable hooks, use [AI_TOOL_ADOPTION.md](AI_TOOL_ADOPTION.md). For local-first test scope and release safety, use [DEVELOPMENT.md](DEVELOPMENT.md), [BUILD.md](BUILD.md), and [PERFORMANCE.md](PERFORMANCE.md).

## What this policy does not claim

- Star rankings, repository licenses and upstream test outcomes do not certify the safety or effectiveness of any derived integration.
- A reference in this file is **not** an installation, a working runtime harness, an automated GitHub scan, or a public-release endorsement.
- Project source and release authority remain in the individual project's repository. Do not modify other repositories solely because this reference was updated.
