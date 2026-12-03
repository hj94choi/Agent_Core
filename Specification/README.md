# Agent Operations Specification (AOS)

A vendor-neutral operating specification for human-directed AI agents. It defines scope, authority, context, execution, verification, error recovery and reporting.

## Read and adopt

- [Specification and contents](SPECIFICATION.md#contents): normative rules and the single current version declaration.
- [Quick start](QUICKSTART.md): adopt the rules in a project or chat workflow.
- [Example agent entry point](examples/AGENTS.md): replace the placeholders with approved scope and sources.
- [Rule ID retirement register](RETIRED_IDS.txt): retired identifiers are permanently reserved.

Stable IDs such as `CAN-010` identify rules across revisions. The category prefix and number are not priority or effective-date indicators. Rule bodies are normative; headings support navigation. Do not renumber existing rules or reuse retired IDs.

The specification does not require a paid service, particular model, private account or execution engine. Host support, actual access and authorization are separate prerequisites. Personal preferences and deployment details remain in private configuration. The user's conversation language is independent of the specification's English text.

## Checks

From this directory, with an existing compatible Python 3.10+ runtime and Git:

```sh
python -B tools/validate_protocol.py
python -B -m unittest discover -s tests -v
python -B tools/validate_protocol.py --base-ref HEAD
```

The first command verifies structure only. The third compares working changes against HEAD when a trusted Git baseline exists. For committed integration, use `--integration --base-ref <verified-prior-commit-SHA>`; omit the baseline only for a verified initial Git root. Preserve rule IDs, retirement history and version changes required by the validator. These checks do not prove agent compliance.

See the [change summary](CHANGELOG.md) and [publication requirements](PUBLICATION.md). For implementation guidance, see [Engineering Standards](../Engineering_Standards/README.md).
