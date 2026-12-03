# Performance Optimization Standard

## Measure distinct goals separately

- Executable size and total distribution size are different measures.
- Measure startup, first and repeat tab entry, throughput, idle and active memory, and UI responsiveness separately.
- Modularization alone does not reduce executable size or CPU time.
- Distinguish developer wait time (focused tests, full regression, dependency preparation, packaging and startup checks) from user-visible runtime performance.

## Optimization sequence

1. Measure relevant bottlenecks during startup, tab changes, work and shutdown in the current environment. For GPU work, also assess VRAM and resource contention.
2. Exclude unused dependencies, resources and Qt plugins.
3. Defer expensive imports and tab construction until needed; measure where users actually experience the delay.
4. Move long-running parsing, search and other computation off the UI thread. Follow the framework's thread rules when manipulating widgets.
5. Defer nonessential preparation until after first display and reuse valid caches. On cancellation or shutdown, clean up application-owned resources; do not wait indefinitely for I/O or worker exit on the UI thread. For resource-lifetime changes, check residual child processes, file handles and memory after repeated runs.
6. Compare PyInstaller/Nuitka, OneDir/OneFile and .NET distribution modes under equivalent conditions.
7. Consider Rust/C++ native modules only for measured computational bottlenecks.
8. Avoid blocking display during project-list and Git-state scans. Consider lazy retrieval, coalescing duplicate requests, bounded caches invalidated on change, cancellation and deadlines. Do not rescan everything or fetch remotely on every UI refresh.
9. Do not optimize on guesswork. On Windows, use tools such as WPR/WPA when needed to examine CPU, disk and UI-thread waits. Check whether concurrency increases memory pressure or input latency.

## Minimal comparison record

Select only metrics relevant to the change; do not require unrelated measurements or builds. Record source SHAs, environment, inputs, method and repetition count. Documentation-only changes without a performance claim need no performance measurement. Preserve correctness and required release checks under [DEVELOPMENT.md](DEVELOPMENT.md) and [BUILD.md](BUILD.md). For caching or concurrency, verify freshness, cancellation, memory and recovery as well.

| Metric | Before | After |
|---|---:|---:|
| Total distribution size (MB) | | |
| Cold startup (s) | | |
| Repeat startup (s) | | |
| Time until basic UI is usable (s) | | |
| First entry into a key tab (s) | | |
| Repeat tab entry (s) | | |
| Idle memory (MB) | | |
| Active CPU/memory | | |
| Focused development checks (s) | | |
| Full regression (s) | | |
| Dependency preparation, packaging and startup checks (s) | | |

Repeat measurements on the same host, inputs and execution conditions, distinguishing cold and repeat starts. Record the median and substantial variation. Results from different hosts do not establish improvement under equivalent conditions. Distinguish cache-hit savings from code optimization. Set project-specific targets after the baseline measurement.
