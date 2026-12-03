# Read-only Governance Inspection Contract

**Status:** adopted interface for lightweight deterministic inspection; not an installed scanner, a new mandatory CI gate, or permission to inspect another repository. Contract schema version: 1.

Use [REPOSITORY_GOVERNANCE.md](REPOSITORY_GOVERNANCE.md) for verification states and branch rules, [VERSIONING.md](VERSIONING.md) for version ownership, [DEVELOPMENT.md](DEVELOPMENT.md) for scope and local-first verification, and [DIRECTORY.md](DIRECTORY.md) for layout and data boundaries. The AOS governs authorization. This contract specifies how to report evidence, not additional application requirements.

## Inputs and safety boundary

- Accept only an explicitly allowed repository/workspace, a requested check set, an identified source snapshot (commit SHA for Git, or a declared local snapshot), and the relevant canonical standard revision(s). An unavailable revision or incomplete snapshot cannot support a conformance claim. Record dirty working-tree state separately from HEAD; do not treat HEAD alone as the inspected source.
- Use declared project metadata: authoritative application version location, live guidance paths, historical/example/vendor paths, local links and any approved project-specific exceptions. Do not invent these mappings from filenames or search the entire host. Unspecified or ambiguous mappings are unverified. A project may supply mappings via existing configuration or explicit invocation; no new manifest is required.
- Enforce the allowlist and exclusions before enumeration or content reads. Exclude Git-prohibited projects, personal context, actual logs, credentials, private work data, local settings, generated outputs, dependency/vendor trees and other non-approved content. Do not follow symlinks, junctions or paths escaping the authorized root. If exclusion safety is uncertain, stop the affected inspection. Use path metadata only where authorized; do not read suspected sensitive contents or include secrets, raw logs, private values or absolute personal paths in output.
- Use bounded, read-only, deterministic inspection of the relevant snapshot. No automatic changes, Git network requests, model calls, build/GUI execution, dependency installation, CI triggers, external link requests, or credential access. Optional supplied remote metadata is evidence only; absent metadata stays unverified. A separately authorized executor may collect such metadata outside the checker.

## Check catalogue

| Check ID | Deterministic scope | Decision boundary |
| --- | --- | --- |
| ENTRY_POINT | Root AGENTS.md or declared equivalent and its live policy/project references | A short entry point is recommended, not universally mandatory. Absence alone is advisory unless the project explicitly requires it. Broken required references are defects; do not measure compliance by file length. |
| VERSION_IDENTITY | Declared current application source version and declared current version mirrors | Compare full SemVer identity including prerelease and build metadata where applicable. A numeric PE version is a separate comparison; dependency versions and historical examples are not application mirrors. Do not infer the change category, installed version, build, tag or Release from source. |
| DOC_LINK | Explicit local relative links in live guidance, including fragments when their resolution rules are supported | Resolve against the containing file and inspected snapshot with case-sensitive Git paths; ignore code examples and excluded historical documents. A missing in-scope target is a defect only when the relevant tree is complete. External URLs, unsupported fragment syntax and unavailable targets remain unverified; no network probing. |
| RETIRED_REFERENCE | Declared obsolete canonical names/paths in live instructions and current navigation | Flag a verified obsolete *active pointer*, not every textual occurrence. Preserve CHANGELOG, migration, retirement records and historical examples. Ambiguous usage is unverified; do not replace automatically. |
| BRANCH_NAME | Supplied branch name plus evidence that it is newly created under the adopted naming policy | Apply the branch format in REPOSITORY_GOVERNANCE.md only to new work. Existing historical names are excluded. If creation/adoption evidence is unavailable, do not infer it from commit date or name; mark unverified. |
| VERIFICATION_STATE | Explicit current status fields and supplied evidence references | Use exactly the seven canonical states. Check field vocabulary and evidence coherence; quoted examples, historical status and other domain-specific enums are not current verification fields. An unknown zero-step failure is UNVERIFIED, not confirmed quota exhaustion. |
| EVIDENCE_IDENTITY | Supplied source, test, build, artifact, install, tag and Release records | Compare each evidence class separately against its declared source identity, scope and relevant environment. Missing evidence is unverified; contradictory identity is a defect. A source SHA never proves execution, publication or installation. |
| PATH_EXCLUSION | Explicitly supplied authorized path inventory against applicable exclusion and tracked-path policies | Report only safe rule identifiers and sanitized relative locations; never open suspected sensitive files. Missing or partial inventory cannot prove safety or clean Git history. |

