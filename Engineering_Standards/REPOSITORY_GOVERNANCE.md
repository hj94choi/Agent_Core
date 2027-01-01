# Repository Governance and Git State Management

**Status:** branch naming and branch lifecycle review are adopted for new work; remaining governance procedures retain their stated status. Branch deletion requires the explicit Owner authorization or narrow standing delegation described below; this document alone does not authorize historical renaming, repository setting changes, or publication.

## Repository inventory

The authoritative inventory is fetched from the GitHub API at inspection time. Record owner, name, visibility, archival status, default branch, base SHA, latest commit date, open PRs, branch count, last CI status and verification scope. Do not treat an old inventory snapshot as current.

Separate:
- Governance/policy repositories and their canonical versions.
- Shared engineering standards and common components.
- User context and other private material.
- Application source, workflows and releases.
- Training, experiments and candidates for archival.

Do not move an application into a shared repository merely to reduce repository count.

## Repository and output names

Before creating a repository or the first build, resolve the display name, repository name, package or import identifier, installed filename and distributed filenames together. Reuse the existing project manifest or build configuration. If there is no project yet, record the mapping once in its initial README. Omit inapplicable fields.

- Preserve established names, casing, proper names and ecosystem requirements. Keep the human-facing title independent of machine identifiers. A package registry, store or host may require a different identifier.
- For a new project without a stronger convention, use a short descriptive English name in Pascal_Snake_Case, with ASCII letters and digits and a single underscore between words. Preserve recognized initialisms. Use the same base for the repository, checkout directory and project-owned launchers. Keep versions, dates, branch names, build status and temporary suffixes out of that base.
- Check the intended owner and destination for collisions before creation. Compare case-insensitively on GitHub and Windows, check any registry-specific normalization, and reject reserved device names and ambiguous paths. Reuse the confirmed project if it is the same one. For a different project choose a meaningful qualifier and recheck. Failure to inspect a destination leaves availability unverified.
- For example, display **Example App**, repository and directory `Example_App`, Python import `example_app`, launcher `Build_Example_App.cmd` and installed executable `Example_App.exe`. See [distribution names](BUILD.md#distribution-and-deliverable-names) for export filenames.

A change to an existing name is a migration. Inventory downstream references, published links, update and rollback paths, signing and package identity, stored data and automation first. Preserve compatibility or verify a transition with the affected consumers. This convention grants no rename, deletion or publication authority.

### Public application names and downloads

Before choosing a new public application name, describe the job it does in one sentence. Check that a reader can infer that job from the proposed title without seeing an internal project or character name. Record any established brand, requested name or language exception with its reason. Put the function in the repository description and opening paragraph in every case.

Before publishing a downloadable app, review the actual repository home page, release notes and first install steps as a new visitor. Use English first for a general international audience unless the project explicitly targets another language. Keep translations easy to reach. A localized application can have a different default interface language. Check the release title, platform, version, download links, extracted filenames and integrity instructions together.

For GitHub ZIP releases with a SHA-256 sidecar, run the [public release check](../Reference/Release_and_Design.md#verify-a-public-application-release) with the candidate files and again with the published text and fresh downloads. Include these checks in the project's release procedure. For other formats verify equivalent inputs through their native distribution channel. Record the reviewed purpose, exceptions and actual result. A successful build or upload alone leaves this review open.

## Branch naming (adopted for new branches)

Use a small set of descriptive branch names across repositories. The name should tell a reader **what the work changes** without requiring a date, ticket lookup, or knowledge of an internal abbreviation.

| Branch | Use it for | Example |
| --- | --- | --- |
| `main` | The default, integration-ready branch | `main` |
| `feature/<description>` | New or improved user-facing capabilities, including UI/UX improvements | `feature/auto-reset` |
| `fix/<description>` | Correcting faulty or unintended behavior | `fix/window-size` |
| `maintenance/<description>` | Internal housekeeping: docs, refactoring, performance, tests, CI, and configuration | `maintenance/ci-optimization` |
| `release/v<MAJOR>.<MINOR>.<PATCH>` | Preparing one identifiable version for release | `release/v1.4.0` |

**Choose the branch type:** releasing a version → `release`; fixing broken behavior → `fix`; adding or improving user-facing behavior → `feature`; all other internal work → `maintenance`. Use the nature of the work, not the file extension or the person doing it. For mixed changes, choose the primary objective; split unrelated work into separate branches.

**Formatting rules**

- Except for `main`, use exactly one slash, with the type on the left and a meaningful description or version on the right.
- Use lowercase English letters (`a-z`), digits (`0-9`), and single hyphens between description words. Do not use spaces, underscores, dates, nested slashes, or opaque abbreviations.
- Use short, specific action-and-target descriptions, such as `fix/self-update-error`, not `fix/changes` or `feature/new-feature`.
- Do not append a date, task ID, or application version to `feature/`, `fix/`, or `maintenance/` names solely for tracking. Git commits and PRs provide traceability.
- `release/` **must** use `vMAJOR.MINOR.PATCH` without leading zeros, e.g. `release/v1.4.0`. When the project actually uses a prerelease, a matching suffix such as `release/v1.4.0-rc.1` is permitted. Do not use an unversioned `release/` branch or a free-form release description. Keep build metadata in the project's release records, not the branch name.
- Match the release branch's version to the intended canonical project/specification version. Create the corresponding `vMAJOR.MINOR.PATCH` tag only after release verification; a branch or tag name alone does not establish that a release was published.

**Existing branches and lifecycle**

- Apply this convention to **new branches**. Existing names are historical records, not automatic rename or deletion targets. Do not rename `main`, alter active PRs, or force-push history for cosmetic consistency.
- Work from the project's verified base, keep each branch scoped to one purpose, and use a PR or other project-approved review route when appropriate.
- After each verified merge, check the actual remote task branch and its local counterparts separately. Automatic deletion settings do not prove removal. Apply the [cleanup checks](#branch-and-pull-request-hygiene) before closing the task. Once required checks pass, remove eligible temporary branches within Owner-approved scope. Preserve active, unknown, release and unmerged branches. Record the reason and next action for each retained task branch.
- Written naming rules are not GitHub server-side enforcement. Apply branch rulesets or automated name checks only after a separately authorized compatibility and permission review.

## Branch and pull-request hygiene

1. Enumerate current branches and PRs, including merged PRs. Preserve the default branch, protected branches, update channels, recovery refs, release/import history and every open PR head/base. Compare remaining tips against current main.
2. Classify ACTIVE, MERGED, RETAINED, ABANDONED_CANDIDATE or UNKNOWN. MERGED requires tip ancestry in main, or an exact merged-PR head SHA whose integration commit is reachable from main (including squash/rebase integration). A closed PR, old name or similar diff alone is insufficient. Preserve unique or uncertain work.
3. For stale PRs, inspect diff, comments, base and mergeability before closing, superseding or recovering changes. Reuse an existing compatible migration branch rather than creating a duplicate.
4. Delete only within explicit cleanup scope or an Owner-approved standing delegation. Standing delegation is limited to temporary remote task branches created for newly authorized work in the adopted repository, with verified integration, completed required checks, and an exact recoverable tip. It excludes existing historical inventory, default/protected refs, release/import history, open PR heads/bases, shared or uncertain work, local branches and repository-setting changes. Recheck protection/rulesets, open PRs and tip SHA immediately before deletion; use a ref lease to reject concurrent changes. If safe deletion capability or any prerequisite is unavailable, retain the branch. Never rewrite main, bulk-delete by name/age or remove local work.
5. Record the repository, branch, exact tip, current main SHA, integration evidence (ancestry or exact merged-PR head plus reachable integration commit), authorization reference, required-check evidence, protection/open-PR check and recovery reference for each deletion candidate. Verify remote absence after deletion and record `DELETED_VERIFIED`; otherwise record `RETAINED` with the observed reason and next action, or `UNVERIFIED` if disposition cannot be established. The task finalization record must distinguish branch disposition from integration and runtime/release acceptance; missing disposition blocks a fully finalized claim. An authorized retained branch is not a deletion success. Use the existing PR or validation record, not a duplicate tracking file.
6. Local branch removal requires explicit local scope. Check the exact tip, integration, recovery point and all linked worktrees. Preserve checked-out branches, unique work and uncertain tips. Verify local removal in the relevant checkout separately from remote deletion or pruning remote-tracking refs.
7. Keep personal/private repository links and current state snapshots out of future public standards unless sanitized.

## Work intake and follow-up

Use existing GitHub issues for work that needs to survive a conversation or development session: reproducible defects, deferred features, unresolved compatibility questions and consequential design proposals. Do not create an issue for every small fix if an existing PR or commit provides sufficient traceability.

- Search existing issues and active PRs before adding a new record. Keep one primary record per problem; reference related work instead of duplicating it across repositories.
- At the start of a substantive change or defect investigation, check the target repository's relevant open issues and active PRs, then reuse matching evidence. During finalization, reconcile the affected issue against observed results. Do not scan every repository on each request. Issue writes require the applicable Owner authorization; a read-only review does not authorize them.
- Capture the affected source version or SHA (and environment when relevant), expected and observed behavior, minimal reproduction or acceptance criteria, impact and any remaining uncertainty. Redact logs and private details.
- Prioritize data-loss, security and broken working behavior ahead of new features, cosmetic work and speculative cleanup. Record the next action or blocker for deferred work; use existing labels or a short note rather than introducing mandatory boards, labels or status automation.
- At intake and after integration, reassess related issues against the current project goal, observed impact and unmet acceptance criteria. Within existing authority, act without another prompt. Close verified fixes, link duplicates to the primary issue after preserving unique requirements, and defer lower-value work with a reason and a trigger for review. Split only independently actionable outcomes. Keep missing evidence visible. For shared guidance, identify the recurring failure and how to detect it across projects.
- Link the implementing PR to the issue. Close a resolved issue only when the relevant change is integrated and the issue's acceptance criteria are evidenced; keep unresolved runtime or release acceptance visible. Document the reason when declining or deferring a proposal.
- Distinguish a confirmed defect, an Owner-reported symptom awaiting reproduction, a deferred requirement, and an outstanding acceptance check. Record the original scope, current state, next action and source-linked evidence; update existing records as candidates change. A pending test or proposal is not a confirmed defect. Use a short priority in the title or existing labels when useful; do not require additional label sets or separate tracking repositories.
- Use a non-closing PR/commit reference while mandatory acceptance remains outstanding. Avoid automatic close keywords for issues requiring later real-host, installed-artifact or deployment checks. Recheck the current integration identity, evidence scope, required conditions and issue state before closing. Record the closure scope and residual uncertainty; reopen if the original defect recurs. Retrospective records are useful for confirmed recurring or consequential defects, not every historical commit.
- For a cross-project incident, keep the application defect and the independently actionable shared-control defect in their respective repositories; cross-link the issues and reuse the evidence rather than copying private logs. Update an existing planning issue when implementation has been integrated but actual acceptance remains open. Do not disclose excluded project identifiers, credentials, internal work data or personal context.
- For public projects, keep contribution instructions short and accessible when external contributions are desired. Explain the accepted scope, reproduction information, review route and applicable license or security-reporting channel. Do not enable public access, issue templates or new repository settings automatically.

Reference for practice, not copied text: [freeCodeCamp contribution guide](https://github.com/freeCodeCamp/contribute/blob/main/README.md) and [GitHub contribution workflow](https://docs.github.com/en/get-started/exploring-projects-on-github/contributing-to-open-source).

## Issue and PR titles

For new issues and pull requests, use a concise English title in the form `[Type] Specific subject`. Use one primary type; select the dominant purpose rather than stacking prefixes.

| Type | Use |
| --- | --- |
| `[Bug]` (Issue), `[Fix]` (PR) | Report an observed defect or describe its correction |
| `[Feature]` | New functionality |
| `[Improvement]` | Improve existing functionality or usability |
| `[Performance]` | Improve speed or resource use |
| `[Refactor]` | Internal structural improvement |
| `[Maintenance]` | Upkeep, documentation or environment cleanup |
| `[Security]` | Security or data protection |
| `[Release]` | Version release, e.g. `[Release] v1.2.0` |

An issue identifies the problem or desired outcome, e.g. `[Bug] Window border rendering error`. A PR describes the actual change, e.g. `[Fix] Correct window border rendering`. Distinguish reported symptoms from confirmed defects in the issue body. Keep progress, verification, model names, dates, internal identifiers and redundant repository names out of titles; include version numbers only when relevant to a release. Use an existing label or a brief priority marker only when useful. Retain details in the body and existing metadata. Apply this convention to new records; do not rename historical records in bulk or add mandatory labels, automation or enforcement for title formatting alone.

## Design decision records

For consequential decisions (framework or UI-stack replacement, data-format changes, shared interfaces, dependencies, persistence or costly architectural changes), retain a compact decision in the existing PR or relevant project document:

- Problem and affected scope; constraints and important assumptions.
- Existing approach and feasible alternatives, including keeping the current implementation.
- Selected approach, rejected alternatives and the trade-offs that justify the choice (compatibility, maintenance, performance, resource cost, security and rollback as applicable).
- Acceptance criteria, evidence, unresolved risks and the condition that would justify revisiting the decision.

Keep durable constraints or architectural decisions in the owning project document and link the original PR; retain historical reasoning in Git rather than maintaining parallel current specifications. An ordinary local bug fix does not require a separate ADR file or a formal design review. Do not adopt distributed-system infrastructure merely because a design reference discusses it.

Reference for practice: [System Design Primer](https://github.com/donnemartin/system-design-primer#how-to-approach-a-system-design-interview-question).

## Quality and CI classification

This is the canonical vocabulary for local checks and CI; existing legacy integrations retain the same meanings. Use the same meanings in all engineering documents.

- PASS: the named check actually ran and succeeded.
- FAIL: executed checks identified a defect.
- INFRA_ERROR: confirmed runner allocation, quota, authentication or external platform failure prevented a meaningful test run.
- CONFIG_ERROR: verified workflow syntax, trigger, configuration or required-permission error prevented execution.
- NOT_RUN: a check was deliberately skipped or not requested.
- UNVERIFIED: evidence does not establish a valid result or the reason an attempted run did not start; a zero-step failure by itself is **not** proof of quota exhaustion, test failure, or a runner outage.
- BLOCKED: a mandatory gate prevents further authorized integration or release.

If a mandatory check cannot run, keep the gate BLOCKED until equivalent authorized evidence is available; record the GitHub run link and exact error if obtainable. A local check is not a remote CI pass.

Local syntax/static tests, unit/regression tests, build, installer behavior, Windows GUI execution, and end-to-end function acceptance are independent evidence. Never report a local check as remote CI success or a Git SHA as runtime validation. Apply the [local-first Actions approval and return policy](DEVELOPMENT.md#github-actions-and-availability-local-first): optional hosted CI is not a prerequisite for ordinary Git work. Missing mandatory evidence blocks the dependent effect only; do not assume a run started or wait indefinitely for one.

## Change and release control

Use a minimal diff on a suitable branch for higher-risk changes, preflight where feasible, inspect the exact diff, then merge into the designated canonical branch.

Before merging, compare the proposed merged tree with the reviewed base. Check the intended change and a working behavior that must survive, including fixes added since the branch diverged. Investigate removed tests or weaker expectations. Block integration on a regression or missing required evidence. If either tip moves, rebuild the comparison and repeat affected checks. Verify the resulting tree against the tested one before [branch cleanup](#branch-and-pull-request-hygiene). On mismatch, preserve recovery refs and resolve the difference first.

For routine integration under verified standing Owner delegation, pin the PR head and reviewed base, confirm scope, repository requirements, all mandatory evidence for that candidate and intended outcome, and any explicit project/PR acceptance. Immediately before merge recheck head, base, approval and relevant protections; use the supported expected-head guard. If the base cannot be safely bound or changes, stop and revalidate the integrated candidate. After a write verify the actual remote integration and resulting tree; ambiguous outcomes require reconciliation before retry. Record the authority/evidence reference and branch disposition or blocker in the existing PR or task record. This contract alone does not authorize or implement auto-merge; do not enable persistent auto-merge settings or bypass mandatory checks. Commit+ref update confirms Git integration only. For deployable binaries, maintain the previous known working artifact and the tested deployment identity.

A branch's protected=false status is a warning but does not fully establish whether other repository rulesets apply. Inspect actual current controls and product-plan limitations before claiming server-side enforcement.

### Verify update channels

For an application with a self-updater, distinguish source integration, local installation and availability through the updater.

1. Identify the channels the client actually reads and how it selects a version. Compare the intended [version and build](VERSIONING.md#verification-gates) with the published candidates. If a requested update is missing from the intended channel, report the gap. Check publication authority separately from permission to merge or install locally.
2. Publish only to the approved channel and audience after the required checks. Recheck the destination and reviewed candidate immediately before the write. Use the project's guarded release path, preserve rollback and leave other channels unchanged.
3. Read back the live channel and run the client's selection logic from a supported prior version against that advertisement. For automatic selection, include all eligible channels. Check the selected version and commit or artifact identity. A stale channel, an incompatible history or an unexpected selection leaves delivery through that route unresolved. Record the observed result separately from any installation or runtime test.

## Project language

Use English by default for new and revised project material, including work in private repositories that may be shared later. This covers documentation, comments, code identifiers, validation reports, commit subjects, issues and pull requests. Follow explicit project or owner language requirements. Keep established localized controls, exact quotations, test inputs and language-specific examples intact. Describe them in English when needed. Conversation language is a separate choice.

Review the changed lines and the affected entry points before handoff or integration. Correct unintended language drift and explain deliberate exceptions. Do not rewrite history or change product names, identifiers or translations merely to conform.

Run `python -B Tools/core.py verify --repo <checkout>` to check tracked working files and changed index entries. `REPOSITORY_LANGUAGE` reports the first line with unquoted Hangul or Kana in each root `README.md`, `AGENTS.md`, `CHATGPT.md`, `QUICKSTART.md`, `CONTRIBUTING.md`, `SECURITY.md`, `PUBLICATION.md`, `EVALUATION.md` or `CHANGELOG.md`. Core verification also checks committed copies, including the active `text` prompt in `CHATGPT.md`. A `REVIEW` finding calls for checking the intended language and any explicit exception. A clean result cannot establish that the prose is English.

Keep exact labels and localized examples in inline code, quotation marks, block quotes or example code fences. Translated filenames such as `README.ko.md` and nested test data are outside this check.

## Documentation lifecycle

Keep current guidance distinct from historical evidence. Reuse existing files and their established locations; the following roles do not require a fixed layout or additional files.

| Document | Responsibility |
| --- | --- |
| README | Current functionality, usage, source identity and concise verification/release status; overview of material component relationships when present |
| ARCHITECTURE (or equivalent, when useful) | Current logical components, actual entry points, boundaries, information flows and verification/recovery responsibilities |
| CHANGELOG | Versioned changes and historical context, not a second current-version authority |
| DEVELOPMENT (or equivalent) | Development, build and verification procedures; link to the current evidence record |
| AGENTS (or equivalent) | Short agent entry point and canonical policy references |
| PR/commit or existing validation record | Detailed evidence, candidate SHA, scope, environment, outcomes and remaining gates |

At change planning, identify whether component boundaries, responsibility, dependency direction, entry points, data or control flows, authority, state/ownership, evidence/recovery, deployment layout or public capability claims change. Review the affected live documentation against the verified baseline and proposed design. Internal fixes, refactors and test-only changes that do not alter these contracts do not require a diagram edit.

For a material architectural change, reconcile the affected current documentation with the actual candidate before integration. Do not require a new record, diagram, runtime replay or inspection tool when existing evidence is sufficient. Preserve any mandatory project or publication acceptance.

At integration and task finalization, reconcile affected current-state statements with the actual merged source and available evidence. Record the tested candidate, integration identity and any relevant source differences; distinguish Owner-supplied logs from directly executed checks. Keep source/build/GUI/installation/release and CI status separate. Mark superseded plans as historical rather than leaving contradictory active instructions. Preserve useful history and project exceptions. Remove or consolidate redundant documents only after checking their references, unique content and authorization.

For material changes to a public distribution, use its existing reader-facing CHANGELOG (where maintained) to explain the verified integration date and public Git identifier, affected area and category, purpose, before/after behavior, demonstrated effect, compatibility and verification scope. Keep rule-version history and detailed validation records in their owning documents. Review the candidate entry against the exact diff and applicable evidence, including direct and indirect identification risks, before publication; do not copy restricted context, internal references or unsupported claims. Reconcile the actual public main identity and date at integration/finalization; unknown historical dates must be identified as unknown rather than inferred from commit dates. A draft is not a completed change. Use the existing PR, commit or task record; no separate registry or automated enforcement is implied. For nonmaterial edits, avoid redundant entries.

For documentation-only changes, verify the exact diff and affected local links/paths. Reuse applicable verification evidence; do not repeat runtime tests, trigger CI manually, bump application versions, or add documentation solely to satisfy a template. Do not claim that written policy enforces itself.

### Document usability and curation

- Start live guidance with its purpose, scope and current applicability. Put the common operation or entry point first; place optional procedures and background after it.
- Group long documents by user task or technical responsibility. Add a small contents index only when navigation is materially improved; use descriptive headings and meaningful link labels.
- For each resource or recommendation, state why it belongs and what it is useful for. Keep only decision-relevant material; link to the owning document rather than maintaining a second copy.
- On an affected document update, check the revised references, obsolete instructions, duplicate entries and consistent terminology. Distinguish current behavior, optional proposals and historical evidence. Preserve historical records; do not turn this into a repository-wide reformatting requirement.
- When motion or a change of state explains the product, put a short example near the opening description and keep the first action easy to find. Show the real interface with synthetic data. Identify the build if it differs from the published release.
- Use descriptive alt text and explain the outcome in nearby text so readers can follow it without animation. Check the first frame, playback and localized captions at the displayed size. Keep other visuals optional and avoid decorative badges and unverified claims.
- When reviewing similar projects, check how quickly a new reader can find the purpose, an example and the first step. Adapt useful patterns to the audience. Popularity alone does not establish readability or permission to reuse artwork.

Reference for practice: [Awesome curation guidance](https://github.com/sindresorhus/awesome/blob/main/awesome.md) and [Build Your Own X topic index](https://github.com/codecrafters-io/build-your-own-x).

## Naming, relocation and publication

Prefer stable, clear English terms for generic standards. Update references and validations as part of any canonical file rename. Physical repository renaming and public/private visibility changes are independent administrator operations; do not claim them complete when only documents have changed.

Before making a private repository public, audit all reachable Git objects, PR/issue content, attachments and workflows for secrets and personal information. Prefer creating a sanitized new public repository if the original history is not safe to expose.

## Low-cost periodic review

When specifically requested, capture the current Git state, list actionable exceptions and compare with the last verified snapshot. Avoid polling or scheduled CI by default. Recurring monitoring requires an actually configured automation, not a promise from a chat response.
