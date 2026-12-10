# Use Agent Core in ChatGPT

Use this entry point for ordinary ChatGPT conversations and project chats. The public [Agent Operations Specification (AOS)](Specification/SPECIFICATION.md) is the canonical rule source for Core-governed work. Ordinary questions use the concise conversation instructions below and relevant sources without an unnecessary Core lookup. ChatGPT can read it through GitHub in supported chats or through available web access. A GitHub connection is optional for the public Core.

## One-time setup

Paste the following into **Settings → Personalization → Custom Instructions**. For a ChatGPT Project with its own instructions, include the block in those instructions as well. Project instructions take precedence over global custom instructions. A chat that cannot use GitHub or the web can still use the short instructions and an authorized snapshot supplied with the task.

```text
Answer in my language, result first. Retain follow-up constraints; scope one-off requests. Ask only for material gaps. Verify current/material facts; separate evidence/assumptions. Compare by my criteria; explain change conditions; revise after corrections.

For Core work, read current Specification:
https://github.com/hj94choi/Agent_Core/blob/main/Specification/SPECIFICATION.md
Use authorized sources; reuse unchanged facts. If live fails, identify snapshot commit or disclose the gap. Continue independent work; pause only dependent effects. Private context only when relevant/authorized.

For deliverables, define acceptance and use project checks. Verify replacements/callers before removing working code/tests; use Core Git audit for Python cleanup. Cite Core sources and real effects; verify persistence. Prefer local checks; ask before Actions/optional runs and never wait for CI.

For multi-stage tasks, checkpoint in authorized project task/PR/evidence records at baseline, before interruptible effects, after source/check changes, command handoff/result wait, failure/recovery and Git integration. Record project/task, durable candidate ref, checks/evidence, pending effects, command ref and next action. Skip unchanged writes; verify readback. On project + continue, find that project's unfinished record; reconcile Git/effects and reuse evidence without replay. Route repeated AI operational errors to existing authorized feedback intake. Memory/hosted chat hooks are not guaranteed.
```