A spelling/format checker can test branch syntax: main; feature/fix/maintenance followed by one slash and lowercase alphanumeric words separated by single hyphens; release followed by /v and a valid SemVer core with an optional valid prerelease, without build metadata. Reject leading zeros in numeric core or numeric prerelease identifiers. Meaningful wording and prohibited tracking-only dates, versions or task IDs require context; a regex match does not prove semantic compliance. Do not automatically rename or delete a branch.

## Result format

Return one JSON object per inspected snapshot (or equivalent structured data), with:

- schema_version (integer 1), repository (approved non-secret identifier), snapshot (source identity and dirty flag or explicitly identified local snapshot), standards (revision identifiers), results (array).
- Each result: check_id, subject (safe relative path, branch or evidence class), applicability (APPLICABLE, EXCLUDED, UNKNOWN), requirement (REQUIRED or ADVISORY), status (canonical verification state), reason_code (stable machine-readable string), message (concise sanitized explanation), evidence (array of safe references: source path/line, commit identity, test identifier or supplied metadata identity), and exception_ref (approved exception reference or null). All listed fields are required, including an explicit null exception_ref when absent. Identifiers, reason_code, message and supplied evidence references must be nonblank; PASS requires nonempty evidence. The consumer checks these fields and expected identity, not the authenticity of evidence. Use the [shared harness contract](AGENT_HARNESS.md) for task-bound integration gates; schema 1 is unchanged.
- Emit a separate result per independent subject/check. Sort by check_id then subject, use relative forward-slash paths and keep output deterministic for identical inputs. A missing prerequisite, excluded subject or unrequested check must not silently vanish or be counted as PASS. Do not emit secrets or raw content. Summary counts, if emitted, count records by status and applicability; they are not a release gate.

Example (synthetic, not a real test result):

```json
{
  "schema_version": 1,
  "repository": "Example",
  "snapshot": {"id": "fixture-001", "dirty": false},
  "standards": {"Engineering_Standards": "fixture-standard"},
  "results": [
    {
      "check_id": "BRANCH_NAME",
      "subject": "feat/old-work",
      "applicability": "EXCLUDED",
      "requirement": "ADVISORY",
      "status": "NOT_RUN",
      "reason_code": "HISTORICAL_BRANCH",
      "message": "Verified branch predates adoption.",
      "evidence": ["fixture:branch-creation-record"],
      "exception_ref": null
    }
  ]
}
```

## Exceptions, status and evidence

- Applicability is separate from execution status. EXCLUDED uses NOT_RUN with an explicit reason (e.g. APPROVED_EXCEPTION, HISTORICAL_BRANCH, OUT_OF_SCOPE). UNKNOWN uses UNVERIFIED. A verified exception records its scope, rationale and approved source reference; honor its conditions. A missing or ambiguous exception is not automatic permission. Safety exclusions override any ordinary project exception.
- PASS requires the named, applicable check to have executed against sufficient evidence. FAIL requires a proven applicable mismatch, not a missing recommendation or unknown input. For an advisory absence, use NOT_RUN with ADVISORY_ABSENCE rather than a violation; record the recommendation in message. Use NOT_RUN for intentional skips; UNVERIFIED for insufficient evidence; INFRA_ERROR and CONFIG_ERROR only for established causes, as defined in REPOSITORY_GOVERNANCE.md.
- Useful reason codes include MATCH, MISMATCH, ADVISORY_ABSENCE, HISTORICAL_BRANCH, APPROVED_EXCEPTION, OUT_OF_SCOPE, NOT_REQUESTED, MISSING_EVIDENCE, AMBIGUOUS_MAPPING, UNSUPPORTED_FORMAT, UNSAFE_PATH, CONFIRMED_INFRA_ERROR and CONFIRMED_CONFIG_ERROR. Additional stable check-specific codes may be documented. No raw exception text containing private paths or values.
- A scanner result is not authorization to integrate or deploy. Only a separately established mandatory gate can be BLOCKED; retain the underlying result and report gate blockage separately with the same evidence. Do not turn an advisory finding into a mandatory gate or hide a failed mandatory check behind a successful summary.
- Existing verification may be reused only when source identity, relevant inputs, scope, environment and check semantics match. In particular, static inspection, local tests, remote CI, real Windows GUI/EXE execution, build and release evidence remain independent. Do not re-run tests or CI solely to populate a report.

## Adoption and acceptance

Implement within the existing approved local inspection tool using standard-library parsing where feasible. Use synthetic fixtures for matching, mismatching, advisory absence, approved exception, historical branch, missing evidence, unknown zero-step failure, and unsafe path exclusion. Include negative cases for prerelease versus final versions, dependency versions, historical references, links outside the root and unavailable remote metadata. Verify that the checker does not mutate files, invoke models, access the network or widen the project allowlist. Implementation and real-host behavior require separate evidence; this document is only the shared contract.
