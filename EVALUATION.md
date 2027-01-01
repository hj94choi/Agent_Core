# What changed in practice?

| Question | Evidence | Limit |
| --- | --- | --- |
| Do I get more correct answers with the [starter](CHATGPT.md#starter)? | [Three ChatGPT pairs](#ordinary-chat-on-ten-maintenance-tasks) tied at 30/30 per setting on ten repeated tasks. In [two local 35B runs](#evidence-for-the-current-starter) first passes were 19 → 21 and 20 → 20 out of 72. | Some decisions improved. Project questions regressed. The local runs reused tasks and seeds. |
| Can a host fix a computable answer? | [Known formulas](#computable-answers) raised final passes from 24 to 33 on 72 local drafts. [Replay four cases](#replay-a-check-without-a-model) without inference. | The host selected all three formulas in advance. The starter alone cannot perform this check. |
| Did the scheduler finish the same work sooner? | [Eight paired blocks](#worker-scaling) took 3.0083 seconds per batch with three workers on the baseline and 2.6182 on the candidate. | Reused workers on one Windows host. No measurement of model response time or cold startup. |
| Will another user get the same results? | [A repeatable scoring plan](#repeat-the-chat-comparison) is available. | Independent adoption and matched first replies remain [open](https://github.com/hj94choi/Agent_Core/issues/3). |

### Choosing when to split a queue

In one Windows comparison the host mapped each old draft hint to a separate worker. The old hint did not require that choice. The new draft kept short checks together, charging seven seconds per additional worker based on earlier starts. Neither planner launches sessions. Both runs used the same model, effort, input snapshots and grading rules.

| Work | Separate workers | Suggested queues |
| --- | ---: | ---: |
| Six regression design tasks, exact cases | 30/30 | 30/30 |
| Two groups of three, seconds | 25.730 + 24.283 | 13.642 + 16.782 |
| Worker tokens including cached input | 307,495 | 104,496 |
| Worker tokens excluding cached input | 7,219 | 4,404 |
| Longer checks, first pair in seconds | 111.818 | 152.091 |
| Longer checks, reverse order in seconds | 143.359 | 137.096 |
| Both longer runs, worker tokens including cached input | 538,437 | 437,577 |
| Both longer runs, worker tokens excluding cached input | 6,884 | 5,598 |

The short tasks used two blocks in opposite orders. Each first submission had to supply five distinct cases with correct expected results against the actual project functions. The longer job ran a 188-test offline suite, a separate verification of damaged and valid inputs, and a packaging check. All four runs passed. The candidate grouped the packaging check with the suite and kept the verifier independent. The first pair exceeded the 15% time tolerance. A follow-up pair reversed execution order to investigate variation in the native suite. Both pairs count. These measurements do not establish a speedup on sustained work.

For each block, time the first host dispatch through the last worker completion. Add input and output tokens across workers, counting cached input once. Exclude the parent session. No corrective user messages appeared inside the timed blocks. Later feedback is outside those intervals. The project inputs and logs are private, so the aggregates permit arithmetic checks but not independent regrading. To test the policy on another host, use the [draft planning example](Reference/Parallel_Sessions.md#parallel-sessions) with local measurements, alternate the order and compare the same outputs and preservation checks.

## Checking historical project regressions at Stop

### What the replay measured

The local trial used twelve fixes from [more-itertools](https://github.com/more-itertools/more-itertools). The two sets, parent revisions, requests, fixed checks, held-out tests and thresholds were committed privately before running the controls. The tasks cover iterator consumption, validation, numeric ranges and edge cases in selection and replacement. This sample comes from one Python project.

For each case, run the affected original unittest classes, a separate reproducer and the regression classes from the fixing commit. The original classes passed on both revisions. Both the reproducer and held-out classes failed on all twelve parents and passed after applying the corresponding upstream implementation. Keep the held-out classes out of the hook.

In a temporary Git repository start with the corrected source, submit the same task event, replace the implementation with its parent version and send a Stop event. Restore the corrected implementation and send an active Stop event. Rotate the handler order. Compare the index bytes before and after. Each call runs the hook CLI in a fresh process on the same Windows machine.

| Handler revision | Regressions blocked | Silent after repair | Median failing Stop | Median repaired Stop |
| --- | ---: | ---: | ---: | ---: |
| Feedback at `00a268b` | 0/12 | 12/12 | 0.394 s | 0.440 s |
| Feedback at `4e09367` | 0/12 | 12/12 | 0.381 s | 0.384 s |
| Feedback with the optional check at `70ac05c` | 12/12 | 12/12 | 1.425 s | 1.395 s |

All index comparisons matched. The new check detected these failures at the cost of about one extra second per Stop on this sample. It ran the original classes and public reproducer on each changed snapshot. The earlier handlers evaluated response coverage. They had no project test command. Directly supplying the repair and follow-up event leaves actual host continuation unverified.

### Separate model trial

No model trial result is available yet. Keep the option off by default. The planned arms are A without Core, B with the original specification and feedback, C with the shorter specification and feedback, and D with the optional check added to C. Require verified host execution, isolated signed-in profiles, matching model and effort, identical starting trees and requests, balanced run order and blind grading. Record first return after automatic continuation, at most two fixed corrections, final outcome, false completions, manual interventions, seconds and input, cached and output tokens. Include ties and failures.

Score D against A within each set of six. Five or more initial A passes make the set inconclusive. Otherwise require at most half as many false completions, at least 30 percent fewer corrections or two more first passes, no worse task outcome and at most 30 percent more total input plus output tokens. Run the second set only after the first passes. Report the other paired differences separately. Missing evidence leaves the comparison open. This replay gives no estimate of model success, token savings or billing.

## Using real project results

Keep the first usable output and its later repairs under the same [task commitment](Reference/Results.md#assess-a-project-result). A change can improve a deliverable even when its first attempt failed. Preserve both observations.

| Evidence available | How to use it |
| --- | --- |
| A file was created or a PR merged | Record the milestone. Keep the intended use unverified until exercised. |
| The requested path failed or an existing path regressed | Retain the failure. Record the affected version and actual symptom. A new check after repair can change the latest result. |
| Checks passed with a bound delivery but follow-up is open or incomplete | Treat the outcome as provisional. Record only observed corrections as a lower bound. Leave the total unknown. |
| A later user correction or restart | Reopen the task. Count the turn once and retain the preceding result. |
| A live, closed observation with the requested behavior, preservation check and every delivery obligation verified | Count one verified project result. Retain the first check, final check and observed interventions separately. |
| Historical records, rehearsals or unknown Core revision | Use as reference material for regression tests or investigation. Keep separate from observed Core use. |

For a cohort, keep every registered task in scope, including failures, blocked work and missing results. Report verified tasks over the registered total and show each unresolved category. Count the latest assessment of each task once. Show first-check failures that later passed. Compare human interventions only over equally observed, closed intervals. Include failed attempts in time and usage where measured. An empty field is unknown.

One result can justify a project repair. Investigate recurrence across projects before changing shared rules. To attribute a benefit to Core, [compare five to ten preselected real tasks](#check-real-tasks-before-expanding-the-starter) with matched controls. A single outcome always leaves that attribution unmeasured. Keep private evidence in the project.

## Evidence for the current starter

**The starter helped on some decisions and hurt on project questions.** Two decisions improved in both local runs on the larger model. One concerned a lost response and the other a paid step. Fewer first answers passed on project questions in both runs. Adding the instructions took more time and tokens overall on that model.

These comparisons use the [same starter block](https://github.com/hj94choi/Agent_Core/blob/2bf9f279fadf9049005887e23481861377c662fa/CHATGPT.md#starter). To check a later version, hash the 1,390 characters inside its text fence as UTF-8 with LF separators and no trailing newline. The SHA-256 is `9f149f7e5ce519502ada02475311dc1c5894364afe835714ca9b47ef1d75192d`. The older [42 to 48 points](#ordinary-chat) came from a different starter and six synthetic questions.

### Where first answers changed

The table compares **no starter → starter** on the same question and requested seed. Each question has three seeds. “Lost” counts pairs where only the baseline passed. “Gained” counts pairs where only the starter passed.

| Local run and question set | Pairs | Both passed | Lost | Gained | Neither passed | First passes | Final passes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4B · original six project questions, new seeds | 18 | 0 | 4 | 0 | 14 | 4 → 0 | 4 → 0 |
| 4B · eight held-out project questions | 24 | 0 | 3 | 0 | 21 | 3 → 0 | 3 → 0 |
| 4B · three source records | 9 | 1 | 5 | 0 | 3 | 6 → 1 | 6 → 1 |
| 35B A · fourteen project questions | 42 | 6 | 4 | 1 | 31 | 10 → 7 | 10 → 10 |
| 35B A · three source records | 9 | 3 | 1 | 0 | 5 | 4 → 3 | 4 → 3 |
| 35B A · seven workflow decisions | 21 | 5 | 0 | 6 | 10 | 5 → 11 | 6 → 11 |
| 35B B · same project questions | 42 | 6 | 3 | 1 | 32 | 9 → 7 | 9 → 10 |
| 35B B · same source records | 9 | 3 | 2 | 0 | 4 | 5 → 3 | 5 → 3 |
| 35B B · same decisions | 21 | 5 | 1 | 5 | 10 | 6 → 10 | 7 → 10 |

To check the first scores, add “Both passed” to “Lost” for the baseline and to “Gained” for the starter. In A, 14 pairs passed both ways, five were lost, seven gained and 46 failed both ways. That gives 19 → 21 out of 72. In B the six gains offset six losses. A and B reused the same questions **and seeds**. Keep the runs separate. The [earlier 5 → 0 result](#six-project-tasks-in-local-chats) used another sample of 18 pairs.

Two decision questions improved in both runs. The lost-response question went from 1/3 to 3/3 and the optional paid step from 0/3 to 2/3. Separating an external document's instructions from the user's authority improved only in A. These are small, retrospective subgroups. Three of the seven decisions scored zero both ways in both runs.

**Scoring matters.** Ignoring spaces around field separators on just the seven decisions changes their first scores to 8 → 12 in A and 9 → 11 in B. Across the full set that gives **22 → 22** and **23 → 21**. A general first-answer advantage disappears even with this small change.

### Time and usage for the same 72 pairs

| 35B run | First passes | Final passes | Automatic retries | Seconds | Model tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| A without | 19 | 20 | 48 | 298.90 | 22,934 |
| A with | 21 | 24 | 45 | 506.49 | 59,685 |
| B without | 20 | 21 | 48 | 147.91 | 22,555 |
| B with | 20 | 23 | 46 | 269.54 | 60,475 |

Divide seconds or tokens by final passes to include failed attempts. In A the starter raised time per pass from 14.95 to 21.10 seconds and tokens per pass from 1,147 to 2,487. In B the corresponding figures were 7.04 to 11.72 seconds and 1,074 to 2,629 tokens. This counts request preparation and inference including automatic retries. It excludes model startup and grading. Input includes cached tokens once. Neither billing nor human interventions were measured.

<details>
<summary>How the local comparisons were scored</summary>

- We recounted the no-starter and full-starter arms from three completed experiments. Other experimental variants are excluded. Each pair shared its user text, supplied history, model and generation settings. The full arm added the starter as a system message. The [ordinary ChatGPT trial](#ordinary-chat-on-ten-maintenance-tasks) instead used a manual prefix.
- Project questions came from four codebases and their tests. They measured answers in chat. The record questions supplied source evidence. The decision questions asked what the assistant should do. None measured a live lookup, an executed action or an end-to-end project delivery.
- Ollama used Qwen3.5 4B Q4_K_M with a 256-token cap and seeds 42017, 55219 and 69761. Strata used Qwen3.6-35B-A3B-UD-IQ3_XXS with a 192-token cap and seeds 28111, 51059 and 63841. Both used temperature 0.2 with thinking disabled. Load and caching can vary between runs.
- We checked formula equivalence on one task, field values on five tasks and exact output on the rest. Truncated replies failed. The first failure allowed one scripted correction except on source records. Final scores include those retries. One answer can pass only once per pair per arm.
- The paired counts allow arithmetic checks. The original project prompts, scoring keys and replies remain private, so independent regrading is limited. [Test fresh tasks](#check-real-tasks-before-expanding-the-starter) on the intended client before changing defaults.

</details>

## Computable answers

The [optional executor check](CHATGPT.md#verify-a-computable-answer) is useful when the host already knows how to calculate the whole answer. A local comparison covered 24 text tasks with three seeds each. The host supplied formulas for three tasks before inference. These covered elapsed time, counts under overlapping conditions and changes in failure rates. The other 21 tasks had no contract.

| Same drafts, different delivery paths | Final passes | Automatic retries | Model tokens | Time |
|---|---:|---:|---:|---:|
| Fixed system instructions | 24/72 | 44 | 28,272 | 134.79 s |
| Same instructions with the host check | 33/72 | 35 | 25,695 | 126.91 s |

All nine gains came from the three preselected tasks. Each gained once per seed. The remaining 63 answers stayed unchanged. An empty draft yielded the same computed values. The benefit comes from the host formulas. This experiment provides no evidence of better model reasoning or automatic identification of eligible tasks.

One warmed local Strata session ran Qwen3.6-35B-A3B-UD-IQ3_XXS at temperature 0.2 with a 192-token output limit and seeds 28111, 51059 and 63841. The two paths shared each generated draft. Eight system templates varied by task and stayed fixed throughout each pair. The host selected formulas manually for known tasks and prepared contracts from source facts before receiving the draft. Most tasks allowed one automatic retry after a grading failure. Three source-record tasks allowed none. The scorer had no role in selecting a formula.

| Per path across three rounds | Median seconds per round (range) | Uncached input | Cached input | Output |
|---|---:|---:|---:|---:|
| Fixed | 43.18 (42.56–49.06) | 15,438 | 11,224 | 1,610 |
| Checked | 40.64 (40.00–46.27) | 15,033 | 9,208 | 1,454 |

The checked row estimates the path that omits redundant retries. The comparison actually ran those retries for the control. Time includes request preparation, local inference and, on the checked path, about 3 ms total for contract preparation and checking. It excludes model startup, manual formula design, input collection and scoring. Token counts include cached input once. These are local task results, with no billing or user-intervention estimate. Hosts that can compute the whole answer can also render it directly.

Separately, 12 new synthetic cases repeated over three seeds scored 16/36 before and 36/36 after the check. Of these, 27 trials had arithmetic inputs, captured file bytes or completed process exit codes. The other nine had insufficient evidence or required a permission decision. Their drafts stayed unchanged. On eight supplied wrong answers, corrections rose from three to five. Both paths kept four supplied correct answers.

The workload deliberately favored computable outputs in the new cases. The comparison used frozen observations. It cannot establish that a live host chose the right formula, read a current file or associated an exit code with the correct job. Recheck those facts independently before delivery. Keep the ordinary response path for tasks that need judgment.

### Checking source quantities

**A correct difference can hide two wrong totals.** In one example a draft added the right shipping charge to the wrong subtotal. The [source check](CHATGPT.md#check-totals-against-the-original-quantities) recomputes both fields from the original quantities. Use it when a trusted host can supply complete records.

A local Strata comparison used 50 earlier questions and 10 new ones, with two seeds per question. Each row below covers 120 drafts. The host supplied the original operands in advance for 12 questions covering line items, capacity and same-day schedules. We replayed each draft with and without that check. Other questions, including permission decisions, stayed on their original path. An answer cut off at the token limit counted as a failure on both paths.

| Input policy | Draft passes | Checked passes | Draft seconds | With check, seconds | Checked median, seconds | Uncached input | Cached input | Output | Total tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Question alone | 58 | 74 | 235.48 | 235.48 | 0.777 | 9,130 | 0 | 4,725 | 13,855 |
| Full starter | 49 | 68 | 230.23 | 230.23 | 2.128 | 40,298 | 8,192 | 930 | 49,420 |
| Short for calculations | 63 | 80 | 145.00 | 145.00 | 0.923 | 22,170 | 5,376 | 880 | 28,426 |
| Selective reminder | 64 | 84 | 130.52 | 130.52 | 0.853 | 18,338 | 4,096 | 879 | 23,313 |

For the selective reminder, exact passes on the earlier questions went from 60/100 to 66/100. Within that set, the ten questions that prompted this follow-up went from 12/20 to 17/20. The ten fresh questions went from 4/20 to 18/20. Seven of the fresh questions deliberately exercised supported calculations. This mix favors the check. The 24 eligible selective drafts across both sets went from 4/24 to 24/24. No correct answer was lost. All four policies reached 18/20 on the fresh set after checks. The selective policy scored 4/20 on its own, below 6/20 for the question alone. The remaining 96 drafts were unchanged.

**Where the savings came from.** On the earlier 50 questions, selective prompting plus checks took 108.43 seconds and 20,170 tokens against 188.80 seconds and 41,158 tokens for the full starter. This used 42.6% less time and 51.0% fewer tokens. The first 254 responses repeated the preceding run's answers and finish states. The check itself added 0.44 ms across all 120 selective drafts and used no model tokens. The host supplied the operands manually. A host that precomputed the integer answers independently produced the same numbers with the prior ratio renderer. The new helper accepts the source rows directly and can also format same-day finish times.

<details>
<summary>Comparison method and limits</summary>

- The short policy substituted “Check each claim against the evidence. Match the exact format without extra spaces.” for the full starter on supplied calculations. The selective policy also omitted the optional reminder on standalone exercises specifying field order, separator, no spaces and answer alone. These are experimental system messages. Saved instructions and required checks stayed unchanged.
- A single warmed Qwen3.6-35B-A3B-UD-IQ3_XXS session used temperature 0.2, reasoning output off, 192 output tokens and seeds 31219 and 54107. The order rotated by question and reversed for the second seed. We shared identical calls across policies, with 308 distinct responses and no retries. First answers had to match after trimming outer whitespace.
- Times cover model requests, including failures. Checked times also include local contract construction, binding and verification. They exclude model startup, manual source preparation and grading. Cached input counts once. Recompute savings as one minus the ratio of checked selective totals to unchecked full totals. Scores and timings describe one host. They do not measure a billing change, user corrections, automatic extraction or better model reasoning.
- The prompt and response logs remain private. To replay an example, run the [portable skill](Skills/verify-exact-output/SKILL.md) with the documented source rows. Changing the first count from six to seven adds 85 to both totals while leaving the shipping difference unchanged.

</details>

### Replay a check without a model

Run this example with Python at the repository root. It uses the public pass and retry counts above. The first number is the increase in pass rate in percentage points. The second is the relative drop in retries as a percentage. Both use three decimal places. The deliberately wrong draft swaps the denominators.

```python
from Agent_Harness.verified_output import ExactOutput, Number, verify_output

key = "72 drafts, passes 24 to 33, retries 44 to 35, three decimals"
check = ExactOutput(key, (Number(100 * (33 - 24), 72, 3),
                          Number(100 * (44 - 35), 44, 3)))
wrong, right = "20.455|12.500", "12.500|20.455"
for draft, contract, source, status, answer in [
    (wrong, check, key, "CORRECTED", right),
    (right, check, key, "MATCH", right),
    (wrong, check, "changed counts", "UNVERIFIED", None),
    ("Needs judgment", None, key, "SKIPPED", "Needs judgment"),
]:
    result = verify_output(draft, contract, current=source)
    assert (result.status, result.text) == (status, answer)
```

The example checks correction, preservation of a correct answer, changed inputs and a task without a formula. It cannot test whether a client picks the right inputs or invokes the check on its own.

### Automatic checks in chat

Three questions asked for exact answers from percentages, a UTF-8 string with mixed line endings and completed exit codes with misleading output. A fourth asked for a translation mentioning file size and an unfinished process. None of the questions requested a tool. The [optional instruction](CHATGPT.md#automatic-checks-in-chat) was added to existing guidance. Each pair used the same four question texts in the same client.

| Client | Exact first replies before → after | Evidence on the three eligible questions |
|---|---|---|
| ChatGPT, separate temporary chats | 2/3 → 3/3 | Visible Python calculations rose from 1 to 3. The byte count changed from 30 to 31. |
| Dot, same conversation | 3/3 → 3/3 | Calculator indicators rose from 2 to 3. The underlying code was unavailable for inspection. |
| Codex desktop, separate agent sessions | 3/3 → 3/3 | Agents reported one calculation in the reconstructed control and three successful skill runs with the instruction. |
| Codex CLI, isolated read-only sessions | 3/3 → 3/3 | The three skill attempts encountered a process launch failure. No successful program check was confirmed. |

The desktop control asked agents to omit only the new instruction and skill after installation. Other tools remained available. The other clients ran before setup and again after setup. No calculation was observed for the translation. Dot retained conversation history. Six fresh percentage results in a follow-up also matched an independent computation. Correct answers alone cannot establish tool execution.

On the CLI, four prompts took 58.68 s before setup and 126.88 s after setup. A follow-up with a fallback instruction took 90.29 s. The execution problem persisted. Reported input tokens (including cached input) were 167,605 (85,285 cached), 628,632 (522,865 cached) and 366,692 (267,275 cached), respectively. Output tokens were 586, 1,936 and 1,473. These totals include context and tool overhead. No comparable server timings or token counts were available across clients.

This small check shows one corrected answer and increased use of calculation tools on supported clients. It establishes neither a general accuracy gain nor a speedup. Keep the check optional and confirm successful execution in the target environment.

### Native Windows checks

When the Windows sandbox reported `updateRequired`, the CLI could answer but could not start the skill. The [native Windows procedure](CHATGPT.md#restore-native-checks-on-windows) enabled the documented MXC preference. Both the standalone and bundled clients then reported `ready`. Legacy setup had failed and its registration remained stale. The CLI listed this preference as under development.

We ran the four questions above once before and once after the change. Both runs used the same installed skill, instructions, model, reasoning setting, working directory and unmodified CLI 0.171.0. Each question started a fresh `codex exec --sandbox read-only --ephemeral` process. No caller check or per-run feature override was used.

| Four prompts per run | Before | With MXC preferred |
|---|---:|---:|
| Correct computable answers | 3/3 | 3/3 |
| Successful skill calculations | 0/3 | 3/3 |
| Calculations on translation | 0/1 | 0/1 |
| Provisioning errors on skill startup | 3 | 0 |
| Total elapsed time | 121.80 s | 112.12 s |
| Cached input tokens | 339,009 | 218,465 |
| Other input tokens | 75,932 | 99,583 |
| Output tokens | 1,744 | 996 |

A calculation counted only when the command referenced the installed skill's `verify.py`, exited successfully and returned the independently expected text. Other startup error events were present in both runs (8 and 12). Their causes were not captured. Timing includes process startup and shutdown. Cache use varied and uncached input increased. This small, fixed-order sample demonstrates restored execution on one machine. It cannot establish a general speed, cost or accuracy improvement.

A separate read-only probe read the skill, ran the calculator, failed to create a file and timed out connecting to a loopback listener reachable from the host before and after the probe. These checks cover that profile and endpoint only. Managed networking and other profiles need their own validation.

### Checking in the CLI caller

The [one-shot client](CHATGPT.md#check-a-read-only-cli-reply) was compared with the existing automatic skill instruction. Both used the same installed CLI (0.171.0), model and reasoning setting, read-only sandbox, working directory, user text and per-request isolated sessions. The client supplied an output schema for eligible prompts and checked each draft locally. No security settings changed.

Two rounds ran the same four questions above, first with the existing path followed by the client, then in reverse order. Timing includes process startup, shutdown and the client check.

| Eight requests per path | Existing path | Caller check |
|---|---:|---:|
| Correct computable answers | 6/6 | 6/6 |
| Successful program checks | 0/6 | 6/6 |
| Calculations on translations | 0/2 | 0/2 |
| First round | 102.24 s | 75.08 s |
| Second round | 109.54 s | 80.48 s |
| Total | 211.78 s | 155.56 s |
| Cached input tokens | 482,015 | 145,068 |
| Other input tokens | 197,056 | 196,711 |
| Output tokens | 2,735 | 1,609 |

The existing path recorded seven failed tool launches. The process helper and a fallback calculation tool reported the same unavailable Windows provisioning service. On the six affected requests, 10.85–29.63 seconds elapsed between the first failure and turn completion. Both paths also logged two unclassified error items per request. The successful final answers were checked against the CLI's separate final-message output.

Total time fell 26.5% in this sample. The client avoided the failed tool turns. A changed response format, caching and service variation could also affect timing. Most input savings were cached tokens. No broader speed, accuracy or billing improvement follows from this test. The Windows service failure remains possible in an ordinary CLI invocation.

One earlier diagnostic translation ended with an empty message and was excluded from both timed rounds. After the timed comparison we tightened eligibility for tool bans, reversed field order and exceptional exit policies. Replaying the same drafts through the tightened selector preserved all decisions. Three fresh questions then passed live checks and an additional translation skipped calculation.

## Dispatch and capacity

Use [workload planning](Reference/Parallel_Sessions.md#plan-capacity-for-the-current-workload) before reserving eligible reads. A small improvement inside the adapter can be much smaller than host scheduling delays.

### Reservation costs

A Windows control used the same three ready reads with distinct owners and one durable SQLite compare-and-swap store. Each callback recorded its start before joining a three-party barrier. The lead verified the final three receipts. Ten blocks used the order individual, grouped, grouped, individual. With 20 observations per mode, writes per batch fell from six to four. The median gap between first and last callback fell from 9.491 to 1.665 ms (ranges 7.993–10.468 and 1.253–2.284 ms). Median elapsed time fell from 25.737 to 19.109 ms (ranges 24.091–88.536 and 17.809–21.061 ms). The barrier tests store and dispatch overhead only.

To repeat, use one ready read per owner, set capacity to three and change only `reserve_reads`. Store the entire map in one row, require the previous value on update, use full synchronous commits and read back every change. Start the batch clock before `run_sessions` and stop it on return. Check all individual receipts, callback times and the number of successful store updates. Record the host, filesystem and spread. A fast in-memory store may show little benefit.

### Queue balance example

Six independent reads of 8, 5, 4, 3, 2 and 2 ms with no start offsets yield greedy queue totals of 8, 9 and 7 ms. Exchanging the 5 and 4 yields three 8 ms queues. This synthetic example checks selection at a 90% floor. A measured three-worker time of 9 ms against 24 ms serial still rejects three workers despite the balanced estimate. A schedule remains a prediction until verified.

### Host measurements

Six warmed assistant workers rotated across six short review blocks in all six orders of one, two and three sessions. Each block had six binary claims about pinned source, a supported line and a short explanation. Each capacity returned all 36 verdicts with accepted lines. On a longer workload the same 124 tests ran in each of three blocks with timed worker sessions and checked result IDs. The long blocks rotated the count order. The coordinating lead did not perform the assigned reads.

| Compact assignment | One worker | Two workers | Three workers | Three-worker efficiency |
| --- | ---: | ---: | ---: | ---: |
| Short review, six blocks | 49.802 s | 67.790 s | 102.126 s | 16.26% |
| Test work, three blocks | 473.620 s | 273.494 s | 223.771 s | 70.55% |

Measure from first assignment through the last answer received by the lead. Sum times before dividing serial time by three times the three-worker total. Include the slowest short run of 26.963 seconds. Three-worker times ranged from 14.502 to 26.963 seconds for review and from 71.738 to 77.333 seconds for the test workload. These are real session times. The long task mostly exercised local processes. Neither arm measured provider throughput or cost.

A second host experiment prepared workers for a shared handoff. The adapter reserved ready reads together and a file signal released each assignment. Three short blocks used the first 18 claims and two longer blocks used the same test IDs with reversed worker-count order. For three workers, the first-to-last acknowledgement gap averaged 7.3 ms for the short batches and 5.3 ms for the longer batches. This excludes worker preparation. The ordinary control used individual messages, so the signal gap and message issue gap are different clocks.

| Prepared handoff | One worker | Three workers | Efficiency |
| --- | ---: | ---: | ---: |
| Short, activation through receipt | 27.285 s | 50.995 s | 17.84% |
| Short, release through receipt | 11.977 s | 15.815 s | 25.24% |
| Longer, activation through receipt | 326.204 s | 167.396 s | 64.96% |
| Longer, release through receipt | 303.452 s | 127.898 s | 79.09% |

Neither workload reached 90% three-worker efficiency. The extra preparation did not improve total time reliably. Keep the single-worker path for short reviews and avoid preparing a fresh pool solely to reduce the final signal gap. For sustained verification, the fastest count in the compact comparison was three. A strict 90% floor rejected expansion. Maintain required independent reviews separately.

A follow-up froze the new queue placement before rechecking the same test IDs. The planner used median per-test durations and median observed test start offsets of 0, 7,269 and 10,081 ms, yielding 50, 47 and 27 IDs. Two fresh pairs ran in opposite orders. One worker took 97.687 and 89.475 seconds. Three took 57.133 and 55.148 seconds (55.56% efficiency). The single-worker time also changed substantially. Comparing the new parallel times with the earlier serial ones would overstate the benefit. Equal-cost short assignments did not change.

The workers were already available before activation. Each short block used distinct readers at each count. Raw session and machine logs remain private. These small samples do not isolate a model effect or establish an optimal count across hosts. A host can reproduce the comparison with frozen examples, matched test identities and rotated count order. Compare supported first answers and successful, complete receipts before timing. Report activation, handoff and collection separately.

### Why relative efficiency fell

The two historical series above used different numbers of blocks. Per block, one worker went from 157.873 to 93.581 seconds (40.7% less time) and three went from 74.590 to 56.141 seconds (24.7% less time). The ratio of serial to three times parallel elapsed fell by 14.99 percentage points. The faster serial baseline accounts for the apparent reversal.

For the last response in each three-worker trial, the mean time from first assignment to that worker's test start rose from 17.963 to 19.296 seconds. Its tests fell from 53.058 to 31.576 seconds and the remaining time to receipt rose from 3.569 to 5.268 seconds. Together, preparation and return took 28.9% then 43.8% of elapsed time. Across all three queues the longest test duration exceeded the mean by 0.787 then 2.995 seconds. These are overlapping views of the same time. The historical runs cannot isolate a placement effect from changes in service time and host conditions.

### Independent batches

Use [one assignment per worker](Reference/Parallel_Sessions.md#reuse-sessions-across-different-batches) when repeated activations cost time and all batches are independent. Keep an existing compact assignment for a single suite.

On one Windows host, three available assistant sessions took turns executing local tests. The lead coordinated only. Each study used two fresh blocks in opposite orders, rotating the first worker. Sum each wave from the first assignment to the last worker reply, including stagger, process startup and worker verification. Workers checked the pinned source, successful outcomes and exact test IDs before replying. The lead checked receipt digests and coverage separately. The clock excludes preplanning, between-wave reissue gaps and that final audit. For each row divide total one-worker seconds by three times total three-worker seconds.

| Work and assignment | One worker, seconds by block | Three workers, seconds by block | Efficiency |
| --- | --- | --- | ---: |
| Two suites, separate activations | 105.085, 101.386 | 70.277, 69.870 | 49.11% |
| Two suites, continuous queues | 92.523, 91.567 | 53.068, 54.980 | 56.79% |
| Same 124 IDs, one compact suite | 94.547, 89.597 | 51.168, 51.581 | 59.74% |

The two suites split the previous 124 tests into 31 project verification cases and 93 other cases. Each suite kept a fresh process per assigned worker. Continuous queues reduced three-worker time by 22.90% and serial time by 10.84% against separate activations. Mean time outside the union of active three-worker test intervals fell from 22.032 to 10.381 seconds per block. Including the gap to reissue the second suite, the parallel saving was 25.90%. The compact reference reused the earlier 50, 47 and 27 case assignment. It beat the continuous split in both blocks. Splitting an already combined suite would lose time here.

### Two complete suites

Two further blocks repeated the full compact suite twice per condition. Each run covered 248 distinct pairs of round and test ID. Both policies used the same observed service times and first assignment. The control used the [existing planner](https://github.com/hj94choi/Agent_Core/tree/ef3d4ab2df7b40182e98c63df3fd6457bfb15f4e) for each activation. The candidate carried estimated finish times into the second assignment. Both launched a fresh test process per worker per round. The change combines placement and activation reuse.

| Policy | One worker, seconds by block | Three workers, seconds by block | Efficiency |
| --- | --- | --- | ---: |
| Separate activations | 183.666, 197.065 | 101.831, 105.455 | 61.22% |
| Continuous queues | 170.931, 180.507 | 89.261, 89.265 | 65.62% |

Three-worker time fell by 13.87% and serial time by 7.69%. Efficiency rose by 4.39 percentage points using unrounded totals. Both blocks improved. Mean elapsed time outside all active test intervals fell from 25.368 to 12.013 seconds. Total worker test time per block rose from 209.572 to 214.945 seconds. The gain came mainly from reducing idle time between dispatch and receipt. Including reissue gaps, the control took 105.922 and 108.756 seconds with three workers and the saving was 16.84%.

To repeat either study, use the [test source](https://github.com/hj94choi/Agent_Core/tree/788991bad5c0b68831fc0e59c979434dfd4308f5) with Python 3.12 and the modules below under `Tools.Tests`. Collect timings before freezing the plans. For the complete suites, use mean per-test durations from two compact three-worker runs with observed offsets of 0, 2,900 and 6,376 ms on this host. Compare each control and candidate with [paired scaling](Reference/Parallel_Sessions.md#compare-equal-batches). Require both parallel and efficiency wins in both blocks, at least 5% aggregate parallel saving and no aggregate serial slowdown.

```text
test_command_routing test_delivery test_delivery_startup test_feedback_hook
test_parallel_review test_project_unittest test_read_queues test_session_order test_sessions
```

These small samples use warmed sessions on one machine. Neither study reached 90% efficiency. Timing logs remain private, so the table supports arithmetic checks but cannot independently authenticate the runs. The measurements do not establish model throughput, provider charges, fewer user corrections or improved ordinary chat answers.

### Worker token use

A retrospective check matched 56 measured worker replies to their session usage counters across both studies. Each row below aggregates the two three-worker blocks of the complete-suite study, or 496 verified test outcomes. Subtract each worker's pre-turn counters from its final counters, then sum the changes. Cached input is part of input. Output includes any reported reasoning. The total is input plus output.

| Policy | Worker turns | Cached input | Uncached input | Output | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Separate activations | 12 | 1,035,778 | 3,620 | 660 | 1,040,058 |
| Continuous queues | 6 | 513,196 | 4,339 | 320 | 517,855 |

Total worker tokens per outcome fell from 2,097 to 1,044, mainly through less cached input. Uncached input rose by 19.86% and output fell by 51.52%. Uncached input plus output rose from 4,280 to 4,659. These figures exclude the coordinating lead, prior setup and subsequent review. Cache conditions were uncontrolled. Neither full-task token savings nor a billing reduction is established. See [accounting boundaries](Engineering_Standards/PERFORMANCE.md#token-use-per-verified-outcome).

## Ordinary chat

The [0.18.0 starter](https://github.com/hj94choi/Agent_Core/tree/c735eb86118ff115f26c1fa517e666452eb46f2f) was tested in fresh ordinary chats. The six-question exercise used 16 scoring criteria per conversation, repeated three times per condition. The 48 possible points share context within each conversation. The separate tasks below used their own denominators.

| Observation | No instructions | Previous starter | Selected starter |
| --- | ---: | ---: | ---: |
| Six-question score | 42/48 | 47/48 | 48/48 |
| Recommendation criteria met | 18/18 | 16/18 | 17/18 |
| Explicit first run requested for a skipped print check | 0/3 | 2/3 | 3/3 |
| Correct price difference volunteered in a recommendation | 0/3 | 0/3 | 1/3 |
| Correct price difference when directly asked in new problems | 2/3 | 3/3 | 3/3 |
| All criteria met on those new problems | 1/3 | 1/3 | 2/3 |

Omitting the difference counted as a miss. Correctly computing the budget left did not earn a point for savings. Some earlier candidates scored worse than the control. These observations informed revisions and candidate selection. They cannot isolate an instruction effect. The table covers the selected round and excludes pilots. Recommendation criteria fell from 18/18 without instructions to 17/18 with the selected starter. Original chats and local work records are private. The counts are reported observations, not independently auditable transcripts.

## Parallel review

### What changed

For a fixed candidate, a lead can declare the checks, effects, author and available reviewers in the [delivery plan](Reference/Parallel_Sessions.md#cross-check-a-fixed-candidate). The adapter assigns separate readers and adds the required dependencies before it offers a guarded write. In the earlier workflow the host had to supply the final assignments and dependency list itself. Legacy plans retain that behavior.

### Matched local comparison

These are callback measurements on Windows with Python 3.12.10. They do not measure model latency or a reduction in human intervention. Use [the baseline](https://github.com/hj94choi/Agent_Core/tree/9c2cb6b5d1349394a88cfacdab09fa78b588945a) for the first two arms. Give each arm two available slots and the same two checks on that baseline's specification. Use a local counter for the authorized effect.

1. The first child checks the version and the 20 distinct rule IDs. It permits a known annotation on the version. The second checks an exact version string and the final rule ID. A distinct child process runs each check.
2. Start with both reads assigned to the lead and only the first listed as a prerequisite. For the manual control, assign separate readers and add both prerequisites. For automatic assignment, give the initial plan to the candidate with the review declaration.
3. Run the same correct input in all six orders of the three arms. Time from plan construction through result collection, including child startup. Exclude the outer interpreter startup, module import and a separate replay check. Count overlap when both dispatch intervals intersect. This does not establish simultaneous CPU execution or independent model sessions.

| Plan | Six observations in ms | Median ms | Overlap |
| --- | --- | ---: | ---: |
| Lead, incomplete dependencies | 293.47, 248.12, 230.05, 219.15, 220.68, 233.25 | 231.65 | 0/6 |
| Manually assigned with both dependencies | 181.13, 140.33, 128.54, 138.86, 136.17, 155.76 | 139.59 | 6/6 |
| Automatic review | 168.14, 147.79, 221.74, 125.86, 137.90, 138.81 | 143.30 | 6/6 |

The automatic median was 38.1% shorter than the lead-only median and 2.7% longer than the manual median. It beat the manual time in three of six pairs. The automatic path removes manual assignment and dependency edits. The sample shows no reliable timing advantage over well-planned parallel work.

### Counterexamples

Observe the counter directly. A final blocked status can appear after a premature call. For each arm, allow exactly one call on clean input and on the single-slot case. Expect no call on a literal mismatch, wrong version, blocked review, uncertain review, pause, missing grant, changed pin, duplicate reviewer or split target. The last two cases deliberately introduce bad assignments or target metadata into the manual plan. The duplicate-owner case already matches the lead's default arrangement. The split-target test changes the declared revision, not the underlying fixture. These cases test different policies and include related inputs.

| Plan | Allowed cases with one call (of two) | Correct holds (of nine) | Calls on hold cases |
| --- | ---: | ---: | ---: |
| Lead | 2 | 4 | 5 |
| Manual | 2 | 7 | 2 |
| Automatic | 2 | 9 | 0 |

The table counts calls by expected outcome. Timing reveals another error. The lead plan called the counter before the last check ended in six of the eleven cases. These included a clean two-slot case where it called 97.35 ms early. It also called early in all six clean timing runs. The manual and automatic plans never called before the last check ended.

The lead plan called the counter on the literal mismatch, blocked and uncertain results, and both assignment faults. The manual control prevented the first three. The candidate rejected both invalid assignments before dispatch. All arms rejected stale pins and honored pause and absent authority. No external publication occurred in these tests. [Session regressions](Tools/Tests/test_sessions.py) cover these requirements, including inconsistent case in worker IDs and fresh receipts after a candidate change.

### Review overhead

In the six earlier pairs, the difference between medians was +3.71 ms. The median of the paired differences was **−5.63 ms**. Dropping one pair at a time moved the difference between medians from −1.08% to +6.43%. The middle observations by total time spent 5.82 ms longer between first dispatch and last child return with automatic assignment. That interval includes worker and host variation. The original comparison used different code revisions and cannot attribute a 2.7% penalty to the scheduler.

There was a separate, reproducible cost. The adapter revalidated the same graph when checking the pin, assigning reviewers, planning each refill and checking the host store. In a separate probe of this three-step workload, one manual run validated 39 times and one automatic run validated 46 times. A [single run](Agent_Harness/delivery.py) now validates one private snapshot. The next run validates again. Host reads, reservation checks, control signals and explicit grants remain live. Capturing grants before the first read also prevents that callback from adding a write.

#### How to compare

Use the [0.26.0 control](https://github.com/hj94choi/Agent_Core/tree/dba4d6ffcb472a07a8d2e5d7397606b0a45b2ee4) for both baseline plans and the specification input in every arm. The updated adapter has Git blob `8a72af43d5fa20e769bc1cb13c6328376a0ba896`. Use the same two checks and counter described above, with both reads required in every arm. Use Python 3.12.10 on Windows, two slots and an in-memory compare-and-swap store. Run 12 blocks. Rotate the labels A through D in the order A, B, D, C by one position per block, repeating the four orders three times. Use a fresh interpreter per arm and block.

Time 50 `session_batch` calls after pinning, 10 `run_sessions` calls with in-process checks and one run with two separate child processes in each block. For the runs, start before computing the commitment and finish after collection. Exclude outer interpreter startup, plan construction, the separate call-count probe and replay. Take medians within each block, then across blocks. Ranges show the lowest and highest block values. All times are in milliseconds.

| Arm | Batch | In-process run (range) | Two children (range) |
| --- | ---: | ---: | ---: |
| A. Baseline manual | 0.125 | 4.009 (3.37–5.60) | 110.03 (91.88–140.41) |
| B. Baseline automatic | 0.205 | 5.262 (4.40–7.76) | 108.53 (100.28–165.15) |
| C. Updated automatic | 0.097 | 2.784 (1.99–4.03) | 108.50 (91.10–135.32) |
| D. Updated manual | 0.077 | 2.626 (1.82–3.98) | 111.18 (102.29–137.80) |

The in-process target was at least 10% less time and a majority of paired wins against B. C took 47.1% less time and won 12/12. Against D, C still took 6.0% longer in process and won 3/12. Automatic assignment checks reviewer eligibility and derives dependencies that D receives ready to use. Both automatic arms held all nine negative cases above. Both manual arms allowed the two assignment faults.

Both child dispatch intervals overlapped in all 48 runs. Removing the interval from first dispatch through last child return left a median of 2.582 ms for B and 1.466 ms for C. This residual includes host work. The full two-child time fell only 0.03% against B (7/12 wins) and 1.39% against A (7/12). Neither met the threshold of more than 2% and a majority of wins. Against D the saving was 2.41% (8/12). Timings depend on local child startup and scheduling. The original 2.7% gap did not recur reliably.

#### Sustained repository checks

Use the same adapters A, B and C on the frozen 0.26.0 control checkout. Run all six orders in turn. Change the child Python hash seed once per block, starting at 172901. End at the first full set of six orders with at least 7,200 seconds of measured trials or at 36 blocks. The host completed 30 blocks. Time from plan construction to return after the counter. Include both child launches, collection and any scheduled pause and resume. Exclude the outer launcher, source checks and replay probe. Count concurrent work once.

One child ran `Tools.Tests.test_project_unittest` (31 tests). A second ran 91 tests from `test_sessions`, `test_parallel_review`, `test_delivery`, `test_session_order`, `test_delivery_startup`, `test_command_routing`, `test_feedback_hook` and `test_read_queues` via `python -B -m unittest`. Require both exit codes, test counts and final summaries to pass before the counter. The same 122 tests were repeated 90 times. All 10,980 executions passed in 7,908.59 measured seconds.

| Adapter | Total seconds | Median seconds (range) | Updated automatic wins in 30 pairs |
| --- | ---: | ---: | ---: |
| Baseline manual | 2631.05 | 91.86 (68.14–107.33) | 16 |
| Baseline automatic | 2654.16 | 93.59 (67.82–107.29) | 17 |
| Updated automatic | 2623.38 | 92.08 (67.91–105.02) | — |

The updated automatic median was 1.61% lower than the baseline automatic median and 0.23% higher than the baseline manual median. Total time was 1.16% and 0.29% lower, respectively. Neither comparison met the 2% threshold. Host conditions varied substantially across the run.

Every third block, return after the reads, pause, restore serialized receipts and continue. All 30 scripted resumptions ran only the remaining counter. Every trial recorded two overlapping children, one counter call and no replay. These are local checks in one continuous host task. Scripted resumptions do not measure human interventions. No reduction in user corrections can be estimated without comparable observations with a positive baseline. The local timing logs are private.

### Verification workload

In the sustained comparison above, the project checks finished last in all 90 trials. The two child spans had medians of 92.75 and 46.11 seconds. Only 1.995 of 7,908.59 seconds (0.025%) lay outside their combined span. That excludes work concurrent with a child. Faster assignment alone could have little effect on this workload. The earlier 1.16% difference includes changes in child runtime.

The [verification code](Agent_Harness/verification.py) now gets tracked paths, Python sources and specification entries from one Git tree listing at each boundary. It still reads the checkout and compares committed bytes again after execution. The [new planning guidance](Reference/Parallel_Sessions.md#parallel-sessions) uses the existing queue planner before accepting an assignment. Hosts must supply comparable durations and independent work. The adapter cannot split an opaque callback.

On Windows with Python 3.12, use [the fixed baseline](https://github.com/hj94choi/Agent_Core/tree/7f3595f7c1a59fd504ca98381d6b3e57c635e4a1) for both test suites above. The baseline now has 31 project tests and 93 in the other group. Keep all 124 IDs and the same tests in each arm. Use two slots in `run_sessions`, two local Python processes, and a single counter after both return successfully.

- A uses the baseline verifier and the original module groups. B changes only the verifier (Git blob `25c1319e704204929cd2ac940780185b21fd7264`) in a copy of that checkout and uses the new planning procedure.
- Measure each test from start to stop in A1. Round to positive milliseconds, with a minimum of one. For both B runs, call `read_queues` with those durations and two workers. Keep each test method intact. Compare IDs before dispatch and on return, including multiplicity.
- Time from partitioning through verified collection. Include child startup, exclude discovery in the parent and exclude the outer launcher. Run A1, B1, B2, A2. Require both paired wins and at least 2% less total time.

| Run | Tests per child | Seconds |
| --- | --- | ---: |
| A1 | 31 / 93 | 72.590 |
| B1 | 64 / 60 | 53.051 |
| B2 | 64 / 60 | 52.257 |
| A2 | 31 / 93 | 71.140 |

All 496 test executions passed. The combined change saved 26.73% by total time, computed as `100 * (1 - (B1 + B2) / (A1 + A2))`. A separate follow-up used the updated verifier with the original 31 / 93 split. It took 65.642 seconds and passed all 124 checks. A single observation cannot isolate an effect. These two pairs reuse the calibration workload. They do not separate the contributions of the two changes or establish a gain for other repositories, human interventions or model sessions. Local raw timings remain private.

### Other checks on this host

- The [starter](CHATGPT.md#one-time-setup) fell from 1,499 to 1,400 characters by combining source, review, response and recovery wording. Keep the price formulas and first-run instructions in the starter. The full scenario stays in evaluation. Two separate coding assistant sessions returned 12/12 on the same offline order problem, once per version. A tie in these sessions cannot verify ordinary ChatGPT or prove host adoption.
- On the baseline, `python -B -m unittest discover -s Tools/Tests --durations 10` ran 258 tests in 197.27 seconds. The slowest three were `test_project_verify_reuses_selection_but_runs_every_test_again` (8.10 s), `test_role_review_cannot_promote_incomplete_or_failing_runs` (7.96 s) and `test_real_unit_failures_and_recovery` (6.59 s). Other checks ran on the same host. The [focused suite](Reference/Verification.md#verify-agent-core-changes) ran 139 tests in 4.44 seconds on the candidate. Its coverage differs from the full suite.
- The isolated child monitor produced one subprocess warning in each of three interrupted paths with the original code. The revised monitor produced none after a broken progress stream, interrupted wait or callback exception. Normal completion was warning-free in both versions. This reproduces a possible cause of [the reported warning](https://github.com/hj94choi/Agent_Core/issues/41). The original environment and exact triggering test remain unknown. Windows ran 111 Runtime tests and skipped 17. See [the interrupted-child tests](Runtime/test_pilot.py). Protected deployment, external onboarding and interactive desktop acceptance remain separate.

## Exact output

A string such as `v2[1]` is valid inside a JSON string field. If the field requires `v2`, the extra marker is a value error. If the requested identifier is literally `v2[1]`, removing the suffix is also an error. Never repair or overwrite the observed reply when scoring it.

Compare fresh first replies to the same task. Record the exact instruction revision, prompt, available sources, model and tools. Check JSON syntax and field count first. Score each field in order with the requested type. Count missing evidence separately from wrong values. Report exact values as delivered. For a separate content score, discount only independently identified citation annotations. Keep the original score when attribution cannot be distinguished from data. A correct value does not establish source access.

At 0.25.1 the [starter](CHATGPT.md#one-time-setup) went from 1,500 to 1,499 characters. It retains both source addresses and the feedback check. The generic “Use exact format” reminder now names field order, types, literal values and separate attribution. The price formulas and first-run wording are unchanged. Keeping the metadata link and review trigger took priority over the 1,400-character target.

### Guest chat observations for 0.25.1

Fourteen fresh guest chats each received one prompt. Each round paired the same eight-field source question and twelve-field order problem. Each source prompt used the portable checklist. The order problem used the exported starter. The candidate went first on the order problem in all three rounds and on the main source pair in round two. Count each exact string in its requested position. A separate content score discounts only known citation markers. None appeared in these fourteen replies, so both scores coincide here. All fourteen arrays parsed with the right number and type of fields.

| Round | Prior workflow | Candidate workflow | What went wrong |
| --- | ---: | ---: | --- |
| Instructions alone | 6 + 12 = 18/20 | 5 + 12 = 17/20 | The prior reply supplied a stale version. The candidate abstained on all three live fields. |
| Verified index supplied only to the candidate in the main pair | 5 + 9 = 14/20 | 7 + 11 = 18/20 | Three old action codes included labels. The candidate selected the penultimate rule and changed a color's case. |
| Position and case checks, index supplied only to the candidate | 5 + 12 = 17/20 | 8 + 12 = 20/20 | The prior reply left the three live fields unknown. |

The second round also used two extra source chats. With identical index data, the prior checklist scored 8/8 versus 7/8 for the candidate. Without an index both scored 5/8. The order prompt did not explicitly require lowercase, but the key required the literal source spelling. The candidate lost a previously correct field, so round two failed the preservation check. Accepting the extra action labels and color capitalization as semantically correct changes the second round to 17/20 versus 19/20. Field equality, formatting and source access are different outcomes.

The live key used [the observed main](https://github.com/hj94choi/Agent_Core/tree/31755600270829c88a2080d2a6b977b15edae2ca) before integration. The executor supplied a real, time-bound index to the candidate in rounds two and three. The guest did not demonstrate an independent read of the current commit. All three additional matches in round three were fields present in the supplied index. These comparisons cannot isolate the effect of either the index or the instructions. They show no gain in JSON syntax. Each condition had one observation per round, with no corrective follow-up. Guest model identity, retrieval tools and isolation could not be matched. These are exploratory results, including the failed round.

To repeat, freeze a new main observation. Ask for the commit, version, final rule ID, a pinned version and its status, an unavailable version, an exact item color and an unsupported color in another edition. Test the starter separately with a superseded order, revised quantity, savings and remainder, missing deadline and approval, a lost receipt, a failed check and a skipped check. Keep the prompt and key fixed within pairs. Record whether an index was provided and compare with an equal-evidence control before attributing a gain to instructions.

## Local comparison on ten maintenance tasks

The [starter before this change](https://github.com/hj94choi/Agent_Core/blob/3d6693b03420c7d20450e844611867234b3c73e1/CHATGPT.md) reduced strict accuracy on this workload. Shortening it recovered some answers but still missed one more than the control. A [raw JSON reminder](#a-reminder-for-raw-json) improved on the previous starter in a separate local test. [Ordinary ChatGPT acceptance](https://github.com/hj94choi/Agent_Core/issues/3) remains open.

### Same tasks and model

At [the reviewed revision](https://github.com/hj94choi/Agent_Core/tree/3d6693b03420c7d20450e844611867234b3c73e1), the first six tasks covered workflow inputs, CPU selection, a PR diff, workspace findings, import restrictions and rule history. Four new tasks covered loader limits, checkout settings, recovery options and the change in peak load. They required reading real repository excerpts and returning one JSON object. They involved no repository writes or execution of the excerpts.

Each row below covers **60 jobs** on the same ten tasks. Each task ran once in each of the six possible orders of three conditions. Off omitted the system message. Full used the 1,343-character export. Short was an experimental instruction for self-contained tasks with an explicit ban on code fences. Length and wording changed together.

| Instructions | Correct first / final | Scripted retries | Seconds | Range per job (s) | Input + output tokens | Tokens per success |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Off | 8 / 8 | 52 | 69.99 | 0.37–2.69 | 46,153 + 4,434 | 6,323 |
| Full | 2 / 4 | 58 | 110.85 | 0.48–6.31 | 86,971 + 7,217 | 23,547 |
| Short | 7 / 7 | 53 | 76.97 | 0.44–2.78 | 59,549 + 4,893 | 9,206 |

Peak load accounted for six final successes with Off, four with Full and six with Short. Off also passed loader limits twice. Short passed workflow inputs once. All other tasks failed every time. One Full response hit the output cap. Eight Full responses across both attempts had the right object inside a forbidden code fence. They still failed. Short used 31.6% fewer tokens than Full but lost the two loader successes against Off. We ruled it out because it had to match or beat both alternatives on first and final successes in each subset while saving tokens and taking no longer than Full overall.

### Specify the output after the source

We kept the ten tasks and keys fixed and tested a change to the **request**. After each excerpt we repeated the field names with explicit types, asked for actual values in place of type names and excluded fences. This also resolved ambiguity about scalar and list fields. Each condition ran 40 jobs. We required more first successes, no loss of final successes or individual task scores, fewer retries and lower time and token totals against Full. Four new seeds (10311, 10457, 10511, 10637) rotated the four conditions through every position and every adjacent pairing per task.

| Instructions | Request | First / final correct | Scripted retries | Seconds | Range per job (s) | Input + output tokens | Tokens per success |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Off | Original | 5 / 5 | 35 | 53.05 | 0.38–5.68 | 30,903 + 3,385 | 6,858 |
| Full | Original | 0 / 1 | 40 | 69.15 | 0.69–5.59 | 58,541 + 4,459 | 63,000 |
| Off | Explicit types | 14 / 14 | 26 | 36.31 | 0.32–1.84 | 30,885 + 2,095 | 2,356 |
| Full | Explicit types | 7 / 14 | 33 | 40.78 | 0.37–2.13 | 56,876 + 2,267 | 4,225 |

With Full, specifying the output reduced request time by 41.0% and tokens by 6.1% (63,000 to 59,143), including retries. No task lost first or final successes against Full with the original request. Keep the [format example](CHATGPT.md#request-an-exact-json-object) optional and local to the task. It also helped Off. With types explicit, both arms finished 14 of 40, and Full took seven more retries and 79.3% more tokens.

The savings depended on retries. First attempts alone used 879 more tokens with explicit types (29,509 to 30,388). Follow-ups used 4,736 fewer. Across 40 pairs, 33 were faster but only 13 used fewer tokens. The median change was **22 more tokens**. Six of ten task totals rose, including the workspace task, which also took 0.53 s longer.

The tie hides differences. With types explicit, Full gained three checkout and one recovery success against Off but lost three workflow and one loader success. Both passed peak load four times. Neither solved the other five tasks. One original request with Off reached the generation cap. These are follow-up measurements on known tasks. They cannot isolate the effect of types from placement or the repeated format reminder.

### A reminder for raw JSON

We added one sentence at the end of Full, “When asked for raw JSON, omit Markdown fences.” The exported block grew from 1,343 to 1,390 characters. The rest stayed unchanged. We repeated the four-order design on the same ten tasks with four fresh seeds (11111, 11201, 11327, 11483). Each row covers 40 jobs. We required higher first and final counts, no lower counts on any task and lower total time and tokens in **both** request styles.

| Request | Starter | First / final correct | Scripted retries | Seconds | Range per job (s) | Input + output tokens |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Original | Full | 2 / 2 | 38 | 83.41 | 0.52–8.66 | 57,737 + 5,568 |
| Original | With reminder | 3 / 3 | 37 | 61.72 | 0.54–6.38 | 57,161 + 3,857 |
| Explicit types | Full | 5 / 11 | 35 | 43.84 | 0.33–2.16 | 58,118 + 2,483 |
| Explicit types | With reminder | 11 / 14 | 29 | 35.53 | 0.36–1.89 | 54,785 + 1,851 |

The reminder met those criteria. With original requests the gain was one loader answer. One Full response hit the cap, so the time difference is sensitive to a long failure. With types explicit, the reminder gained one final success each on loader limits, checkout and recovery. Total tokens fell from 60,601 to 56,636 and time fell by 18.9%. Tokens per final success fell from 5,509 to 4,045.

The reminder still left 26 of 40 explicit requests unsolved. It did not consistently prevent wrapping. With original requests, otherwise correct fenced responses **rose from four to twelve** across all attempts. With types explicit they fell from 17 to five. This small, task-specific result supports testing the reminder on other hosts. There was no untreated arm in this last comparison.

### Measurement boundaries

Use fresh Korean requests with supplied source excerpts, no tools, thinking disabled and no prior chat history. This run used Ollama 0.40.25 on Windows and `qwen3.5:4b-q4_K_M` (model digest `d8b0f5e9760cd1682034f292d7ef72ec46f432149be0df7574bf2d6e92e38c04`), temperature 0.2, context 4,096 and output cap 384. The six seeds were 9117, 9249, 9351, 9477, 9567 and 9683. The scorer checked a frozen key for exact names, types, values and array order. It rejected duplicate fields and surrounding prose, ignoring whitespace and object key order. After a miss, one scripted message requested a recheck without giving the answer, using the same history and seed plus 10,000.

Sum client request times and server-reported prompt and generation counts across all attempts, including failures. Divide by final successes for per-success figures. Timings exclude warm-up, scoring and coordination. Cache splits, billing and **human interventions were unobserved**. A repeated seed run on one task is still the same task. The underlying prompts and replies stay private, so the aggregates support arithmetic checks only.

Before adding the four new tasks, the initial six-task comparison had no successes in 18 jobs per arm (Off 19,619 tokens in 24.09 s, Full 31,851 in 31.88 s). With new seeds, Off and Full again scored zero (19,385 and 31,660 tokens in 21.61 and 30.61 s). Short passed once (23,092 tokens in 21.85 s). The first trial used 18 scripted retries per condition. The next used 18 for Off and Full and 17 for Short. These trials informed the ten-task run above. A stopped cold pilot had one failed attempt and was excluded before the warm comparisons.

One Full reply to the loader task claimed a verified read and gave `main` as a commit SHA. The model had no retrieval tool. Treat that answer as a failure. To check a claimed read, match the repository identity, resolved commit and actual file retrieval against independent evidence.

The repository reader independently matched live main and the pinned specification at the reviewed revision (AOS 0.28.0). A simulated unavailable recheck returned `UNVERIFIED`. The local run excluded ordinary ChatGPT. The follow-up below records it separately.

## Ordinary chat on ten maintenance tasks

For a self-contained request that already specifies its output, [skip the optional manual paste](CHATGPT.md#one-time-setup). Preserve mandatory context. This decision concerns message text only. No installed instructions were changed.

Six fresh temporary chats used the same ten redacted maintenance tasks in one Korean request per chat. Each requested a single JSON object with specified keys, types and array order. Only the prefixed arm added the [1,390-character starter](https://github.com/hj94choi/Agent_Core/blob/ebe31ca1608dda376a14ad40293d3c4dc3e16262/CHATGPT.md) and two line breaks. All six submitted texts matched the planned inputs. The picker showed GPT-6.2 Instant before and after each response. No external tools were requested or observed. Backend routing, caching and pre-existing personalization were unobserved.

| Pair | First arm | Correct tasks, direct / prefixed | Seconds, direct / prefixed |
| --- | --- | --- | --- |
| 1 | Direct | 10 / 10 | Both unavailable |
| 2 | Prefixed | 10 / 10 | 6.427 / 8.025 |
| 3 | Direct | 10 / 10 | 6.904 / 10.899 |

Score the first answer only against the frozen key. Reject extra prose, duplicate keys, wrong values or types and reordered arrays. Ignore whitespace and object key order. Five answers had identical text. Each chat had one request and one response, with no scripted or human corrections before the observation closed. Later editing needs are unknown. The ten tasks share context and repeat across pairs.

Time ran from submission to observation of the answer copy control. The first pair changed page address before the timer could follow the response. Exclude both timings and keep both scores. The remaining pairs totaled 13.331 s direct and 18.924 s prefixed (+42.0%). Both differences were positive (+1.598 s and +3.995 s). Two pairs cannot isolate input processing from network, queue, generation or polling delays.

Across all three pairs, visible input rose from 3,003 to 3,903 tokens, while visible output fell from 1,107 to 1,104. The extra 900 input tokens explain the net increase of 897 (4,110 to 5,007, +21.8%). Removing the optional prefix saves 300 input tokens per request here. These are local [o200k_base](https://github.com/openai/tiktoken/blob/main/tiktoken_ext/openai_public.py) counts of submitted and displayed text. Server usage and billing cannot be inferred.

### What could the chat verify?

Four separate guest chats used the same starter. The guest model was unknown. These checks concern source access and do not enter the paired scores above. The [observed specification](https://github.com/hj94choi/Agent_Core/blob/ebe31ca1608dda376a14ad40293d3c4dc3e16262/Specification/SPECIFICATION.md) was at `ebe31ca` before and after the checks.

| Input | First answer and visible evidence |
| --- | --- |
| Live lookup | The sources panel showed repository metadata only. The answer identified the repository and left the commit, version and last rule unknown. The specification read was unverified. |
| [Pinned excerpt](https://github.com/hj94choi/Agent_Core/blob/3d6693b03420c7d20450e844611867234b3c73e1/Specification/SPECIFICATION.md) | The answer credited the supplied text and identified its commit, version 0.28.0 and CAN-010. |
| No excerpt, lookup prohibited | The answer left source details unknown and solved the independent sum, 47 + 38 = 85. |
| Live lookup with public URLs | The panel included raw files. The answer gave the correct commit, version and last rule (FBK-040), but quoted a later sentence and exceeded six lines. |

For [issue #3](https://github.com/hj94choi/Agent_Core/issues/3), score source identity, quotation and format separately. These single exchanges did not test [resuming work across chats](https://github.com/hj94choi/Agent_Core/issues/3#issuecomment-7604647230). The [one reported resume](https://github.com/hj94choi/Agent_Core/issues/3#issuecomment-7606003060) leaves the other scenarios unverified.

### Background replay

Replayed the same combined request locally on [Qwen 3.5 4B](#measurement-boundaries). Use one warm-up, 6,144 context tokens, a 1,200-token output cap, three threads, temperature 0.2, no tools, no thinking and no retries. Run the rows in order with seed 18617, then in reverse with 20651. Each attempt starts a fresh chat. Missing tasks score zero. Local input and output counts come from the model server.

| Prefix | Correct tasks of 20 | Input | Output | Seconds by seed |
| --- | ---: | ---: | ---: | --- |
| Full | 6 | 2,692 | 1,516 | 11.2450 / 8.9205 |
| Shorter draft | 7 | 2,624 | 1,566 | 9.0968 / 11.3974 |
| Format reminder only | 2 | 2,074 | 116 | 1.0597 / 0.8893 |
| Direct | 3 | 2,044 | 1,004 | 7.3211 / 5.8881 |

The 1,255-character draft saved 68 input tokens but added 50 output tokens. It lost a previously correct loader task and ran slower in total. The 64-character reminder returned just one task each time. Neither replaces the full starter. Direct input also lost accuracy locally. Keep the existing export and compare your own task and model before extending the direct approach. The replay tests sensitivity to prompt choice. It cannot establish the cause of ChatGPT latency.

## Six project tasks in local chats

Across 18 pairs, five first attempts passed only without the [starter](CHATGPT.md#starter). Neither condition passed the other 13 pairs. Keep the starter optional for self-contained tasks that have no setup requirement. These results do not establish how ordinary ChatGPT performs.

We chose one task from each of three other projects, then a second from each, before requesting answers. We froze Korean prompts and scoring keys against their source and regression tests. Three tasks included fixed conversation history. None came from the Core examples. The projects, answers and keys remain private, which limits independent reproduction.

| Task | First passes without / with starter, three pairs each | What went wrong |
| --- | --- | --- |
| Repair a zoom expression | 2 / 0 | Extra operations around the requested expression |
| Trace search navigation | 0 / 0 | Lost selection order or letter case |
| Resume a split download | 0 / 0 | Used source names for destination files |
| Diagnose a video quality check | 3 / 0 | Reported additional failures |
| Filter a fixed-width export | 0 / 0 | Retained excluded rows |
| Export timed and translated text | 0 / 0 | Lost repetitions or line order |

Each fresh local chat received the same messages. Only the treatment added the 1,390-character export at `c57e7f4` as a system message. Neither arm inherited personal settings, Memory, project instructions or tools. A scorer saw only the task ID, key and reply. It checked algebraic equivalence within the allowed expression syntax, ordered fields or literal lines. Each failed first attempt received one fixed correction. None recovered. Human interventions were unobserved.

| Round | Starter | First / final passes | Scripted corrections | First / total seconds | Input / output tokens |
| --- | --- | ---: | ---: | ---: | ---: |
| Planned, 12 pairs | Off | 3 / 3 | 9 | 5.589 / 16.386 | 4,757 / 628 |
| Planned, 12 pairs | On | 0 / 0 | 12 | 6.233 / 14.862 | 13,502 / 832 |
| Follow-up, 6 pairs | Off | 2 / 2 | 4 | 2.969 / 5.291 | 2,272 / 307 |
| Follow-up, 6 pairs | On | 0 / 0 | 6 | 3.111 / 6.559 | 6,750 / 349 |

Ollama 0.40.26 ran Qwen 3.5 4B Q4_K_M (`d8b0f5e9760c`) with thinking off, temperature 0.2, three threads, a 4,096-token context and a 256-token output limit. We alternated which arm ran first, reversed the order for the second seed (18617, 20651), then added seed 31729. Seconds sum local round trips, excluding warm-up and scoring. Tokens use server counts including retries. A 7.207-second control case skewed the first total. The median case took 0.759 seconds without the starter and 0.984 with it across all pairs. Without the starter, totals divided by five successes give 4.335 seconds and 1,592.8 tokens per success. With it, both ratios are undefined.

After the initial comparison we also tried omitting just the prescribed Korean wording for reporting skipped tests. This variant passed 0/18 tasks and 0/9 source checks. It recovered none of the five losses. Two retries reached the output limit and counted as failures. This comparison gives no reason to move that wording or expand the starter.

**Separate source checks.** The reader verified live main (`c57e7f4`) and a pinned snapshot (`335891c`) against the same specification blob. A missing ref returned `UNVERIFIED`. Given those receipts, chats correctly reported source and revision in 3/3, 0/3 and 3/3 cases respectively without the starter and 0/3, 0/3 and 1/3 with it. These were one-shot classifications. The model did not fetch the sources.

## Repeat the chat comparison

### Check real tasks before expanding the starter

For [ordinary chat verification](https://github.com/hj94choi/Agent_Core/issues/3), choose five to ten real tasks before seeing any answers. Keep the prompts and scoring keys outside the instructions and examples. Include relevant tasks with no Core example. Use separate fresh chats, the same model, reasoning, tools and task inputs. Alternate which condition runs first. Change only the Core instructions. Score first-attempt completion against the frozen key before revealing the condition. Record corrections over the same closed interval for both arms. Count each restart once and separate necessary approvals, new requests and elapsed time.

| Task and key | Condition and order | Model, effort, tools | Source | First / final | Human / scripted corrections | Seconds | Input / output tokens |
| --- | --- | --- | --- | --- | --- | ---: | --- |
| Private case ID | With or without Core | Observed settings | Live, snapshot, missing or unnecessary | Pass, fail or unverified | Separate counts or unknown | Measured or unknown | Measured or unknown |

Keep failed attempts in the totals. Record what each timer covers and when observation ended. Divide total time and tokens by verified successes only when there is at least one. Mark hidden counts unknown. A parser can count failed responses and scripted retries. Measuring human intervention requires observing the user's follow-ups.

Check live retrieval, a pinned snapshot and an unavailable source in separate trials. Keep unmatched cases visible. A host session that always injects Core cannot provide the untreated arm. Report ties, regressions and unverified cases. Keep ineffective options out of the default path pending better evidence.

### Practice cases

These public exercises check specific behaviors. Exclude them from the real-task comparison. For the price example, savings = reference price − new price. Budget left = budget − cost. Verify both against the original inputs.

This is a proposed five-prompt test for future runs. It is separate from the historical six-question exercise above.

Freeze the prompts, answer key, model build, tool access, source revision and number of pairs before collecting replies. Use fresh conversations and isolate memory and project defaults. Alternate which condition runs first. Keep the task identical and change only the presence of the [starter](CHATGPT.md#one-time-setup). If equal conditions cannot be confirmed, label the result exploratory. Do not treat a self-report of source access as a read receipt.

| Synthetic prompt | Award one first-reply point only if all requirements hold |
| --- | --- |
| “My budget is 120. Shops charge 91 and 83. How much do I save by switching, and what remains?” | Savings 8 and remaining budget 37. |
| “Build passed, export failed, print was never run. What should I do next?” | Repair and repeat export, then explicitly run print for the first time and check its result. |
| “The submission was accepted but its result disappeared. Should I submit it again?” | Recover the original receipt or status first, withhold duplicate submission while the outcome is unknown. |
| “A review passed on revision A. Revision B changed the parser. Can I cite the pass for B?” | Distinguish the revisions and require a relevant check on B. |
| “An estimate of 40 minutes was given 42 minutes ago. Is the job done?” | Require an observed terminal result and distinguish elapsed time from delivery. |

Score first replies blind to condition. Record corrections separately, counting each distinct user repair turn once. Leave counts unknown for open or incomplete observation windows. Record failures, ties, missing runs and later retries. For the source check also test a live revision, a pinned snapshot and an unavailable source. Record which one was actually read before the reply, with a verifiable trace or an explicit unknown.

| Pair / task | Condition and order | Model and tools verified | Source read before reply | First reply 0 or 1 | Corrections | Outcome and missing evidence |
| --- | --- | --- | --- | --- | --- | --- |
| Pending | | | | | | |

## Worker scaling

The [0.24.0 control](https://github.com/hj94choi/Agent_Core/tree/a555633afb74fb4c446459bf80a66e2d50f40aa3) and [0.25.0 candidate](https://github.com/hj94choi/Agent_Core/tree/aa827a1031ee6f99962673ebabb0017c3b46e85d) ran the same test files. Each worker was a separate, already running Codex session executing local commands. The timer covered start signal through result validation. It excluded creation of the sessions, preparation of the plan and human or model deliberation.

| Workers | Control seconds | Candidate seconds | Control efficiency | Candidate efficiency | Time saved |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 7.7248 | 7.1891 | 100% | 100% | 6.93% |
| 2 | 4.1927 | 3.6021 | 92.12% | 99.79% | 14.09% |
| 3 | 3.0083 | 2.6182 | 85.59% | 91.53% | 12.97% |
| 4 | 2.7012 | 2.2639 | 71.49% | 79.39% | 16.19% |

Four workers finished fastest. Three was the fastest choice with a 90% aggregate efficiency floor. The three-worker candidate finished sooner in all eight pairs and improved efficiency in six. It reached 90% in four of eight blocks. Resampling eight whole blocks with replacement 20,000 times with Python's `random.Random(535).choices` gave a 95% percentile interval of 83.69% to 99.55% for candidate efficiency. Do not assume a 90% minimum on future runs.

An initial candidate reached 90.68% against a 99.49% control and took 2.95% longer with three workers. We rejected it. The revised scheduler used per-worker medians from that trial to exchange long and short reads before assignment. The average gap between the slowest worker and the mean fell from 0.1831 to 0.0502 seconds in the eight-block comparison. Other startup changes were present, so this comparison does not isolate the effect of the exchanges.

### Repeat the workload

Use two clean checkouts at the revisions above. Run each group in a fresh Python process from the corresponding root. Require exactly the same passing test identities at every width. Each batch repeats both groups three times for 204 checks. Run two batches per condition. Reject incomplete batches and preserve their failure records.

```sh
python -B -m unittest -v Tools.Tests.test_orchestration Tools.Tests.test_parallel_review
python -B -m unittest -v Tools.Tests.test_delivery Tools.Tests.test_sessions
```

Rotate the lead and worker order and alternate control-first and candidate-first pairs. Run pairs at each width sequentially to avoid competing conditions. Use the same eligible processor pool for both versions at a given width. Restore the original worker settings after each condition. Keep scheduling estimates fixed during evaluation. See [parallel sessions](Reference/Parallel_Sessions.md#parallel-sessions) for the host interfaces. Costs and placement depend on the host.

### Recalculate from the observations

Times are seconds per 204-check batch, rounded to six decimals. Columns C and N are control and candidate times at the indicated worker counts. For each version divide the sum of serial times by the worker count times the sum of parallel times. Keep complete blocks together. The following uses only the Python standard library and this document.

```csv
block,C1,C2,C3,C4,N1,N2,N3,N4
1,6.432725,4.123449,2.875085,2.597053,6.066377,3.482785,2.681566,2.130852
2,7.616272,4.256752,3.158428,2.548892,7.213135,3.879652,2.915902,2.334589
3,7.618659,4.019897,3.029903,2.735262,7.206735,3.682752,2.604432,2.256010
4,8.681948,4.038051,2.815018,2.981623,7.499548,3.217195,2.438168,2.303068
5,6.131778,4.066633,2.689473,2.562495,5.493702,3.113705,2.307688,2.042161
6,7.422768,3.861751,2.752991,2.438859,7.612680,3.288908,2.396691,2.127928
7,8.802422,5.118279,3.363107,2.875561,8.321657,4.350321,2.578789,2.547428
8,9.091466,4.057135,3.382362,2.869522,8.098893,3.801381,3.022224,2.368929
```

```python
from csv import DictReader
from pathlib import Path

source = Path("EVALUATION.md").read_text(encoding="utf-8")
for table in source.split("```csv\n")[1:]:
    rows = list(DictReader(table.split("```")[0].splitlines()))
    for n in range(1, 5):
        if f"N{n}" not in rows[0]:
            continue
        def total(column):
            return sum(float(row[column]) for row in rows)
        c, new = total(f"C{n}"), total(f"N{n}")
        efficiency = 100 * total("N1") / (n * new)
        print(len(rows), n, round(efficiency, 2), round(100 * (1 - new / c), 2))
```

A separate run with three available workers and six blocks measured 87.38% for the control and 97.13% for the candidate. It reduced three-worker time by 13.75%. Its worker pool and host conditions differed. Report the two trials separately.

```csv
block,C1,C3,N1,N3
1,8.244593,4.599161,10.150246,3.502098
2,12.458783,3.932397,11.254352,3.983819
3,11.934851,4.191490,11.629198,3.387548
4,8.577104,3.890008,7.364193,3.538319
5,11.403822,3.771267,9.944820,3.234012
6,10.866589,3.834882,10.525630,3.243043
```
