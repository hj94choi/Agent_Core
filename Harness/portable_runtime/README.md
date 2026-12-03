# Bounded host runtime

This is an optional bounded library and runtime component, not an installed service or automatic ChatGPT/Codex hook. It is optional and separate from the policy library.

## Host prerequisites and authority boundary

Use a reviewed distribution checkout, Python 3.10+, local Git and an already installed GitHub CLI with an existing authorized github.com login. No installation, login, token retrieval, permission escalation, remote write or fetch is performed here. The current adapter supports exact HTTPS github.com origins and named branches only; local Git SHA-1 and the remote branch SHA must agree for new reads and runs. Other providers and offline fallback require separate adapters. GitHub pull permission is necessary but does not authorize local code execution.

The trusted operator or independently authorized host service must provision and protect the host directory, all ancestor directories, executable installations, current grant and settlement records, journal, and local Git metadata. Keep the host directory and journal separate from all candidate checkouts. Do not give candidate code or an untrusted model authority to edit these records. The adapter checks exact record contents and regular file identity but does not establish filesystem ACL protection, a signed grant, or process containment. Do not use it as a security sandbox or run untrusted code. Never generate a grant just because a request exists.

## Records

All input files are UTF-8 JSON. Duplicate keys and unknown fields are rejected at the record boundary. The following field lists describe the private operator contract; they are not grants or deployment defaults.

| Record | Required fields |
| --- | --- |
| host.json | host_id, git (absolute executable), gh (absolute executable), journal (existing absolute directory), canonical |
| grant.json | grant_id, host_id, action, request_sha256, active, expires_at (UTC Unix seconds as integer) |
| Read request | profile, kind, task_id, bindings, allowed_sources, target, user_context |
| Regression request | plan, policy |
| Regression plan | task_id, attempt_id, host_id, source, files, tests, python (exact current interpreter), policy_sha256 |
| Policy receipt | binding, path, blob, version, rule_ids, sections_sha256 |
| Recovery request | plan (original policy-bound regression plan), observation |
| settlement.json | observation, settled, grant_id |

