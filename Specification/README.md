# Agent Operations Specification (AOS)

[Current rules and version](SPECIFICATION.md) · [Adoption](QUICKSTART.md) · [Change history](CHANGELOG.md)

The specification is a vendor-neutral instruction contract. It does not grant permissions or enforce external AI hosts. Personal settings and project-specific checks stay in their authorized sources.

## Maintainer checks

For a change to the specification itself, retain existing rule IDs and [retired IDs](RETIRED_IDS.txt) without reuse. The existing optional Python 3.10+ standard-library Specification validator checks structure and, with Git, a trusted baseline. Its entry point is `Specification/tools/validate_protocol.py`; the historical filename is retained for existing callers and tests. It validates the Agent Operations Specification (AOS), not a separate current protocol. Run these commands from `Specification/`:

```sh
python -B tools/validate_protocol.py
python -B tools/validate_protocol.py --base-ref HEAD
```

Run the validator's existing focused tests when changing its code or contract. For a committed integration use its `--integration --base-ref <verified-prior-commit-SHA>` mode. These checks concern the rules document; they are not required to use the rules in another project and do not establish host enforcement. [Publication requirements](PUBLICATION.md) remain separate.
