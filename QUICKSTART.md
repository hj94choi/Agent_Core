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

From the distribution root, verify the specification and the library separately:

```sh
cd Specification
python -B tools/validate_protocol.py
python -B -m unittest discover -s tests -v
cd ../Harness
python -B -m unittest discover -s tests -v
```

The first command is a structure check, not integration evidence. Tests use supplied metadata and local synthetic fixtures. They do not prove automatic execution, authenticated authorization or operation on untested hosts.

## 4. Evaluate the bounded runtime (optional)

Read the [runtime guide](Harness/portable_runtime/README.md) before configuring any real host. From the Harness directory, the synthetic runtime tests require only Python and Git; they do not require a GitHub login.

```sh
python -B -c "import os,sys,unittest;p=os.path.abspath('portable_runtime');sys.path[:0]=[p,os.getcwd()];os.environ['PYTHONPATH']=os.pathsep.join([p,os.getcwd()]);r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.discover('portable_runtime'));sys.exit(not r.wasSuccessful() or bool(r.skipped or r.expectedFailures or r.unexpectedSuccesses) or r.testsRun!=175)"
```

The command expects the 175 runtime tests for this revision and rejects skips, expected failures and incomplete discovery. The expected count is not an execution result. The specification and library fixtures are verified separately above. It is a local fixture check, not a release verification receipt. A real GitHub read additionally needs an independently approved host configuration and existing authorized GitHub CLI login. The runtime does not issue its own grants or automatically clear uncertain execution claims.

## 5. Review the outcome

Distinguish PASS, FAIL, NOT_RUN, UNVERIFIED and BLOCKED. Check the actual source identity, expected checks and retained evidence. Do not treat a partial result as whole-task completion. Reconcile uncertain side effects before retrying. Only the optional bounded Python test adapter is provided; arbitrary dispatch and automatic replay are excluded.

See [publication requirements](PUBLICATION.md) before distributing any copy.
