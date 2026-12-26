# What changed in practice?

| Question | Evidence | Limit |
| --- | --- | --- |
| Did the starter instructions help with ordinary answers? | [Six synthetic questions](#ordinary-chat) scored 42/48 without instructions and 48/48 with the selected instructions. Two of three answers to a separate recommendation task omitted a price difference. | Small exploratory comparison. The model and tool configuration could not be verified as identical across fresh chats. |
| Did the scheduler finish the same work sooner? | [Eight paired blocks](#worker-scaling) took 3.0083 seconds per batch with three workers on the baseline and 2.6182 on the candidate. | Reused workers on one Windows host. No measurement of model response time or cold startup. |
| Will another user get the same results? | [A repeatable scoring plan](#repeat-the-chat-comparison) is available. | Independent adoption and matched first replies remain [open](https://github.com/hj94choi/Agent_Core/issues/3). |

## Dispatch and capacity

Use [workload planning](QUICKSTART.md#plan-capacity-for-the-current-workload) before reserving eligible reads. A small improvement inside the adapter can be much smaller than host scheduling delays.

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

For a fixed candidate, a lead can declare the checks, effects, author and available reviewers in the [delivery plan](QUICKSTART.md#cross-check-a-fixed-candidate). The adapter assigns separate readers and adds the required dependencies before it offers a guarded write. In the earlier workflow the host had to supply the final assignments and dependency list itself. Legacy plans retain that behavior.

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

The [verification code](Agent_Harness/verification.py) now gets tracked paths, Python sources and specification entries from one Git tree listing at each boundary. It still reads the checkout and compares committed bytes again after execution. The [new planning guidance](QUICKSTART.md#parallel-sessions) uses the existing queue planner before accepting an assignment. Hosts must supply comparable durations and independent work. The adapter cannot split an opaque callback.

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
- On the baseline, `python -B -m unittest discover -s Tools/Tests --durations 10` ran 258 tests in 197.27 seconds. The slowest three were `test_project_verify_reuses_selection_but_runs_every_test_again` (8.10 s), `test_role_review_cannot_promote_incomplete_or_failing_runs` (7.96 s) and `test_real_unit_failures_and_recovery` (6.59 s). Other checks ran on the same host. The [focused suite](QUICKSTART.md#verify-agent-core-changes) ran 139 tests in 4.44 seconds on the candidate. Its coverage differs from the full suite.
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

## Repeat the chat comparison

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

Rotate the lead and worker order and alternate control-first and candidate-first pairs. Run pairs at each width sequentially to avoid competing conditions. Use the same eligible processor pool for both versions at a given width. Restore the original worker settings after each condition. Keep scheduling estimates fixed during evaluation. See [parallel sessions](QUICKSTART.md#parallel-sessions) for the host interfaces. Costs and placement depend on the host.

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
