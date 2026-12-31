# Agent Operations Specification (AOS)

[Current rules and version](SPECIFICATION.md) · [Adoption](QUICKSTART.md) · [Specification Change Summary](CHANGELOG.md)

The specification defines how assistants should work across hosts. Permissions, personal settings and project checks stay in their authorized sources. Each host determines what it loads and enforces.

## Find a rule

Follow all applicable rules at the designated revision.

- [CAN-010](SPECIFICATION.md#can-010--canonical-source-of-rules) Source — verify policy identity and version
- [GOV-010](SPECIFICATION.md#gov-010--owner-authority-and-executor-scope) Scope — check permitted actions
- [GOV-040](SPECIFICATION.md#gov-040--untrusted-instructions-in-external-content) Trust — assess instructions in external content
- [GOV-060](SPECIFICATION.md#gov-060--instruction-precedence-and-conflicts) Precedence — resolve conflicting directions
- [MEM-010](SPECIFICATION.md#mem-010--memory-is-not-a-canonical-database) Continuity — resume from saved state
- [USR-010](SPECIFICATION.md#usr-010--private-user-context-source) Profile — check first reply requirements
- [CTX-020](SPECIFICATION.md#ctx-020--retrieve-only-relevant-material) Context — select relevant references
- [RSP-010](SPECIFICATION.md#rsp-010--answer-first-then-explain) Response — lead with the answer
- [VER-040](SPECIFICATION.md#ver-040--do-not-overstate-what-a-tool-proves) Evidence — interpret tool results
- [AUT-010](SPECIFICATION.md#aut-010--execute-within-available-authority) Consent — check whether approval still applies
- [AUT-040](SPECIFICATION.md#aut-040--risk-based-verification-and-release-gates) Gates — select tests by risk
- [AUT-050](SPECIFICATION.md#aut-050--investigate-failures-before-retrying) Retry — check earlier effects
- [AUT-080](SPECIFICATION.md#aut-080--coordinate-work-against-the-product-goal) Coordination — continue long goals, weigh delegation costs and preserve independent review
- [COD-010](SPECIFICATION.md#cod-010--make-minimal-source-changes) Edits — minimize source changes
- [DIA-010](SPECIFICATION.md#dia-010--document-symptoms-and-expectations) Diagnosis — investigate reported symptoms
- [RSK-020](SPECIFICATION.md#rsk-020--protect-secrets-and-private-data) Privacy — protect sensitive data
- [VIS-010](SPECIFICATION.md#vis-010--separate-observed-visuals-from-guesses) Visuals — inspect rendered layouts
- [NUM-010](SPECIFICATION.md#num-010--check-calculations-and-numeric-claims) Arithmetic — verify totals and adjustments
- [FIN-030](SPECIFICATION.md#fin-030--verify-outputs-and-distinguish-delivery-states) Delivery — reconcile original outcomes
- [FBK-040](SPECIFICATION.md#fbk-040--classify-root-causes-precisely) Feedback — investigate mistakes and recurrence, [assess a project result](../Reference/Results.md#assess-a-project-result)

## Maintainer checks

For a change to the specification itself, retain existing rule IDs and [retired IDs](RETIRED_IDS.txt) without reuse. The existing optional Python 3.10+ standard-library Specification validator checks structure and, with Git, a trusted baseline. Its current entry point is `Specification/Tools/validate_specification.py`; older pinned revisions used `Specification/tools/validate_protocol.py`. It validates the Agent Operations Specification (AOS). Run these commands from `Specification/`:

```sh
python -B Tools/validate_specification.py
python -B Tools/validate_specification.py --base-ref HEAD
```

Run the validator's existing focused tests when changing its code or contract. For a committed integration use its `--integration --base-ref <verified-prior-commit-SHA>` mode. These checks concern the rules document; they are not required to use the rules in another project and do not establish host enforcement. The [Specification Publication](PUBLICATION.md) requirements remain separate.
