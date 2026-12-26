# Performance Optimization Standard

## Select checks by change impact

- **New program:** Choose technology for the expected workload and host. Design the main user paths so they can be timed or profiled and capture the first usable baseline when they run.
- **Existing program:** Identify affected paths such as startup, frequently used UI or data operations, network calls, resource cleanup, builds or packaging. For material changes, capture or reuse a comparable baseline before editing when practical. Select the affected metrics and functional checks, including settings and compatibility where relevant.
- **Optimization task:** Reproduce the bottleneck under a representative workload, identify the cause and make the smallest relevant change. Use the comparison below to decide whether to retain it.

Treat wording changes and style-only changes without plausible performance impact as focused checks under [DEVELOPMENT.md](DEVELOPMENT.md#verification-by-change-impact). Existing project performance and release gates remain binding.

## Measure distinct goals separately

- Executable size and total distribution size are different measures.
- Measure startup, first and repeat tab entry, throughput, idle and active memory, and UI responsiveness separately.
- Modularization alone does not reduce executable size or CPU time.
- Distinguish developer wait time (focused tests, full regression, dependency preparation, packaging and startup checks) from user-visible runtime performance.

## Evidence for an improvement

Before the trial, define the outcome, comparison, unit, sample count, acceptance threshold and stopping rule. Keep the original measurements and failed trials. Match inputs and identify the exact candidates. Separate absolute performance from change against the control.

Make the result discoverable from the project entry point. Include the denominator, observed spread, regressions, omitted checks, environment differences and a way to recompute the claim. If raw material is private, retain it privately and publish only authorized, disclosure-reviewed aggregates or synthetic examples. Mark any limits on independent verification.

Test passes establish behavior under the exercised conditions. To assess an assistant's effect on replies, compare matched first attempts with and without the intervention and count later user corrections separately. See [the worked comparison and scoring plan](../EVALUATION.md).

### Token use per verified outcome

Keep quality and required checks fixed. Compare elapsed time and tokens per accepted result, including retries, rejected attempts and coordination. Use measured usage deltas for the same boundaries. Separate the lead and workers, cached and uncached input, and output. Do not count cached input or reasoning twice when included in larger totals. State which parts are unobserved. Report an increase in uncached input even when total tokens fall. Without applicable rates and billing evidence, leave the cost difference unknown.

Avoid resending whole histories when a short reference and the necessary evidence suffice. Reuse matching reads, request focused results and retain detailed evidence at the source. Confirm that the recipient can resolve the reference. Treat shorter text as a size observation until token usage is measured.

## Optimization sequence

Select the techniques that fit the affected paths and measured bottleneck.

1. Measure relevant bottlenecks during startup, tab changes, work and shutdown in the current environment. For GPU work, also assess VRAM and resource contention.
2. Exclude unused dependencies, resources and Qt plugins.
3. Defer expensive imports and tab construction until needed; measure where users actually experience the delay.
4. Move long-running parsing, search and other computation off the UI thread. Follow the framework's thread rules when manipulating widgets.
5. Defer nonessential preparation until after first display and reuse valid caches. On cancellation or shutdown, clean up application-owned resources; do not wait indefinitely for I/O or worker exit on the UI thread. For resource-lifetime changes, check residual child processes, file handles and memory after repeated runs.
6. When selecting or changing a packaging mode, compare the relevant options under equivalent conditions. Use [BUILD.md](BUILD.md) for the project's packaging and release contract.
7. Consider Rust/C++ native modules only for measured computational bottlenecks.
8. Avoid blocking display during project-list and Git-state scans. Consider lazy retrieval, coalescing duplicate requests, bounded caches invalidated on change, cancellation and deadlines. Do not rescan everything or fetch remotely on every UI refresh.
9. Do not optimize on guesswork. On Windows, use tools such as WPR/WPA when needed to examine CPU, disk and UI-thread waits. Check whether concurrency increases memory pressure or input latency.

## Minimal comparison record

For a fixed workload and worker count, divide serial elapsed time by the worker count times parallel elapsed time. Use each revision's own serial measurements. Compare the same cases, round depth, host, launch policy and verification boundaries. Alternate which version runs first. Rotate workers and retain slow samples. Record the serial and parallel times, efficiency change in percentage points and the number of paired wins. If the serial path sped up more, report that loss in relative efficiency even when throughput rose.

To choose a count, compare complete blocks on the same inputs. Include dispatch and verified collection. For reusable workers record startup separately and amortize it only over observed reuse. Compare elapsed savings with a preselected margin and require a majority of paired wins. Check the ratio of totals against a requested efficiency floor before rounding. Keep fewer workers on ties. Confirm the choice again when workload, capacity or host conditions change.

Break down parallel time into average work per worker, the busiest worker's excess over that average and the remaining coordination time. Compare the sum of work durations with serial work to locate concurrency costs. Compare workers on the same input before exchanging work. Keep session count separate from process concurrency. Check a competing explanation before attributing those costs to hardware. Keep exploratory results separate from the fresh comparisons used to accept a change.

For repeated commands, compare the same cases in both orders. Keep the worker count, process isolation, input IDs and acceptance checks fixed within each pair. Record the distribution of paired differences. Distinguish startup, active work, slowest-worker delay and collection. A small change in a rounded mean can hide mixed outcomes. Use diagnostic runs to locate repeated setup costs and time the uninstrumented workload separately. Test both the lightweight path and the commands that still need the deferred dependencies.

For an endurance check, cap the work and elapsed time, honor stop signals, verify results at each boundary and retain partial or uncertain attempts. Report observed active time as the union of execution intervals. Separate waiting, coordination, system permissions and human interventions. A long-running process alone does not demonstrate autonomous decisions.

Select only relevant metrics and prefer the project's existing benchmark, profiler or timed workflow. Record the baseline and candidate source or artifact IDs, host and build/runtime configuration, representative inputs, method and repetition count. Include affected functional checks. For caching or concurrency, verify freshness, cancellation, memory and recovery as well.

| Metric | Before | After |
|---|---:|---:|
| Executable size (MB) | | |
| Total distribution size (MB) | | |
| Cold startup (s) | | |
| Warm or repeat startup (s) | | |
| Time until basic UI is usable (s) | | |
| First entry into a key tab (s) | | |
| Repeat tab entry (s) | | |
| Idle and active CPU/RAM | | |
| GPU/VRAM use and contention | | |
| Processing time, throughput, UI input delay or request count | | |
| Residual workers, handles or memory after repeated runs | | |
| Focused development checks (s) | | |
| Full regression (s) | | |
| Dependency preparation, packaging and startup checks (s) | | |

Compare on the same host with the same inputs and execution conditions, including cache state. Distinguish cold starts, warm starts and cache hits. Repeat where feasible and record the median and spread (for example, the observed range). Apply existing project targets or set a target based on the baseline and its variation.

Report the measured change and observed regressions. Mark performance `UNVERIFIED` with the reason when a necessary measurement or comparable baseline is unavailable. Accept an optimization after a comparable measurement demonstrates the intended gain and affected functional checks pass. Reconsider retaining the change if the gain is within measurement variation, a project budget is exceeded, or a functional or resource regression appears.
