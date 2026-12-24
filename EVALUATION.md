# What changed in practice?

| Question | Evidence | Limit |
| --- | --- | --- |
| Did the starter instructions help with ordinary answers? | [Six synthetic questions](#ordinary-chat) scored 42/48 without instructions and 48/48 with the selected instructions. Two of three answers to a separate recommendation task omitted a price difference. | Small exploratory comparison. The model and tool configuration could not be verified as identical across fresh chats. |
| Did the scheduler finish the same work sooner? | [Eight paired blocks](#worker-scaling) took 3.0083 seconds per batch with three workers on the baseline and 2.6182 on the candidate. | Reused workers on one Windows host. No measurement of model response time or cold startup. |
| Will another user get the same results? | [A repeatable scoring plan](#repeat-the-chat-comparison) is available. | Independent adoption and matched first replies remain [open](https://github.com/hj94choi/Agent_Core/issues/3). |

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

## Exact output

A string such as `v2[1]` is valid inside a JSON string field. If the field requires `v2`, the extra marker is a value error. If the requested identifier is literally `v2[1]`, removing the suffix is also an error. Never repair or overwrite the observed reply when scoring it.

Compare fresh first replies to the same task. Record the exact instruction revision, prompt, available sources, model and tools. Check JSON syntax and field count first. Score each field in order with the requested type. Count missing evidence separately from wrong values. Report exact values as delivered. For a separate content score, discount only independently identified citation annotations. Keep the original score when attribution cannot be distinguished from data. A correct value does not establish source access.

The [starter](CHATGPT.md#one-time-setup) went from 1,500 to 1,499 characters. It retains both source addresses and the feedback check. The generic “Use exact format” reminder now names field order, types, literal values and separate attribution. The price formulas and first-run wording are unchanged. Keeping the metadata link and review trigger took priority over the 1,400-character target.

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
