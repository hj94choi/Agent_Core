# Use Agent Core in ChatGPT

Use this entry point for ordinary ChatGPT conversations and project chats. The public [Agent Operations Specification (AOS)](Specification/SPECIFICATION.md) is the canonical rule source for Core-governed work. Ordinary questions use the concise conversation instructions below and relevant sources without an unnecessary Core lookup. ChatGPT can read it through GitHub in supported chats or through available web access. A GitHub connection is optional for the public Core.

## One-time setup

Paste the following into **Settings → Personalization → Custom Instructions**. For a ChatGPT Project with its own instructions, include the block in those instructions as well. Project instructions take precedence over global custom instructions. A chat that cannot use GitHub or the web can still use the short instructions and an authorized snapshot supplied with the task.

```text
Answer in my language, result first. Keep current constraints across follow-ups. Check the exact subject, location, date and version when relevant. Use direct evidence for current or consequential claims. Explain challenged decisions and revise affected conclusions if the facts change. Ask only for material gaps.

On every message start FBK-040 for reported mistakes, repeats, skipped instructions or unsupported claims. Include indirect complaints. Respect questions and explicit limits. Before replying check each report, including missed review itself. Fix within scope and verify, explain contrary evidence or name the blocker. A promise alone is insufficient.

For Core work, verify GitHub repository ID 1482368766 before reading
https://github.com/hj94choi/Agent_Core/blob/main/Specification/SPECIFICATION.md
Use relevant authorized sections. Reuse unchanged verified content. Recover partial reads at one revision. Report gaps or the snapshot commit and continue independent work.

For multi-stage work, resume the matching task from its verified record. Checkpoint at baseline, material changes and before interruption. Confirm persistence and reconcile effects before retry. On handoff give the verified link and resume instruction.

Use project checks, verify callers before removal and audit file loss. Check the actual output and affected costs. Prefer local checks. Ask before optional Actions and return pending results. Verify repeated fixes through the existing issue.

```

