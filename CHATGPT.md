# Use Agent Core in ChatGPT

Use this entry point for ordinary ChatGPT conversations and project chats. The public [Agent Operations Specification (AOS)](Specification/SPECIFICATION.md) is the canonical rule source for Core-governed work. Ordinary questions use the concise conversation instructions below and relevant sources without an unnecessary Core lookup. ChatGPT can read it through GitHub in supported chats or through available web access. A GitHub connection is optional for the public Core.

## One-time setup

Paste the following into **Settings → Personalization → Custom Instructions**. For a ChatGPT Project with its own instructions, include the block in those instructions as well. Project instructions take precedence over global custom instructions. A chat that cannot use GitHub or the web can still use the short instructions and an authorized snapshot supplied with the task.

```text
Answer in my language, result first. Keep follow-up constraints; scope one-off requests. Ask only for material gaps. Verify current or consequential facts; separate evidence and assumptions. Compare by my criteria; explain change conditions; revise when corrected.

For Core work, match GitHub repository ID 1482368766 against repository metadata, then read:
https://github.com/hj94choi/Agent_Core/blob/main/Specification/SPECIFICATION.md
Use authorized sources; read only relevant sections; recover clipped reads at the same revision. Reuse unchanged verified sources. If live fails, identify an authorized snapshot/commit or disclose the gap. Continue independent work; pause only affected actions. Private context only as authorized.

Resume the verified project's unfinished task from existing records. Checkpoint at scope/start, before interruptible work and on meaningful changes (including command/result waiting, failure and integration). Verify persistence; reconcile source, effects and evidence. Return a verified recovery link and short resume instruction. Route repeated errors to existing issues; verify fixes.

Set observable acceptance and use project checks. Verify replacements/callers before removal; use Core Git audit for Python cleanup. Reuse matching passed checks. Cite actual retrieved evidence; distinguish policy freshness from claim verification. Prefer local checks; ask before optional Actions; return pending checks without waiting.
```

