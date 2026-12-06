# Agent Core — Change history

This log explains material changes present in the public default branch, rather than listing every changed file. It is not a release announcement or a second version source. The [Specification change summary](Specification/CHANGELOG.md) owns rule-version history; the [README](README.md) describes current capabilities.

**Dates and evidence.** Historical dates below are UTC Git committer dates, not independently established dates of first public availability or main integration. All seven referenced commits were observed in the public main history on 2026-12-06. Exact earlier public integration dates are unverified. Future entries distinguish verified public main integration dates from commit dates. Verification descriptions identify the available scope; test files or source inspection alone do not establish execution, production readiness or a published release.

## 2026-12-06 — Development review, response delivery and read-path efficiency

[7176a4d7](https://github.com/hj94choi/Agent_Core/commit/7176a4d7fa1601af2a372b9bb3f7366a3814cec7) · Harness / Runtime · Capability, safety, performance

- **Purpose:** Connect approved development constraints to candidate review, check reviewed response delivery, and avoid redundant local document reads.
- **Before:** Workflow state and evidence checks existed separately; command delivery did not provide the bounded response-choice repair path. Rule selection allocated and searched per-rule slices; Git blob metadata required a separate size query.
- **After:** Optional development preflight selects mandatory and affected checks (all for elevated risk); candidate review binds the retained plan, observed paths, constraints and evidence. Reviewed response delivery checks supplied continuation and response evidence, permitting only bounded repair of an omitted choice list under the reviewed contract. Context selection searches source boundaries directly; one tree read supplies blob mode, identity and size.
- **Effect:** Provides reusable review interfaces and removes one Git metadata subprocess per applicable blob read. Existing exact-byte, size and authority checks remain; no claim of a measured whole-workflow speedup.
- **Compatibility:** Existing library routes remain available; cooperating hosts must supply and independently verify the new review inputs. These interfaces do not grant edit, display, dispatch or merge authority.
- **Verification:** Public diff includes focused planning, recurrence and Git read regression coverage. This entry does not attest to a new test run or automatic integration with an AI host.

## 2026-12-05 — Architecture and documentation review

[f88ed283](https://github.com/hj94choi/Agent_Core/commit/f88ed28382c3e7129c675e1e946973ddbedf859a) · Engineering Standards / documentation · Documentation, maintainability

- **Purpose:** Keep architecture descriptions and affected documentation aligned with implemented interfaces.
- **Before:** Overview diagrams omitted several existing planning, environment and recovery boundaries; change review did not explicitly cover affected views.
- **After:** The logical views distinguish policy, routing, environment inspection, planning, reviewed delivery, independently authorized execution and settlement. Existing documentation lifecycle and publication guidance require affected-view reconciliation.
- **Effect:** Readers can distinguish proposed operations from host-owned effects and identify the owning documentation. Review requirements are explicit.
- **Compatibility:** Documentation-only change; no executable interface change.
- **Verification:** Source diff contains documentation changes only. No new runtime result is claimed.

## 2026-12-05 — Exact reviewed command envelope

[52a9b01b](https://github.com/hj94choi/Agent_Core/commit/52a9b01b992cd1c12f30722cf716e6b400cad18b) · Harness · Security, compatibility

- **Purpose:** Bind command delivery to independently reviewed bytes, not merely supplied matching metadata.
- **Before:** The explicit delivery mode accepted a reviewed command envelope without a separately pinned envelope digest.
- **After:** Delivery requires an independently obtained SHA-256 of the exact UTF-8 input envelope; duplicate JSON fields and unpinned delivery are rejected.
- **Effect:** Changed input cannot pass the exact-envelope check against the retained digest. Review authenticity still belongs to the trusted controller.
- **Compatibility:** Callers using the delivery mode must now provide `--review-sha256` with the independently reviewed digest. Read-only evidence evaluation remains separate.
- **Verification:** Public diff includes updated command-delivery tests. Actual host review and command execution are not established by this record.

## 2026-12-05 — Planning, feedback, environment inspection and engineering guidance

[d4231dd3](https://github.com/hj94choi/Agent_Core/commit/d4231dd3f9dadcc311b67f1038bc5a74eada0e2a) · Engineering Standards / Harness / Runtime · Capability, safety, usability

- **Purpose:** Support safer continuation and evidence reuse across cooperating hosts without making the library an autonomous scheduler.
- **Before:** Planning and ownership interfaces were more limited; there were no corresponding dedicated environment discovery, inventory and planning modules.
- **After:** Added host-aware eligibility and selected-scope checks, portable feedback review/checkpoint handling, evidence retention classifications, reviewed command delivery, and read-only environment discovery, inventory and planning. Extended runtime observation interfaces, architecture documentation, evidence lifecycle guidance and desktop appearance guidance.
- **Effect:** Hosts have more explicit inputs for checking continuation, reviewing feedback and evaluating prepared environments; evidence classifications distinguish retention from disposal authority.
- **Compatibility:** Existing rules-only and library adoption remain possible. Optional host and environment interfaces require their documented prerequisites; no mandatory installer, scheduler or new service is implied.
- **Verification:** Public source diff includes new and expanded fixture tests. Operational enforcement, actual storage disposal and installed desktop behavior are not proven by this entry.

## 2026-12-03 — Distribution license and ownership planning inputs

[3aef59b5](https://github.com/hj94choi/Agent_Core/commit/3aef59b59f711b7da5c07608d31e32a53481f116) · Distribution / Harness · License, capability

- **Purpose:** Clarify distribution terms and allow ownership planning to use the continuation planner's current inputs.
- **Before:** The distribution contained the MIT license; ownership planning did not forward the optional capability and untouched-work inputs.
- **After:** This distribution uses Apache-2.0 with a NOTICE file; ownership plan and claim-proposal interfaces accept optional stop, capability and untouched-work inputs.
- **Effect:** Distribution terms and caller-supplied planning conditions are explicit. A proposal remains distinct from atomic publication or authority.
- **Compatibility:** Previously granted licenses and applicable third-party terms remain in effect; existing unscoped planning callers retain the optional-argument defaults.
- **Verification:** Public diff shows the license, attribution and targeted ownership tests. No independent deployment or legal audit is asserted here.

## 2026-12-03 — Architecture and bounded recovery guide

[12d55697](https://github.com/hj94choi/Agent_Core/commit/12d55697fa41224e5cd1e0e874ccb31e671b3d34) · Documentation · Documentation, usability

- **Purpose:** Explain the relationships between components and the bounded execution and recovery path.
- **Before:** Component descriptions and runtime guidance were primarily textual.
- **After:** Added logical architecture and recovery-flow diagrams, including independent run grants, retained claims, terminal settlement and recovery observations.
- **Effect:** Makes the responsibilities and limits of the optional runtime easier to inspect; diagrams do not introduce execution or recovery behavior.
- **Compatibility:** Documentation-only change.
- **Verification:** Public diff shows documentation changes only; no new runtime verification claimed.

## 2026-12-03 — Initial distribution source

[f975b801](https://github.com/hj94choi/Agent_Core/commit/f975b801b817cfefc25a62302da9cde3a4ac3192) · Specification / Engineering Standards / Harness / Runtime · Initial source baseline

- **Purpose:** Establish one distributable source tree for operating rules, engineering guidance and verification primitives.
- **Before:** No predecessor exists in this public Git lineage; earlier development history is outside the scope of this log.
- **After:** Initial tree contains the versioned Specification, engineering guidance, Python Harness, optional bounded runtime, tests and documentation.
- **Effect:** Consumers can adopt the documentation, library or supported bounded runtime independently of a specific maintainer environment.
- **Compatibility:** Initial baseline for this Git lineage; no prior public-tree compatibility assertion.
- **Verification:** Public root commit and source/test inventory are available. Source presence is not a released version, installed artifact or general operational acceptance.

## Further reading

- [Public commit history](https://github.com/hj94choi/Agent_Core/commits/main/)
- [Specification change summary](Specification/CHANGELOG.md)
- [Implementation architecture](Harness/ARCHITECTURE.md)
- [Documentation lifecycle](Engineering_Standards/REPOSITORY_GOVERNANCE.md#documentation-lifecycle)
