# Feedback guide

[Quick start](../QUICKSTART.md) · [Command reference](../QUICKSTART.md#command-reference)

## Core Desk

Windows users with Git on PATH and Python 3.10+ including Tk can open `Core_Desk.cmd` from the checkout. On other supported Python desktops run `python -I -B Tools/core_desk.py`. No installation or elevation is requested. Use only a trusted, idle Git workspace and trusted private local directories.

1. **프로젝트 열기** (Ctrl+O) selects a project. **진단** (F5) checks HEAD, staging and working files. **커밋 검증** compares HEAD with its first parent for file loss. A missing parent stays unverified. Neither action executes project tests.
2. **선택 백업** copies explicitly selected working files to a new backup in a separate folder. Preserve that folder including its local path list and digest in `backup.json`. Keep the original private backup trusted. The digest cannot authenticate a replacement of both data and manifest.
3. **복구 미리보기** opens that manifest. Confirm the missing paths. **복구 실행** rechecks the preview, refuses conflicts and writes only missing files. Inspect both sides if interrupted. Permissions, staged-only changes and ignored files need separate protection.
4. **기록 연결** in the footer selects an existing approved private directory outside the checkout for the current session. **다음 점검** shows what to check next. **요약 복사** replaces the clipboard with the displayed summary only. Reconnect the same directory for later sessions. **연결 해제** keeps the files.

## Respond to corrections

Apply [FBK-040](../Specification/SPECIFICATION.md#15-improvement-fbk) to the first report, including complaints embedded in another request. Reconcile the original outcome and any missed handling before ending the response. A simple question can be answered directly. A chat host that loads only the rules relies on the executor to do this. Updating this repository does not change another host's settings.

### Choose guidance by task

The [project hook](#optional-local-codex-check) selects a reminder on each eligible user message. No mode name is needed. A request to pause, stop or only explain keeps its existing handling. A correction keeps its review record. The selector changes only the guidance sent to the assistant.

| Scope | Typical request | What to focus on |
| --- | --- | --- |
| Light | Translate a sentence or calculate from supplied values | Answer directly and check the requested output. |
| Normal | Edit a file or update a setting | Make routine choices within scope and check the change and existing behavior. |
| Thorough | Resume work, investigate a regression or coordinate projects | Resolve available steps and reconcile earlier outcomes, omissions and regressions. |
| Strict | Publish a change, delete data, spend money or change permissions | Check authority, target, evidence and recovery before acting. Verify the effect. |

For example, “Translate "git push" into French” asks for words. “Translate "git push" and execute it” also asks for an external effect. The latter gets strict guidance. This never grants permission to push.

**For an executor that already retains verified Core rules**, pass the current request through standard input to select a per-task supplement. Pin the reviewed revision and run from the matching trusted checkout. Avoid putting private task text in command lines or logs.

```sh
python -I -B Tools/core.py instructions --ref REVIEWED_COMMIT --task-stdin < request.txt
```

Use the returned text for this task only. Strict selection keeps the original starter and adds a design reminder for interface tasks. Without the flag, `instructions` still returns that starter. The selector handles common Korean and English cues. Unclear follow-ups get thorough guidance. Long inputs above 48,000 characters select strict guidance and inputs above 192,000 bytes are rejected. For missing context, unsupported language or uncertainty, keep the full rules. A trusted caller can raise the minimum in [the Python interface](../Agent_Harness/task_scope.py), for example `instructions(prompt, starter, minimum="strict")` during a deployment.

**All scopes retain the same requirements.** Check applicable sources, safety, approvals, verification and completion independently. Continue authorized work without asking for the same approval again. If the actual operation is more consequential than its wording suggests, apply its full requirements. Neither the hook nor the selector performs the requested operation. Updating a checkout does not replace an independently installed adapter or change a chat client's saved instructions.

Run `python -B -m unittest Tools.Tests.test_task_scope Tools.Tests.test_feedback_hook` to exercise mixed requests, quoted commands, corrections, limits and starter selection. Model timing and user intervention depend on the host. These tests verify routing and boundaries.

### Optional local Codex check

A trusted local project can add an independent check through [Codex hooks](https://developers.openai.com/codex/hooks/). With the trusted Python interpreter and a reviewed, stable Core checkout, generate the two handlers for one authorized Git root and an existing private observation directory outside it.

```sh
python -I -B Tools/core.py feedback-hooks --repo PROJECT --observations PRIVATE_DIR
```

The command prints JSON. It does not write configuration or start a session. Review the absolute paths and Python command for the local shell (POSIX shell or Windows PowerShell). Merge only these entries into the trusted project's `.codex/hooks.json` without duplicating existing handlers. Keep machine paths private. Review trust in the host before use. Only enable where one additional review within the current turn is authorized. Check the installed handler with a disposable Git project before relying on it.

- `UserPromptSubmit` supplies the semantic check on each in-scope message. Explicit stop requests take priority. Common correction cues also open a local `reported / REVIEW` observation before any response. A trusted adapter that already recognizes a report may set the boolean `correction_report` in the input event, independently of these cues. Standard Codex events do not require this field. The hook uses the checkout HEAD, never a claimed fix. It does not post to Git or invoke a model.
- `Stop` looks up that project and turn even if HEAD changed. When a flagged answer appears to lack a cause, action and result or concrete blocker, it asks the host to continue once. An active continuation gets only a warning. This may use host allowance. Wording can suppress a reminder but never changes an observation to PASS. Verify and settle the issue in its existing authorized record.
- A direct request to run checks can trigger a one-turn reminder if the answer hands routine testing back to the user. It grants no permission. A real access limit or pending decision still applies. A neutral status question alone should not count as a correction. Treat automatically detected reports as leads when measuring actual user interventions.
- The hooks read event JSON from standard input (up to 1 MiB). They do not read transcripts or persist message text, replies, session names or paths. They use the existing bounded project observer below. A repeated event in the same turn counts once. Related hints across revisions do not prove a common cause. Storage or input errors surface as UNVERIFIED. A cue can miss reports or flag examples, so the rule applies independently of the cue list.

#### Optional check for changed turns

Use only in a trusted Git project with a reviewed, offline check that is safe to repeat. Project code and its tests can run with the hook process's permissions. Review the command, interpreter, repository and configuration first. Keep the default feedback hook when this is unsuitable. Nothing is installed or trusted automatically.

```sh
python -I -B Tools/core.py feedback-hooks --repo PROJECT --observations PRIVATE_DIR --check python -B -m unittest discover -s tests
```

Replace the example with the project's approved argument list. Review the generated pair in the host's hook manager (`/hooks` in Codex). Use one pair in place of the original feedback handlers. Do not add a second Stop handler for this check. The equivalent single-event command reads JSON on standard input.

```sh
python -I -B Tools/core.py completion-gate --repo PROJECT --state PRIVATE_DIR -- python -B -m unittest discover -s tests
```

The submit event records a Git fingerprint. Stop compares HEAD, staged entries, status and dirty file content including new unignored files. Ignored files are outside this comparison. There is no staging. A changed turn runs the fixed command. Exit zero needs a positive unittest count with OK and no skips, or a trusted wrapper that prints `CORE_CHECKS=N` with the actual positive count. Route diagnostics to a private location outside the project. The hook does not relay command output.

A nonzero exit requests one correction. Repeated failure produces a warning. A successful check adds no message. Feedback reminders remain independent. Missing evidence, a timeout, concurrent changes, an unsupported file or more than 256 MiB of dirty input produce UNVERIFIED. Explicit stops and limited requests take priority. State in `project-checks.sqlite3` holds digests and outcomes. Keep it private.

Before relying on this option, use a disposable repository to confirm the host actually runs both events, requests one correction after a failing edit and stays silent after a passing edit. A CLI simulation alone does not establish this.

#### Check Unicode in a Windows test runner

A private Windows CPython runner that copies selected extensions needs `unicodedata.pyd` to run the feedback checks. The [staging helper](../Agent_Harness/feedback_runtime.py) copies only that extension from the running interpreter's `DLLs` folder. It does not configure the host or start a process.

Use a fresh, host-owned directory before granting the isolated runner access. Keep the reviewed SHA-256 for the original build. For a newer release **already supported by the host**, the [Windows release helper](../Agent_Harness/feedback_release.py) can supply a new digest automatically on each run.

```python
from Agent_Harness.feedback_release import verified_unicode_digest
from Agent_Harness.feedback_runtime import stage_unicode_extension

# The host has already checked the version floor, ABI and standard library.
expected = verified_unicode_digest(runner, cache_root=trusted_package_cache)
stage_unicode_extension(runner, expected_sha256=expected)
```

- Supply a resolved local Windows installer cache from trusted host configuration. Never take paths, versions or hashes from the project. Keep the original build on its fixed digest and reject downgrades.
- This supports standard Windows x64 CPython releases with one matching cached `lib.msi`. The helper uses [offline Windows signature validation](https://learn.microsoft.com/en-us/windows/win32/api/wintrust/ns-wintrust-wintrust_data), a pinned issuer and root, and the same Python Software Foundation signer for Python, the installer and its reference extension. It reads the exact release's embedded cabinet with [read-only Windows Installer access](https://learn.microsoft.com/en-us/windows/win32/api/msiquery/nf-msiquery-msiopendatabasew) and runs the system `expand.exe` for one file. The reference digest is temporary.
- Missing cache, unfamiliar signing chain, ambiguous release, changed bytes or any other preparation failure must stop the check. Discard the runner and report the result as unverified. Do not save a digest derived from the installed extension or retry with relaxed checks.

Keep isolation flags and access controls unchanged. Confirm an import and normalization assertion in the isolated process. Check that an incorrect assertion fails and a different signed release cannot supply the digest.

### Check unfinished requests

The [item detector](../Agent_Harness/feedback_items.py) separates named corrections and simple task lists. The [follow-up check](../Agent_Harness/feedback_scope.py) compares the reply with those items individually. For example, a verified fix for A cannot settle a missing B just because both were in one request. A standalone continuation follows the latest task in the same session and directory. Only an explicit request for earlier unfinished work can reach past it to a pending request. Each carried item stays linked to its source. A new assignment, a complaint about repeated prompts or a mention of earlier work cannot import those items or settle them by reusing a name. See [separate tasks in one session](Delivery.md#separate-tasks-in-one-session) for hosts that register delivery plans. Check the original instructions for their names and limits. A separate question does not resume a job.

Report each change with its check. For example, after merging a PR into main, name both and compare the merged tree with the tested tree. A merge announcement alone lacks that check. A concrete blocker explains the current gap while keeping the item open for follow-up. A zero pending count cannot prove completion or invalidate a verified result. A later failure reopens the affected item.

Explicit delegation can trigger a reminder when a reply offers to finish already authorized work later. A request to cancel clears these reminders for that conversation and directory. Required approvals, explicit limits and stop requests still take priority. The check never grants permission or repeats a prior operation.

Only keyed item fingerprints, anonymous conversation and turn identifiers, and reminder flags are kept in a separate local table, bounded to 256 entries. No transcript is read. A lost or expired entry, changed working directory, unfamiliar name or phrasing can miss a connection. A reminder is a cue to check the original request. It cannot certify tests or outputs. Verify the saved artifact with an appropriate project check before claiming success.

## Learn from project work

Use existing results when an ordinary task exposes a failure, repeated manual step or missed target. Record the smallest permitted reference with the observed scope and compare the next relevant outcome. Keep private and local-only material within its authorized boundary. One report cannot establish a common cause.

For one deliverable with a known acceptance check, [assess the project result](Results.md#assess-a-project-result). For recurring problems across revisions, use the local observer below.

The optional [local observer](../Agent_Harness/feedback.py) runs without a model or network. Without a selected folder, the normal project commands write no observation database. With a folder connected, Desk records subsequent diagnoses, commit checks and recovery outcomes. For an existing scoped unit audit or project verification, the executor can add `--observations PRIVATE_DIR` once to its invocation. A storage problem is reported separately from the original outcome. Read the summary before the next related change without rerunning checks.

```sh
python -B Tools/core.py verify --repo PROJECT --observations PRIVATE_DIR
python -B Tools/core.py feedback --repo PROJECT --observations PRIVATE_DIR
```

Repeat `--repo` on the feedback command only for specifically authorized comparisons in the same data boundary. Cross-project results indicate shared categories to investigate. Only local or native observations with problems contribute. No repository discovery, project upload, policy change or scheduling occurs.

Existing build and update adapters can use the same optional interface at a known milestone. Provide the exact Git commit, a stable existing receipt identity, a workload including relevant environment and configuration, and controlled symptom identifiers. Count additional user actions only when observed. Leave unknown values unset.

```python
from Agent_Harness.feedback import observation, record

event = observation(project, commit, "update", result, proof=receipt_id,
                    origin="native", workload=installed_version_and_host_profile,
                    symptoms=observed_issue_codes, elapsed_ms=measured_ms,
                    interventions=extra_user_actions)
report = record(project, private_directory, event)
```

The local SQLite file keeps up to 256 distinct observations per resolved checkout path. Use separate locations when reusing a path for another project. Keys include host, interpreter, origin, category and workload. Retained data includes commit IDs, categories, outcomes, digests, optional times and intervention counts. Keep the file private. File names, individual test names and logs stay out of the database. At most 128 distinct symptom digests per observation are used. Recurrence needs the same symptom at two different commits in the same group. A later pass leaves previous evidence intact. Timing is the median of measured successful samples only. Unknown effort differs from zero. Summaries guide review, never replace the original evidence or authorize an action.
