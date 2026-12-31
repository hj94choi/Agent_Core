# Verification guide

[Quick start](../QUICKSTART.md) · [Command reference](../QUICKSTART.md#command-reference)

## Fast checks

For repeated invocations, `delivery` and `orchestrate` load the shared input checks without initializing the source verifier. Run `python -B -m unittest Tools.Tests.test_command_startup` from a committed checkout to check command isolation, duplicate fields and the full local context paths. For a separate import diagnostic use `python -B -X importtime Tools/core.py delivery` with a known request on standard input. Keep diagnostics out of timed trials.

For a quick local check of assignment, delivery, parallel review, session ordering and recovery, run from the repository root.

```sh
python -B -m unittest Tools.Tests.test_orchestration Tools.Tests.test_parallel_review Tools.Tests.test_delivery Tools.Tests.test_sessions Tools.Tests.test_session_order Tools.Tests.test_read_queues Tools.Tests.test_session_start Tools.Tests.test_command_startup Tools.Tests.test_read_windows Tools.Tests.test_command_routing Tools.Tests.test_read_scaling Tools.Tests.test_worker_pool Tools.Tests.test_read_capacity Tools.Tests.test_delivery_startup Tools.Tests.test_balance_window
```

This focused run omits the Specification suite, remaining tool tests, tracked input checks and Runtime. Run [full verification](#verify-agent-core-changes) for code changes and [Runtime checks](../Runtime/README.md#verify-the-runtime) separately when affected. On Python 3.12 or newer, profile slow tool tests with `python -B -m unittest discover -s Tools/Tests --durations 10`. Investigate if the focused set exceeds one minute or a full tool run exceeds four minutes twice on a comparable host. Compare test names, skips, failures and host load before attributing a slowdown.

## Verify Agent Core changes

Run the verification command locally by default. Hosted CI is optional, not a prerequisite for opening or merging a PR.

```sh
python -B Tools/core.py verify --base-ref BASE_COMMIT
```

Use a clean checkout of the candidate and the reviewed baseline commit. The CLI checks for lost or heavily reduced tracked regular files and actual tracked path spelling, validates the committed ChatGPT instruction block and the Specification, and runs the existing Specification and Core tool tests. Verification refuses assume-unchanged and skip-worktree index flags and checks tracked Python and Specification execution inputs against their committed bytes (normal CRLF checkout conversion is allowed). Independent regression suites both run after a suite failure; any mandatory failure still returns a nonzero exit code. For intentional edited moves, follow the [reviewed-move audit procedure](../CHATGPT.md#review-python-cleanup) with exact commit IDs; never suppress unresolved findings.

Use the [local-first Actions policy](../Engineering_Standards/DEVELOPMENT.md#github-actions-and-availability-local-first) if a needed check cannot run locally. Ask the Owner before dispatching or knowingly triggering optional CI. The [GitHub workflow](../.github/workflows/core-verification.yml) is manual-only: after it is available on the default branch, an approved run selects the reviewed ref and supplies full `base_commit` and `candidate_commit` SHAs (the candidate must match the selected ref at dispatch). If needed, supply only already reviewed move pairs as a JSON array of `[old, new]` pairs through `reviewed_moves`; the default is `[]`. The same Core CLI and audit protections apply. Inputs do not authorize a run or independently establish review. Do not wait for a pending run in the current response; return the actual status and confirmed run link, then reconcile it on a later request. Manual dispatch is not a substitute for an existing required server-side PR check. Other repositories retain their own mandatory gates and must check existing automatic triggers before writes.

## Checkout path transition

Git tree paths are case-sensitive, even when the existing Windows filesystem treats case variants as the same path. Before updating, preserve existing local changes, untracked/ignored data and the current checkout; never use a forced checkout, reset, global `core.ignorecase` change or blanket cleanup to force a rename. Use the reviewed full target commit ID and the repository's normal authorized update route. After a clean update, run this read-only check from the candidate checkout:

```sh
python -B Tools/core.py paths --ref CANDIDATE_COMMIT_SHA
```

The checker requires the selected commit at HEAD and reads actual directory entry names for every tracked path, detecting missing paths, spelling differences, case aliases, symlinks and reparse points. It does not alter files, change Git settings or assert that file contents, ignored files or the full verification suite are correct. The full `verify` command also performs this check after its source audit.

If a case-only transition fails, preserve the existing checkout rather than repeatedly pulling or forcibly renaming directories. Where the exact reviewed commit already exists locally and the destination is an authorized new, unused sibling workspace, a fresh linked worktree is the safe alternative: `git worktree add --detach NEW_UNUSED_PATH CANDIDATE_COMMIT_SHA`. Run the path check inside that worktree and check Git status before using it. Keep the original checkout and local data untouched; do not automatically delete, replace or relocate the original workspace. Verify Windows behavior on an actual Windows host before reporting Windows transition acceptance. Linux fixture checks are not Windows acceptance.
