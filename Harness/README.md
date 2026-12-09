# Harness

The active Python source reader lives here. [Git source](git_source.py) resolves and reads exact local Git objects. [Context preparation](context.py) identifies the public GitHub commit, reads the committed specification, verifies the blob, and assembles a source record for a caller.

The [Core CLI](../tools/core.py) exposes preparation, export, audit and verification. A caller can inspect the preparation result before requesting a model response. Model execution, adoption in the ChatGPT website, and actual GitHub workflow runs have separate verification requirements.

## Legacy Harness

The previous planning, policy, reviewed-delivery, verification and bounded-runtime APIs are not part of the active lightweight Core. Their exact source, tests and documentation remain at [the 0.9.0 baseline](https://github.com/hj94choi/Agent_Core/blob/9915fa8a6970957d663f576695972c63306048b4/Harness/README.md) (commit `9915fa8a6970957d663f576695972c63306048b4`).

Existing tasks and integrations using these APIs must continue with their verified approved revision, original grants, required evidence, recovery and acceptance conditions. Do not silently switch their plan, test inventory or runtime to the redesign. Incomplete protected-operation checks remain incomplete; removal from the ordinary path is not a waiver or proof of operational adoption.

For new ordinary tasks use the [current Specification](../Specification/SPECIFICATION.md) and the project's own authorized tools and checks. The legacy runtime still has its own acceptance conditions.
