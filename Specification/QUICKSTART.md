# Quick start

AOS defines how a human-directed agent should manage scope, evidence, execution and verification. It is not an executable product, a security sandbox or a guarantee that an AI host will follow every rule.

## 1. Choose a trusted source

Read [SPECIFICATION.md](SPECIFICATION.md) and its version. Choose a reviewed revision and configure its repository/location as the canonical source for your deployment. Record an exact commit or trusted release for reproducibility; check the designated default branch when evaluating current policy changes. If no Git access is available, provide a verified local copy and identify the limitation.

## 2. Connect your project

Copy [examples/AGENTS.md](examples/AGENTS.md) to the project's agent-instruction file, if supported by your host. Replace the placeholders with your approved source and project-specific settings. For a chat-only host, provide the same entry point and accessible specification directly in the conversation or supported project context. Do not assume an instruction file or link is loaded automatically.

Apply CTX-020 and CTX-080 at task start and when a material information gap appears. Use available, authorized read tools to identify and retrieve only the relevant guidance, project entry points and task files; the Owner need not list each file. Reuse current verified material and disclose inaccessible or unverified sources. This is an agent instruction, not automatic host retrieval or hook enforcement.

Keep one canonical AOS specification; avoid duplicating rules into many project files. Project source, build commands, release criteria and technology choices remain project-specific. Optional private user preferences are separate and must not be required for basic use.

## 3. Define the task

State the desired outcome, allowed targets, forbidden actions and acceptance criteria. Specify whether modifications, Git integration or external actions are authorized. The agent must respect host permissions and higher-priority instructions; configuration alone cannot grant tool access.

Example request:

> Correct the settings dialog's resize regression. Modify only the affected UI and tests. Preserve existing settings. Run the relevant local tests, report what was actually verified, and do not publish a release.

## 4. Review the result

Expect a scoped outcome, changed paths, evidence of checks, and clear disclosure of anything unverified. The agent must not equate a commit, tool response or successful static check with verified runtime behavior.

## 5. Validate the specification (maintainers)

From the AOS checkout, with a compatible installed Python 3.10+ (standard library only) and Git available for baseline checks:

```sh
python tools/validate_protocol.py
python -m unittest discover -s tests -v
```

For proposed edits in a working tree, compare against the verified baseline (for example, `HEAD` before committing):

```sh
python tools/validate_protocol.py --base-ref HEAD
```

For a committed-change audit or integration, run `python tools/validate_protocol.py --integration --base-ref <verified-prior-commit-SHA>`. Choose the baseline for the full change range; the last parent alone may miss earlier changes. Only an actual initial root may use `--integration` without a baseline. The first command above is structure-only; it is not integration evidence. See [README.md](README.md#checks) for verification commands. CI is optional for local adoption; these checks validate specification integrity, not agent compliance.

## Optional configuration

Select local tools or model backends only when suitable, accessible and authorized. AOS does not require a specific operating system, assistant provider, paid subscription, multi-agent feature, external context service or shared engineering repository.
