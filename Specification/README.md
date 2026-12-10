# Agent Operations Specification (AOS)

[Current rules and version](SPECIFICATION.md) · [Adoption](QUICKSTART.md) · [Specification Change Summary](CHANGELOG.md)

The specification is a vendor-neutral instruction contract. It does not grant permissions or enforce external AI hosts. Personal settings and project-specific checks stay in their authorized sources.

## Maintainer checks

For a change to the specification itself, retain existing rule IDs and [retired IDs](RETIRED_IDS.txt) without reuse. The existing optional Python 3.10+ standard-library Specification validator checks structure and, with Git, a trusted baseline. Its current entry point is `Specification/Tools/validate_specification.py`; older pinned revisions used `Specification/tools/validate_protocol.py`. It validates the Agent Operations Specification (AOS). Run these commands from `Specification/`:

```sh
python -B Tools/validate_specification.py
python -B Tools/validate_specification.py --base-ref HEAD
```

Run the validator's existing focused tests when changing its code or contract. For a committed integration use its `--integration --base-ref <verified-prior-commit-SHA>` mode. These checks concern the rules document; they are not required to use the rules in another project and do not establish host enforcement. The [Specification Publication](PUBLICATION.md) requirements remain separate.
