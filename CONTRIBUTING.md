# Contributing to Agent Core

Start with [AGENTS.md](AGENTS.md) and look for a matching issue or pull request. Focus on a reproducible defect, a missing check or a specific improvement to everyday use. For suspected vulnerabilities follow [Security](SECURITY.md).

## Make a focused change

- Describe the source revision, environment, steps, expected result and actual result. Use synthetic examples and redact private details.
- Follow [branch naming](Engineering_Standards/REPOSITORY_GOVERNANCE.md#branch-naming-adopted-for-new-branches) and [issue and PR titles](Engineering_Standards/REPOSITORY_GOVERNANCE.md#issue-and-pr-titles). For example, use `maintenance/clarify-setup` and `[Maintenance] Clarify first use in ChatGPT` for an onboarding edit.
- For a rules change, edit the [canonical Specification](Specification/SPECIFICATION.md). Update its version and [change summary](Specification/CHANGELOG.md). Preserve existing IDs and record retired IDs in [RETIRED_IDS.txt](Specification/RETIRED_IDS.txt) without reusing them. Review affected [chat instructions](CHATGPT.md) and tests. Include a failing example and a case that should still work.
- For documentation alone, review the exact diff, paths, links and examples. Reuse relevant evidence. A wording fix needs no application version bump.

### Review a guide split

The default audit reports a large reduction in `QUICKSTART.md` for review. For an intentional partition, inspect the original and candidate first. Use `python -B Tools/core.py verify --base-ref BASE_SHA --ref CANDIDATE_SHA --reviewed-split QUICKSTART.md Reference/First.md Reference/Second.md` with full commit IDs and the actual new pages in reading order. The same option works with `audit`.

The check reconstructs the expected files from the original headings. It permits only the generated index, page navigation and relative link updates. Keep original section text in order, start each page at a unique level-two heading, and make editorial changes separately. Other reductions and removals still require review.

### Keep room in ordinary chat instructions

Keep the exported starter at or below the 1,400-character target when possible. The hard limit is 1,500. See the [measured change](EVALUATION.md#exact-output). For each addition, show the text it replaces and the change in length. Keep examples in the [paired evaluation](CHATGPT.md#paired-evaluation-for-issue-3). Retain the price formulas and explicit first-run wording until a shorter version preserves both behaviors in comparable conversations. Check both exports and score missing answers separately from wrong answers. A length check alone cannot show that a shorter prompt works.

## Check the candidate locally

For executable or rule changes, use Git and Python 3.10+ from the root of a clean, reviewed candidate checkout. Replace `BASE_COMMIT` with the full SHA of the reviewed baseline preceding the change. Use only [trusted code](SECURITY.md#execution-boundaries).

```sh
python -B Tools/core.py verify --base-ref BASE_COMMIT
```

[Core verification](Reference/Verification.md#verify-agent-core-changes) checks committed inputs and runs the Specification and Core regression suites. Use the [maintainer checks](Specification/README.md#maintainer-checks) when editing rules. For Runtime changes, also run the separate [Runtime checks](Runtime/README.md#verify-the-runtime) on the applicable hosts.

```sh
python -B -m unittest discover -v -s Runtime -t .
```

[Fast checks](Reference/Verification.md#fast-checks) help during editing. Keep all required checks in place. Follow the [local-first policy](Engineering_Standards/DEVELOPMENT.md#github-actions-and-availability-local-first) and obtain Owner approval before optional hosted runs.

## Request review

Open a focused pull request against `main`. Link the issue and describe the effect, compatibility risks, exact candidate, commands, results and checks still pending. Distinguish local tests from hosted checks and actual host use. Leave unresolved acceptance conditions visible.

Keep contributions compatible with the [Apache-2.0 license](LICENSE) and preserve [NOTICE](NOTICE). Review [publication requirements](PUBLICATION.md) before sharing any source, logs or artifacts.
