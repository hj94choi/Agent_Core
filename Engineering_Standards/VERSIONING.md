# Version Management Standard

**Status:** shared engineering policy. This document defines common application version decisions; it does not retroactively rename past releases or force one implementation language on every project.

## Version components

Use `MAJOR.MINOR.PATCH` for independently versioned applications and public interfaces. Record a change category with the proposed version:

| Change | Version impact | Example |
| --- | --- | --- |
| Documentation, comments, tests or CI refactoring with no user-visible behavior or distributable artifact change | No application version bump | `1.15.22` stays `1.15.22` |
| Compatible bug fix, layout correction, usability polish, performance fix or internal refactor | PATCH +1 | `1.15.22 → 1.15.23` |
| New optional capability, command, setting, output mode or user-facing feature without breaking compatibility | MINOR +1, PATCH resets to 0 | `1.15.22 → 1.16.0` |
| Incompatible public API, configuration, saved-data, CLI, plugin or protocol contract change after stable 1.0 | MAJOR +1, MINOR/PATCH reset to 0 | `1.15.22 → 2.0.0` |

Classify the **actual effect** of a change; commit size, file count, PR count, UI prominence and whether the tool was built locally do not determine the version category. A feature that fixes a defect but adds a new independently usable option normally counts as MINOR. A private internal helper introduced solely to fix a bug without new user capability can remain PATCH. Do not infer an incompatible change from renaming a private implementation detail alone.

For pre-1.0 applications (`0.x.y`), maintain the same practical distinction: MINOR for feature additions and significant breaking interface revisions, PATCH for compatible fixes. Explain any compatibility break explicitly. Initial `0.0.1` is a new release line only when a new product/specification lineage is intentionally established; never silently reset an existing application's historical version.

When multiple change categories are included in one release, select the **highest-impact** category. Multiple commits before the same release may share a source candidate version only if they are identified by Git SHA and not falsely labeled distinct final releases.

## Prerelease and build metadata

Use full SemVer syntax for application source identity where practical: `1.2.3-dev.1`, `1.2.3-rc.1`, `1.2.3+build.7`. Preserve prerelease identifiers and all three numeric fields; never normalize `1.0.0` to `1.0` or strip `-dev` when describing source identity. For comparisons, SemVer build metadata (`+...`) does not affect precedence, but it may be useful provenance and must not be silently conflated with a tested artifact.

Windows PE `FileVersion` can be four-part numeric (`1.2.3.0`) and cannot reliably represent prerelease semantics. Compare its numeric core separately from the full declared source version. A prerelease must not be declared a verified final release merely because the numeric core matches. Use a validated commit-specific build record, artifact checksum, build mode and actual startup/test evidence to establish which EXE corresponds to which source.

Package-local dependency versions, such as a Rust extension's `Cargo.toml` version, are **not** necessarily the application version. Declare ownership and relationship explicitly; do not change or compare their version numbers as if they were interchangeable.

## Single source of version truth per project

- Store one authoritative application source version (e.g. Python `__version__`, .NET `<Version>`, or a project manifest). Render the in-app version from the same value; do not maintain an independently shortened display string.
- Document source versions accurately in README/CHANGELOG and distinguish source candidate, tested build, installed executable and published stable release. If docs contain a versioned historical example, label it as history rather than current.
- Avoid editing multiple constants just to increment a version. Where unavoidable, verify they agree. A documented tag or Release is a **distinct** fact and must not be assumed to exist from a source version or a successful build.
- An explicit release marker may be `vX.Y.Z`; match it to the application's canonical version before publishing. Keep old tags immutable.
- Require the original baseline SHA and intended changed behavior when deciding the increment. For current policy adoption, do **not** retroactively change the version of already shipped changes or rewrite historical CHANGELOG entries.

## Verification gates

1. Read the actual application's version source, recent commit and changelog changes, local/remote Git state, and applicable test/build process.
2. Record change category (DOCS, FIX, FEATURE, BREAKING), expected next version and justification. An automated helper may **recommend** a bump, but a commit prefix or edited version string alone cannot prove the classification.
3. Check that changed source version, application display, README current version, release changelog heading and build metadata agree where applicable. Identify prerelease separately.
4. Run targeted parser/version tests plus affected functionality. For an actual release, run the project's required build, runtime/GUI and install/update checks; do not bypass a failed release gate because GitHub Actions runners are unavailable.
5. Distinguish VERIFIED_SOURCE, BUILT, RUNTIME_VERIFIED, RELEASED and INSTALLED. A Git commit, tag, CI success or version string alone proves none of the later states.

When tooling cannot access a Windows EXE, GitHub tag, private runner or installed application, mark that check UNVERIFIED rather than manufacturing a PASS. Keep routine code checks local-first and avoid automatic full builds on documentation-only changes.

## Adoption and exceptions

Each project's README or DEVELOPMENT.md should identify its authoritative app version source, packaging versions, the expected visible version, and its actual release entrypoint. For complex projects, an additional lightweight version-consistency test is appropriate; do not require every project to adopt a heavyweight central CI service. Exceptions must be documented where the project's ABI, Windows file version or third-party runtime imposes a different format.

This standard governs **future version decisions**; it does not claim every historical patch number reflects a SemVer-correct decision. Detect historical misclassifications for auditing, but never reassign already-published tags merely to make the history aesthetically uniform.
