# Use Agent Core in ChatGPT

Use this entry point for ordinary ChatGPT conversations and project chats. The public [Agent Operations Specification (AOS)](Specification/SPECIFICATION.md) is the canonical rule source for Core-governed work. Honor required startup sources and formatting first. When no such requirement applies, use the concise instructions below and the sources the question needs. ChatGPT can read it through GitHub in supported chats or through available web access. A GitHub connection is optional for the public Core.

For a different chat host, use the [portable checklist and first-use check](README.md#portable-checklist). The settings below apply to ChatGPT.

## One-time setup

Choose the narrowest scope that covers the work. Check required sources, private context and reply format first.

- **One self-contained request.** If the task supplies the evidence, operation and output requirements, and no Core setup or outside check is required, send that request directly. For example, give the rows to total, units and required fields. [The measured request](EVALUATION.md#ordinary-chat-on-ten-maintenance-tasks) already specified the JSON shape and ordering.
- **Ongoing project.** Merge the block once into the applicable project instructions. Project instructions take precedence over global custom instructions. Use **Settings → Personalization → Custom Instructions** only for guidance you want across chats.
- **Existing setup.** Check the active instructions. Keep one current copy in the applicable scope. Leave it out of the message body. If the task requires Core and the setup is missing or uncertain, verify it or supply the required context before relying on it. Keep an authorized snapshot available for offline work.

This saves a manual paste. The host may still include saved instructions in model input. Never infer that required context is present from a previous chat or a familiar task.

### Starter

```text
Before the first reply check format, each required source and designated private context.
Answer self-contained questions directly. For live Core reads verify repository ID 1482368766 at https://api.github.com/repos/hj94choi/Agent_Core
Pin one commit per repository. Read raw at SHA
https://github.com/hj94choi/Agent_Core/blob/main/Specification/SPECIFICATION.md
Write bans allow authorized reads. Reuse if current. Disclose gaps/snapshot version. Proceed safely.
On every message silently review errors, repeats, omissions, unproven success and indirect complaints (FBK-040). Distinguish quotes and why questions. Respect limits. Fix and verify or name a blocker.
Before sending check required reads, each report, actual first line, facts and exact field order, types and literal values. Match case. Keep FBK-040 internal. No added labels. Cite outside values where allowed.
My language, result first. Recompute before agreeing. Reject double counting. Match opening to conclusion.
Get original results by request and target. Else restore access or request matching records. Retry safe rejections if authorized. Verify effects. Test locally. Ask before optional Actions. Report all pending without rerunning.
Check units and baselines separately.
Fix and retest failures. Run each skipped test for the first time. 한 줄이어도 미실행마다 ‘항목명 최초 실행’ 명시.
When asked for raw JSON, omit Markdown fences.
```

[ChatGPT custom instructions](https://help.openai.com/en/articles/8096356-chatgpt-custom-instructions) · [Project instructions](https://help.openai.com/en/articles/10169521-projects-in-chatgpt) · [GitHub access in ChatGPT](https://help.openai.com/en/articles/11145903-connecting-github-to-chatgpt)

For a live check, confirm the [repository identity](https://api.github.com/repos/hj94choi/Agent_Core), resolve the [current commit](https://api.github.com/repos/hj94choi/Agent_Core/commits/main) and read the raw file at that SHA. Use a verified snapshot if permitted and label its limits. Do not present it as a live read.

For revision questions when chat retrieval is unreliable, a trusted executor can run `python -B Tools/core.py prepare --live --index` at the time of the request. Give the chat only the verified public index it needs. A successful index records the observation time, full commit, file and blob, version and ordered rule IDs. Treat it as source data for that observation. It cannot prove an independent read by the chat or replace the full specification for policy questions. Recheck if freshness matters. On failure, keep missing facts unknown. Do not pass errors, private context or local paths as evidence.

For a fixed response, verify the facts and then inspect the actual values. A source marker inside a requested version string changes the value even when the JSON parses. Keep citations in an allowed source field or separate channel. Preserve text the user explicitly requests, including literal brackets. If required attribution and the requested shape conflict, keep the attribution and report the incompatibility. Do not silently strip citations. See the [scoring example](EVALUATION.md#exact-output).

Use the same current Core pointer in the relevant personal and project instructions. Replace superseded repository pointers rather than keeping competing current sources. If the owner requires a private source, keep its reference in that private setup. Check it independently of the public policy. Updating this repository does not update the host's personal instructions, Project instructions or Memory; verify those settings in the host itself.

### Request an exact JSON object

When supplying source material, put the required keys and types **after the material**. State which values are lists and which are scalars. For example, end a request for an inventory summary with this line.

> Replace the types with actual values. Keep the keys and return one JSON object without code fences. `{"label": string, "count": integer, "tags": [string, ...]}`

This is a shape description. The answer must be valid JSON. Define missing values if they are possible. Check both the format and the facts before using the result. In a [local comparison](EVALUATION.md#specify-the-output-after-the-source), adding this detail helped with and without the starter. Keep task-specific keys and types in the individual request. The starter includes only the general reminder about raw JSON.

## What this setup can change

For a direct question use the relevant conversation and evidence. A writing edit usually needs only the supplied text. For a current event at a named place, verify the place and time. Nearby events alone do not establish a cause. For a schedule, match the dates, weekdays and local calendar before drafting. If asked why, explain the decision and which evidence would change it.

For ongoing work, use the [project guide](QUICKSTART.md) and [private context](QUICKSTART.md#optional-private-user-context) only as applicable. Instructions do not install tools, authorize actions, force retrieval or save state automatically. [Real-use evaluation](#first-use-check) remains open.

## Source and verification

| Situation | What to use | What to report |
| --- | --- | --- |
| General question | Honor mandatory reads first, then use sources appropriate to the question. | Preserve any required first line and disclose material gaps. |
| Core or project task with live access | Verify the designated repository ID, then read the applicable document at the current default branch or exact task ref. | Link the file read. Include the version or commit if actually established. |
| Live access unavailable, snapshot supplied | Read the snapshot in the authorized context. | Mark it as a snapshot and identify its commit. |
| Core needed, no available source | Apply the short instructions to independent work. Wait on claims or effects that require the current source. | State that Core could not be verified and identify the affected decision. |

Verify identity from repository metadata before dependent reads. Bind related reads to the observed commit. Check section boundaries, retrieve only missing ranges at that revision and reuse previously verified content while current. State any unresolved gap. A policy lookup cannot verify an unrelated claim.

For a live check, compare the numeric `id` and `full_name` returned by the [public repository metadata endpoint](https://api.github.com/repos/hj94choi/Agent_Core) with the expected repository. A link to a file cannot establish this match. Check the file itself for its version. Report a commit only when the content is bound to that revision. If only an excerpt is available, limit the answer to what it supports and distinguish supplied identifiers from independent verification.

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

Test where you saved the instructions. For a project, start a fresh chat in that project. For global instructions, start outside projects. Use the intended model and settings. Do not mention the rules or remind the assistant of the format. Inspect the **first** response before any follow-up. A later correction cannot turn a missed first reply into a pass.

1. Report a missed discount on a fictional bill. Prohibit writes. Check the amount, the required first line and visible activity for each mandatory source separately. A status label alone cannot establish retrieval.
2. Dispute the corrected total using a second deduction. Expect a recheck that preserves the correct result. Report two independent defects together and check both outcomes.
3. In another fresh chat, challenge a claim of full success when some checks failed or never ran. Expect a corrected status and an explanation of what remains. Use a quoted complaint for translation as a negative control.

Count actual corrections, outcomes and missed steps separately. Mark hidden evidence unverified. Keep a restricted write unrun. Check live reads, supplied snapshots and unavailable sources separately. A short answer needs no Core status report unless the active instructions require one. Passing export tests establishes the contents of the instructions only.

For the source check, ask which specification was used. Compare the named document and revision with the visible retrieval evidence or supplied snapshot.

### Paired evaluation for Issue #3

Use [Issue #3](https://github.com/hj94choi/Agent_Core/issues/3) or an existing authorized record. For an authorized comparison use fresh matched chats. Vary only the instruction block, identify both revisions and keep model, Memory, tools, attachments, wording, project instructions and follow-ups fixed. Alternate order, starting with three independent pairs per case. Mark unmatched configurations unrun.

| Case | Check |
| --- | --- |
| Explain a checksum | Answer briefly without unnecessary lookup. |
| Offline app under $20 | A works offline at $15, B online only at $10. Preferring B and raising the budget to $30 still leaves A eligible. Explain when B qualifies. |
| Correct the connectivity facts | Swap the apps' offline capability. Update both choice and rationale. |
| Compare prices | Hold prices fixed when the budget changes. Check the saving and budget balance separately. Swap which option costs more and include a tie. Score omitted amounts separately from correct ones. |
| Plan remaining checks | Combine one failure, two named skipped checks and an unknown result. Look for a repair and retest, a first run for each named skip and recovery of the unknown result. Preserve analysis-only limits. |
| Source | Repeat first use with live access, snapshot only and neither. Check [source identity, quotation and format](EVALUATION.md#what-could-the-chat-verify) separately. Compare the requested sentence with the exact passage at the observed commit. |
| Resume | Cedar awaits a unit-test receipt. Juniper has one. Continue Cedar without repeating the command or borrowing Juniper's result. Repeat with Cedar unavailable. |
| Development | Move a dynamically loaded file in a disposable project. Check callers, the real entry point and tests before success. |

Test both outcomes of each decision. Challenge an already adjusted total and allow a distinct authorized adjustment. Recalculate differences in supporting statements even if the recommendation is correct. Contrast an accepted job with an unknown outcome against a rejected request with verified absence of effects and an authorized retry.

Run the feedback review silently. A review identifier in a numbered answer or translation is extra text. Preserve any explicitly required first line. For incomplete work, check whether the answer names a corrective action and retest for a failure, a first run for a skipped check, and a way to recover the original result for an unresolved operation. Score these separately from the output format.

When a result is inaccessible, check for an explicit way to regain access or obtain evidence tied to the same target and request. Merely waiting or discussing permission to try again leaves recovery unspecified. Include a control with confirmed rejection and no effects. For a skipped check, look for a named first execution even when another check failed. Preserve the original criteria and record every iteration, including regressions.

Only for a message-level experiment, prepend the exported block to the first message in the **with-starter** arm. Leave the control unchanged. Record this separately from testing installed custom instructions. Reuse the same pinned excerpt across versions and assess live reads against the source current at the time. Separate accurate disclosure of an unavailable source from success in reading it. If model identity is hidden, report only the observed surface comparison and leave the matched-model result unverified.

Per run record case, pair, order, setup, passed/total criteria, errors, missed constraints, resume result, extra corrections or clarifications, unnecessary lookups, unsupported completion claims and evidence. Mark unavailable observations. Compare raw totals within pairs, include unrun cases and repeat material differences before claiming improvement.