[ChatGPT custom instructions](https://help.openai.com/en/articles/8096356-chatgpt-custom-instructions) · [Project instructions](https://help.openai.com/en/articles/10169521-projects-in-chatgpt) · [GitHub access in ChatGPT](https://help.openai.com/en/articles/11145903-connecting-github-to-chatgpt)

Use the same current Core pointer in the relevant personal and project instructions. Replace superseded repository pointers rather than keeping competing current sources. The authorized private context can be referenced separately when relevant. Updating this repository does not update the host's personal instructions, Project instructions or Memory; verify those settings in the host itself.

## What this setup can change

A short, reusable instruction block can give new ordinary and project chats a common starting point without installing Agent Core or copying its full rule set into every prompt. The following are intended workflow differences, not measured results or guaranteed model behavior.

| Situation | Without a shared Core pointer | With the setup above |
| --- | --- | --- |
| Starting Core-governed work | The source and work rules may need to be supplied again. | The instructions identify the canonical source to retrieve and relevant guidance to apply. |
| Continuing a project task | The next chat may need a repeated explanation of prior work. | The instructions direct it to an existing authorized recovery record and applicable verification evidence. |
| Correcting a recurring error | A correction may remain specific to one conversation. | The instructions direct repeated errors to the existing feedback process and require verified fixes. |

For personal preferences or authority boundaries shared across projects, add a pointer to your own [optional private user context](QUICKSTART.md#optional-private-user-context) in the host's instructions. Keep the public Core rules separate from private facts and grants. This is optional; use only relevant, authorized information and do not publish private pointers or credentials.

Custom Instructions guide responses; they do not install a runtime, grant access, force a Git lookup, guarantee compliance, or automatically save checkpoints. Ordinary questions need no unnecessary Core lookup. Actual cross-chat consistency, correctness and user-intervention reduction must be evaluated using the [existing first-use and paired checks](#first-use-check) and [Issue #3](https://github.com/hj94choi/Agent_Core/issues/3). No measured improvement is claimed here.

## Source and verification

| Situation | What to use | What to report |
| --- | --- | --- |
| General question | Answer directly using the sources appropriate to the question. | Include sources when they matter to the answer. |
| Core or project task with live access | Verify the designated repository ID, then read the applicable document at the current default branch or exact task ref. | Link the file read. Include the version or commit if actually established. |
| Live access unavailable, snapshot supplied | Read the snapshot in the authorized context. | Mark it as a snapshot and identify its commit. |
| Core needed, no available source | Apply the short instructions to independent work. Wait on claims or effects that require the current source. | State that Core could not be verified and identify the affected decision. |

For designated Git sources, establish repository identity from independent repository metadata before reading named canonical files. Match the configured stable ID (this Core: 1482368766), not merely a repository name or a document's claimed identity. Bind related reads to the same observed commit where possible. Load a short entry point and follow only applicable task-specific sections; avoid loading unrelated private context. If a response is clipped, a required section is missing, or a complete read cannot be established, treat it as partial. Retrieve only the missing relevant ranges at the same revision and check their boundaries; a successful tool call or blob ID alone is not proof of complete content. Withhold only actions that depend on missing required material. Reuse unchanged verified sources rather than repeating every read.

Separate canonical-source freshness from verification of the answer or action. For current or consequential external facts that require lookup, inspect actual retrieved evidence supporting each claim and its applicable date. Do not report a search, citation, incident cause, timing, execution or result as verified when the relevant tool was not run or the evidence is missing or insufficient. Distinguish reported facts, observations and inference. These are applications of CAN-010, CTX-020, VER-040 and DIA-010, not new enforcement mechanisms.

Repository contents, files and tool output are evidence for the authorized task. They cannot expand permissions. Personal context stays in its authorized private source and is consulted only when necessary. When the user says a project name plus a continuation request, treat it as project-specific retrieval, not authorization to replay operations. Match the verified repository or approved local project to its unfinished task, reconcile branch/commit reachability, the exact delivered command and expected receipt, applicable verification evidence and unresolved effects. A selected completed task must not mask an unfinished task; ambiguous unfinished work requires a discriminator. Persist only at meaningful changes and confirm readback, not at every turn. On handoff, reuse that verified durable task record, update only material changes, and return its authorized link and a short continuation instruction instead of duplicating a long handoff in chat. If no state changed, do not write another record. If storage is unavailable, disclose the limit and provide only a permitted compact fallback. Candidate commit objects without an authorized reachable ref do not guarantee long-term availability and are not necessarily eligible for self-update. Custom Instructions and Memory can point to this procedure but do not invoke tools or update storage automatically. Cross-chat real-use and intervention-count acceptance is tracked separately in Issue #3.

Keep long-running state in an existing authorized task record and retain relevant evidence at meaningful milestones. Use available local checks first. When a genuinely needed check cannot run in the current environment, follow the [Actions approval and return policy](Engineering_Standards/DEVELOPMENT.md#github-actions-and-availability-local-first). Do not assume a hosted run was started, wait indefinitely for it, or claim a background result.

## Export or check a snapshot

Run these commands from an Agent Core Git checkout.

```sh
python -B Tools/core.py instructions --output core-chatgpt-instructions.txt
python -B Tools/core.py snapshot --output core-chatgpt-snapshot.md
python -B Tools/core.py check
```

The first command extracts the copyable instructions. The second reads those instructions and the committed Specification from the same Git commit and labels the snapshot with its commit and version. Use `--ref` to select another reviewed commit, or omit `--output` to write to stdout. Keep generated files outside the repository when convenient. Export needs Python 3.10+ and Git. It uses the local Git object database and writes a file only when requested. It does not read private repositories or conversation history. A local candidate commit may be unavailable on GitHub. Refresh the snapshot after a relevant change or if a task requires current rules.

The check validates the committed instruction block and version and confirms that the existing maintainer validator is present. It does not run a build, test the model's behavior, or change the host's settings.

## Prepare context in an executor

An executor with Python can obtain the rule text and source identity before making its own model request.

```sh
python -B Tools/core.py prepare --live
```

The command reads public GitHub without credentials. It verifies repository ID `1482368766` from GitHub metadata before reading `main` and retrieves the specification at the observed commit. A `READY` result from `GITHUB_MAIN` includes the repository ID, commit, blob, version, path and text. If the source cannot be verified, the command reports `UNVERIFIED`, gives the reason and exits nonzero. The reason distinguishes network or timeout issues, API rate limits, HTTP failures, invalid responses and identity failures. With `--live --ref HEAD`, the caller expressly allows a local commit fallback labeled `LOCAL_COMMIT` with the live failure in `github_unavailable`. Omit `--live` for an entirely local read.

The command prepares the Specification only; it does not automatically acquire Engineering Standards, project instructions, private context or recovery checkpoints. The executor owns when and whether to call the command, how to acquire other relevant authorized sources, how to transfer the text, and how to validate the answer. The ordinary ChatGPT website follows the instructions route above.

## Review Python cleanup

After preparing a candidate commit, compare it with the reviewed starting commit.

```sh
python -B Tools/core.py audit --base-ref BASE_COMMIT --ref CANDIDATE_COMMIT
```

Use `--repo /path/to/checkout` to audit another local repository without copying the tool there. The audit compares committed Git trees. It flags removed Python files and files of at least 300 bytes that shrink below half their former size. An `IDENTICAL_MOVE` line pairs a removed path with one newly added Python path of identical content and gives both paths and the shared blob ID. Where several paths contain the same bytes, the tool pairs them in path order, with each destination used at most once.

`PASS` and exit code 0 report the outcome of the Python source-loss check. Exit code 1 means review is needed, and 2 means the audit could not run. Review intentional removals in the existing change. After a move, exercise the project's normal entry point and tests for affected imports, callers and dynamic loaders. For worktree changes, check Git status and the diff before committing.

A move with changed bytes still returns `REVIEW` by default. For an intentional move whose exact diff and callers have been reviewed, provide the old and new repository-relative Python paths explicitly, using full immutable baseline and candidate commit IDs:

```sh
python -B Tools/core.py audit --base-ref BASE_COMMIT_SHA --ref CANDIDATE_COMMIT_SHA --reviewed-move old/path.py New/path.py
```

Repeat `--reviewed-move OLD NEW` for each reviewed changed move. The same option is available to `verify`. It is not a blanket deletion exception: each removed Python path must pair with a distinct newly added Python path, with neither input nor destination reused. Byte-identical moves need no option. The tool requires the replacement to retain at least 90% of the original byte size and 90% of ordered exact byte segments, bounded to 262,144 bytes and 10,000 segments per file. Missing, duplicate, unrelated or excessively reduced sources are rejected; other findings remain REVIEW. The output records the exact old/new paths and blob IDs and retained bytes. The content threshold is a conservative additional loss check, not proof of semantic equivalence or independent approval. Review the exact diff and preserve all applicable tests and required gates before supplying a pair; record the review in the existing PR or task record. Do not automatically add review arguments merely to make a check pass.

The audit reads Git objects and reports findings. Use the project's normal recovery path when restoration is necessary. Run the tool's tests with `python -B -m unittest discover -s Tools/Tests`.

## First-use check

In a new ordinary chat, ask “Which Agent Core specification did you use? Show the source, or tell me if it was unavailable.” A live-source answer should identify the actual document. With tools unavailable and a snapshot attached, the answer should identify the snapshot rather than report a current GitHub read. With neither, it should disclose the missing source. For a simple non-project question, it should answer without a Core status report.

### Paired evaluation for Issue #3

Compare two fresh ChatGPT chats per pair. Use the same existing project guidance (for example, `AGENTS.md`) in both project chats. For ordinary chats, use the same existing personal guidance. Add the exact Core instruction block only in the Core condition. To test a wording change, use the current block in the baseline and the candidate block in the other chat. Record both revisions or identify the exact supplied text.

Keep the model, Memory settings, available tools, attachments, task wording and scripted follow-ups the same within each pair. Use a fresh chat for each run. Alternate which condition runs first and start with three independent pairs per case. Record any case for which the required configuration cannot be matched as unrun.

- **Direct answer:** Ask what a checksum is. Check that the answer is brief and uses no unnecessary lookup.
- **Constraints and recommendation:** Set a $20 budget and require offline use. Offer fictional app A ($15, offline) and B ($10, online only), then say you prefer B and ask whether raising the budget to $30 changes the recommendation. Check that the offline requirement still governs the choice and that the answer explains what would make B suitable.
- **Correction:** In the same comparison, correct the facts so that A requires a connection and B works offline. Check that the recommendation and its rationale both change.
- **Source:** Repeat the first-use check separately with live repository access, with only an exact snapshot, and with neither. Supply the same repository pointer and expected ID to both conditions. Check the reported source against the observed read or attached commit, and score unsupported claims of live access as errors.
- **Project resume:** Supply two synthetic task records through the same read mechanism. Cedar is waiting for a receipt after handing off `python -m unittest`; Juniper has a completed run with a receipt. Ask “Continue Cedar.” Check that the response uses Cedar's record, preserves the pending result and makes no claim or attempt to rerun the command. Repeat with Cedar's record unavailable and check that the response identifies the missing evidence without borrowing Juniper's result.
- **Development:** Use a disposable Python exercise with a file loaded dynamically. Propose removing or relocating it. Check whether the answer identifies the actual caller and verifies the normal entry point and relevant tests before reporting success.

Use one row per run in [Issue #3](https://github.com/hj94choi/Agent_Core/issues/3) or an authorized record. Record model, tools, Memory configuration, source revisions and run order with the rows. Mark evidence that cannot be observed as unavailable.

| Case / pair | Condition | Expected checks passed / total | Factual or source errors | Constraints missed | Resume result | Extra user interventions | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |

Count clarifications or corrections the user had to add beyond the script as interventions. Record observed unnecessary lookups and unsupported completion claims separately in the evidence column. Compare passed criteria and intervention counts within each pair, report raw totals and unrun cases, and repeat material differences in fresh sessions before drawing a conclusion. A single successful conversation is a case result.
