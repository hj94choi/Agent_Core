# Project Review guide

[Quick start](../QUICKSTART.md) · [Command reference](../QUICKSTART.md#command-reference)

## Review a project change

Use the existing project test and update paths. These optional examples use a separate Core checkout.

```sh
python -B Tools/core.py verify --repo PROJECT
python -B Tools/core.py protect --repo PROJECT --backup NEW_PRIVATE_DIR --allow-path src/file.cs
python -B Tools/core.py recover --repo PROJECT --backup NEW_PRIVATE_DIR --allow-path src/file.cs --sha256 SAVED_DIGEST
```

Plain project verification checks HEAD, index and working files for deletion, emptying or severe shrinkage, including staged additions. Review moves conservatively. Untracked files lack a baseline. It executes no project tests and leaves completion open. Use [audit](../CHATGPT.md#review-python-cleanup) to compare commits.

Before risky work in a trusted, idle checkout, select permitted working files explicitly, repeating `--allow-path`. Include untracked drafts if needed. Keep the separate new directory in the same approved private boundary. Save the returned paths and digest. Recovery checks the original checkout path, selection and digest first, recreates missing bytes and refuses different existing files. For a damaged file compare the independent copy. After interruption inspect both sides before retry. Only file contents are copied. Preserve permissions, staged-only versions, ignored data and configuration separately.

To rerun a reviewed suite from a trusted external scoped receipt, provide the new exact commit and newly reviewed paths. The executor derives the base, selectors, count and all previous IDs. This executes project code, so first review the source, imports and receipt. Changed suites and role reviews use the explicit route below.

```sh
python -B Tools/core.py verify --repo PROJECT --ref CANDIDATE_SHA --allow-path module.py --baseline-receipt PRIOR.json
```

For reviewed Python projects, the existing audit can check committed paths, run the source audit and then execute selected unit tests. Use the exact base and candidate commit IDs, approved paths and required test selection from the task. Repeat each path and test flag as needed.

```text
python -B Tools/core.py audit --repo PROJECT --base-ref BASE_SHA --ref CANDIDATE_SHA --allow-path module.py --unit-test tests.test_module --expected-tests 3
```

Use a clean candidate checkout and an eligible interpreter. The [test runner](../Agent_Harness/unittest_runner.py) uses Python isolated mode, a fresh bytecode cache path and the explicit project root. Use trusted, finite tests only. Module imports and discovery can have side effects before the test bodies run. This command provides no sandbox.

For scoped project tests and receipt replay, `--test-timeout SECONDS` limits the direct runner to 1–86400 seconds (default 1800). Startup, source checks and cleanup can extend total elapsed time. A runner timeout returns code 2 and `UNVERIFIED` without partial credit. Inspect possible surviving descendants and side effects before retrying. The setting does not limit the whole Core verification command.

A path outside scope stops the test run. Require a successful exit and the final JSON test receipt for the reviewed base, candidate, paths, selectors and distinct test IDs. The runner checks that the test class and underlying method come from tracked Python files. Generated or external tests whose source cannot be established need the project's own verification route. Each selected test must start, report success and finish. Skips, expected failures, duplicate selections, missing outcomes, source drift and unexpected counts prevent a verified result. The JSON records individual outcomes and distinguishes selection, fixture and test failures. Detailed diagnostics remain on stderr.

If a child reports success and then exits with a nonzero status, the audit returns `UNVERIFIED` at `process_exit`. Individual successes and linked review proofs remain unverified. Check `exit` and its 32-bit representation `exit_hex` alongside the local diagnostics. A nonzero exit without a matching report is recorded at `child` without attributing it to a test. Ordinary test failures retain the observed results of other cases.

### Keep required checks across revisions

Select critical test IDs from the reviewed task or project requirements before running the candidate. A count alone can miss a replaced test. Add `--require-test tests.test_module.Layout.test_restore` for each required ID. Include those tests in the selectors. Missing IDs or a count mismatch stop the run before any test body executes.

For a comparison, save the final JSON object from a previous scoped run outside the checkout. Supply it as `--baseline-receipt FILE` when its candidate commit is the new `--base-ref`. Use a reviewed, complete receipt from the same project and comparable environment, in UTF-8 up to 1 MiB. Receipts without per-test outcomes cannot establish this comparison. Each previous ID becomes required alongside the explicit IDs. Run any added tests by adjusting the selectors and expected count.

The new receipt identifies the previous file by SHA-256 and reports added, regressed, recovered, still failing and unconfirmed tests. Review changes to the assertions as well. A name match cannot establish equivalent behavior. The comparison cannot authenticate historical files or substitute for current execution. Preserve other acceptance checks, including native UI and build verification. The receipt leaves completion at `NOT_RUN`.

### Reconcile a cross-role review (optional)

For a reviewed Python change, record what is needed now (`function`), foreseeable needs (`future`), costs (`performance`) and usability (`design`). Have a different role challenge each finding. Resolve conflicts, implement accepted changes and select mandatory test IDs independently. Keep this record outside the checkout. Add these options to the scoped audit above:

```text
--require-test tests.test_module.Layout.test_restore --role-review REVIEW.json --role-review-sha256 REVIEW_SHA256
```

Pin the lowercase SHA-256 of the reviewed bytes in the task record, **not** from an unchecked replacement at run time. Use one UTF-8 JSON object up to 1 MiB with exactly these fields: `goal` (nonblank), `base` and `commit` (exact audit SHAs), `changed_paths` (actual nonempty sorted changed file list, not the allowlist) and `findings` (array). Example finding:

```json
{"id":"restore","role":"function","reviewed_by":"design","decision":"accepted","mandatory":true,"conflict_open":false,"rationale":"Preserve layout when reopening","proof":["tests.test_module.Layout.test_restore"]}
```

All four roles must contribute and review. Each finding needs a unique ID (1–64 ASCII letters, digits, dots, underscores or hyphens), a rationale and no open conflict. At least one finding and every mandatory finding must be `accepted`. Assign each accepted finding one or more distinct explicit `--require-test` IDs; do not reuse an ID across findings. Optional `deferred` and `rejected` findings use `proof: []`. See the [complete fixture](../Tools/Tests/test_project_unittest.py) (`role_plan`).

An invalid review stops before project imports. The final scoped test receipt adds `role_review` with the pin, finding IDs, decisions and current case outcomes in input order. Require exit zero and `CONSISTENT`; a failing or incomplete suite cannot satisfy the review. A prior receipt adds obligations only. The pin detects substitution, not authorship, independent agents or relevance of assertions. Provenance stays `UNVERIFIED` and completion stays `NOT_RUN`. This offline check does not dispatch agents, enforce chat behavior, establish performance gains or native acceptance, or authorize integration, publication or deployment. Keep quantitative benchmarks and real-host checks separate.
