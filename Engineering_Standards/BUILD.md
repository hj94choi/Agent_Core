# Build and Distribution Standard

## Recommended build stages

```text
Inspect local source and changes
  -> Synchronize Git when explicitly requested
  -> Verify source and dependencies
  -> Build in a temporary staging directory
  -> Verify relevant tests, artifacts and icons
  -> Replace the executable only on success
  -> Preserve the last working version on failure
```

- Use the root `Build_Project_Name.cmd` as a consistent user-facing build entry point.
- Keep build logic in `_project/build/` by default. Preserve verified technology-specific exceptions documented in [DIRECTORY.md](DIRECTORY.md) and the project development guide. Do not duplicate equivalent build logic.
- Choose safe application shutdown according to the project; forced termination is not the default.
- Preserve the previous executable, user settings and necessary patch files if a build or test fails.
- Measure executable size, full distribution size and aggregate installation size separately; identify possible runtime duplication across standalone applications.
- Avoid unnecessary copies of shared source in development clones. Use pinned dependencies and shared caches as described in [SHARED_MODULES.md](SHARED_MODULES.md).
- Distinguish locked output files, Windows icon caches, signing and antivirus effects from build defects.

## Distribution and deliverable names

Resolve the [project name mapping](REPOSITORY_GOVERNANCE.md#repository-and-output-names) before generating files. Use the project's actual version source and keep the path used by launchers and self-updaters stable. Generate exported names from that mapping in the existing build entry point.

| Purpose | Default for a new project | Example |
| --- | --- | --- |
| Installed application | Stable base and native extension | `Example_App.exe` |
| Downloadable archive | Base, version and relevant target | `Example_App-v1.2.3-windows-x64.zip` |
| Installer | Same fields with a role when needed | `Example_App-v1.2.3-windows-x64-setup.exe` |
| User-facing report | Base and purpose, with a revision only for distinct snapshots | `Example_App-Verification.md` |
| Checksum | Complete exported filename plus checksum extension | `Example_App-v1.2.3-windows-x64.zip.sha256` |

Keep a prerelease suffix from the approved version. Use one leading `v` for a semantic version in an export. Omit target qualifiers on platform-independent files. For unversioned snapshots use an actual revision or a meaningful reporting date when needed. Avoid labels such as `final-final`, `latest2` and machine-specific paths. Preserve localized or explicitly requested deliverable names and platform-native package formats.

Before replacing a file, compare the full set of intended paths under the destination's case and normalization rules. Stop the affected write on collisions or a different existing artifact at an immutable name. Verify actual filenames, package contents, displayed version, checksums and affected download, install, update and rollback references. Reuse verified identical artifacts. A filename alone establishes neither content nor publication.

## Local build and remote CI independence

- Installed application **Run** means local execution. Do not block it on Actions status, quota or remote build approval. Git synchronization, CI checks and new dependency installation are separate user-selected operations.
- Prefer offline builds when existing environments, caches and pinned dependencies suffice. Fail clearly if required dependencies are absent and preserve the working executable. Do not require remote Actions success for local packaging or wait automatically for remote quota.
- Follow the risk-based verification paths in [DEVELOPMENT.md](DEVELOPMENT.md), plus the project's required packaging and runtime checks for release. Identify equivalent local evidence by its actual source.
- For unavailable formal CI, apply [the CI classification and required gates](REPOSITORY_GOVERNANCE.md#quality-and-ci-classification). Investigate unexplained zero-step termination. Local success does not automatically replace a mandatory remote gate. Existing executable Run remains independent of remote status.

## Development and release boundaries

- **Focused development checks:** follow [DEVELOPMENT.md](DEVELOPMENT.md); do not require release builds, full regression or dependency reinstallation on every edit.
- **Formal release:** replace the official artifact through Build/Publish/Update only after preserving the working version and passing required full regression, staged build, executable startup/UI smoke, icon and configuration checks. Compilation alone does not prove release success.
- Keep source Run, installed executable Run, Build and Publish distinct in meaning and triggers. Do not add repeated build prompts or implicit publication to the normal Run path.
- Put inexpensive checks first, measure duplicated verification time, and separate external authentication/network checks from actual Windows GUI checks.
- Reuse existing virtual environments and package/compiler caches; invalidate them on Python version, lockfile, build setting, architecture or compiler-option changes. Compare time and reproducibility before adopting uv, incremental builds or changes to `--clean` policy.
- Reduce unrelated CI work based on paths and dependencies, but never skip mandatory release gates solely through path filters. Keep detailed logs separately.

## Installing node and extension changes

When an approved node addition or improvement requires files in an installed application, check
the request and any standing installation permission for that target. Within that scope, install
the required files and dependencies as part of the change without asking again. A source-only
request or an example preview leaves the installed application untouched.

1. Identify the active application, profile and runtime. Compare the required backend, frontend
   and workflow files with the installed copies. Reuse compatible dependencies.
2. Preserve local edits, running jobs and a rollback copy. Use the supported installer or file
   layout. Stop the affected step if it needs additional authority, payment or destructive changes.
3. Verify the installed files and exercise the changed node in the target runtime. Reload safely
   when possible. Report any pending restart or unverified session separately from installation
   and source integration.

## Project-owned build and publication boundary

- When a project provides an official build script with required regression/publication checks, use that contract for its official executable. A generic compiler, packager or startup smoke result is not a substitute for a failed or omitted required check.
- Allow noncolliding development artifacts where supported, but do not replace the official output or clear its failed verification record. Preserve the last working official artifact on failure.
- Bind the publication claim to the expected build contract revision and the actual regression, build, startup, publication and artifact evidence. A source merge or a unit-test receipt alone does not establish official publication.

## End-to-end verification of in-place updates

For an update-readiness or update-success claim, select checks from the actual installed application's entry point, not only from the candidate source. Record the installed baseline and target source/artifact identity, host and attempt before the run. Check the actual update chain: baseline startup, remote access/fetch when applicable, source transition, dependency preparation, required regression, candidate build and startup, publication, relaunch, installed version and state preservation. Map these checks to the project's architecture; explicitly account for inapplicable steps under its own release policy rather than fabricating PASS.

- Source inspection, mocked subprocess tests, a manual fresh clone/build and a successful in-app update establish different outcomes. Neither an external shell's Git success nor candidate startup proves that the installed application's external process execution or updater works.
- Retain the first failed stage and its actual evidence; subsequent steps not reached remain NOT_RUN. Missing target-host evidence is UNVERIFIED. An approval to integrate source does not waive operational verification.
- Reuse the existing build/test logs and capture minimal provenance; do not collect credentials or raw private logs into shared repositories. Avoid extra full builds where existing relevant evidence suffices, but never substitute evidence from a different source pair, host or attempt for the claimed end-to-end run.

## Environment portability (task-scoped)

- Resolve paths and separate portable defaults from machine-local settings according to [DIRECTORY.md](DIRECTORY.md).
- Check Python/.NET/Rust or other runtime/SDK versions only when needed. Discover compatible installed versions from project constraints; never silently use incompatible runtimes, install tools or alter system settings. Missing required dependencies need actionable errors; optional ones must not block unrelated functions.
- For Python project-script builds, pass the selected executable only through the project's explicitly declared interpreter-selection contract. Otherwise preserve the script's own environment contract. A default launcher may resolve a compatible installed runtime; an explicit incompatible selection must fail with an actionable message, not silently switch. A CI test-lane version is not an exact runtime requirement.
- Pin or reproducibly resolve build dependencies; invalidate incompatible caches. Test changed paths/dependencies/builds with alternate paths and a clean supported environment when risk warrants. Ordinary edits need no multi-PC builds.
- Inspect monitors, resolution and DPI only for relevant UI work; verify supported configurations as needed. No continuous polling or forced identical PC settings.
- Record tested OS/runtime/architecture; distinguish static, simulated and actual target-host evidence. Untested PCs are not verified. Existing EXEs must not depend on optional dev/AI tools.

## Python

- Evaluate PyInstaller and Nuitka with actual measurements.
- OneDir may reduce startup extraction costs and keep the top-level directory clean by separating dependencies in `_internal/`.
- OneFile simplifies single-file distribution but may incur extraction costs at startup.
- Load icons and images required at runtime from packaged resources, not external development paths.
- Check hidden imports and unnecessary bundled Qt modules/plugins.

## C# / WPF

Enforce warnings as errors through the normal build. Verify clean compilation across affected application, test, dependency and publish paths. Fix causes without hiding diagnostics. Report unresolved warnings and unverified paths explicitly.

- For SDK projects, enable `TreatWarningsAsErrors` for each affected compiler invocation, including referenced libraries and tests. Use a shared project setting or pass `-p:TreatWarningsAsErrors=true` through each build and publish entry point. Use `-warnaserror` as well when all MSBuild warnings must fail the command. MSBuild alone can return failure after the compiler has emitted output that a later incremental invocation reuses. For direct Roslyn calls use `-warnaserror+`. Propagate nonzero exits before staging or replacing artifacts.
- Verify a clean build for each affected configuration, including package-specific targets. Use `dotnet build --no-incremental` or clean the corresponding configuration and runtime before compiling. A quick incremental run can skip compilation. When introducing enforcement, prove a deliberate warning fails in an isolated fixture and that the corrected input passes. Run the normal regression tests.
- Inspect diagnostics from application, test, generated and vendored inputs even if a layout review excludes those directories. Separate repeated summary lines from distinct diagnostics by file, location, code and message. Preserve absent values and lifetime contracts. Cover the failure and a valid case. Avoid blanket suppressions, turning off nullable checks, or adding null-forgiving operators to silence warnings. If an external issue cannot be fixed within scope, record the exact diagnostic, affected build and remaining action.
- See [checking MSBuild logs](../Reference/CSharp.md#check-c-compiler-warnings) for a supplementary local check. Keep raw logs private.
- Choose framework-dependent or self-contained .NET deployment according to target-host runtime availability and size.
- Verify the distinct display roles of executable `ApplicationIcon` and WPF window `Icon`.
- Do not make blanket changes to runtime, target framework or deployment mode of working projects without separate approval.

## Rust / Python + Rust

- Check the actual Cargo manifest, Rust toolchain, target architecture and build profile. For Windows Python extensions, verify interpreter, ABI and native toolchain compatibility.
- For reproducible application builds, track a verified `Cargo.lock` and use project-supported `--locked` build/test commands. Change the lockfile only for intentional dependency updates and review the diff. Check the existing library's distribution and lockfile policy separately.
- Distinguish Python-only and native-enabled checks. For changes affecting native code, ABI, dependencies or packaging, run Rust tests, extension build/import and related Python integration checks. Do not require a full Rust build for every Python/UI change.
- Build offline only when required crates, Python packages and toolchains are available. Do not silently bypass a missing or inconsistent lockfile or required native dependency. Allow Python fallback only where the project explicitly supports and verifies it.
- Follow [VERSIONING.md](VERSIONING.md) for application/native package version responsibilities. A Rust lockfile alone does not establish Python dependency or executable-byte reproducibility.

## Build completion gate

Verify the requested scope: relevant tests, actual execution, key UI behavior, preserved settings and icon display. Compilation alone is insufficient. Record limitations if actual Windows testing is unavailable.

For a packaged UI, repeat the [affected control and window checks](UI_STANDARD.md#verification) in the staged executable. Record the packaged result separately from the development run. For desktop applications, require an outcome for each applicable [title bar action](UI_STANDARD.md#desktop-window-controls) before marking the window verified.

## Reduce clone, update and repeat build time

Measure clone, fetch, dependency preparation, verification, packaging and first usable launch separately. Compare like-for-like cold and warm runs and check the same target and behavior. Prefer the existing project entry point.

| Stage | Fast path | When to keep the full path |
| --- | --- | --- |
| Clone | For a disposable build checkout, transfer one branch without tags. Limit depth to one only for a tip-only build. | Normal development, tag-derived versions, merge bases, history checks, LFS and submodules need their actual inputs. |
| Update | Resolve the target once from the verified source. If unchanged, validate local state. Otherwise fetch the specific branch once, verify the fetched commit and ancestry and advance a clean stage by fast-forward. | Dirty, detached, diverged, renamed, hidden or uncertain state requires reconciliation. Preserve work and the last runnable version. |
| Build | Reuse a compatible environment and locked dependencies. Rebuild changed targets and their dependents. For an identical verified single-file package, validate the build key and artifact bytes. | Uncertain dependency closure, missing fingerprints, changed or corrupt output, signing and required fresh builds follow the original contract. |

Optional Python example for an authorized project adapter with exclusive use of a trusted scratch checkout. Resolve the repository, origin, target and previous commit independently. Supply absolute local file URIs or trusted HTTPS origins without credentials. Keep outputs and caches elsewhere.

```python
from Agent_Harness.build import find_stage, sync_stage, package_key, reusable_package

# For a new stage, supply a new path and leave previous unset.
if previous is not None:
    stage = find_stage(approved_stage_roots, origin, branch)
stage_result = sync_stage(stage, origin, branch, target, previous=previous, tip_only=True)
key = package_key(stage, target, toolchain=compiler_and_sdk, dependencies=resolved_lock_digest,
                  settings=build_recipe_and_flags, environment=platform_and_external_inputs)
reuse = reusable_package(output, key, verified_key=accepted_key, verified_sha256=accepted_digest)
```

Use complete fingerprints including host architecture, interpreter, resources, environment and any external inputs. Read prior keys and artifact SHA-256 only from a trusted successful project record. Rebuild on a miss. Recheck the inputs after a build and verify the exact output before recording it. Reuse never grants execution, installation, release or a waiver of tests. A changed commit invalidates this conservative key. If the build reads history, untracked data, paths or other inputs that cannot be pinned, keep the normal build.

### Resume an interrupted build checkout

Supply only existing, trusted checkout roots that the task owns. The [helper](../Agent_Harness/build.py) matches the exact origin and branch even when a folder has moved. If two copies match, preserve both and reconcile their history with the task record. A clean copy has no preference over one with local work. Never point the helper at an active installation or a user's development checkout.

If a worker stopped after a fast-forward, retry with the same reviewed previous and target commits. The helper returns `UNCHANGED` without fetching or merging again only after checking the checkout, previous head, fetched tip and ancestry. This establishes the checkout state only. Check build outputs separately. Keep a partial clone or conflicting state for inspection.

Before [cleanup](DIRECTORY.md#temporary-work-and-cleanup), check worktree references, processes, local edits, untracked and ignored files, stashes and unique commits. Verify recovery and keep shared or busy tools available. Record retained resources and the reason privately. Stage selection grants no permission to remove a checkout.
