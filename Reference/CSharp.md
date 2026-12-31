# C# guide

[Quick start](../QUICKSTART.md) · [Command reference](../QUICKSTART.md#command-reference)

## Check C# compiler warnings

Use the [native warning settings](../Engineering_Standards/BUILD.md#c--wpf) in each project's normal commands. Confirm clean compilation, exit codes and tests for the current source. For MSBuild, keep one fresh plain log per command, including the success line and warning and error counts. Use normal verbosity and disable the terminal logger where supported. From Agent Core, check the logs using paths relative to the Git checkout with forward slashes.

```console
python -I -B Tools/core.py verify --repo PROJECT --csharp-log _build/build.log --csharp-log _build/publish.log
```

Check each `csharp_logs` entry in argument order. Missing logs, diagnostics or an unrecognized summary cause a nonzero exit. The check accepts English and Korean MSBuild summaries in UTF-8 or BOM-marked UTF-16. Identical diagnostic lines count once per log after trimming whitespace and removing the MSBuild node prefix. For other formats and direct compiler calls, use the native result and inspect the diagnostics directly.

Log inspection cannot establish source identity, freshness, command exit status or whether compilation ran. It leaves `tests` at `NOT_RUN`. Use `--csharp` separately or alongside these options to require a source placement review.

## Review source placement for C#

For a new C# project or an added feature, review the [project layout](../Engineering_Standards/DIRECTORY.md#source-and-test-folders-for-c) before adding files and before integration. From Agent Core, run this command against a Git checkout with a commit.

```sh
python -I -B Tools/core.py verify --repo PROJECT --csharp
```

Ordinary workspace verification reports an advisory `csharp` result for a tracked or staged `.csproj`. The explicit flag also checks untracked, non-ignored paths and ignored C# files directly at the repository root or beside a detected project file. Layout findings then cause a nonzero exit status. Read `csharp.status` and `csharp.reasons` separately from unrelated workspace checks. Review the file list directly before the first commit or when the tool is unavailable.

The check uses paths to flag flat implementation files and likely misplaced tests. It allows entry points, framework companions and dedicated test projects. It cannot infer every project convention, evaluate MSBuild conditions or prove test discovery. Review any exception against the native project and check actual build inputs and behavior.
