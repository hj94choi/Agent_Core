# Optional Runtime

Standard-library Python 3.10+ utilities for a cooperating, authorized executor. The Specification and project-native checks remain sufficient for ordinary work. Runtime is not a scheduler, an authorization source, a mandatory dependency or a hosted-chat interceptor.

| Module | Function |
| --- | --- |
| checkpoint.py | Exact task state, history, scoped recovery and cooperating local/Git stores |
| command_guard.py | Independent review pins, exact inputs, typed parameters, scope checks and verification planning |
| __main__.py | Explicit JSON CLI, context identity reuse, reviewed artifact transport and Git checkout planning |
| windows_pilot.py | Restricted synthetic Windows fixture adapter, not production dispatch |

From the distribution root, `python -B -m Runtime --help` lists the CLI. JSON payloads use checkpoint.raw() canonical encoding. Review pins must originate independently of drafts; hashes bind identities, not authority or truth.

- source-plan: independently reviewed source inventories and review/current pins; optional verification inventory bound by observation-pin returns RUN, REUSE, NOT_SELECTED, pending checks and next action. Unknown inputs or environment invalidate reuse. Mandatory acceptance remains binding. If metadata is unavailable, use ordinary project verification, not user-built inventories.
- context-plan: current_blob, retained_blob and text. Reuse only actually retained verified canonical text matching independently observed current blob identity. Missing/changed content requires retrieval; supplied bytes must match Git blob and version. Results contain identity metadata rather than duplicate text.
- guard-render --delivery: exact independently reviewed PowerShell .ps1, CMD .cmd/.bat or Python .py UPDATE/VERIFY files with original runtime and parameters. ARTIFACT_READY means byte transport, not execution approval or native acceptance. Never substitute an interpreter around a denied policy.
- git-switch-plan: verified absolute --root and independent --review-pin over root_digest, source_branch, source_head, target_branch, target_head and partial_ref. Target commit must be locally present and independently approved. partial_ref is null unless an independently reviewed original attempt establishes the exact partial transition and scope. The plan describes pinned local checkout without tracking guesses; it does not fetch, alter refspecs, reset, stash or discard changes. The executor re-observes current state, applies existing locking/authority and review, uses exact argv in the verified root and independently reconciles exit, HEAD, branch, index, worktree and effects. Do not use this route if upstream tracking is required. Read-only Git failures report stage, reason and exit code if available. Normal collision protections remain binding.

- checkpoint-save / git-event-plan: a completion event, removal of pending checks, or transition from a pending/unknown attempt to SETTLED requires independently verified observations bound to the old record, proposed record and exact source. Supply the observation and --observation-pin, --now; settled_checks must map each removed item to a PASS evidence_ref present in the proposed evidence_refs; preserve prior evidence. Completion requires completion_ref; effect settlement requires AFTER_EFFECT and the matching effect_ref. The legacy git-plan keeps ordinary start/save/select operations but refuses these settlement changes; use git-event-plan instead. Pins alone do not establish truth. The low-level transition API retains its existing compatibility contract and is not a substitute for event settlement. No automatic dispatch or hosted enforcement.

Native guard-run CLI remains restricted to eligible POSIX Python verification with durable pending attempts; child exit is not independent effect settlement. Windows adapter is synthetic-only. Production Windows dispatch, shutdown, deployment and automatic hosted-chat invocation are not established. Preserve original protected revisions and acceptance contracts.

Focused tests: `python -B -m unittest -v Runtime.test_git_switch_plan Runtime.test_delivery_cli`. Fixtures use disposable repositories or synthetic inputs; do not infer production acceptance. Reuse applicable prior evidence and run affected and mandatory checks.

### Live execution observation

The existing guard-run accepts optional --progress. Stdout remains one terminal JSON result; stderr reports observed PID, elapsed time, process completion (not test completion), log byte count and time since log activity at bounded intervals. ETA stays UNKNOWN. A quiet log is not proof of a stalled test, and no fixed total timeout or forced termination is introduced. The child exit code is distinct from independent effect settlement. On interruption the claimed attempt stays unresolved; preserve the actual observed code if known, safe exception type, stage, PID and log bytes, and reconcile before any retry. A caller must enforce its original authorized deadlines, GUI test contracts and terminal/descendant acceptance; this is not a generic Windows modal monitor.