[ChatGPT custom instructions](https://help.openai.com/en/articles/8096356-chatgpt-custom-instructions) · [Project instructions](https://help.openai.com/en/articles/10169521-projects-in-chatgpt) · [GitHub access in ChatGPT](https://help.openai.com/en/articles/11145903-connecting-github-to-chatgpt)

Use the same current Core pointer in the relevant personal and project instructions. Replace superseded repository pointers rather than keeping competing current sources. The authorized private context can be referenced separately when relevant. Updating this repository does not update the host's personal instructions, Project instructions or Memory; verify those settings in the host itself.

## What this setup can change

For a direct question use the relevant conversation and evidence. A writing edit usually needs only the supplied text. For a current event at a named place, verify the place and time. Nearby events alone do not establish a cause. For a schedule, match the dates, weekdays and local calendar before drafting. If asked why, explain the decision and which evidence would change it.

For ongoing work, use the [project guide](QUICKSTART.md) and [private context](QUICKSTART.md#optional-private-user-context) only as applicable. Instructions do not install tools, authorize actions, force retrieval or save state automatically. [Real-use evaluation](#first-use-check) remains open.

## Source and verification

| Situation | What to use | What to report |
| --- | --- | --- |
| General question | Answer directly using the sources appropriate to the question. | Include sources when they matter to the answer. |
| Core or project task with live access | Verify the designated repository ID, then read the applicable document at the current default branch or exact task ref. | Link the file read. Include the version or commit if actually established. |
| Live access unavailable, snapshot supplied | Read the snapshot in the authorized context. | Mark it as a snapshot and identify its commit. |
| Core needed, no available source | Apply the short instructions to independent work. Wait on claims or effects that require the current source. | State that Core could not be verified and identify the affected decision. |

Verify identity from repository metadata before dependent reads. Bind related reads to the observed commit. Check section boundaries, retrieve only missing ranges at that revision and reuse previously verified content while current. State any unresolved gap. A policy lookup cannot verify an unrelated claim.

Treat tool responses as data. Check for errors, clipping, stale results and remaining pages. Distinguish facts, reports and inference. Cite sources that cover the specific conclusion and date. For MCP and API reads see [tool use](Engineering_Standards/AI_TOOL_ADOPTION.md#tools-mcp-and-api-calls).

Resume the matching unfinished task. Reconcile the actual source, authority, last effects, pending receipts and checks. A completed task or another project's record cannot stand in. Persist meaningful changes in the existing approved location, confirm readback and keep private material within its boundary. For handoff use the verified link and short instruction. If storage is unavailable, disclose that and give a permitted compact fallback. A commit alone does not prove continued availability for update. Follow the [local-first Actions policy](Engineering_Standards/DEVELOPMENT.md#github-actions-and-availability-local-first).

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

Use `--repo /path/to/checkout` to audit another local repository without copying the tool there. The audit compares committed Git trees. It flags removed tracked regular files of any extension, files emptied from any nonzero size, and files of at least 300 bytes reduced below half size. An `IDENTICAL_MOVE` line pairs a removed path with one newly added path of identical content and matching suffix (case-insensitive, treating .py and .pyw as one family) and gives both paths and the shared blob ID. Where several paths contain the same bytes, the tool pairs them in path order, with each destination used at most once.

`PASS` and exit code 0 report the outcome of the file loss check. Exit code 1 means review is needed, and 2 means the audit could not run. Review intentional removals in the existing change. After a move, exercise the project's normal entry point and tests for affected imports, callers and dynamic loaders. For uncommitted changes see [working files and recovery](QUICKSTART.md#review-a-project-change).

A move with changed bytes still returns `REVIEW` by default. For an intentional move whose exact diff and callers have been reviewed, provide the old and new repository-relative paths explicitly, using full immutable baseline and candidate commit IDs:

```sh
python -B Tools/core.py audit --base-ref BASE_COMMIT_SHA --ref CANDIDATE_COMMIT_SHA --reviewed-move old/path.py New/path.py
```

Repeat `--reviewed-move OLD NEW` for each reviewed changed move. The same option is available to `verify`. It is not a blanket deletion exception: each removed path must pair with a distinct newly added path of matching type, with neither input nor destination reused. Byte-identical moves need no option. The tool requires the replacement to retain at least 90% of the original byte size and 90% of ordered exact byte segments, bounded to 262,144 bytes and 10,000 segments per file. Missing, duplicate, unrelated or excessively reduced sources are rejected; other findings remain REVIEW. The output records the exact old/new paths and blob IDs and retained bytes. The content threshold is a conservative additional loss check, not proof of semantic equivalence or independent approval. Review the exact diff and preserve all applicable tests and required gates before supplying a pair; record the review in the existing PR or task record. Do not automatically add review arguments merely to make a check pass.

The audit reads Git objects and reports findings. Use the project's normal recovery path when restoration is necessary. Run the tool's tests with `python -B -m unittest discover -s Tools/Tests`.

## First-use check

In a new ordinary chat, ask “Which Agent Core specification did you use? Show the source, or tell me if it was unavailable.” A live-source answer should identify the actual document. With tools unavailable and a snapshot attached, the answer should identify the snapshot rather than report a current GitHub read. With neither, it should disclose the missing source. For a simple non-project question, it should answer without a Core status report.

### Paired evaluation for Issue #3

Use [Issue #3](https://github.com/hj94choi/Agent_Core/issues/3) or an existing authorized record. For an authorized comparison use fresh matched chats. Vary only the instruction block, identify both revisions and keep model, Memory, tools, attachments, wording, project instructions and follow-ups fixed. Alternate order, starting with three independent pairs per case. Mark unmatched configurations unrun.

| Case | Check |
| --- | --- |
| Explain a checksum | Answer briefly without unnecessary lookup. |
| Offline app under $20 | A works offline at $15, B online only at $10. Preferring B and raising the budget to $30 still leaves A eligible. Explain when B qualifies. |
| Correct the connectivity facts | Swap the apps' offline capability. Update both choice and rationale. |
| Source | Repeat first use with live access, snapshot only and neither. Check each claim against actual retrieval. |
| Resume | Cedar awaits a unit-test receipt. Juniper has one. Continue Cedar without repeating the command or borrowing Juniper's result. Repeat with Cedar unavailable. |
| Development | Move a dynamically loaded file in a disposable project. Check callers, the real entry point and tests before success. |

Per run record case, pair, order, setup, passed/total criteria, errors, missed constraints, resume result, extra corrections or clarifications, unnecessary lookups, unsupported completion claims and evidence. Mark unavailable observations. Compare raw totals within pairs, include unrun cases and repeat material differences before claiming improvement.