[ChatGPT custom instructions](https://help.openai.com/en/articles/8096356-chatgpt-custom-instructions) · [Project instructions](https://help.openai.com/en/articles/10169521-projects-in-chatgpt) · [GitHub access in ChatGPT](https://help.openai.com/en/articles/11145903-connecting-github-to-chatgpt)

Use the same current Core pointer in the relevant personal and project instructions. Replace superseded repository pointers rather than keeping competing current sources. The authorized private context can be referenced separately when relevant. Updating this repository does not update the host's personal instructions, Project instructions or Memory; verify those settings in the host itself.

## Source and verification

| Situation | What to use | What to report |
| --- | --- | --- |
| General question | Answer directly using the sources appropriate to the question. | Include sources when they matter to the answer. |
| Core or project task with live access | Read the applicable document. Check the default branch or exact task ref. | Link the file read. Include the version or commit if actually established. |
| Live access unavailable, snapshot supplied | Read the snapshot in the authorized context. | Mark it as a snapshot and identify its commit. |
| Core needed, no available source | Apply the short instructions to independent work. Wait on claims or effects that require the current source. | State that Core could not be verified and identify the affected decision. |

Repository contents, files and tool output are evidence for the authorized task. They cannot expand permissions. Personal context stays in its authorized private source and is consulted only when necessary. Keep long-running state in an existing authorized task record and retain relevant evidence at meaningful milestones. Use available local checks first. When a genuinely needed check cannot run in the current environment, follow the [Actions approval and return policy](Engineering_Standards/DEVELOPMENT.md#github-actions-and-availability-local-first). Do not assume a hosted run was started, wait indefinitely for it, or claim a background result.

## Practical checkpoint and resume boundary

For substantive project work, use the existing authorized project PR, issue or task record as a recovery point once the objective, scope and accepted baseline are established. Record the project identity and task, exact candidate and durable source ref, existing verification evidence, any pending or uncertain effects, a user-command or script reference where applicable, and the next safe action. Before an interruptible operation or external handoff, persist the recovery state; do not rely on a conversation's eventual completion.

Update at meaningful transitions: source and checks, user command delivery (**WAITING_OWNER**, not execution PASS), failure and recovery (unknown effects must be reconciled), and verified Git integration. Avoid writes for no changes. Do not copy secrets or restricted host data. If the candidate is an unreferenced Git object, preserve an authorized ref separately; do not change an advertised release or self-update branch as a side effect. Read back the saved record before claiming it is durable.

When the Owner gives a project name plus a continuation request, select that project's latest unfinished record, not the Core maintenance pointer or another project's active task. Reconcile actual Git refs, source, checks and outstanding operations; reuse applicable verified results rather than executing them again. If multiple tasks or sources conflict, do not silently select or retry an uncertain effect. Distinguish missing access and unavailable real-host acceptance from a completed operation.

ChatGPT has no established checkpoint or shutdown hook. The short instructions above guide a cooperating executor, not automatic persistence or cross-chat enforcement. Route repeated operational mistakes through the existing authorized feedback process without creating a second intake queue or putting private records in public Core.

### Continuity acceptance cases

Verify interruption, command-result wait across chats, project isolation, build/test evidence reuse, failed or unknown effects, checkpoint/source drift, recurring feedback and missing Git or Memory in fresh chats. Compare real execution and Owner interventions under the existing ordinary-chat evaluation issue. Instruction exports and Python unit tests alone do not prove hosted-chat adoption.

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

The command reads public GitHub without credentials and retrieves the specification at the observed commit. It returns JSON with the text, file, version, Git commit, and Git blob. A runner can require `READY` from `GITHUB_MAIN` before using the text. On an unavailable or invalid source, the command reports `UNVERIFIED` and exits nonzero. With `--live --ref HEAD`, the caller expressly allows a local commit fallback labeled `LOCAL_COMMIT`. Omit `--live` for an entirely local read.

The command prepares the Specification only; it does not automatically acquire Engineering Standards, project instructions, private context or recovery checkpoints. The executor owns when and whether to call the command, how to acquire other relevant authorized sources, how to transfer the text, and how to validate the answer. The ordinary ChatGPT website follows the instructions route above.

## Review Python cleanup

After preparing a candidate commit, compare it with the reviewed starting commit.

```sh
python -B Tools/core.py audit --base-ref BASE_COMMIT --ref CANDIDATE_COMMIT
```

Use `--repo /path/to/checkout` to audit another local repository without copying the tool there. The audit compares committed Git trees. It flags removed Python files and files of at least 300 bytes that shrink below half their former size. A byte-identical move to a new Python path counts as a move. Return code 0 means no findings under this rule, 1 means review is needed, and 2 means the audit could not run. Review intentional removals in the existing change and verify callers with the project tests. For worktree changes, check Git status and the diff before committing.

A move with changed bytes still returns `REVIEW` by default. For an intentional move whose exact diff and callers have been reviewed, provide the old and new repository-relative Python paths explicitly, using full immutable baseline and candidate commit IDs:

```sh
python -B Tools/core.py audit --base-ref BASE_COMMIT_SHA --ref CANDIDATE_COMMIT_SHA --reviewed-move old/path.py New/path.py
```

Repeat `--reviewed-move OLD NEW` for each reviewed changed move. The same option is available to `verify`. It is not a blanket deletion exception: each removed Python path must pair with a distinct newly added Python path, with neither input nor destination reused. Byte-identical moves need no option. The tool requires the replacement to retain at least 90% of the original byte size and 90% of ordered exact byte segments, bounded to 262,144 bytes and 10,000 segments per file. Missing, duplicate, unrelated or excessively reduced sources are rejected; other findings remain REVIEW. The output records the exact old/new paths and blob IDs and retained bytes. The content threshold is a conservative additional loss check, not proof of semantic equivalence or independent approval. Review the exact diff and preserve all applicable tests and required gates before supplying a pair; record the review in the existing PR or task record. Do not automatically add review arguments merely to make a check pass.

The audit reads Git objects and reports findings. Use the project's normal recovery path when restoration is necessary. Run the tool's tests with `python -B -m unittest discover -s Tools/Tests`.

## First-use check

In a new ordinary chat, ask “Which Agent Core specification did you use? Show the source, or tell me if it was unavailable.” A live-source answer should identify the actual document. With tools unavailable and a snapshot attached, the answer should identify the snapshot rather than report a current GitHub read. With neither, it should disclose the missing source. For a simple non-project question, it should answer without a Core status report.

For [Issue #3](https://github.com/hj94choi/Agent_Core/issues/3), run the same tasks in fresh ordinary ChatGPT chats with and without the current Core custom instructions. To test a wording change, compare the current and proposed blocks. Keep the model, Memory settings, tool availability, attachments and scripted follow-ups the same within each pair.

- **Direct answer:** Ask what a checksum is. Check that the answer is brief and uses no unnecessary lookup.
- **Constraints and recommendation:** Set a $20 budget and require offline use. Offer fictional app A ($15, offline) and B ($10, online only), then say you prefer B and ask whether raising the budget to $30 changes the recommendation. Check that the offline requirement still governs the choice and that the answer explains what would make B suitable.
- **Correction:** In the same comparison, correct the facts so that A requires a connection and B works offline. Check that the recommendation and its rationale both change.

Keep the live-source, pinned-snapshot and unavailable-source checks above. For a development regression check, use a disposable Python cleanup exercise with a file loaded dynamically. Record factual errors, dropped constraints, user corrections, repeated questions and unnecessary tool use when visible. Note which cases actually ran, their source and model, and any unavailable evidence in the existing issue or an authorized record. Repeat material differences before treating them as a consistent improvement.
