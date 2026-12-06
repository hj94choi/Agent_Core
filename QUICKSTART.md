# Quick Start

Choose the level of adoption your environment supports. The [architecture overview](README.md#architecture) and [implementation architecture](Harness/ARCHITECTURE.md) distinguish the operating rules, library proposals and checks, optional reviewed-command delivery, and independently granted bounded runtime. Do not install an execution runtime merely to adopt the operating rules.

## 1. Adopt the operating rules

Read [the specification](Specification/SPECIFICATION.md) and select a trusted version or Git revision. Copy the [project instruction example](Specification/examples/AGENTS.md) into your project's supported instruction entry point, or provide it directly to a chat-only host. Replace the placeholders. Verify that the host can access the chosen sources; a link or instruction file alone does not establish that it was loaded.

Keep personal preferences, credentials, actual repository scopes and machine-specific settings private. A project instruction file cannot grant permissions that the host or Owner has not authorized.

## 2. Choose engineering guidance

Use the [engineering document map](Engineering_Standards/README.md#document-map) to select standards relevant to the task. Existing working behavior and project-specific release contracts take precedence over generic layout examples.

An example task:

> Fix a settings dialog resize regression. Restrict edits to the relevant UI and tests. Preserve existing settings and shortcuts. Run the relevant local checks; report actual results and unverified runtime behavior. Do not publish or deploy.

## 3. Evaluate the library (optional)

Use an existing compatible Python 3.10+ environment and Git. No dependency installation is part of this preview. The [Harness guide](Harness/README.md) describes the included modules and a synthetic planning example.

From the root of an existing trusted Git checkout of the complete Core distribution, run the optional local verification command:

```sh
python -I -B verify.py --commit <full-commit-sha>
```

Replace the placeholder with the exact lowercase commit SHA. This command verifies the committed source, not uncommitted edits, and runs the existing specification validator and three unittest suites in temporary source snapshots. It derives expected flat unittest IDs from committed test declarations before imports, then compares expected, discovered, started and successful IDs. Missing, duplicate or extra IDs, loader errors, failures, errors, skips and expected/unexpected failures cannot produce PASS. Unsupported test layouts or altered/missing snapshot files require review. A dirty working tree is not modified or tested. Only run trusted committed code.

For specification integration validation, add `--base-ref <full-ancestor-sha>` (or `--integration` for a verified initial root). The existing validator checks the actual committed specification inputs and ancestry. Without either option the baseline is explicitly NOT_RUN (structure only); a successful fixture run is not integration authority. Git newline defaults are overridden for the archive command only; repository settings are preserved and any transformed or omitted committed blob is rejected.

Each invocation records the exact commit/tree, tracked inventory count and digest, interpreter and Git information, expected and observed IDs, per-stage command and elapsed time, raw logs and their SHA-256 digests in a new local evidence directory. The default is a retained OS temporary directory outside the checkout; if the configured temporary location is inside the checkout, the default is rejected. Use `--output` with a new path outside the checkout for durable local retention. The temporary source snapshot is created inside that external evidence directory and normally removed after execution. Keep evidence private unless transfer is separately authorized. A digest does not authenticate the producer or prove host authority. The inventory is independent of discovery, not independent of the trusted commit: review intentional test source removals against the applicable baseline separately. There is no upload, installation, new authority or automatic retry.

For a scoped task, keep the existing component commands rather than repeating an unrelated full suite. For example, in `Specification` use `python -B tools/validate_protocol.py` and `python -B -m unittest discover -s tests -v`; in `Harness` use the applicable targeted unittest commands. These component checks do not establish the integrated inventory result.

## 4. Evaluate the bounded runtime (optional)

Read the [runtime guide](Harness/portable_runtime/README.md) before configuring any real host. The complete verification command above includes the synthetic runtime tests; these require only Python and Git and no GitHub login. A real GitHub read additionally needs an independently approved host configuration and an existing authorized GitHub CLI login. The runtime does not issue its own grants or automatically clear uncertain execution claims.

## 5. Review the outcome

Distinguish PASS, FAIL, NOT_RUN, UNVERIFIED and BLOCKED. Check the actual source identity, expected checks and retained evidence. Do not treat a partial result as whole-task completion. Reconcile uncertain side effects before retrying. Only the optional bounded Python test adapter is provided; arbitrary dispatch and automatic replay are excluded.

See [publication requirements](PUBLICATION.md) before distributing any copy.
