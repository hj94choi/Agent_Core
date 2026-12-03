# Agent entry point — Agent Operations Specification

1. Inspect the canonical [SPECIFICATION.md](SPECIFICATION.md) and its VERSION on the designated default branch. This file is a pointer, not the rule source.
2. Determine the Owner's actual request, scope, authority, current Git state and project-specific constraints before changing files. Apply CTX-020 and CTX-080 proactively at task start and when a material information gap appears: retrieve relevant accessible canonical guidance and project files without requiring the Owner to name them individually. Reuse verified current evidence; do not expand authorized scope, read excluded data or claim unavailable access.
3. Use the user's preferred conversational language. Apply user-specific prefixes or environment settings only if configured and authorized. Private context is optional and must remain separate.
4. Prefer minimal changes and relevant local verification. Distinguish actual test failures from unavailable CI infrastructure and unexecuted checks.
5. Maintain stable rule IDs and the [RETIRED_IDS.txt](RETIRED_IDS.txt) register. Increment versions according to CAN-040 and run the validator and regression tests before adopting rule changes.
6. Do not infer actual program behavior, Memory persistence or publication from a Git commit. For maintainers preparing a release, follow [PUBLICATION.md](PUBLICATION.md).
7. For adoption in another project, use [QUICKSTART.md](QUICKSTART.md) and the [example entry point](examples/AGENTS.md); do not assume access to this repository's development history.
