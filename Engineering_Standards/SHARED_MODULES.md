# Shared Modules

## Purpose

Reuse only genuinely duplicated, verified code: configuration I/O, paths, file utilities, logging, version management and build helpers. A central shared repository and its distribution format are separate design decisions; do not create one by default.

## Three layers of sharing

| Layer | Reduces duplication in | Default approach |
|---|---|---|
| Shared source and UI components | Source maintenance | Not adopted by default; evaluate a versioned shared package only after verifying duplication and compatibility |
| Development and build caches | Downloads and builds | Reuse existing package-manager caches, such as pip and NuGet |
| Runtime libraries and DLLs | Installed distributions | Choose a compatible shared installed runtime only where appropriate; standalone executables may bundle dependencies |

Source deduplication does not imply smaller executables. Standalone PyInstaller/Nuitka OneDir or OneFile distributions may each bundle Python, Qt and common code. Framework-dependent .NET deployment can share an installed runtime, but requires a compatible runtime on the target host.

Sharing system Python/Qt can reduce distribution size at the cost of version conflicts, installation dependencies and recovery complexity. Do not require it by default. Consider local clones and editable references only after an approved shared repository actually exists. Environment-specific libraries may still be duplicated; editable development references do not replace pinned dependencies in reproducible release builds.

## Management principles

- Separate Python and .NET shared libraries, and keep framework-specific UI code apart from general logic.
- Each consumer uses a verified pinned version (released version or Git commit). Avoid copying identical shared source into multiple repositories.
- Do not automatically propagate central repository changes into existing applications.
- Include required build code in the application or supply it as a verified project dependency.
- Standalone runtime use must not require access to the shared source repository or the internet.
- Keep a feature in its owning application if centralization increases build complexity or package size.
- Evaluate mixed-language modules such as Rust/C++ DLLs after measuring the bottleneck.