All cooperating independent authority writers must acquire the same stable OS lock in the host directory (`.controller-lock`, using the coordination module's `_controller(host_directory)` context manager) before replacing or modifying host.json, grant.json or settlement.json. Do not delete the lock file or acquire the journal controller lock while holding the host lock. The recovery controller holds this host lock through its last authority/settlement observation and claim archive. The final successful observation under the host lock is the authorization point for that recovery transition. A grant that is expired, revoked or changed at that observation, or a missing or changed settlement, blocks archive and retains the active claim and any existing receipts. A cooperating writer cannot commit a revocation while the host lock is held; a failed lock acquisition is not a completed revocation. A grant that expires after the final successful observation does not invalidate that already authorized transition solely because the filesystem rename completes later. This is not an atomic wall-clock expiry guarantee at rename, and unrelated writers that ignore the lock are outside the contract. Record a revocation request separately from its completed record update. A retained exact receipt can resume only with the same currently valid grant and freshly verified settlement. If that grant is no longer usable or a different grant ID is required, preserve the claim and receipts for separate operator reconciliation; do not overwrite receipts, automatically release or replay execution. Low-level callers of recover_recorded must provide an equivalent finalization lock and cooperating authority writers to obtain this serialization guarantee.

The independently protected host canonical object contains alias, root, origin, ref and path. Read and regression requests cannot substitute another canonical source. The revision is independently observed against both the exact local commit and remote branch, not supplied as authority by the caller.

A profile contains canonical (alias/path pair), standards_repo, standards_prefix, projects (alias and path-list pairs), and private_context (separate alias/path pair or null). Each source binding contains alias, root, origin, ref and revision. Each regression file contains path, blob and size. Test IDs must match the sorted static inventory. Recovery observation contains claim_id, plan_sha256, terminal_sha256, state and host_id. The request digest is SHA-256 of the ASCII canonical JSON serialization with sorted keys, separators comma and colon, ensure_ascii enabled and NaN rejected; see host_entry.digest. The independent authority must check the entire request before issuing the exact digest. Missing, changed, expired or revoked authority blocks the action.

## Entry points

Run only from a reviewed checkout, from the Harness directory, using the included harness package and portable_runtime module directory. Set PYTHONPATH to precisely those two absolute roots for the existing Python interpreter, then use:

```sh
python -B portable_runtime/host_entry.py read --host <trusted-host-dir> --request <approved-request.json>
python -B portable_runtime/host_entry.py run --host <trusted-host-dir> --request <approved-request.json>
python -B portable_runtime/host_entry.py recover --host <trusted-host-dir> --request <approved-recovery.json>
```

The placeholders must be replaced; do not run against an unreviewed environment or create approval records from these examples.

- **read:** verify remote repository pull permission and branch identity before/after actual local committed-file reads; check canonical version and selected required rule IDs. CLI returns identities/version/IDs only. A code-task read without private context also returns a private policy_receipt and policy_sha256; this records evidence, never grants execution authority. Trusted in-process consumers can use Host.read_documents to obtain documents and selected policy text. No automatic prompt injection is established.
- **run:** approve the exact manifest, interpreter, test inventory and canonical policy receipt using a distinct run grant. Bind plan.policy_sha256 to the receipt digest. Verify actual committed canonical bytes, code-task rule IDs and section digest at preparation, immediately before dispatch and during settlement checks. A changed ref, substituted canonical source, missing rule category or mismatched receipt blocks dispatch or acceptance. The plan/journal identity includes the policy digest. This verifies canonical identity and rule selection, not semantic compliance with every rule, complete engineering/private context or containment. The coordinated controller retains a dispatched claim when actual process/side-effect settlement is unverified. A test-stage PASS is not overall operational PASS. The current CLI does not automatically establish quiescence or release completed executions.
- **recover:** only an independently established, exact terminal settlement record and current recovery grant can authorize archival. Recovery verifies the original local commit and repository identity and current remote pull permission, not equality with a moving branch tip. New execution still requires exact current local and remote refs. The final recovery observation checks authority and settlement again under the cooperating host lock. If an exact recovery receipt was previously written but archival was interrupted, the same still-valid grant and freshly verified settlement can resume that archive without overwriting the receipt or replaying execution. Partial or conflicting receipts remain blocked. Uncertain dispatch is not automatically replayed or released. A new attempt is a separate authorized task. Existing result and receipts remain unchanged.

Exit 0 denotes accepted read or recorded recovery release (or accepted overall run, if a future settlement provider permits it); exit 1 denotes non-accepted result, exit 2 denotes blocked input/observation. A retained claim is not a request to delete the journal. Reconcile it before any new attempt. No process killing, credential disclosure, policy override or arbitrary shell dispatch.

## Verification status

The prior distribution candidate completed all 106 runtime fixture checks on isolated Linux CPython 3.13.5, with no skips and exit 0. An earlier 101-method inventory also has maintainer-reported Windows synthetic verification. These results apply to the tested inputs only. Changes to executable inputs require new applicable regression evidence. The fixtures use real temporary Git repositories, actual unittest subprocesses and host JSON records, with substituted GitHub responses/CLI transport. A separate supervised Windows pilot verified actual authenticated reading, a single trusted test dispatch, retention of the execution claim, external process observation and separately approved recorded-terminal recovery. This limited pilot does not establish protected host deployment, automatic authority issuance, general effect settlement, unattended operation or authenticated execution on other platforms.

## Independent runtime review

The runtime and its tests can be evaluated with just the runtime module directory and the projected Harness policy/context modules. No private export generator, manifest, operational project adapter, owner-specific configuration or credential is required for synthetic fixture tests. Runtime code still requires a trusted host for actual GitHub authentication, authorization and effect settlement. In this reviewed layout, place the projected `harness` package and `portable_runtime` directory under one parent, set PYTHONPATH to that parent and the portable_runtime directory, and run unittest discovery in portable_runtime. Inspect the test inventory for the exact revision being adopted. Verify the exact revision and environment you intend to use; prior fixture evidence is not acceptance of another installation. A staged copy is not a public release.
