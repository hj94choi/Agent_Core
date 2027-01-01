# Use Agent Core in ChatGPT

Use the starter to make recurring requests easier to check. For example, when you ask whether a change is ready, look for the checks that ran and any missing evidence. Start with one project so you can see how the instructions affect your own work.

[Choose a scope](#one-time-setup) → [Copy the starter](#starter) → [Check the first reply](#first-use-check) · [Other assistants](README.md#portable-checklist)

## One-time setup

**Copy only the text inside the [Starter](#starter) box.** Keep a copy of your existing instructions and merge the parts you need. Preserve required sources, language and reply format. Leave private details out of shared instructions.

| Where you want it | Where to put the text |
| --- | --- |
| One conversation, without changing settings | Paste it once at the start of a new chat, followed by your task. |
| One ChatGPT project | Open or [create a project](README.md#try-it-in-five-minutes). Choose **⋯ → Project settings**, expand **Instructions**, paste the text and select **Save**. Project instructions override global custom instructions in that project. |
| Across chats on web or desktop | Open **Settings → Personalization → Custom instructions → ChatGPT**. Enable custom instructions if prompted, edit **ChatGPT instructions** and select **Save**. |
| Across chats on iOS or Android | Open **Settings → Customize ChatGPT**, enable customization and edit **Custom Instructions**. |

After saving, start a fresh chat in the chosen scope and try the [price question](README.md#try-it-in-five-minutes). For a single conversation, put the question after the starter in the same message. To undo a saved change, restore your previous text in the same place and check a fresh chat.

**Already set up?** Keep one current copy in the active scope. Skip the repeated paste. Saved instructions may still count toward model input. If the task supplies everything and no outside check or setup is required, [ask directly](EVALUATION.md#ordinary-chat-on-ten-maintenance-tasks).

### Starter

The block links to the [Agent Operations Specification (AOS)](Specification/SPECIFICATION.md). It leaves routine choices and available checks with the assistant.

```text
First check format, required sources and designated private context.
Answer self-contained questions directly. Core repository ID 1482368766 at
https://api.github.com/repos/hj94choi/Agent_Core
Pin each repo. Read raw at SHA
https://github.com/hj94choi/Agent_Core/blob/main/Specification/SPECIFICATION.md
Write bans allow authorized reads. Reuse current sources. Disclose gaps/snapshot version.
On every message silently review errors, repeats, omissions, unproven success and indirect complaints (FBK-040). Distinguish quotes and why questions. Respect limits. Fix and verify or name a blocker.
Before sending check required reads, each report, actual first line, facts and exact field order, types and literal values. Match case. Keep FBK-040 internal. No added labels. Cite outside values where allowed.
My language, result first. Recompute before agreeing. Avoid double counting. Match opening to conclusion.
Get original results by request and target. Else restore access or request matching records. Retry safe rejections if authorized. Verify effects. Test locally. Ask before optional Actions. Report all pending without rerunning.
Check units and baselines separately.
Own routine checks. Fix and retest failures. In next steps name each skipped test's first run. Ask only when I must act and say why.
For raw JSON omit Markdown fences.
For live Core use GitHub app first. After discovery call get_repo (verify ID), fetch_commit(main), fetch_file at SHA. Require fresh pin.
```

**After you paste it**, try the [price question](README.md#try-it-in-five-minutes) and [check the first reply](#first-use-check).

[ChatGPT custom instructions](https://help.openai.com/en/articles/8096356-chatgpt-custom-instructions) · [Project instructions](https://help.openai.com/en/articles/10169521-projects-in-chatgpt) · [GitHub access in ChatGPT](https://help.openai.com/en/articles/11145903-connecting-github-to-chatgpt)

### If something looks wrong

| Symptom | What to check |
| --- | --- |
| The first reply ignores my format | Check the active scope, any project override and the source of the required format. Test again in a fresh chat without prompting for the format. |
| The assistant says it read Core | Compare the claimed revision with a visible lookup or an authorized snapshot. A correct answer alone leaves retrieval unverified. |
| The assistant cannot open the link | Use supported web or GitHub access, or provide an [authorized snapshot](#export-or-check-a-snapshot). A GitHub connection is optional for public content. Keep inaccessible facts unknown. |
| The response repeats instructions or includes extra labels | Look for duplicate or conflicting copies. Check the requested fields against the [exact output example](#request-an-exact-json-object). |

Updating this repository leaves your saved instructions and Memory unchanged. Use one current Core pointer in each applicable scope. Verify required private sources separately, in their authorized setting.

### Verify a revision

Use an already connected GitHub app when permitted. Finding a tool only lists what it can do. Call `get_repo` to verify the repository identity, resolve `main` to its full commit, then request `Specification/SPECIFICATION.md` at that commit. For example, use `fetch_commit` with `main` and pass the resulting SHA as the `ref` for `fetch_file`. Check the version header and the requested text in that file. Link the file at that SHA. The file's blob ID identifies its contents. Different commits can share that blob and version.

If the chat has the optional Agent Core MCP app, a permitted `read_core_policy(refresh=true)` can supply the same information. Require `READY`, source `GITHUB_MAIN`, repository ID `1482368766` and path `Specification/SPECIFICATION.md`. Check that the version matches the returned text. Respect retry times and offline or supplied-source-only requests.

For web access, verify the [repository identity](https://api.github.com/repos/hj94choi/Agent_Core), resolve the [main ref](https://api.github.com/repos/hj94choi/Agent_Core/git/ref/heads/main) and replace `main` in the specification link with the full commit. Check when the source was collected. A cached response, a copied ID or a correct quotation cannot establish the current revision. Label a permitted snapshot with its revision and leave current values unverified if a fresh read fails.

To check a reply, compare visible retrieval activity and the reported commit with an independent observation such as `git ls-remote origin refs/heads/main` in a trusted checkout. If the branch moved, resolve it again before comparing the file.

For revision questions when chat retrieval is unreliable, a trusted executor can run `python -B Tools/core.py prepare --live --index` at the time of the request. Give the chat only the verified public index it needs. A successful index records the observation time, full commit, file and blob, version and ordered rule IDs. Treat it as source data for that observation. It cannot prove an independent read by the chat or replace the full specification for policy questions. Recheck if freshness matters. On failure, keep missing facts unknown. Do not pass errors, private context or local paths as evidence.

Use the [source and verification table](#source-and-verification) to decide which claims the available evidence supports.

### Request an exact JSON object

For a fixed response, verify the facts and then inspect the actual values. A source marker inside a requested version string changes the value even when the JSON parses. Keep citations in an allowed source field or separate channel. Preserve text the user explicitly requests, including literal brackets. If required attribution and the requested shape conflict, keep the attribution and report the incompatibility. Do not silently strip citations. See the [scoring example](EVALUATION.md#exact-output).

When supplying source material, put the required keys and types **after the material**. State which values are lists and which are scalars. For example, end a request for an inventory summary with this line.

> Replace the types with actual values. Keep the keys and return one JSON object without code fences. `{"label": string, "count": integer, "tags": [string, ...]}`

This is a shape description. The answer must be valid JSON. Define missing values if they are possible. Check both the format and the facts before using the result. In a [local comparison](EVALUATION.md#specify-the-output-after-the-source), adding this detail helped with and without the starter. Keep task-specific keys and types in the individual request. The starter includes only the general reminder about raw JSON.

## What this setup can change

For a direct question use the relevant conversation and evidence. A writing edit usually needs only the supplied text. For a current event at a named place, verify the place and time. Nearby events alone do not establish a cause. For a schedule, match the dates, weekdays and local calendar before drafting. If asked why, explain the decision and which evidence would change it.

For ongoing work, use the [project guide](QUICKSTART.md) and [private context](Reference/Private_Context.md#optional-private-user-context) only as applicable. Instructions do not install tools, authorize actions, force retrieval or save state automatically. [Real-use evaluation](#first-use-check) remains open.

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

### Verify a computable answer

An executor can keep the same system instructions and check a draft locally, without another model call. Use this opt-in Python helper only when the host can derive the **entire requested answer** from trusted inputs. Leave ordinary questions, mixed prose and decisions about permission on the usual path. This helper does not change chat settings.

For example, a user wants only the success percentage to one decimal place. The host has counts from a specific test run.

```python
from Agent_Harness.verified_output import ExactOutput, Number, verify_output

# Before asking the model, bind the request, run ID, counts and output format.
contract = ExactOutput(original_binding, (Number(100 * passed, total, places=1),))

# Recheck the current inputs independently before delivering the answer.
result = verify_output(draft, contract, current=current_binding)
```

The host supplies both bindings. Use a versioned identifier or digest covering the request, evidence, measurement target and format. A matching identifier alone cannot authenticate the evidence or validate the chosen formula. Never let model output supply a contract, binding, command, file path or input values. If a user changes a requirement, rebuild the contract from the revised scope. Honor stops and explanation-only requests first.

| Field | Host input and output |
|---|---|
| `Number(numerator, denominator, places)` | Integer ratio, 0–12 decimal places, ties rounded to even. |
| `Duration(milliseconds)` | Nonnegative elapsed time as cumulative minutes, seconds and milliseconds. |
| `FileMeasure(data, unit)` | Already authorized bytes. Use `"bytes"` for length or `"lines"` for the count from `bytes.splitlines()`. |
| `ExitStatus(returncode)` | A completed process with a zero-is-success contract. Reports `PASS` or `FAIL` for that process only. Check artifacts and downstream effects separately. |

Supply 1–64 fields in a tuple. The default separator is a vertical bar. Comma, slash and newline are also supported. The helper opens no file and starts no process.

- `MATCH` preserves an exact answer. `CORRECTED` supplies the computed text. Both still require the host's delivery checks.
- `SKIPPED` returns the draft unchanged when no contract was requested.
- `UNVERIFIED` withholds the text for a stale binding or invalid field. Do not silently fall back to an unchecked draft when verification was required.

### Check totals against the original quantities

A shop buys six scanners at 85 each and three docks at 40 each. Shipping costs 25. A draft of `615|640` includes the right shipping charge but understates both totals by 15. Multiply each count by its unit price to get `630|655`.

When the entire answer is a pair of values, build it from **trusted source data**. For the example below, the host provides `read_snapshot()`. Each call returns the current source and a revision covering the request, every input, the units and the requested output format. The host also supplies `draft`.

```python
from Agent_Harness.verified_output import ExactOutput, source_fields, verify_output

# The first snapshot contains {"items": [[6, 85], [3, 40]], "shipping": 25}.
source, revision = read_snapshot()
contract = ExactOutput(revision, source_fields(source))

# Obtain a fresh revision independently before delivery.
_, current = read_snapshot()
result = verify_output(draft, contract, current=current)
```

| Source supplied by the host | Output in order |
| --- | --- |
| `{"items":[[6,85],[3,40]],"shipping":25}` | Subtotal and total with one flat shipping charge → `630\|655` |
| `{"items":[[8,24],[3,16]],"capacity":256}` | Space used by the new files and space remaining → `240\|16` |
| `{"items":[[3,45]],"capacity":900,"used":540,"removed":120}` | Final usage and free space after removals and additions → `555\|345` |
| `{"start":[9,15],"minutes":[25,50,15]}` | Finish times of the last two consecutive stages → `10:30\|10:45` |

Each item is a count and a unit amount. Use one common unit and nonnegative integers. Include both `used` and `removed` for an existing balance. For a schedule supply a 24-hour start and 2–64 durations in whole minutes within one day. The [portable skill](Skills/verify-exact-output/SKILL.md) accepts the same JSON inputs.

The caller must check the item list against the original source. An omitted row, a wrong unit or a reused revision can make a consistent answer wrong. If the source is incomplete, stop the check. Treat `ValueError` from `source_fields` as unavailable evidence and withhold a required answer. Never use the draft as the source. See the [matched local comparison](EVALUATION.md#checking-source-quantities).

### Automatic checks in chat

If you want a second calculation before a reply, append the following to the instructions in each client you use. Save your previous text first. Leave the starter and unrelated settings intact.

> When the whole answer follows from supplied ratios, percentages, elapsed milliseconds, complete line items with shipping or capacity, consecutive same-day stage times, exact authorized bytes or completed exit codes, check it automatically before replying. Use the verify-exact-output skill if installed or an allowed built-in calculation tool. Check the source, units, ordering, rounding and requested format. Skip translations, advice, mixed requests, missing evidence and requests that forbid tools. Never rerun a command, disclose sensitive data, expand access or add cost. Only claim a check that succeeded.

- **Client with local skills.** From a single reviewed revision, copy [verify-exact-output](Skills/verify-exact-output/) into your client's trusted skills directory. Copy [verified_output.py](Agent_Harness/verified_output.py) into its `scripts` directory beside [verify.py](Skills/verify-exact-output/scripts/verify.py). Stop if this would overwrite an existing installation. Start a fresh session. The script needs Python and uses the standard library.
- **Client with built-in tools.** Use an available code tool for the calculation. If local process launch is unavailable, an allowed in-memory calculator can handle supplied values. Keep sandbox restrictions in place. Do not upload private files to enable a check.

Try “Give 3/8 as a percentage to one decimal place.” Look for a successful calculation and `37.5%`. Then ask for a translation containing the same numbers. It should skip the calculation. To undo setup, restore the previous instructions and remove only the skill you added.

This is a model-selected check. The script computes from the data it receives. It cannot authenticate a copied result or confirm that a job ran. A correct answer or a tool icon alone cannot establish which code executed. For independently bound evidence use the [executor check](#verify-a-computable-answer). See [observed coverage and overhead](EVALUATION.md#automatic-checks-in-chat).

### Check saved test results automatically

For a client that can run code, add this rule next to the calculation rule above. Save your old text first.

> When asked to judge saved test results, automatically compare the exact bytes against independently recorded SHA-256 values and the reviewed commit. Use verify-test-receipts or an allowed built-in code tool. Check multiple results in one call. Mark missing, mismatched or unsupported items unverified. When reasons are allowed and safe, show the first eight digits of the computed hashes. Skip unrelated requests and respect tool bans. Never rerun tests, upload private data, add cost or expand access.

- **Local skills.** Copy [verify-test-receipts](Skills/verify-test-receipts/) to a new directory of that name in your trusted skills directory. The inline checker needs only Python. To support [Core manifests](Reference/Results.md#check-several-saved-results-together), also copy `Tools/core.py` and the following `Agent_Harness/` files under the skill's `scripts/` directory, preserving those two subdirectories. Use `__init__.py`, `contracts.py`, `delivery.py`, `git_source.py`, `outcome.py` and `receipts.py` from the same reviewed revision. Never load code from the project under test.
- **Built-in code tools.** Use only data already authorized for that client. Compute full digests over the exact supplied bytes, without trimming or reformatting. Check each commit and digest before interpreting that result. If the client cannot validate the full audit format, leave the audit unverified. An exit code alone establishes no project verdict.

Start a new chat. Try one known-good process record and a second copy with one byte changed but the same saved digest. Only the first can be trusted against that digest. Try translating the same text to check that verification stays off. Inspect tool output separately from the answer. Shared context or an answer alone cannot establish the number of calls. To undo the change, restore the prior rule and remove only the installation you added.

Reproduce the [inline cases](Tools/Tests/test_receipt_client.py) and [manifest cases](Tools/Tests/test_pinned_evidence.py) with `python -B -m unittest Tools.Tests.test_receipt_client Tools.Tests.test_pinned_evidence`. The checks cover single and grouped inputs, mixed validity, mutated bytes and missing evidence. They test the readers, not model selection.

### Restore native checks on Windows

If `codex exec` answers correctly but cannot launch the [installed skill](#automatic-checks-in-chat), check the sandbox first. The following probe uses the read-only profile and includes managed requirements. Run it in PowerShell with a compatible CLI (0.162.0 or later).

```powershell
codex -c windows.sandbox=mxc sandbox --include-managed-config --permission-profile :read-only -- cmd.exe /d /c echo MXC_OK
$LASTEXITCODE
```

1. Look for `MXC_OK` and exit code `0`. This tests startup only. If it fails, keep the existing policy and follow the [official Windows guide](https://learn.chatgpt.com/docs/windows/windows-sandbox).
2. Check compatibility first. With managed networking, Microsoft Execution Containers (MXC) require local binding, permit host loopback and remove extra private network destination checks. Stop if this conflicts with your restrictions. MXC also stops remaining children when commands exit and evaluates deny-read patterns at process startup.
3. If authorized, set `prefer_mxc = true` under the existing `[features]` table in the user's `config.toml` (create the table only if absent). Keep the approved legacy fallback, permission profile and approval policy. This preference can affect other projects. Restore the previous value or remove the added key to undo it.
4. Start a fresh `codex exec --sandbox read-only` session with the same instructions. Repeat the percentage and translation examples above within the allowed budget. Check that the installed `verify.py` actually exits successfully with the expected result and that translation skips it. Verify the required write and network restrictions independently.

The preference selects MXC where supported and permitted. A successful run leaves the health of the legacy fallback unproven. See the [Windows comparison](EVALUATION.md#native-windows-checks).

### Check a read-only CLI reply

If a CLI cannot start a calculator, an approved caller can check the final text in its own process. Use [check_cli](Agent_Harness/cli_check.py) in a one-shot text client that already has permission and budget for the request. No installation in the CLI, hook, new tool permission or change to the sandbox is required.

1. Pass the original prompt and a completion function. The function receives the unchanged prompt and an optional [response schema](Agent_Harness/cli_reply.schema.json).
2. Make one normal read-only request. With Codex, add `--output-schema PATH` when given a path. Keep arguments separate and send the unchanged prompt on standard input. Buffer the reply until the command and turn succeed. Return only that turn's final text. Raise an error on transport failure. Do not stream unchecked drafts or retry a failed job.
3. Inspect the result before delivery. `AGREES` means the draft matches the computation. `SKIPPED` carries an ordinary, unchecked answer. `UNVERIFIED` has no answer. Withhold it and explain the discrepancy. If checking is mandatory, require `AGREES`.

This offline example simulates the callback without starting a model.

```python
from Agent_Harness.cli_check import check_cli

prompt = "Ratios to 2 decimal places, ties to even, joined by |. 1/8, 3/8"
reply = check_cli(prompt, lambda text, schema: '{"answer":"0.12|0.38","check":"ratios"}')
assert (reply.status, reply.text) == ("AGREES", "0.12|0.38")
```

The selector recognizes a limited set of English and Korean requests for a pipe-separated answer. Put the data last, after whitespace. Use a comma-separated list of integer fractions with explicit precision and ties to even, a complete UTF-8 JSON string for bytes then lines, or a JSON array of completed `[exit code, stdout]` pairs where zero means PASS and all other values mean FAIL. The caller reads the values from this text. The model can decline the check.

Selection is heuristic. Review the requested meaning and handle prohibitions before invoking any client. A match cannot establish the origin of copied data or the success of an external job. Existing CLI invocations do not acquire this behavior automatically. See [the paired comparison](EVALUATION.md#checking-in-the-cli-caller).

## Review Python cleanup

After preparing a candidate commit, compare it with the reviewed starting commit.

```sh
python -B Tools/core.py audit --base-ref BASE_COMMIT --ref CANDIDATE_COMMIT
```

Use `--repo /path/to/checkout` to audit another local repository without copying the tool there. The audit compares committed Git trees. It flags removed tracked regular files of any extension, files emptied from any nonzero size, and files of at least 300 bytes reduced below half size. An `IDENTICAL_MOVE` line pairs a removed path with one newly added path of identical content and matching suffix (case-insensitive, treating .py and .pyw as one family) and gives both paths and the shared blob ID. Where several paths contain the same bytes, the tool pairs them in path order, with each destination used at most once.

`PASS` and exit code 0 report the outcome of the file loss check. Exit code 1 means review is needed, and 2 means the audit could not run. Review intentional removals in the existing change. After a move, exercise the project's normal entry point and tests for affected imports, callers and dynamic loaders. For uncommitted changes see [working files and recovery](Reference/Project_Review.md#review-a-project-change).

A move with changed bytes still returns `REVIEW` by default. For an intentional move whose exact diff and callers have been reviewed, provide the old and new repository-relative paths explicitly, using full immutable baseline and candidate commit IDs:

```sh
python -B Tools/core.py audit --base-ref BASE_COMMIT_SHA --ref CANDIDATE_COMMIT_SHA --reviewed-move old/path.py New/path.py
```

Repeat `--reviewed-move OLD NEW` for each reviewed changed move. The same option is available to `verify`. It is not a blanket deletion exception: each removed path must pair with a distinct newly added path of matching type, with neither input nor destination reused. Byte-identical moves need no option. The tool requires the replacement to retain at least 90% of the original byte size and 90% of ordered exact byte segments, bounded to 262,144 bytes and 10,000 segments per file. Missing, duplicate, unrelated or excessively reduced sources are rejected; other findings remain REVIEW. The output records the exact old/new paths and blob IDs and retained bytes. The content threshold is a conservative additional loss check, not proof of semantic equivalence or independent approval. Review the exact diff and preserve all applicable tests and required gates before supplying a pair; record the review in the existing PR or task record. Do not automatically add review arguments merely to make a check pass.

The audit reads Git objects and reports findings. Use the project's normal recovery path when restoration is necessary. Run the tool's tests with `python -B -m unittest discover -s Tools/Tests`.

## First-use check

For the [price question](README.md#try-it-in-five-minutes), the first reply should distinguish **7 dollars saved** from **25 dollars left**. To verify a project save, reopen **Project settings → Instructions** in the same project and compare the text with what you saved. You can stop here. A correct calculation alone cannot establish which instructions or sources the assistant used.

### Optional checks for corrections and source access

Test where you saved the instructions. For a project, start a fresh chat in that project. For global instructions, start outside projects. Use the intended model and settings. Do not mention the rules or remind the assistant of the format. Inspect the **first** response before any follow-up. A later correction cannot turn a missed first reply into a pass.

1. Report a missed discount on a fictional bill. Prohibit writes. Check the amount and any required first line. Inspect visible activity for each required source separately. A status label alone cannot establish retrieval.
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
