# Quick Start

For Core-governed work, use the verified current [Agent Operations Specification (AOS)](Specification/SPECIFICATION.md), either through authorized Git reads or an exact supplied copy. Ordinary questions follow the lightweight [ChatGPT Guidance](CHATGPT.md) without an unnecessary Core lookup. Configure a short project pointer only if useful; the host may not load it automatically. A [project example](Specification/Examples/AGENTS.md) is optional.

Define the goal, allowed scope, exclusions and acceptance criteria in the request or existing task record. Read the relevant sources and [engineering guidance](Engineering_Standards/README.md), do the authorized work and use the existing project checks. Reuse matching evidence. Do not turn missing optional Core tooling into a blocker. When an actual mandatory capability or check is unavailable, preserve the result and isolate only the dependent action.

Keep resume information in the existing PR, issue, commit or handoff when needed: goal/scope, current candidate, observed effects/checks, remaining work and recovery point. Resume or update an existing record only when the current request matches its task scope and the candidate identity has been verified against the actual source. For unrelated work, use its own existing authorized task record; preserve unresolved work and its evidence. Do not create a separate state file by default. User intervention is reserved for real decisions or a necessary unavailable capability.

## Start in an AI host

For ordinary ChatGPT, use the [copyable instructions and source-access guide](CHATGPT.md). They distinguish a live read, an attached snapshot, and an unavailable source.

1. In your existing chat, project instructions or agent entry point, identify the canonical Core source (for example, the repository URL and `Specification/SPECIFICATION.md` path). Use a host-supported, authorized read mechanism or provide a verified exact copy. A URL alone does not grant access.
2. Give the AI one concrete task with its allowed scope, exclusions and acceptance criteria. The [optional project example](Specification/Examples/AGENTS.md) shows how to link existing project guidance and checks rather than copying the rules.
3. Ask it to report the source/version it actually read and any unavailable source or capability. Confirm that the first task follows your scope and uses your project's checks. For subsequent chats, reuse the short pointer and check that it is loaded; do not assume automatic cross-chat enforcement.

For a first chat or a host that does not load project instructions automatically, adapt this short message:

```text
Use the current Agent Operations Specification (AOS) at <canonical URL or verified copy>.
Read only the relevant engineering standards and project guidance.
My task: <goal>. Allowed scope: <scope>. Exclusions: <limits>.
Acceptance: <existing checks or expected result>.
Report the source used, actual results and remaining limitations.
```

## Review a project change

Keep one current task record in the project or its approved private store. Link the public rules and any required private instructions by reference. Before resuming, compare the recorded project, baseline and outstanding checks with the current source and task. Treat a completed step from an older revision as history. Reuse matching evidence and keep open checks visible.

For reviewed Python projects, the existing audit can check committed paths, run the source audit and then execute selected unit tests. Use the exact base and candidate commit IDs, approved paths and required test selection from the task. Repeat each path and test flag as needed.

```text
python -B Tools/core.py audit --repo PROJECT --base-ref BASE_SHA --ref CANDIDATE_SHA --allow-path module.py --unit-test tests.test_module --expected-tests 3
```

Use a clean candidate checkout and an eligible interpreter. The [test runner](Agent_Harness/unittest_runner.py) uses Python isolated mode, a fresh bytecode cache path and the explicit project root. Use trusted, finite tests only. Module imports and discovery can have side effects before the test bodies run. This command provides no sandbox.

A path outside scope stops the test run. Require a successful exit and the final JSON test receipt for the reviewed base, candidate, paths, selectors and distinct test IDs. The runner checks that the test class and underlying method come from tracked Python files. Generated or external tests whose source cannot be established need the project's own verification route. Each selected test must start, report success and finish. Skips, expected failures, duplicate selections, missing outcomes, source drift and unexpected counts prevent a verified result. The JSON records individual outcomes and distinguishes selection, fixture and test failures. Detailed diagnostics remain on stderr.

### Keep required checks across revisions

Select critical test IDs from the reviewed task or project requirements before running the candidate. A count alone can miss a replaced test. Add `--require-test tests.test_module.Layout.test_restore` for each required ID. Include those tests in the selectors. Missing IDs or a count mismatch stop the run before any test body executes.

For a comparison, save the final JSON object from a previous scoped run outside the checkout. Supply it as `--baseline-receipt FILE` when its candidate commit is the new `--base-ref`. Use a reviewed, complete receipt from the same project and comparable environment, in UTF-8 up to 1 MiB. Receipts without per-test outcomes cannot establish this comparison. Each previous ID becomes required alongside the explicit IDs. Run any added tests by adjusting the selectors and expected count.

The new receipt identifies the previous file by SHA-256 and reports added, regressed, recovered, still failing and unconfirmed tests. Review changes to the assertions as well. A name match cannot establish equivalent behavior. The comparison cannot authenticate historical files or substitute for current execution. Preserve other acceptance checks, including native UI and build verification. The receipt leaves completion at `NOT_RUN`.

## Verify Agent Core changes

Run the verification command locally by default. Hosted CI is optional, not a prerequisite for opening or merging a PR.

```sh
python -B Tools/core.py verify --base-ref BASE_COMMIT
```

