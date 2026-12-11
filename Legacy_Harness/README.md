# Legacy Harness

`Legacy_Harness/` is the current Legacy Harness documentation path; historical revisions used `Harness/`. It is distinct from the active [Agent Harness Python package](../Agent_Harness/) and [Core CLI](../Tools/core.py), described in the [current implementation boundaries](../README.md#implementation-boundaries). Neither this directory nor its historical architecture describes the active package. The separate [optional Runtime](../Runtime/README.md) supplies a bounded interface for cooperating executors. Its presence does not establish automatic host enforcement or protected migration.

The previous planning, policy, reviewed-delivery, verification and bounded-runtime APIs are not part of the active lightweight Core. Their exact source, tests and documentation remain at [the 0.9.0 baseline](https://github.com/hj94choi/Agent_Core/blob/9915fa8a6970957d663f576695972c63306048b4/Harness/README.md) (commit `9915fa8a6970957d663f576695972c63306048b4`).

Existing tasks and integrations using these APIs must continue with their verified approved revision, original grants, required evidence, recovery and acceptance conditions. Do not silently switch their plan, test inventory or runtime to the redesign. Incomplete protected-operation checks remain incomplete; removal from the ordinary path is not a waiver or proof of operational adoption.

For new ordinary tasks use the [current Specification](../Specification/SPECIFICATION.md) and the project's own authorized tools and checks. The legacy runtime still has its own acceptance conditions. The optional Runtime does not replace these conditions.
