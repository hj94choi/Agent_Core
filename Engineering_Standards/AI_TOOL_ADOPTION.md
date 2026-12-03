# Free-first AI Tool and Workflow Adoption

**Status:** shared evaluation guide; **not** a tool installation, automatic agent policy, or project-wide migration.

[UPSTREAM_REUSE.md](UPSTREAM_REUSE.md) covers general engineering, GUI, testing and dependencies. This guide covers AI skills, agents, model billing and optional AI tooling.

For GitHub AI tooling in Windows development, authority stays in [Agent Operations Specification](../Specification/SPECIFICATION.md); code, dependencies and executable tests stay in application repositories.

## Decision rules

1. **Free-first:** adopt optional tools only for free local/open-source workflows requiring no paid subscription, metered API, SaaS, hosted storage or marketplace feature. A free license does not make inference, integration, hosting, CI or third-party packages free.
2. **Inspect before adoption:** apply [UPSTREAM_REUSE.md](UPSTREAM_REUSE.md) evidence/license/dependency/security/compatibility gates. Recheck inference backend, accounts, agent hooks, data processing and actual model/service prices at installation; free tiers may change.
3. **Approval:** reading docs/adapting ideas does not authorize upstream install scripts/plugins, global agent settings, account connections, private-code export or charges. Require explicit decisions for paid, uncertain, telemetry-dependent or hosted components.
4. **Small changes:** prefer built-in Git/Python/PowerShell and already available suitable tools such as Ruff, uv, pytest, Serena or GitHub tools over new runtimes/agents. Select relevant skills/processes, not whole frameworks per bug.
5. **Isolation:** trial optional dependencies in disposable environments; development assistance must not become a shipped Windows app startup/runtime dependency. Pin versions, record rollback; exclude secrets, local paths and private prompts from Git.
6. **Low verification cost:** use [DEVELOPMENT.md](DEVELOPMENT.md) risk-based checks and [BUILD.md](BUILD.md) release gates. No extra Actions merely to prove documentation adoption.

## Optional upstream references

**Examples for evaluation, not installation or adoption decisions.** Verify exact upstream component license, dependencies and suitability in your environment before installation.

| Upstream | Historical repository license reference (recheck) | Useful idea | Suggested evaluation |
| --- | --- | --- | --- |
| [obra/superpowers](https://github.com/obra/superpowers) | MIT | Reproduce failures, plan targeted implementation, use meaningful red/green tests and review evidence | **Consider the lightweight method only**; no required plugin or agent subscription |
| [github/spec-kit](https://github.com/github/spec-kit) | MIT | Separate expected behavior, acceptance criteria, implementation tasks, and verification on complex changes | **Consider a small specification checklist** when complexity justifies it; CLI is optional |
| [affaan-m/ECC](https://github.com/affaan-m/ECC) | MIT | Keep agent skills, context, security review, and reusable operations modular | **Reference only**; no bulk skill imports, marketplace app or cloud integrations |
| [microsoft/markitdown](https://github.com/microsoft/markitdown) | MIT | Convert supported local Office/PDF files to Markdown for AI-assisted analysis | **Optional local-only pilot** when the project has real document-conversion work; exclude hosted/API-dependent options |
| [anthropics/skills](https://github.com/anthropics/skills) | Component-specific terms can vary | Examples of task-specific skill packaging | **Review each skill's license and requirements separately**; do not bulk-copy or assume uniform free usage |

Stars alone never justify adoption. Defer candidates without confirmed upstream, license, free-only workflow, Windows support or billing path.

## Lightweight workflow to reuse without installation

### Ordinary bug fixes and feature changes

Use [DEVELOPMENT.md](DEVELOPMENT.md) for reproduction, targeted edits, verification and reporting; [UPSTREAM_REUSE.md](UPSTREAM_REUSE.md#practical-implementation-loop) for adaptation. For complex AI work define objective, exclusions, acceptance criteria, files and rollback; split only independent tasks per [AGENT_HARNESS.md](AGENT_HARNESS.md). No mandatory ceremony, delegation, full suite or new Markdown for minor fixes.

### Skill, hook or agent extension review

- Prefer a short project entrypoint pointing at authoritative documents; apply the [shared context contract](AGENT_HARNESS.md#proactive-context-discovery-and-hooks) for selective loading.
- Inspect executable scripts, installation hooks, permissions, prompt-injection surfaces, data export, auto-update and background execution **before** enabling them.
- Avoid copying third-party rule sets wholesale into the canonical Agent Operations Specification; extract only nonduplicate principles compatible with existing Owner authority.
- For an optional tool, define a single-project trial with an exit condition: measurable time savings or reduced escaped regressions, with no new paid dependencies or startup performance regression.

## Approval and recording

Record proposed install: upstream URL/pinned revision, license/scope, zero-cost feasibility, external/network needs, target project, install/uninstall commands and targeted verification. Use **REVIEW_ONLY**, **OPTIONAL_FREE_PILOT**, **ADOPTED_IN_PROJECT**, **DEFERRED_COST** or **REJECTED**.

**ADOPTED_IN_PROJECT** requires separate approval and actual integration. This guide modifies no app, installs no packages and authorizes no paid services.

## Source references

- Superpowers: https://github.com/obra/superpowers
- Spec Kit and its MIT LICENSE: https://github.com/github/spec-kit
- ECC README/license: https://github.com/affaan-m/ECC
- MarkItDown README/license: https://github.com/microsoft/markitdown
- Anthropic Skills: https://github.com/anthropics/skills
