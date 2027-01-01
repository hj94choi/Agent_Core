# Directory Standard

## Workspace and project ownership

Resolve workspace paths from the user's selected workspace, script location or appropriate OS data directory. Do not hardcode account names, drives or installation paths. Preserve existing data paths and explicit local overrides.

```text
Workspace/
├── Example_App/
├── Example_Worker/
└── Shared_Library/       # optional, separately versioned source
```

Each project owns its source, build, tests and assets. A shared library is optional and justified by demonstrated duplication and compatibility. Pin build dependencies; use editable local references only for development. Do not require cloning another application's runtime or private repository. Shared guidance can be accessed from an approved source without a mandatory local clone.

## Temporary work and cleanup

- Reuse the existing authorized project checkout, build staging area or managed verification workspace. If temporary work is necessary, select one task-owned temporary area within an authorized workspace on the actual host; resolve its absolute location and ownership before creating files. Keep helper scripts, downloads, archives, extracted copies and scratch output there. Do not use Desktop, Downloads or AppData (including Local) as incidental scratch destinations, create scattered helper files, or move existing user data. Honor explicit delivery locations, project staging contracts, normal application data, package/compiler caches and host-managed files. Prefer supported task-local path or process settings over global OS changes; if a tool cannot control its output path, identify and report that limitation rather than claim containment.
- Follow the [Specification](../Specification/SPECIFICATION.md#aut-050--investigate-failures-before-retrying) for recovery and cleanup. On success, failure or interruption, reconcile observed effects and identify which task-created temporary paths can be removed and which must be retained for recovery or evidence. On resume, reconcile unfinished cleanup before creating duplicate artifacts. Remove only confirmed task-owned, unneeded paths within the verified boundary; check the resolved target and avoid following links or reparse points outside it. Never clear whole shared folders, caches, existing user files, working builds or uncertain artifacts. Verify actual absence after deletion; a successful command alone is insufficient. Retain and report remaining paths and reasons (including locked files, inaccessible hosts or unresolved effects) in the existing task record when needed for safe resumption. If cleanup cannot be executed or observed, report it separately as unverified or blocked.
- No new persistent workspace registry, cleanup service, mandatory folder layout or automatic global cleanup is required. Do not treat this guidance as authority to inspect or delete unrelated files, change host protections, or waive existing project, data and host restrictions.

## Development layout

Resolve [repository and output names](REPOSITORY_GOVERNANCE.md#repository-and-output-names) before creating this layout. See [distribution and deliverable names](BUILD.md#distribution-and-deliverable-names) for packaged files.

```text
Example_App/
├── Build_Example_App.cmd    # optional user-facing build entry point
├── Example_App.exe          # generated artifact, not source
├── _project/
│   ├── src/
│   ├── assets/icons/
│   ├── build/
│   ├── tests/
│   └── project.toml         # optional metadata
├── _internal/               # generated OneDir dependencies if needed
└── .gitignore
```

This is a reference layout, not a requirement to create unused folders. Preserve language-native packages, solution layouts and documented compatibility exceptions. UI, theme and component responsibilities are logical boundaries; move physical files only through a verified migration. Avoid duplicate build wrappers and conflicting sources of version/build metadata.

Track source, tests, build scripts and project assets. Exclude generated executable and runtime files where appropriate. A legacy directory may contain tracked source, updater or compatibility code: inspect the actual tree before changing ignore rules or removing anything. Preserve its project-specific contract.

### Documentation placement

Keep the main README at the root with files that readers or tools expect there, such as a license or a project-wide `AGENTS.md`. Before adding another guide, check whether an existing section covers the task. Group supporting guides, translations and example media in the established documentation tree, such as `docs/`, or beside the component they explain. Link them from the relevant [entry point](REPOSITORY_GOVERNANCE.md#document-usability-and-curation). Preserve required locations and established public links.

For an authorized move, update relative links, anchors, media paths, ignore rules, source checks and packaging together. Check each supported language in the rendered documentation. If guides ship offline, open the extracted package without network access and verify navigation and media there too. Keep published archive paths stable unless a migration is intended.

### Source and test folders for C#

Check placement before adding files and again before integration. Group related implementations by feature, keep tests identifiable in their own tree or project and preserve justified native layouts and entry points. Verify actual compile inputs and test coverage after moves.

Before scaffolding or adding a feature, locate the owning project, entry point, production code and tests. Place new files beside the feature they implement. A small entry point can stay beside the project file. When distinct responsibilities accumulate there, group them before adding more. Moving a flat list wholesale into `src/` leaves the same navigation problem.

For a new standalone app, a useful starting point is `_project/src/Program.cs`, `_project/src/Audio/Player.cs` and `_project/tests/Audio/PlayerTests.cs`. A solution with `src/App/Audio/` and `tests/App.Tests/` already expresses the same split. Keep framework companions together, preserve generated and vendor boundaries, and record an intentional exception in the existing project guide. In-process tests may need to remain in the production assembly even when their files live in a separate tree.

Before integration, [check the layout](../Reference/CSharp.md#review-source-placement-for-c) and include a placement regression in the normal project tests when practical. Exercise a misplaced file and a valid feature. For an existing project, limit moves to the authorized scope.

For a move, map old paths to new ones. Check ignore rules, source allowlists, explicit and default compile items, resources, test discovery, evidence inventories and packaging. On supported MSBuild versions, compare `dotnet msbuild App.csproj -getItem:Compile` before and after for each affected configuration. Account for exclusions, generated inputs and duplicates. Run the normal build and tests and check the resulting archive when its contents depend on these paths. Preserve earlier commits in history audits without allowing stale paths in new work.

## Distribution layout

A standalone executable may require bundled runtime files; a OneDir distribution is not necessarily one file. Do not require development source or a separate asset repository at runtime. Shared source does not automatically reduce packaged runtime duplication; see [SHARED_MODULES.md](SHARED_MODULES.md).

Separate portable defaults from credentials, machine-specific settings, interpreter choices, caches, logs, presets and user outputs. Use appropriate OS user-data directories where applicable. Never overwrite user state with generated build output. Validate paths imported from another machine.

## Directory responsibilities

Keep one owning location for equivalent source, test, build and asset responsibilities. Language modules, third-party code, documentation and distribution runtime may have distinct locations. Preserve separate test directories when they have genuinely different execution contracts; document their commands. Identify duplicates through actual tree and blob inspection; record why a necessary compatibility copy exists, how it is updated and when it may be removed.

Use [UI_STANDARD.md](UI_STANDARD.md) for UI layout and assets. Package required resources; never import another application's internal UI package as an undeclared runtime dependency.

## Agent Core repository naming

In Agent Core, use Pascal_Snake_Case for owned directory names (for example, `Agent_Harness`, `Engineering_Standards`, `Specification`, `Tools`, `Tests`, `Examples` and `Legacy_Harness`), UPPER_SNAKE_CASE for Markdown filenames and snake_case for Python module names. Preserve ecosystem-defined paths such as `.github/workflows/` and special filenames such as `__init__.py`. Use title case for document titles (H1) and named component labels, and sentence case for descriptive subheadings and prose. Use `Owner` for the formal authority role; retain lowercase `owner` for generic repository or file ownership and `executor` for the execution role, as in the AOS. Preserve exact proper names, identifiers, paths and historical quotations. Other projects retain their technology-native and documented naming conventions.

Treat names, physical paths, imports, entry commands, current document links, tests and workflow references as one migration. Preserve pinned historical references and verified protected candidates. Check case-sensitive paths and existing Windows checkout transitions; no silent duplicate implementation, arbitrary deletion or unverified caller migration. The [Core component map](../README.md#components) shows the current layout.

## Entry points and migration verification

Prefer explicit file selection or the project's declared run/build entry point. For Python, a root launcher may be valid even when a source package exists; use the actual module execution contract. If the entry point is ambiguous, do not guess. Source discovery, file-tree display and entry point resolution are independent responsibilities.

For new projects or structure changes, inspect the Git tree, entry commands, import/resource paths, CI/build/test references, user-data locations and artifact paths. Verify old/new entry paths, preserve existing settings and working distributions, and document exceptions. Use [MIGRATION.md](MIGRATION.md) for a migration plan. Report unrun Windows build/runtime verification as UNVERIFIED. Do not add mandatory remote CI or create directories solely to claim compliance.