Use a clean checkout of the candidate and the reviewed baseline commit. Python checks for lost or heavily reduced source and actual tracked path spelling, validates the committed ChatGPT instruction block and the Specification, and runs the existing Specification and Core tool tests. Verification refuses assume-unchanged and skip-worktree index flags and checks tracked Python and Specification execution inputs against their committed bytes (normal CRLF checkout conversion is allowed). Independent regression suites both run after a suite failure; any mandatory failure still returns a nonzero exit code. For intentional edited moves, follow the [reviewed-move audit procedure](CHATGPT.md#review-python-cleanup) with exact commit IDs; never suppress unresolved findings.

Use the [local-first Actions policy](Engineering_Standards/DEVELOPMENT.md#github-actions-and-availability-local-first) if a needed check cannot run locally. Ask the Owner before dispatching or knowingly triggering optional CI. The [GitHub workflow](.github/workflows/core-verification.yml) is manual-only: after it is available on the default branch, an approved run selects the reviewed ref and supplies full `base_commit` and `candidate_commit` SHAs (the candidate must match the selected ref at dispatch). If needed, supply only already reviewed move pairs as a JSON array of `[old, new]` pairs through `reviewed_moves`; the default is `[]`. The same Core CLI and audit protections apply. Inputs do not authorize a run or independently establish review. Do not wait for a pending run in the current response; return the actual status and confirmed run link, then reconcile it on a later request. Manual dispatch is not a substitute for an existing required server-side PR check. Other repositories retain their own mandatory gates and must check existing automatic triggers before writes.

## Checkout path transition

Git tree paths are case-sensitive, even when the existing Windows filesystem treats case variants as the same path. Before updating, preserve existing local changes, untracked/ignored data and the current checkout; never use a forced checkout, reset, global `core.ignorecase` change or blanket cleanup to force a rename. Use the reviewed full target commit ID and the repository's normal authorized update route. After a clean update, run this read-only check from the candidate checkout:

```sh
python -B Tools/core.py paths --ref CANDIDATE_COMMIT_SHA
```

The checker requires the selected commit at HEAD and reads actual directory entry names for every tracked path, detecting missing paths, spelling differences, case aliases, symlinks and reparse points. It does not alter files, change Git settings or assert that file contents, ignored files or the full verification suite are correct. The full `verify` command also performs this check after its source audit.

If a case-only transition fails, preserve the existing checkout rather than repeatedly pulling or forcibly renaming directories. Where the exact reviewed commit already exists locally and the destination is an authorized new, unused sibling workspace, a fresh linked worktree is the safe alternative: `git worktree add --detach NEW_UNUSED_PATH CANDIDATE_COMMIT_SHA`. Run the path check inside that worktree and check Git status before using it. Keep the original checkout and local data untouched; do not automatically delete, replace or relocate the original workspace. Verify Windows behavior on an actual Windows host before reporting Windows transition acceptance. Linux fixture checks are not Windows acceptance.

## Optional private user context

For simple use, keep preferences and boundaries in the request or existing personal instructions. If the same context is needed across projects, create a private local folder or, if you want authorized remote access, your own private repository named `User_Context` (the name and layout are optional). Do not clone or publish another person's context. Start with only the information you need.

### Minimal example

The following fictional templates are deliberately empty of personal data and grants. Replace placeholders privately; omit irrelevant fields. Keep facts and preferences separate from operating instructions.

**User_Context/AGENTS.md** — user-specific instructions and authority boundaries:

```markdown
# User instructions
- Core source: <canonical URL or verified exact copy>
- User profile: PROFILE.md
- Response and work preferences: <your preferences>
- Allowed routine actions: <explicit scope; none implied>
- Ask before: <decisions or effects you reserve>
- Exclusions: <data, hosts or actions outside scope>
```

**User_Context/PROFILE.md** — relevant facts, environment and preferences:

```markdown
# User profile
- Preferred language: <your choice>
- Relevant working environment: <verified facts, if needed>
- Workflow preferences: <your preferences>
- Last reviewed: <date>
```

Use these as examples, not mandatory files. Do not put passwords, tokens, sensitive logs or unnecessary personal information in the context, even in a private repository. Keep secrets in an appropriate secret store. Instructions and repository access do not themselves confer permission to execute actions.

### Connect and maintain it

- In the AI host's supported personal instructions, project instructions or private agent entry point, add a short pointer to your own private source, alongside the Core pointer. For example: "For my tasks, read the relevant authorized User_Context/AGENTS.md and PROFILE.md at <private source or verified local copy>. Use the current Core rules and applicable project guidance. If access is unavailable, report that limitation; do not invent preferences or grants." Keep private pointers and contents out of public project files. Authorize only the necessary access through the host; never paste credentials into a prompt.
- Check that the host can actually retrieve the intended files in a fresh conversation. If it cannot, supply only the relevant, permitted excerpts or a verified copy. Missing optional context need not block independent work, but missing authority blocks the affected action. Different hosts may have different access.
- Update the private source when your confirmed preferences, facts or grants change. Review the exact change and verify persistence before relying on it. Keep existing project requirements in their owning project; do not duplicate Core rules or treat memory, stale copies or generated summaries as a second authority. Refresh relevant context at task start or when it changes. No automatic creation, synchronization, memory update or permission grant is implied.

For Core rule maintenance only, see the [optional validator](Specification/README.md#maintainer-checks). Previous Harness users should keep their [exact historical revision](Legacy_Harness/README.md) for in-flight work. No installation or migration is implied.
