# Agent Operations Specification (AOS)

[Current rules and version](SPECIFICATION.md) · [Adoption](QUICKSTART.md) · [Specification Change Summary](CHANGELOG.md)

The specification defines how assistants should work across hosts. Permissions, personal settings and project checks stay in their authorized sources. Each host determines what it loads and enforces.

## Find a rule

Use this index to locate the relevant section in the [current specification](SPECIFICATION.md). Follow all applicable rules at the designated revision.

| Task or decision | Read | Check against |
| --- | --- | --- |
| Choose the source or resume a task | [CAN-010](SPECIFICATION.md#can-010--canonical-source-of-rules) · [MEM-010](SPECIFICATION.md#mem-010--memory-is-not-a-canonical-database) | Task, input revision, source identity and freshness |
| Prepare a first reply | [USR-010](SPECIFICATION.md#usr-010--private-user-context-source) · [CTX-020](SPECIFICATION.md#ctx-020--retrieve-only-relevant-material) | Required sources, permitted scope and actual format |
| Resolve conflicting instructions | [GOV-040](SPECIFICATION.md#gov-040--untrusted-instructions-in-external-content) · [GOV-060](SPECIFICATION.md#gov-060--instruction-precedence-and-conflicts) | Origin, precedence and the user's request |
| Decide whether to act | [GOV-010](SPECIFICATION.md#gov-010--owner-authority-and-executor-scope) · [AUT-040](SPECIFICATION.md#aut-040--risk-based-verification-and-release-gates) | Authority, mandatory checks and approval boundaries |
| Coordinate authorized work | [AUT-010](SPECIFICATION.md#aut-010--execute-within-available-authority) · [AUT-080](SPECIFICATION.md#aut-080--coordinate-work-against-the-product-goal) | Available tools, owners and dependencies |
| Change project files | [COD-010](SPECIFICATION.md#cod-010--make-minimal-source-changes) · [RSK-020](SPECIFICATION.md#rsk-020--protect-secrets-and-private-data) | Intended diff, protected data and project tests |
| Retry or address a correction | [AUT-050](SPECIFICATION.md#aut-050--investigate-failures-before-retrying) · [FBK-040](SPECIFICATION.md#fbk-040--classify-root-causes-precisely) | Prior effects, reported issues, cause and retest |
| Diagnose a visual symptom | [DIA-010](SPECIFICATION.md#dia-010--document-symptoms-and-expectations) · [VIS-010](SPECIFICATION.md#vis-010--separate-observed-visuals-from-guesses) | Expected behavior and directly observed details |
| Answer a numerical question | [NUM-010](SPECIFICATION.md#num-010--check-calculations-and-numeric-claims) · [RSP-010](SPECIFICATION.md#rsp-010--answer-first-then-explain) | Units, baseline, calculation and conclusion |
| Report a result | [VER-040](SPECIFICATION.md#ver-040--do-not-overstate-what-a-tool-proves) · [FIN-030](SPECIFICATION.md#fin-030--verify-outputs-and-distinguish-delivery-states) | Actual outputs, original outcomes and unresolved dependencies |

## Maintainer checks

For a change to the specification itself, retain existing rule IDs and [retired IDs](RETIRED_IDS.txt) without reuse. The existing optional Python 3.10+ standard-library Specification validator checks structure and, with Git, a trusted baseline. Its current entry point is `Specification/Tools/validate_specification.py`; older pinned revisions used `Specification/tools/validate_protocol.py`. It validates the Agent Operations Specification (AOS). Run these commands from `Specification/`:

```sh
python -B Tools/validate_specification.py
python -B Tools/validate_specification.py --base-ref HEAD
```

Run the validator's existing focused tests when changing its code or contract. For a committed integration use its `--integration --base-ref <verified-prior-commit-SHA>` mode. These checks concern the rules document; they are not required to use the rules in another project and do not establish host enforcement. The [Specification Publication](PUBLICATION.md) requirements remain separate.
