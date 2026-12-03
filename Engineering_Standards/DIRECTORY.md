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

## Development layout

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

## Distribution layout

A standalone executable may require bundled runtime files; a OneDir distribution is not necessarily one file. Do not require development source or a separate asset repository at runtime. Shared source does not automatically reduce packaged runtime duplication; see [SHARED_MODULES.md](SHARED_MODULES.md).

Separate portable defaults from credentials, machine-specific settings, interpreter choices, caches, logs, presets and user outputs. Use appropriate OS user-data directories where applicable. Never overwrite user state with generated build output. Validate paths imported from another machine.

## Directory responsibilities

Keep one owning location for equivalent source, test, build and asset responsibilities. Language modules, third-party code, documentation and distribution runtime may have distinct locations. Preserve separate test directories when they have genuinely different execution contracts; document their commands. Identify duplicates through actual tree and blob inspection; record why a necessary compatibility copy exists, how it is updated and when it may be removed.

Use [UI_STANDARD.md](UI_STANDARD.md) for UI layout and assets. Package required resources; never import another application's internal UI package as an undeclared runtime dependency.

## Entry points and migration verification

Prefer explicit file selection or the project's declared run/build entry point. For Python, a root launcher may be valid even when a source package exists; use the actual module execution contract. If the entry point is ambiguous, do not guess. Source discovery, file-tree display and entry point resolution are independent responsibilities.

For new projects or structure changes, inspect the Git tree, entry commands, import/resource paths, CI/build/test references, user-data locations and artifact paths. Verify old/new entry paths, preserve existing settings and working distributions, and document exceptions. Use [MIGRATION.md](MIGRATION.md) for a migration plan. Report unrun Windows build/runtime verification as UNVERIFIED. Do not add mandatory remote CI or create directories solely to claim compliance.
