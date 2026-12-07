# Change history

Material changes to Agent Core, grouped by date. Latest changes first.

[README](README.md) · [Specification changes](Specification/CHANGELOG.md) · [Architecture](Harness/ARCHITECTURE.md) · [Git history](https://github.com/hj94choi/Agent_Core/commits/main/)

> **Date convention (UTC):** Older entries use Git committer dates because their first public integration dates are unverified. All historical commits below were observed on public main by December 6, 2026. New entries use the verified public main integration date. This is source history, not a release list.

## 2026-12-07

**Conservative development check selection**

| Area / category | Before → After | Benefit |
| --- | --- | --- |
| Harness · Verification planning | Caller-classified mandatory, affected and remaining checks → optional host-reviewed file inputs promote overlapping or unknown remaining checks. | Helps avoid omitted affected checks without adding a dependency graph or relaxing mandatory verification. |

**Compatibility:** Existing calls remain valid; elevated tasks still select all checks. File-input completeness and evidence applicability remain the host's responsibility.

**Verification:** Twenty-seven existing regression methods and four additional boundary assertions passed in scoped Linux verification. Five focused methods have retained local logs; the expected complete inventory is 446, not a newly executed full suite. No native Windows result, production adoption, automatic evidence reuse or measured execution-time improvement is claimed.

**Controlled execution-report evidence binding**

| Area / category | Before → After | Benefit |
| --- | --- | --- |
| Harness · Reporting / verification | Reviewed response body could include execution claims outside the supplied checks → optional separately pinned host observation, bound to the task, source, attempt, stage inventory and exact controlled report text. | Prevents mismatched or unsupported stage status claims in this controlled delivery path; non-PASS stages cannot be reported as ALL_VERIFIED. |
| Harness · Delivery | Existing reviewed response and bounded omitted-choice repair → reuse the same response boundary for exact observed execution reports. | Preserves continuation instructions and feedback without a new dispatcher, authority source or management service. |

**Compatibility:** Existing response and command delivery envelopes remain supported; the additional observation pin is required when the controlled report contract is used. The cooperating host owns actual observations, evidence retention and rendering. No claim of automatic hosted-chat interception, production writer adoption, native Windows verification or generic semantic validation.

**Verification:** Seven new focused test methods and ten directly affected existing CLI methods passed in scoped isolated Linux execution. The original missing observation-binding case was reproduced with a failed child process and an unrun dependent build; the controlled path rejects the mismatched report. The expected complete inventory is 441, not a newly executed full suite. Complete distribution and clean-host verification remain separate requirements.

## 2026-12-06

**Local complete-distribution verification entry point**

| Area / category | Before → After | Benefit |
| --- | --- | --- |
| Verification · Usability | Separate component commands and a manually maintained runtime count → optional root `verify.py` with an independent committed test-ID inventory. | One explicit local command; mismatched discovery or execution, duplicate/missing IDs and non-success outcomes fail closed. |
| Verification · Source integrity | Host newline defaults could alter archived bytes → command-local LF settings and exact blob/mode verification. | Preserves the trusted committed source without changing Git configuration. |
| Evidence · Traceability | Separate command output → exact source identities, per-stage commands, IDs, logs and digests in a new local directory outside the checkout. | Supports scoped review and evidence retention without an external service or authority grant; rejects a default temporary location inside the checkout. |

**Compatibility:** Existing component commands, policy and runtime APIs, authorization boundaries and validators remain. The optional full-distribution command requires an existing trusted Git checkout and Python 3.10+. Unsupported inventory layouts are rejected rather than silently omitted.

**Verification:** Retained evidence for 422 existing tests; twelve new verifier fixture methods have scoped evidence, including CRLF configuration, omission/baseline and temporary-output boundary regressions. This is mixed evidence, not a freshly executed 434-test suite. Linux CRLF configuration simulation does not establish native Windows or actual protected-host operation. No additional dependencies, network service or permission are required.

**Conservative Git control-file compatibility and boundary verification**

| Area / category | Before → After | Benefit |
| --- | --- | --- |
| Harness · Compatibility / safety | All leading-dot path components rejected → only exact lowercase terminal `.gitignore` and `.gitattributes` accepted within otherwise admissible paths. | Allows explicitly scoped tracked Git control-file metadata and fixture reads without opening arbitrary hidden directories or excluded names. |
| Harness / Runtime · Verification | Existing identity, interpreter and aggregate manifest limits → five additional regression methods covering the exact candidate/base identity, interpreter pin, byte cap and Git control-file boundaries. | Strengthens regression coverage without relaxing the existing guards. |
| Documentation · Usability | Historical test counts and incomplete module references → distinct evidence and expected inventory counts, explicit routing/module references and path-authority boundaries. | Clarifies adoption and verification requirements. |

**Compatibility:** Existing APIs, scope and independent authority checks remain. Lexical path admissibility does not grant write access, establish physical path safety or permit arbitrary hidden directories, sensitive names, Git metadata or workflows.

**Verification:** 105 distinct candidate test methods passed in scoped Linux runs; 317 earlier method results were reconciled for unchanged inputs and unaffected fixture paths. The combined 422-ID evidence inventory is not a newly executed full suite. Six separate boundary fixture audits passed; three selected deliberate guard mutations were detected. Actual protected-host execution, Windows verification for this candidate and production write enforcement are not established.

**Development review, safer delivery and lighter document reads**

| Area / category | Before → After | Benefit |
| --- | --- | --- |
| Harness · Capability | Separate workflow and evidence checks → optional development preflight and candidate review, bound to the retained plan, scope, constraints and required evidence. | Makes mandatory and affected checks explicit; elevated risk selects all checks. |
| Harness · Safety / correctness | Candidate review checked selected evidence rows → revalidates the retained mandatory, affected and remaining inventory and the risk-based selection. | Rejects omitted mandatory version checks, inconsistent partitions and incomplete elevated-risk selections. |
| Harness · Safety | Reviewed commands only → reviewed response and continuation checks with bounded repair of missing choices. | Detects delivery omissions without inventing user actions or authority. |
| Harness / Runtime · Performance | Per-rule slice searches and separate Git size query → direct source-boundary search and combined blob metadata read. | Removes one Git metadata subprocess per applicable blob; existing size, hash and authority checks remain. |
| Documentation · Usability | Specification-only change summary → root change history, README navigation and existing documentation review updated. | One place to follow Core-wide changes. |

**Compatibility:** Existing library routes remain. New review interfaces are optional and require independently verified host inputs; they confer no execution or merge authority.

**Verification:** Focused planning, recurrence and Git read tests added in source. Nine focused development-review checks and 17 workflow/checkpoint regression checks passed in local verification of the correction. No fresh full-suite regression, production host enforcement or measured end-to-end speedup is claimed. Change-history integration observed on this date.

**Commits:** [7176a4d7](https://github.com/hj94choi/Agent_Core/commit/7176a4d7fa1601af2a372b9bb3f7366a3814cec7) · [f798e856](https://github.com/hj94choi/Agent_Core/commit/f798e856b4f9b5e8e4e5d513134124a1c57c8138)

## 2026-12-05

**Planning, evidence lifecycle and stronger command review**

| Area / category | Before → After | Benefit |
| --- | --- | --- |
| Harness · Capability / safety | Limited planning and ownership → host-aware eligibility, selected-scope checks, feedback checkpoints and evidence-retention classifications. | Clearer continuation and evidence review without an autonomous scheduler or deletion authority. |
| Runtime · Capability | No dedicated environment modules → read-only discovery, inventory and planning; expanded host observations. | More explicit prepared-environment checks. |
| Harness · Security / compatibility | Reviewed command without a pinned envelope → independently obtained SHA-256 of exact UTF-8 input required; duplicate JSON fields rejected. | Rejects altered or unpinned delivery envelopes. |
| Engineering Standards · Guidance | Less detailed evidence and desktop guidance → retention lifecycle, appearance and window-control guidance. | Clearer adoption and review requirements; not an installed UI or retention service. |
| Documentation · Maintainability | Incomplete logical views → architecture and publication guidance reconciled with implementation; affected views reviewed during changes. | Distinguishes proposals from independently authorized execution and settlement. |

**Compatibility:** Command-delivery callers must supply `--review-sha256`. Rules-only and library adoption remain available. Optional runtime paths retain their documented prerequisites and trusted-controller responsibilities.

**Verification:** Public diffs include expanded fixture coverage and documentation changes. Actual host enforcement, storage disposal and installed UI behavior are not established here.

**Commits:** [d4231dd3](https://github.com/hj94choi/Agent_Core/commit/d4231dd3f9dadcc311b67f1038bc5a74eada0e2a) · [52a9b01b](https://github.com/hj94choi/Agent_Core/commit/52a9b01b992cd1c12f30722cf716e6b400cad18b) · [f88ed283](https://github.com/hj94choi/Agent_Core/commit/f88ed28382c3e7129c675e1e946973ddbedf859a)

## 2026-12-03

**Initial distribution, architecture and licensing**

| Area / category | Before → After | Benefit |
| --- | --- | --- |
| Core · Initial source | No predecessor in this Git lineage → Specification, Engineering Standards, Python Harness, optional bounded Runtime, tests and docs. | Independent adoption of the documented components. |
| Documentation · Usability | Textual component descriptions → architecture and recovery-flow diagrams. | Clarifies grants, retained claims and settlement; no new execution behavior. |
| Distribution · License | MIT distribution → Apache-2.0 with NOTICE. | Explicit distribution terms and attribution. |
| Harness · Capability | Limited ownership inputs → optional stop, capabilities and untouched-work inputs forwarded to planning. | Better-informed claim proposals; not atomic publication or authority. |

**Compatibility:** Previously granted licenses and applicable third-party terms remain in effect. Existing unscoped planning callers retain default optional arguments.

**Verification:** Root inventory, documentation and license diffs, and ownership test additions are visible. No new deployment, runtime or legal-audit result is claimed.

**Commits:** [f975b801](https://github.com/hj94choi/Agent_Core/commit/f975b801b817cfefc25a62302da9cde3a4ac3192) · [12d55697](https://github.com/hj94choi/Agent_Core/commit/12d55697fa41224e5cd1e0e874ccb31e671b3d34) · [3aef59b5](https://github.com/hj94choi/Agent_Core/commit/3aef59b59f711b7da5c07608d31e32a53481f116)

---

*Maintenance: use one heading per integration date, group related changes, keep source links and state compatibility and verification limits once per date where applicable. See the existing [documentation lifecycle](Engineering_Standards/REPOSITORY_GOVERNANCE.md#documentation-lifecycle).*
